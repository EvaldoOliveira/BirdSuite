################################################################################
# scripts/utils/helpers.py - SHARED HELPERS: SETTINGS, PATHS, NAMES
#
# PURPOSE:
#   Shared helpers of the Python side: the settings (BirdSuite.conf read like PHP does), the paths of the
#   layout (core.env), fonts, the language, the species names (common_name, english_name) from the label
#   files, the test location.
#
# DEPENDENCIES:
#   - scripts/utils/core.py
#   - scripts/core.sh
#
# USAGE:
#   Referenced by scripts/birdnet_changeidentification.sh, scripts/disk_species_count.sh,
#   scripts/lib/clips.php, scripts/location_data.py, scripts/most_recent.sh, scripts/purge_protection.py,
#   scripts/purge_stage.py …
################################################################################

import csv
import glob
import json
import os
import re
import subprocess
from collections import OrderedDict
from configparser import _UNSET, ConfigParser
from itertools import chain

from . import core

_settings = None

# the folder layout: core.env through utils/core.py (owner 2026-11-02; core.sh and core.php read the same file)
BASE_PATH = core.BS_PROG
CONFIG_DIR = core.BS_CONFIG
CONF_PATH = core.BS_CONF
LISTS_DIR = core.BS_LISTS
CUSTOM_LISTS_DIR = core.BS_CUSTOM_LISTS
NOTIFY_DIR = core.BS_NOTIFY
DB_PATH = core.BS_DB
MODEL_PATH = core.BS_MODEL
FONT_DIR = os.path.join(core.BS_HOMEPAGE, 'static')
ANALYZING_NOW = core.BS_ANALYZING_NOW

def get_font():
    conf = get_settings()
    if conf['DATABASE_LANG'] == 'ar':
        ret = {'font.family': 'Noto Sans Arabic', 'path': os.path.join(FONT_DIR, 'NotoSansArabic-Regular.ttf')}
    elif conf['DATABASE_LANG'] in ['ja', 'zh_CN', 'zh_TW']:
        ret = {'font.family': 'Noto Sans JP', 'path': os.path.join(FONT_DIR, 'NotoSansJP-Regular.ttf')}
    elif conf['DATABASE_LANG'] == 'ko':
        ret = {'font.family': 'Noto Sans KR', 'path': os.path.join(FONT_DIR, 'NotoSansKR-Regular.ttf')}
    elif conf['DATABASE_LANG'] == 'th':
        ret = {'font.family': 'Noto Sans Thai', 'path': os.path.join(FONT_DIR, 'NotoSansThai-Regular.ttf')}
    else:
        ret = {'font.family': 'Roboto Flex', 'path': os.path.join(FONT_DIR, 'RobotoFlex-Regular.ttf')}
    return ret


class PHPConfigParser(ConfigParser):
    # fallback defaults to configparser's own "no fallback" mark: with None here a missing key came back as None, so
    # getint / getfloat / getboolean(KEY, fallback=...) raised TypeError instead of giving the fallback (2026-12-21: the
    # BirdNET V2.4 range model on a station whose BirdSuite.conf has no DATA_MODEL_VERSION)
    def get(self, section, option, *, raw=False, vars=None, fallback=_UNSET):
        value = super().get(section, option, raw=raw, vars=vars, fallback=fallback)
        if raw:
            return value
        else:
            # (a fallback that is a number comes back as it is: conf.get('KEY', -95) raised on a station without the key)
            return value.strip('"') if isinstance(value, str) else value


# US-121 (2026-10-20): every default of the program, in the base folder beside BirdSuite.conf
DEFAULTS_PATH = core.BS_DEFAULTS


