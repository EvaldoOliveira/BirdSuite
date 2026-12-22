################################################################################
# scripts/utils/analysis.py - THE ANALYSIS ENGINE
#
# PURPOSE:
#   The analysis engine: loads the model(s), splits a recording into chunks, runs the inference, filters human
#   voice, applies the settings (reloaded when the configuration changes) and returns the detections; used by
#   birdnet_analysis.py.
#
# DEPENDENCIES:
#   - scripts/utils/classes.py
#   - scripts/utils/daylight.py
#   - scripts/utils/helpers.py
#   - scripts/utils/models.py
#   - scripts/utils/shadow.py
#   - scripts/select_species_list.py
#
# USAGE:
#   python3 scripts/utils/analysis.py <arguments> (see main)
#   Referenced by scripts/ebird_report.py, scripts/model_page.php, scripts/select_species_list.py,
#   scripts/species_tools.php
################################################################################

import datetime
import json
import logging
import os
import time

import librosa
import numpy as np

from . import core, modules
from .classes import Detection
from .daylight import is_daylight
from .helpers import CONF_PATH, get_language, get_settings, is_test_location
from .helpers import common_name as extra_common_name
from .models import get_model, is_human

log = logging.getLogger(__name__)

MODEL = None
# BirdSuite.conf as last read here: a change (Now page: minimum confidence, sensitivity, overlap) applies from the next
# recording without restarting the service (owner 2026-10-09)
_CONF_MTIME = None
_MODEL_SENS = None
# time slots of the last analysed file that the privacy filter blanked (start, end)
LAST_HUMAN_SLOTS = []
# the official model has a human class (BirdNET+ V3.0's Homo sapiens, the 'Human ...' classes of BirdNET V2.4 and 6K)
# or not (the BirdNET+ V3.0 preview): without one, the privacy filter can only work through a shadow model that has it
# (owner 2026-10-25, utils/shadow.py), which fills SHADOW_HUMAN_SLOTS
LAST_MODEL_HAS_HUMAN = True
# the lowest score of Homo sapiens (BirdNET+ V3.0) that counts for the privacy filter (filter_humans); the human classes
# of BirdNET V2.4 and 6K count at any score, as they always did
HUMAN_MIN_SCORE = 0.005
SHADOW_HUMAN_SLOTS = []
# the extra scores of each window of the last recording, when the model in use is one of a module (utils/modules.py):
# time slot -> the scores the module's window filter reads
LAST_EXTRA = {}


class UnreadableRecording(Exception):
    """A recording the engine cannot read (not an audio file, a name that is not the station's): birdnet_analysis.py puts
    it in the quarantine (2026-11-06 deep review E1: it failed again at every start, from the backlog)."""


def loadCustomSpeciesList(path):
    species_list = []
    if os.path.isfile(path):
        with open(path) as csfile:
            # a blank line is no species: one in the active list made it "not empty" and excluded every detection (2026-11-14 review)
            species_list = [line.strip().split('_')[0] for line in csfile.readlines() if line.strip()]

    return species_list


_REGION = {'key': None, 'week': {}}


def loadRegionWeek(week48):
    # the probability of occurrence of every species this week (1-48) from scripts/region_profile.json, {} without it;
    # read again only when the file or the week changes (it is 2-3 MB, the analysis asks every recording)
    path = os.path.join(core.BS_SCRIPTS, 'region_profile.json')
    try:
        key = (os.path.getmtime(path), int(week48))
        if _REGION['key'] != key:
            with open(path, encoding='utf-8') as f:
                data = json.load(f).get('data', {})
            _REGION['week'] = {sci: float(v[int(week48) - 1]) for sci, v in data.items() if len(v) >= int(week48)}
            _REGION['key'] = key
        return _REGION['week']
    except (OSError, ValueError, TypeError, IndexError):
        return {}


def loadSpeciesConfidence(path):
    # US-48: per-species minimum confidence, one 'Sci_Name=0.60' per line
    # (written by the Species Management page); unlisted species use CONFIDENCE
    thresholds = {}
    if os.path.isfile(path):
        with open(path) as f:
            for line in f:
                sci_name, _, value = line.strip().partition('=')
                try:
                    value = float(value)
                except ValueError:
                    continue
                if sci_name and 0.0 < value < 1.0:
                    thresholds[sci_name] = value
    return thresholds


def splitSignal(sig, rate, overlap, seconds=3.0, minlen=1.5):
    # Split signal with overlap
    sig_splits = []
    for i in range(0, len(sig), int((seconds - overlap) * rate)):
        split = sig[i:i + int(seconds * rate)]

        # End of signal?
        if len(split) < int(minlen * rate):
            break

        # Signal chunk too short? Fill with zeros.
        if len(split) < int(rate * seconds):
            temp = np.zeros(int(rate * seconds))
            temp[:len(split)] = split
            split = temp

        sig_splits.append(split)

    return sig_splits


