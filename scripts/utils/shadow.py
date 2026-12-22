################################################################################
# scripts/utils/shadow.py - SHADOW MODE
#
# PURPOSE:
#   Shadow mode: a second model analyses the same recordings, beside the official one.
#
# DEPENDENCIES:
#   - scripts/utils/classes.py
#   - scripts/utils/helpers.py
#   - scripts/utils/models.py
#   - scripts/createdb.sh
#
# USAGE:
#   Referenced by scripts/utils/analysis.py
################################################################################

"""Shadow mode: a second model analyses the same recordings, beside the official one.

The official model (MODEL) keeps feeding birds.db, the extractions and the notifications. The shadow model
(SHADOW_MODEL_NAME) only writes what it would have detected to a database of its own (config/data/birds_shadow.db), so
both can be compared over weeks before a model switch. Nothing is extracted and nobody is notified.

BirdSuite.conf keys (none of them ends in the name of an official key: the settings pages once rewrote those with unanchored
patterns such as "/MODEL=.*/"): SHADOW_MODEL_NAME (empty = off), SHADOW_MIN_CONF, SHADOW_SENS and
SHADOW_GEO_THRESH (location threshold of the shadow model); a missing key takes the factory value (factory_defaults.conf).
"""
import logging
import os
import sqlite3
import time

from . import analysis, core, locations, modules
from .classes import Detection
from .helpers import get_language, get_settings
from .models import V3_MODELS, get_model, is_human

log = logging.getLogger(__name__)

SHADOW_DB_PATH = core.BS_SHADOW_DB  # config/data, with the station's data (#132)
SHADOW_MODEL = None
SHADOW_FAILED = False


def conf_float(conf, key, default):
    # conf.getfloat(key, fallback=...) cannot be used: PHPConfigParser.get() turns a missing key into None,
    # which getfloat() then feeds to float()
    try:
        return float(conf.get(key, fallback=None))
    except (TypeError, ValueError):
        return default


def shadow_settings():
    conf = get_settings()
    return {
        # SHADOW_ENABLED=0 keeps the shadow model and its parameters configured but inactive;
        # absent = off (the default)
        'enabled': (conf.get('SHADOW_ENABLED', fallback='0') or '0').strip() not in ('0', 'false', 'no', ''),
        'model': (conf.get('SHADOW_MODEL_NAME', fallback=None) or '').strip(),
        # the defaults are the ones the BirdNET Live app uses for BirdNET+ V3.0
        'confidence': conf_float(conf, 'SHADOW_MIN_CONF', 0.7),
        'sensitivity': conf_float(conf, 'SHADOW_SENS', 1.25),
        # the location threshold is the station's own unless the shadow model gets one of its own
        'sf_thresh': conf_float(conf, 'SHADOW_GEO_THRESH', 0.99),
    }


def build_shadow_model(settings):
    extra = modules.first('get_model', settings['model'], settings['sensitivity'], settings['sf_thresh'])
    if extra is not None:
        return extra  # a model of an installed module (utils/modules.py)
    if settings['model'] in V3_MODELS:
        return V3_MODELS[settings['model']](settings['sensitivity'], settings['sf_thresh'])
    model = get_model(settings['model'])
    # get_model() builds the model with the OFFICIAL sensitivity and location threshold: give it the shadow ones
    if model is not None and hasattr(model, '_sensitivity'):
        model._sensitivity = max(0.5, min(1.0 - (settings['sensitivity'] - 1.0), 1.5))
    meta_model = getattr(model, '_mdata_model', None)
    if hasattr(meta_model, '_sf_thresh'):
        meta_model._sf_thresh = settings['sf_thresh']
    return model