def _load_settings(settings_path=CONF_PATH, force_reload=False):
    global _settings
    if _settings is None or force_reload:
        parser = PHPConfigParser(interpolation=None)
        # preserve case
        parser.optionxform = lambda option: option
        # the defaults first, the station's BirdSuite.conf over them: a key the station never set takes its default
        if os.path.isfile(DEFAULTS_PATH):
            with open(DEFAULTS_PATH) as f:
                parser.read_file(chain(("[top]",), f))
        with open(settings_path) as f:
            lines = chain(("[top]",), f)
            parser.read_file(lines)
        _settings = parser['top']
    return _settings


def get_settings(settings_path=CONF_PATH, force_reload=False):
    settings = _load_settings(settings_path, force_reload)
    return settings


def station_name(conf=None):
    """SITE_NAME, else BirdSuite-<last 4 of the board's MAC>, the default the pages show (scripts/lib/station.php
    default_sitename()): the BirdSuiteNest folder and sidecar, the notification titles and texts (2026-12-11 run 23, #165:
    an unnamed station uploaded as 'station', two of them into one folder)."""
    station_name = str((get_settings() if conf is None else conf).get('SITE_NAME') or '').strip('"\' ')
    if not station_name:
        # the station's ID: its own network port's MAC, never a USB adapter's (as common.php station_mac())
        mac = ''
        names = sorted(os.listdir('/sys/class/net')) if os.path.isdir('/sys/class/net') else []
        for wireless in (False, True):
            for i in names:
                d = f'/sys/class/net/{i}'
                if mac or not os.path.isdir(f'{d}/device') or os.path.isdir(f'{d}/wireless') != wireless:
                    continue
                own = (os.path.basename(os.path.realpath(f'{d}/device/subsystem')) != 'usb'
                       or os.path.basename(os.path.realpath(f'{d}/device/driver')) in ('smsc95xx', 'lan78xx'))
                try:
                    with open(f'{d}/address') as f:
                        m = f.read().strip()
                except OSError:
                    continue
                if own and m and m != '00:00:00:00:00:00':
                    mac = m.replace(':', '')[-4:].upper()
        # the last 4 digits of the MAC (owner 2026-11-05, privacy), as field_net.py ap_ssid()
        station_name = 'BirdSuite' + ('-' + mac if mac else '')
    return station_name


def is_test_location(conf=None):
    """The station is at the built-in Test / Playback location (owner 2026-10-20; config/locations/locations.json, "builtin":
    "test"): nothing is notified or uploaded, so playing recordings to the station leaves only its own records behind."""
    from . import locations  # the current location: LOCATION_ID, else the one holding the coordinates (owner 2026-10-21)
    loc = locations.current(conf or get_settings())
    return bool(loc) and loc.get('builtin') == 'test'


def get_open_files_in_dir(dir_name):
    result = subprocess.run(['lsof', '-w', '-Fn', '+D', f'{dir_name}'], check=False, capture_output=True)
    ret = result.stdout.decode('utf-8')
    err = result.stderr.decode('utf-8')
    if err:
        raise RuntimeError(f'{ret}:\n {err}')
    names = [line.lstrip('n') for line in ret.splitlines() if line.startswith('n')]
    return names


# the dated folders of an older recorder, <Month>-<Year>/<Day>-<Weekday> (date +%B-%Y/%d-%A)
_DATED_REC = re.compile(r'^[^/]+-\d{4}/\d{2}-[^/]+/[^/]+$')


def get_wav_files():
    conf = get_settings()
    # only the dated folders of an older recorder beside StreamData: '*/*/*.wav' also took the audio of an External
    # files import (External/<folder>/*.wav), analysed it as live recordings and deleted it (2026-11-14 review)
    dated = [f for f in glob.glob(os.path.join(conf['RECS_DIR'], '*/*/*.wav'))
             if _DATED_REC.match(os.path.relpath(f, conf['RECS_DIR']))]
    files = dated + glob.glob(os.path.join(conf['RECS_DIR'], 'StreamData/*.wav'))
    files.sort()
    files = [os.path.join(conf['RECS_DIR'], file) for file in files]
    # compared by their real paths (2026-11-17 review 4, T1-01): StreamData is a link to the RAM drive
    # (/run/birdsuite-streamdata) while it is on, and lsof names the files there, so the recording still being written
    # was taken for a finished one
    rec_dir = os.path.realpath(os.path.join(conf['RECS_DIR'], 'StreamData'))
    open_recs = {os.path.realpath(f) for f in get_open_files_in_dir(rec_dir)}
    files = [file for file in files if os.path.realpath(file) not in open_recs]
    return files


