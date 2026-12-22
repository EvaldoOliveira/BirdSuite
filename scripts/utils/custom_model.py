################################################################################
# scripts/utils/custom_model.py - CUSTOM MODELS (US-165): CLASSES, PARAMETERS, NOISE LOG
#
# PURPOSE:
#   What the analysis (utils/custom_analysis.py), the Create model engine (create_model.py) and the pages share about the station's own
#   models: the class of a training folder (<scientific name>_<sound type>, Noise_<subtype>), the custom root, the
#   parameters per class (config/custom_model.json), the classes of a Custom model, and the noise log and alert.
#
# DEPENDENCIES:
#   - scripts/utils/core.py, scripts/utils/helpers.py, scripts/utils/reporting.py
#
# USAGE:
#   Referenced by scripts/utils/custom_analysis.py, scripts/create_model.py
################################################################################

"""Custom models (US-165): a classifier trained on the BirdNET+ V3 embeddings, shipped as one ONNX with V3."""

import contextlib
import datetime
import json
import logging
import os
import re
import unicodedata

from . import core
from .helpers import MODEL_PATH, avilist_name, get_settings

log = logging.getLogger(__name__)

PREFIX = 'Custom_'
BASE_MODEL = 'BirdNET-Plus_V3.0_Global_10K'
UNTYPED = 'nao-classificado'
OTHER = '_other'  # the station's other sounds: never reported, only teaches the model what is none of the classes
NOISE_PREFIXES = ('noise', 'ruido')
BACKGROUND = ('background', 'fundo')
GUNSHOT = ('tiro', 'disparo', 'gunshot')
PARAMS_PATH = os.path.join(core.BS_CONFIG, 'custom_model.json')
TRAIN_STATE = os.path.join(core.BS_STATE, 'custom_model_train.json')
NOISE_LOG = os.path.join(core.BS_STATE, 'custom_noise.jsonl')
NOISE_ALERTS = os.path.join(core.BS_STATE, 'custom_noise_alert.json')
NAME_RE = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
_BINOMIAL = re.compile(r'^([A-Z][a-z]+)[ _]([a-z][a-z-]+)(?:[ _](.+))?$')


def _plain(text):
    return ''.join(c for c in unicodedata.normalize('NFD', str(text)) if unicodedata.category(c) != 'Mn').lower()


def is_custom(model):
    return str(model or '').startswith(PREFIX)


def location_model_name(model):
    """The model whose location model and class list a model uses: a Custom model is BirdNET+ V3.0 underneath
    (utils/custom_analysis.py CustomV3), so the location filter, the Probability and the region-rare alerts come from
    V3.0 as in the analysis; any other model is its own."""
    return BASE_MODEL if is_custom(model) else model


def settings():
    """The module's own settings: "@settings" of config/custom_model.json (root, conf)."""
    s = load_params().get('@settings')
    return s if isinstance(s, dict) else {}


def root(conf=None):
    """The folder of the training sounds: the setting when it is a folder of its own inside the station user's home (not
    the home itself, not a dot folder, not inside the program or the recordings), else ~/Custom."""
    default = os.path.join(core.BS_HOME, 'Custom')
    value = os.path.realpath(os.path.expanduser(str(settings().get('root') or '').strip() or default))
    home = os.path.realpath(core.BS_HOME)
    inside = lambda p, d: p == d or p.startswith(d.rstrip('/') + '/')  # noqa: E731
    rel = os.path.relpath(value, home)
    if not inside(value, home) or value == home or rel.startswith('.') or inside(value, os.path.realpath(core.BS_PROG)) \
            or inside(value, os.path.realpath(core.BS_RECS)):
        return default
    return value


def default_conf(conf=None):
    try:
        return float(settings().get('conf') or 0.7)
    except (TypeError, ValueError):
        return 0.7


def parse_folder(name):
    """The class of a training folder: dict(kind 'bird' | 'noise', species, type, cls), or None (not recognised).

    'Turdus rufiventris_canto', 'Turdus_rufiventris_canto' -> bird Turdus rufiventris, type canto (AviList name);
    'Turdus rufiventris' -> type nao-classificado; 'Noise_motor', 'Ruido_tiro', 'Ruído_fundo' -> noise, subtype."""
    name = str(name).strip()
    head, sep, sub = name.partition('_')
    if sep and _plain(head) in NOISE_PREFIXES and sub.strip():
        return {'kind': 'noise', 'species': '', 'type': sub.strip(), 'cls': f'{head}_{sub.strip()}'}
    m = _BINOMIAL.match(name)
    if not m:
        return None
    species = avilist_name(f'{m.group(1)} {m.group(2)}')
    stype = (m.group(3) or '').strip() or UNTYPED
    return {'kind': 'bird', 'species': species, 'type': stype, 'cls': f'{species}_{stype}'}