def load_shadow_model():
    global SHADOW_MODEL, SHADOW_FAILED
    settings = shadow_settings()
    if not settings['model'] or not settings['enabled'] or SHADOW_FAILED:
        return None
    if settings['model'] == get_settings()['MODEL']:
        log.warning('SHADOW_MODEL_NAME is the official model: shadow mode is off')
        SHADOW_FAILED = True
        return None
    if SHADOW_MODEL is None:
        log.info('LOADING SHADOW MODEL %s...', settings['model'])
        try:
            SHADOW_MODEL = build_shadow_model(settings)
        except Exception as e:  # noqa: BLE001  any error here is logged and the station goes on
            # a broken shadow model must never stop the station
            log.error('Shadow model could not be loaded, shadow mode is off until restart: %s', e)
            SHADOW_FAILED = True
            return None
        if SHADOW_MODEL is None:
            log.error('Unknown SHADOW_MODEL_NAME %s, shadow mode is off until restart', settings['model'])
            SHADOW_FAILED = True
            return None
        log.info('SHADOW MODEL LOADED!')
    return SHADOW_MODEL


def overlaps_human(start, end):
    return any(start < h_end and end > h_start for h_start, h_end in analysis.LAST_HUMAN_SLOTS)


def run_shadow_analysis(file):
    """Analyse a recording with the shadow model. Call it right after run_analysis() on the same file."""
    model = load_shadow_model()
    if model is None:
        return []

    settings = shadow_settings()
    conf = get_settings()
    overlap = conf.getfloat('OVERLAP')
    include_list = analysis.loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'include_species_list.txt'))
    exclude_list = analysis.loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'exclude_species_list.txt'))
    whitelist_list = analysis.loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'whitelist_species_list.txt'))
    names = get_language(conf['DATABASE_LANG'])
    model_names = getattr(model, 'common_names', {})

    start = time.time()
    try:
        chunks = analysis.readAudioData(file.file_name, overlap, model.sample_rate, model.chunk_duration)
    except Exception as e:  # noqa: BLE001  any error here is logged and the station goes on
        log.error('Shadow analysis could not read %s: %s', file.file_name, e)
        return []

    model.set_meta_data(conf.getfloat('LATITUDE'), conf.getfloat('LONGITUDE'), file.week48)
    predicted_species_list = model.get_species_list()

    extra_scores = getattr(model, 'extra_scores', None)
    if extra_scores is not None:
        extra_scores.clear()
    preds = [model.predict(chunk) for chunk in chunks]
    hook = modules.first('window_filter', model, conf, False)
    # privacy through the shadow model (owner 2026-10-25): the official model has no human class (the BirdNET+ V3.0
    # preview) and this one has (V3.0's Homo sapiens), with a privacy threshold set: its human windows drop the official detections too (the analysis service)
    if not analysis.LAST_MODEL_HAS_HUMAN and conf_float(conf, 'PRIVACY_THRESHOLD', 0) > 0 \
            and any(is_human(x) for x in (getattr(model, 'labels', None) or [])):
        analysis.SHADOW_HUMAN_SLOTS[:] = analysis.human_slots(preds, model.chunk_duration, overlap)
    detections = []
    pred_start = 0.0
    for i, p in enumerate(preds):
        pred_end = pred_start + model.chunk_duration
        noise, typed = hook(extra_scores[i], None, file) if hook is not None and i < len(extra_scores) else (False, {})
        # a human voice here (official model, or this one for privacy): the shadow model keeps nothing of that window;
        # a window the module's model drops (a noise class) neither
        if not noise and not overlaps_human(pred_start, pred_end) and not any(pred_start < e and pred_end > s for s, e in analysis.SHADOW_HUMAN_SLOTS):
            seen = set()
            for sci_name, confidence in p[:10]:
                if confidence < settings['confidence']:
                    break
                if is_human(sci_name):
                    continue
                if sci_name not in include_list and len(include_list) != 0:
                    continue
                if sci_name in exclude_list and len(exclude_list) != 0:
                    continue
                if sci_name not in predicted_species_list and len(predicted_species_list) != 0 and sci_name not in whitelist_list:
                    continue
                com_name = names.get(sci_name) or model_names.get(sci_name, sci_name)
                d = Detection(file.file_date, pred_start, pred_end, sci_name, com_name, confidence)
                d.sound_type = typed.get(sci_name, (None,))[0]
                seen.add(sci_name)
                detections.append(d)
            # a species only the module's model hears
            for sci_name, (stype, score) in typed.items():
                if sci_name in seen or sci_name in exclude_list or (include_list and sci_name not in include_list):
                    continue
                d = Detection(file.file_date, pred_start, pred_end, sci_name, names.get(sci_name) or sci_name, score)
                d.sound_type = stype
                detections.append(d)
        pred_start = pred_end - overlap

    write_shadow_detections(file, detections, settings)
    log.info('SHADOW DONE! %d detections, time %.2f SECONDS', len(detections), time.time() - start)
    return detections