def get_language(language=None):
    if language is None:
        language = get_settings()['DATABASE_LANG']
    file_name = os.path.join(MODEL_PATH, f'l18n/labels_{language}.json')
    with open(file_name) as f:
        ret = json.loads(f.read())
    return ret


def save_language(labels, language):
    file_name = os.path.join(MODEL_PATH, f'l18n/labels_{language}.json')
    with open(file_name, 'w') as f:
        f.write(json.dumps(OrderedDict(sorted(labels.items())), indent=2, ensure_ascii=False))


# Species names are presentation only (owner 2026-11-05, "one index only"): the database, the analysis, the lists and
# the files know a species by its scientific name alone; the English name (the model's own: the V3 labels, then
# the English l18n file, which also names the species of older detections) and the common name (the l18n file of the Common name Language,
# falling back on the English one, then on the scientific name) are looked up when something is shown or sent. Same
# rule as common.php get_english_name() / common_name(). The maps follow a change of language or labels (mtime).
_name_maps = {}


def _name_map(key, paths, parse):
    stamp = tuple((p, os.path.getmtime(p)) for p in paths if os.path.exists(p))
    cached = _name_maps.get(key)
    if cached and cached[0] == stamp:
        return cached[1]
    names = {}
    for path, _ in stamp:
        try:
            for sci, name in parse(path):
                if sci and name:
                    names.setdefault(sci, name)
        except (OSError, ValueError, AttributeError):
            pass
    _name_maps[key] = (stamp, names)
    return names


def _label_lines(path):
    with open(path, encoding='utf-8') as f:
        for line in f:
            sci, _, name = line.strip().partition('_')
            yield sci, name


def _json_items(path):
    with open(path, encoding='utf-8') as f:
        return list(json.load(f).items())


def english_name(sci):
    labels = sorted(p for p in glob.glob(os.path.join(MODEL_PATH, 'BirdNET-Plus_*_Labels.txt')) if '_Geo_' not in p)
    names = _name_map('en', [*labels, os.path.join(MODEL_PATH, 'l18n', 'labels_en.json'),
                                   os.path.join(MODEL_PATH, 'l18n', 'custom_names_en.json')],  # species a model of a module adds
                      lambda p: _json_items(p) if p.endswith('.json') else _label_lines(p))
    return names.get(sci or '', '')


def common_name(sci, language=None):
    if language is None:
        try:
            language = get_settings()['DATABASE_LANG'] or 'en'
        except Exception:  # noqa: BLE001  no readable settings (a test, a tool run elsewhere): English
            language = 'en'
    language = re.sub(r'[^A-Za-z_]', '', language) or 'en'
    names = _name_map('com_' + language, [os.path.join(MODEL_PATH, 'l18n', f'labels_{language}.json'),
                                           os.path.join(MODEL_PATH, 'l18n', f'custom_names_{language}.json')], _json_items)
    return names.get(sci or '') or english_name(sci) or (sci or '')


def db_names(con):
    """com_name(Sci_Name) and en_name(Sci_Name) as SQL functions of a sqlite3 connection (as common.php db_names())."""
    con.create_function('com_name', 1, common_name, deterministic=True)
    con.create_function('en_name', 1, english_name, deterministic=True)
    return con


_AVILIST = None