def class_of(cls):
    """(kind, species, type) of a class name of a Custom model."""
    if cls == OTHER:
        return 'other', '', ''
    p = parse_folder(cls)
    return (p['kind'], p['species'], p['type']) if p else ('other', '', '')


def folder_name(species, stype):
    return f'{species}_{stype}'


def load_params():
    try:
        with open(PARAMS_PATH, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_params(params):
    tmp = PARAMS_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(params, f, indent=1, ensure_ascii=False, sort_keys=True)
    os.replace(tmp, PARAMS_PATH)


def class_params(cls, params=None, conf=None):
    """min_conf, drops, alert of a class: config/custom_model.json, else the defaults (US-165)."""
    params = load_params() if params is None else params
    kind, _, stype = class_of(cls)
    p = params.get(cls) or {}
    out = {'min_conf': float(p.get('min_conf', default_conf(conf)))}
    if kind == 'noise':
        out['drops'] = bool(p.get('drops', _plain(stype) not in BACKGROUND))
        out['alert'] = bool(p.get('alert', _plain(stype) in GUNSHOT))
    return out


def model_dir(name):
    return os.path.join(MODEL_PATH, name)


def read_classes(name):
    with open(os.path.join(model_dir(name), 'classes.json'), encoding='utf-8') as f:
        return json.load(f)


def list_models():
    """The Custom models installed (current versions), by name."""
    out = []
    with contextlib.suppress(OSError):
        for entry in sorted(os.listdir(MODEL_PATH)):
            if entry.startswith(PREFIX) and os.path.isfile(os.path.join(MODEL_PATH, entry, f'{entry}.onnx')):
                out.append(entry)
    return out


# ---- noise log and alert (the analysis) --------------------------------------------------------------------------

def log_noise(file, start, stop, cls, score, conf):
    """One noise window: its clip kept as evidence, a line in the noise log, the alert when the class has it."""
    from .reporting import extract_safe  # lazy: the analysis imports this module, reporting is heavy
    stype = class_of(cls)[2]
    when = file.file_date + datetime.timedelta(seconds=float(start))
    folder = os.path.join(conf['EXTRACTED'], 'Noise', when.strftime('%Y-%m-%d'))
    clip = os.path.join(folder, f'{cls}-{when.strftime("%Y-%m-%d_%Hh%Mm%Ss")}-{round(score * 100)}.{conf.get("AUDIOFMT") or "flac"}')
    try:
        os.makedirs(folder, exist_ok=True)
        extract_safe(file.file_name, clip, float(start), float(stop))
    except Exception as e:  # noqa: BLE001  the log line is kept without its clip
        log.warning('noise clip not kept: %s', e)
        clip = ''
    line = {'time': when.strftime('%Y-%m-%d %H:%M:%S'), 'class': cls, 'type': stype, 'score': round(float(score), 4),
            'clip': os.path.relpath(clip, conf['EXTRACTED']) if clip else ''}
    with open(NOISE_LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(line, ensure_ascii=False) + '\n')
    _trim_noise()
    if class_params(cls, conf=conf).get('alert'):
        _alert(line, clip, conf)


def _trim_noise(keep=2000):
    """The log keeps its last lines; the clips of the lines that left it go too."""
    try:
        if os.path.getsize(NOISE_LOG) < 400 * keep:
            return
        with open(NOISE_LOG, encoding='utf-8') as f:
            lines = f.readlines()
    except OSError:
        return
    if len(lines) <= keep:
        return
    extracted = get_settings()['EXTRACTED']
    for old in lines[:-keep]:
        with contextlib.suppress(ValueError, OSError, KeyError):
            clip = json.loads(old).get('clip')
            if clip:
                os.remove(os.path.join(extracted, clip))
    with open(NOISE_LOG + '.tmp', 'w', encoding='utf-8') as f:
        f.writelines(lines[-keep:])
    os.replace(NOISE_LOG + '.tmp', NOISE_LOG)


def _alert(line, clip, conf):
    from .helpers import is_test_location
    if is_test_location(conf):
        return  # Test / Playback sends nothing
    try:
        with open(NOISE_ALERTS, encoding='utf-8') as f:
            sent = json.load(f)
    except (OSError, ValueError):
        sent = {}
    now = datetime.datetime.now().timestamp()
    if now - float(sent.get(line['class'], 0)) < 600:
        return  # at most one alert per subtype every 10 minutes
    sent[line['class']] = now
    with open(NOISE_ALERTS, 'w', encoding='utf-8') as f:
        json.dump(sent, f)
    try:
        from .i18n import fmt_num, t
        from .notifications import notify
        body = t('str_noise_alert_body', type=line['type'], time=line['time'], score=fmt_num(line['score'], 2))
        notify(body, t('str_noise_alert_title', type=line['type']), clip or '')
    except Exception as e:  # noqa: BLE001  an alert that cannot go is logged, the analysis goes on
        log.warning('noise alert not sent: %s', e)