def readAudioData(path, overlap, sample_rate, chunk_duration):
    log.info('READING AUDIO DATA...')

    # Open file with librosa (uses ffmpeg or libav)
    # soxr ships with librosa; 'kaiser_fast' needs resampy, which is only missed once a model is not 48 kHz
    try:
        sig, rate = librosa.load(path, sr=sample_rate, mono=True, res_type='soxr_hq')
    except Exception as e:  # whatever the reader raises: the file is not a recording the station can read
        raise UnreadableRecording(f'cannot read {os.path.basename(path)}: {e}') from e

    # Split audio into chunks
    chunks = splitSignal(sig, rate, overlap, seconds=chunk_duration)

    log.info('READING DONE! READ %d CHUNKS.', len(chunks))

    return chunks


def analyzeAudioData(chunks, overlap, lat, lon, week):
    detections = []
    model = load_global_model()

    start = time.time()
    log.info('ANALYZING AUDIO...')

    model.set_meta_data(lat, lon, week)
    predicted_species_list = model.get_species_list()

    extra_scores = getattr(model, 'extra_scores', None)
    if extra_scores is not None:
        extra_scores.clear()
    # Parse every chunk
    for chunk in chunks:
        p = model.predict(chunk)
        log.debug("PPPPP: %s", p)
        detections.append(p)

    labeled = {}
    pred_start = 0.0
    LAST_HUMAN_SLOTS.clear()
    SHADOW_HUMAN_SLOTS.clear()
    LAST_EXTRA.clear()
    global LAST_MODEL_HAS_HUMAN
    LAST_MODEL_HAS_HUMAN = any(is_human(x) for x in (getattr(model, 'labels', None) or ['Human']))
    for i, p in enumerate(filter_humans(detections)):
        # Save timestamp and result
        pred_end = pred_start + model.chunk_duration
        labeled[str(pred_start) + ';' + str(pred_end)] = p
        if p[0][0] == 'Human_Human':
            # the shadow model (utils/shadow.py) has to drop the same windows
            LAST_HUMAN_SLOTS.append((pred_start, pred_end))
        elif extra_scores is not None and i < len(extra_scores):
            LAST_EXTRA[str(pred_start) + ';' + str(pred_end)] = extra_scores[i]

        pred_start = pred_end - overlap

    log.info('DONE! Time %.2f SECONDS', time.time() - start)
    return labeled, predicted_species_list


def human_slots(predictions, chunk_duration, overlap):
    """The windows (start, end) the privacy filter drops, from the predictions of every chunk of a recording."""
    out, start = [], 0.0
    for p in filter_humans(predictions):
        if p[0][0] == 'Human_Human':
            out.append((start, start + chunk_duration))
        start = start + chunk_duration - overlap
    return out


def filter_humans(predictions):
    conf = get_settings()
    priv_thresh = conf.getfloat('PRIVACY_THRESHOLD')
    if priv_thresh <= 0:
        return [prediction[:10] for prediction in predictions]  # 0 = the privacy filter is off: nothing is dropped (US-08)
    human_cutoff = max(10, int(6000 * priv_thresh / 100.0))
    log.debug("HUMAN-CUTOFF AT: %d", human_cutoff)
    try:
        if conf.getint('EXTRACTION_LENGTH') > 9:
            log.warning("EXTRACTION_LENGTH is set to %d. Privacy filter might miss human sound, "
                        "if you care about privacy, set EXTRACTION_LENGTH to below 9 or leave empty.", conf.getint('EXTRACTION_LENGTH'))
    except ValueError:
        pass

    # mask for humans: a human class among the top predictions, with a score of at least HUMAN_MIN_SCORE (owner
    # 2026-12-20, US-08): in a quiet window every score is tiny and Homo sapiens of V3.0 can rank high with almost
    # nothing (rank 20 at 0.008 on a silent room); on speech, calls, singing and music V3.0 then still drops every
    # window V2.4 dropped (191 windows of 22 recordings, none missed) and no window of bird-only recordings. The
    # 'Human ...' classes of BirdNET V2.4 and 6K keep their rule: no minimum score
    human_mask = [False] * len(predictions)
    for i, prediction in enumerate(predictions):
        for p in prediction[:human_cutoff]:
            if is_human(p[0]) and (p[1] >= HUMAN_MIN_SCORE or not str(p[0]).startswith('Homo sapiens')):
                human_mask[i] = True
                break

    # mask for predictions that have a human neighbour
    human_neighbour_mask = [False] * len(predictions)
    for i, _ in enumerate(human_mask):
        if i != 0 and human_mask[i - 1]:
            human_neighbour_mask[i] = True
        if i != len(human_mask) - 1 and human_mask[i + 1]:
            human_neighbour_mask[i] = True

    clean_detections = []
    for prediction, human, has_human_neighbour in zip(predictions, human_mask, human_neighbour_mask, strict=False):
        if human or has_human_neighbour:
            log.debug('Overwriting prediction %s', prediction[0])
            kept = [('Human_Human', 0.0)]
        else:
            kept = prediction[:10]
        clean_detections.append(kept)

    return clean_detections