def avilist_name(sci):
    """The AviList v2026 name of a scientific name (model/taxonomy/clements_to_avilist.json, US-168); itself when the
    table has no entry (already AviList, not a species, or a name the owner has not decided yet)."""
    global _AVILIST
    if _AVILIST is None:
        try:
            with open(os.path.join(MODEL_PATH, 'taxonomy', 'clements_to_avilist.json'), encoding='utf-8') as f:
                _AVILIST = {k: v['to'] for k, v in json.load(f)['names'].items()}
        except (OSError, ValueError, KeyError):
            _AVILIST = {}
    return _AVILIST.get(sci, sci)


def read_v3_labels(path):
    """Rows of a BirdNET+ V3 labels table as dicts sci, com, cls, species (True for a species, False for a sound class).

    The V3.0 preview table is ';' separated (idx, sci_name, com_name, class), the V3.0 one ',' separated (ix,
    scientific_name, common_name, taxon_group, record_type)."""
    with open(path, encoding='utf-8-sig') as f:
        sep = ';' if ';' in f.readline() else ','
        f.seek(0)
        out = []
        for r in csv.DictReader(f, delimiter=sep):
            sci = r.get('sci_name') or r.get('scientific_name') or ''
            if sci:
                out.append({'sci': sci, 'com': r.get('com_name') or r.get('common_name') or '',
                            'cls': (r.get('class') or r.get('taxon_group') or '').strip(),
                            'species': (r.get('record_type') or 'species') == 'species'})
    return out


def get_model_labels(model=None):
    if model is None:
        model = get_settings()['MODEL']
    file_name = os.path.join(MODEL_PATH, f'{model}_Labels.txt')
    with open(file_name) as f:
        labels = [line.strip() for line in f.readlines()]
    if labels and labels[0].count('_') == 1:
        labels = [re.sub(r'_.+$', '', label) for label in labels]
    return labels


# Species folders and clip names by the scientific name only (owner 2026-10-24), the same rule as common.php
# species_folder(): By_Date/<date>/<Sci_safe>/<Sci_safe>-<date>_<time>-...
def name_safe(name):
    return str(name or '').replace("'", '').replace(' ', '_')


def species_folder(sci):
    return name_safe(sci)


# what follows the species in a clip's name: -<date>_<time>-... (BirdSuite) or -<confidence>-<date>-... (BirdNET-Pi)
CLIP_TAIL = re.compile(r'-(\d{1,3}-)?\d{4}-\d{2}-\d{2}[-_]')


def clip_rest(file_name):
    """The clip's name without its species: '-2026-10-01_06h00m01s-...'; '' when it has no date in it."""
    m = CLIP_TAIL.search(str(file_name))
    return str(file_name)[m.start():] if m else ''


def clip_target(sci, com, file_name):
    """(the folder a clip is in, its name in the scientific-name layout), for the imports of BirdNET-Pi clips."""
    s, c, f = name_safe(sci), name_safe(com), str(file_name)
    m = CLIP_TAIL.search(f)
    if s and f.startswith(s + '-'):
        folder = s
    elif m and not (c and f.startswith(c + m.group(0))):
        folder = f[:m.start()]  # an old clip named in another language: its folder is the start of its name
    else:
        folder = c
    if m:
        return folder, s + f[m.start():]
    for p in (s, c):  # no date in the name: only the species part is replaced
        if p and f.startswith(p):
            return folder, s + f[len(p):]
    return folder, f'{s}-{f}'


def clip_rel(date, sci, file_name):
    return os.path.join(str(date), species_folder(sci), file_name)



def set_label_file():
    lang = get_language()
    # in AviList v2026 (US-168), as the model gives them: one line per class of the model, so a lump of BirdNET V2.4 or 6K
    # appears twice (the line count is how birdnet_analysis.py sees a labels file of another model)
    labels = [f'{name}_{lang.get(name, name)}\n' for name in map(avilist_name, get_model_labels())]
    file_name = os.path.join(MODEL_PATH, 'labels.txt')
    if os.path.islink(file_name):
        os.remove(file_name)
    with open(file_name, 'w') as f:
        f.writelines(labels)