def drop_common_names(con):
    """One index only (owner 2026-11-05): the shadow database follows birds.db (scripts/createdb.sh) and knows a species by
    its scientific name alone. A database of an older version loses its Com_Name column once: the indexes that hold it
    first (SQLite refuses to drop an indexed column), then DROP COLUMN (SQLite 3.35+)."""
    if 'Com_Name' not in [r[1] for r in con.execute("PRAGMA table_info(detections)")]:
        return
    for idx in [r[1] for r in con.execute("PRAGMA index_list(detections)")]:
        if 'Com_Name' in [r[2] for r in con.execute(f'PRAGMA index_info("{idx}")')]:
            con.execute(f'DROP INDEX IF EXISTS "{idx}"')
    con.execute("ALTER TABLE detections DROP COLUMN Com_Name")
    con.commit()
    log.info('Shadow database: the common names left the database')


def write_shadow_detections(file, detections, settings):
    if not detections:
        return
    conf = get_settings()
    con = None
    try:
        con = sqlite3.connect(SHADOW_DB_PATH, timeout=10)
        con.execute("""CREATE TABLE IF NOT EXISTS detections (
            Date DATE, Time TIME, Sci_Name VARCHAR(100) NOT NULL,
            Confidence FLOAT, Lat FLOAT, Lon FLOAT, Cutoff FLOAT, Week INT, Sens FLOAT, Overlap FLOAT,
            File_Name VARCHAR(100) NOT NULL, Model VARCHAR(100) NOT NULL, Location INTEGER)""")
        drop_common_names(con)
        if 'Sound_Type' not in [r[1] for r in con.execute('PRAGMA table_info(detections)')]:
            con.execute('ALTER TABLE detections ADD COLUMN Sound_Type TEXT')  # the sound type a module's model gives
        con.execute("CREATE INDEX IF NOT EXISTS detections_date_time ON detections (Date, Time)")
        loc_id = locations.current_id(conf)
        # the species by its scientific name only: the common name is presentation, looked up when shown
        con.executemany("INSERT INTO detections (Date, Time, Sci_Name, Confidence, Lat, Lon, Cutoff, Week, Sens, "
                        "Overlap, File_Name, Model, Location, Sound_Type) SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ? "
                        # not twice for a recording analysed again (as the station's own database)
                        "WHERE NOT EXISTS (SELECT 1 FROM detections WHERE Date = ? AND Time = ? AND Sci_Name = ? AND File_Name = ? AND Model = ?)", [
            (d.date, d.time, d.scientific_name, d.confidence, conf['LATITUDE'], conf['LONGITUDE'],
             settings['confidence'], str(d.week), settings['sensitivity'], conf['OVERLAP'],
             os.path.basename(file.file_name), settings['model'], loc_id, getattr(d, 'sound_type', None),
             d.date, d.time, d.scientific_name, os.path.basename(file.file_name), settings['model']) for d in detections])
        con.commit()
    except sqlite3.Error as e:
        log.warning('Shadow database: %s', e)
    finally:
        if con is not None:
            con.close()