def window_hits(model, conf):
    """The window filter of a model of an installed module (utils/modules.py): a function of (slot, file) giving (drop the
    window, {species: (sound type or None, score)}). Other models: nothing is dropped or added."""
    hook = modules.first('window_filter', model, conf, True)
    if hook is None:
        return lambda slot, file: (False, {})

    def hits(slot, file):
        scores = LAST_EXTRA.get(slot)
        return (False, {}) if scores is None else hook(scores, slot, file)
    return hits


def load_global_model():
    global MODEL
    if MODEL is None:
        log.info('LOADING MODEL...')
        MODEL = get_model()
        log.info('LOADING DONE!')

    return MODEL


def reload_settings_if_changed():
    global _CONF_MTIME, _MODEL_SENS, MODEL
    try:
        mtime = os.path.getmtime(CONF_PATH)
    except OSError:
        return
    if _CONF_MTIME is not None and mtime != _CONF_MTIME:
        conf = get_settings(force_reload=True)
        log.info('settings changed: confidence %s, sensitivity %s, overlap %s, location threshold %s',
                 conf.get('CONFIDENCE'), conf.get('SENSITIVITY'), conf.get('OVERLAP'), conf.get('SF_THRESH'))
        # the sensitivity and the location threshold are built into the model object: load it again when they changed
        if _MODEL_SENS is not None and (conf.get('SENSITIVITY'), conf.get('SF_THRESH')) != _MODEL_SENS:
            MODEL = None
    _CONF_MTIME = mtime
    if _MODEL_SENS is None or MODEL is None:
        _MODEL_SENS = (get_settings().get('SENSITIVITY'), get_settings().get('SF_THRESH'))


class Filters:
    """The station's filters, in this order, for a detection of the model or of a module's extra class (run_analysis)."""

    def __init__(self, file, conf, include_list, exclude_list, whitelist_list, predicted, species_min_prob, region_week, nocturnal):
        self.file, self.conf = file, conf
        self.include_list, self.exclude_list, self.whitelist_list = include_list, exclude_list, whitelist_list
        self.predicted, self.species_min_prob, self.region_week, self.nocturnal = predicted, species_min_prob, region_week, nocturnal

    def passes(self, sci_name, com_name, time_slot, geo=True):
        conf, file = self.conf, self.file
        if sci_name not in self.include_list and len(self.include_list) != 0:
            log.warning("Excluded as INCLUDE_LIST is active but this species is not in it: %s %s", sci_name, com_name)
        elif sci_name in self.exclude_list and len(self.exclude_list) != 0:
            log.warning("Excluded as species in EXCLUDE_LIST: %s %s", sci_name, com_name)
        elif geo and sci_name not in self.predicted and len(self.predicted) != 0 and sci_name not in self.whitelist_list:
            log.warning("Excluded as below Species Occurrence Frequency Threshold: %s %s", sci_name, com_name)
        elif sci_name in self.species_min_prob and sci_name in self.region_week and self.region_week[sci_name] < self.species_min_prob[sci_name]:
            log.warning("Excluded as below the species minimum probability of occurrence (%s < %s): %s %s",
                        self.region_week[sci_name], self.species_min_prob[sci_name], sci_name, com_name)
        elif sci_name in self.nocturnal and is_daylight(file.file_date + datetime.timedelta(seconds=float(time_slot.split(';')[0])),
                                                        conf.getfloat('LATITUDE'), conf.getfloat('LONGITUDE'),
                                                        conf.getint('NOCTURNAL_DAWN_MARGIN', fallback=30), conf.getint('NOCTURNAL_DUSK_MARGIN',
                                                            fallback=30)):
            log.warning("Excluded as a nocturnal species by day: %s %s", sci_name, com_name)
        else:
            return True
        return False


def extra_detections(file, model, names, flt, species_confidence, min_confidence, time_slot, entries, typed):
    """A species the module's model hears and the model did not report at its threshold: a detection of that score."""
    out = []
    reported = {e[0] for e in entries if e[1] >= species_confidence.get(e[0], min_confidence)}
    for sci_name, (stype, score) in typed.items():
        if sci_name in reported or score < species_confidence.get(sci_name, 0.0):
            continue
        com_name = names.get(sci_name) or getattr(model, 'common_names', {}).get(sci_name) or extra_common_name(sci_name)
        # the location filter only knows the model's own species: a species the module adds passes it
        if flt.passes(sci_name, com_name, time_slot, geo=sci_name in getattr(model, 'common_names', {})):
            d = Detection(file.file_date, time_slot.split(';')[0], time_slot.split(';')[1], sci_name, com_name, score)
            if stype:
                d.sound_type, d.type_conf = stype, round(float(score), 4)
            log.info('Detected by the module model: %s %s (%s)', sci_name, stype, score)
            out.append(d)
    return out


def run_analysis(file):
    reload_settings_if_changed()
    include_list = loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'include_species_list.txt'))
    exclude_list = loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'exclude_species_list.txt'))
    whitelist_list = loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'whitelist_species_list.txt'))
    species_confidence = loadSpeciesConfidence(os.path.join(core.BS_LISTS, 'species_confidence.txt'))
    # per-species minimum probability of occurrence (owner 2026-10-22, species page Precision): the week's probability
    # from region_profile.json, the same number the pages show; species_min_prob.txt holds Sci_Name=0.05 lines
    species_min_prob = loadSpeciesConfidence(os.path.join(core.BS_LISTS, 'species_min_prob.txt'))
    region_week = loadRegionWeek(file.week48) if species_min_prob else {}

    conf = get_settings()
    min_confidence = conf.getfloat('CONFIDENCE')
    # species that only sing at night (owner 2026-10-30, US-131): dropped by day, between sunrise and sunset with the margins
    # NOCTURNAL_DAWN_MARGIN / NOCTURNAL_DUSK_MARGIN for the twilight (Species › Night-only species); empty list = no rule. Not at
    # Test / Playback: its recordings come from any hour
    nocturnal = [] if is_test_location(conf) else loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'nocturnal_species_list.txt'))
    # include_species_list.txt is the active species list (a link into species_lists/, chosen in
    # Settings > Location > Species list filter — scripts/select_species_list.py); empty = none
    model = load_global_model()
    names = get_language(conf['DATABASE_LANG'])

    # Read audio data (an unreadable file raises UnreadableRecording: the service quarantines it)
    audio_data = readAudioData(file.file_name, conf.getfloat('OVERLAP'), model.sample_rate, model.chunk_duration)

    # Process audio data and get detections
    raw_detections, predicted_species_list = analyzeAudioData(audio_data, conf.getfloat('OVERLAP'), conf.getfloat('LATITUDE'),
                                                              conf.getfloat('LONGITUDE'), file.week48)
    flt = Filters(file, conf, include_list, exclude_list, whitelist_list, predicted_species_list, species_min_prob, region_week, nocturnal)
    passes = flt.passes
    window = window_hits(model, conf)
    confident_detections = []
    for time_slot, entries in raw_detections.items():
        sci_name, confidence = entries[0]
        log.info('%s-(%s_%s, %s)', time_slot, sci_name, names.get(sci_name, sci_name), confidence)
        drop, typed = window(time_slot, file)
        if drop:
            continue  # the module's model drops this window (a noise class): nothing of it is kept
        for sci_name, confidence in entries:
            if is_human(sci_name):
                continue  # a human class only feeds the privacy filter, never a detection
            if confidence >= species_confidence.get(sci_name, min_confidence):
                # V3 classes missing from the language file keep the model's own common name
                com_name = names.get(sci_name) or getattr(model, 'common_names', {}).get(sci_name, sci_name)
                hit = typed.pop(sci_name, None)
                if passes(sci_name, com_name, time_slot):
                    d = Detection(file.file_date, time_slot.split(';')[0], time_slot.split(';')[1], sci_name, com_name, confidence)
                    if hit and hit[0]:
                        d.sound_type, d.type_conf = hit[0], round(float(hit[1]), 4)
                    confident_detections.append(d)
        confident_detections += extra_detections(file, model, names, flt, species_confidence, min_confidence, time_slot, entries, typed)
    # AVOID_DUPLICITY=1 (Settings > Models): one species per recording — only the species with the
    # highest confidence in this file is kept (all its detections); the others are dropped. It removes the
    # second name a model gives to one song, and also real birds singing in the same seconds.
    if confident_detections and (conf.get('AVOID_DUPLICITY') or '0').strip() == '1':
        best = max(confident_detections, key=lambda d: d.confidence).scientific_name
        for d in confident_detections:
            if d.scientific_name != best:
                log.info('Dropped by the avoid duplicity filter: %s %s (%s)', d.scientific_name, d.common_name, d.confidence)
        confident_detections = [d for d in confident_detections if d.scientific_name == best]
    return confident_detections
