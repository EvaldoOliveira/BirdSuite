#!/usr/bin/env python3
################################################################################
# scripts/ebird_report.py - EBIRD
#
# PURPOSE:
#   EBird (owner 2026-10-27): the species of a day, a week or a month as a table by day and as eBird
#   checklists, with a filter (only the species confirmed by ear, every detection from a minimum confidence,
#   or every detection not answered No), sent by e-mail by the schedule. Every
#   species row carries the weather at the hour it was first heard and every checklist the day's weather
#   (Open-Meteo, no key; N/A without internet). The same days and filter also as one file for iNaturalist's
#   CSV import (owner 2026-11-09): one observation per species, day and location. The same again as a Darwin
#   Core occurrence table (GBIF and the national biodiversity portals) and as a plain table for
#   Observation.org, and the confirmed sounds with their data for xeno-canto and WikiAves (owner 2026-11-10).
#   With sounds, each upload file comes in a zip with the sounds in the format best for its platform.
#
# DEPENDENCIES:
#   - scripts/utils/helpers.py
#   - scripts/utils/i18n.py
#   - scripts/utils/analysis.py
#   - scripts/utils/notifications.py
#   - scripts/utils/core.py
#   - scripts/utils/locations.py
#   - scripts/field_net.py
#
# USAGE:
#   python3 scripts/ebird_report.py <arguments> (see main)
#   Referenced by scripts/ebird_page.php, scripts/lib/locations.php, templates/cleanup.cron
################################################################################

"""eBird (owner 2026-10-27): the species of a day, a week or a month as a table by day and as eBird checklists, with a
filter (only the species confirmed by ear, every detection from a minimum confidence, or every detection not answered
No), sent by e-mail on request or every week by the schedule. Every species row carries the weather at the hour it was
first heard and every checklist the day's weather (Open-Meteo, no key; N/A without internet). The same days and filter
also as one file for iNaturalist's CSV import (owner 2026-11-09), as a Darwin Core occurrence table and as a plain
table for Observation.org (owner 2026-11-10).

  ebird_report.py days FROM TO [mode] [min]   JSON of the table for those days (at most 31: a day, a week, a month)
  ebird_report.py csv FROM TO [mode] [min] [skip] [name]  the eBird Record Format file (one checklist per day and location);
                                              skip = scientific names joined by | (the species unticked on the page)
                                              name = the location name of every checklist (else EBIRD_LOCATION_NAME)
  ebird_report.py zip FROM TO [mode] [min] [skip] [name]  a zip of one eBird file per day (a week or a month)
  ebird_report.py inat FROM TO [mode] [min] [skip] [name] [geoprivacy]  the iNaturalist file (one observation per
                                              species, day and location, any period in one file); geoprivacy = open (the
                                              exact place is shown) or private, else obscured
  ebird_report.py dwc FROM TO [mode] [min] [skip] [name] [place]  the Darwin Core occurrence file (one occurrence per
                                              species, day and location); place = exact (the station's point), else
                                              rounded (coordinates to 0.1 degree)
  ebird_report.py obs FROM TO [mode] [min] [skip] [name] [place]  the same lines as a plain table for Observation.org
  ebird_report.py clips FROM TO [mode] [min] [skip] [places [place [name]]]  JSON: the best detections of every bird (the
                                              page's sounds zip); with places also the English name, the location and a
                                              remark of each sound (the data sheets of the xeno-canto and WikiAves packs)
  ebird_report.py name FROM TO [kind]         the report's name (EBIRD_REPORT_NAME) for those dates, as a file name; kind
                                              = inat, dwc, obs, xc or wikiaves: the name of that file or pack
  ebird_report.py bundle KIND FROM TO [mode] [min] [skip] [n] [place] [name]  the upload file of KIND (ebird, inat, dwc,
                                              obs) with the sounds confirmed by ear as 16-bit WAV (n a species), a zip on
                                              stdout (the page's and the export's "With sounds")
  ebird_report.py pack KIND FROM TO [mode] [min] [skip] [n] [exact] [name]  the xeno-canto or WikiAves pack (MP3, sheet,
                                              README), a zip on stdout
  ebird_report.py send                        e-mail the scheduled report now (the last seven days, the schedule's filter,
                                              the station's species lists)
  ebird_report.py due                         cron: send when this week's EBIRD_REPORT_DAY / EBIRD_REPORT_TIME has passed
                                              and its report has not gone yet
  mode: confirmed (only the species confirmed by ear), minconf (from min, default EBIRD_REPORT_MIN_CONF, and the
  confirmed ones) or all (every detection not answered No)

eBird Record Format (eBird › Submit › Import data, "eBird Record Format (Extended)"): no header line, no quotation
marks; Common Name (left blank: eBird matches the species by Genus and Species, in any account language),
Genus, Species, Number, Species Comments, Location Name, Latitude, Longitude, Date (MM/DD/YYYY), Start Time (HH:MM),
State/Province, Country Code, Protocol, Number of Observers, Duration (min), All observations reported (Y/N), Effort
Distance Miles, Effort area acres, Submission Comments. The checklists are Stationary, one observer, complete
(owner 2026-11-05: every species of the filter), the number X (present), the effort from the first to the last detection of the day.

iNaturalist file (inaturalist.org/observations/import, "Import from CSV"; the format is read from iNaturalist's own
lib/bulk_observation_file.rb): a header line (required), then by position Taxon name (the scientific name), Date
observed (YYYY-MM-DD HH:MM, read in the time zone of the account), Description, Place name, Latitude, Longitude, Tags
(joined by commas), Geoprivacy (blank, obscured or private). A text with a comma goes between double quotes and holds
none itself; iNaturalist reads the file as ISO-8859-1 and takes fewer than 10,000 lines. Every line becomes one
observation of the account that imports it; a name iNaturalist does not know stops the whole import.

Darwin Core file (dwc.tdwg.org/terms; the occurrence core GBIF's publishing tools and the national portals read): UTF-8,
a header line of Darwin Core term names, one occurrence per species, day and location, basisOfRecord
MachineObservation (a detection by a model, with how many were confirmed by ear). The Observation.org file holds the
same lines as a plain UTF-8 table with a header. In both the coordinates are rounded to 0.1 degree unless the exact
point is asked (place_precision): a station is often someone's home.
"""
import contextlib
import csv
import datetime
import glob
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import unicodedata
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import core, locations
from utils.helpers import DB_PATH, MODEL_PATH, db_names, get_settings, name_safe, species_folder

try:
    from utils.i18n import en as t_en
    from utils.i18n import fmt_num, t  # the page's language (US-122)
except Exception:  # noqa: BLE001  without the language helper the messages stay in English
    def t(text, **values):
        for k, v in values.items():
            text = text.replace('{' + k + '}', str(v))
        return text
    t_en = t

    def fmt_num(n, dec=0):
        return f'{n:.{dec}f}'

STATE = core.BS_STATE
WEATHER_DIR = os.path.join(STATE, 'weather')
SENT = os.path.join(STATE, 'ebird_report.json')
UA = {'User-Agent': 'BirdSuite (https://github.com/EvaldoOliveira/BirdSuite)'}

# WMO weather codes of Open-Meteo, in a few words (text keys); the English text goes to eBird, t() of it to the page and the e-mail
WMO = [((0,), 'str_clear_sky'), ((1, 2), 'str_partly_cloudy'), ((3,), 'str_overcast'), ((45, 48), 'str_fog'), ((51, 53, 55, 56, 57), 'str_drizzle'),
       ((61, 63, 66, 80, 81), 'str_rain'), ((65, 67, 82), 'str_heavy_rain'), ((71, 73, 75, 77, 85, 86), 'str_snow'),
       ((95, 96, 99), 'str_thunderstorm')]


def wmo_text(code):
    for codes, text in WMO:
        if code in codes:
            return text
    return ''


def db():
    # com_name(Sci_Name): the database knows a species by its scientific name only, the common name is looked up
    return db_names(sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=10))


def english_names():
    """English names, the model's own (owner 2026-11-05, the BirdNET way): the V3 labels ("Sci_English" lines), then
    BirdNET's English l18n file for the V2.4 / 6K species (their labels hold only the scientific name)."""
    names = {}
    for path in sorted(glob.glob(os.path.join(MODEL_PATH, 'BirdNET-Plus_*_Labels.txt'))):
        if '_Geo_' in path:
            continue
        try:
            with open(path, encoding='utf-8') as f:
                for line in f:
                    sci, _, en = line.strip().partition('_')
                    if sci and en:
                        names.setdefault(sci, en)
        except OSError:
            pass
    try:
        with open(os.path.join(MODEL_PATH, 'l18n', 'labels_en.json'), encoding='utf-8') as f:
            for sci, en in json.load(f).items():
                names.setdefault(sci, en)
    except (OSError, ValueError, AttributeError):
        pass
    return names


def no_test(col='Location'):
    """The SQL condition that leaves out the built-in Test / Playback location (US-16: it sends no records to any
    repository; 2026-11-17 review 4: its playback rows reached the files, the packs, the e-mail and the iNaturalist job,
    and a Yes at home let its unconfirmed rows of that species leave too). Integer ids only, '' without such a location."""
    ids = locations.test_ids()
    return f' AND COALESCE({col}, -1) NOT IN ({", ".join(str(i) for i in ids)})' if ids else ''


def confirmed(date_from, date_to):
    """Every detection answered Yes (also changed to this species) between the dates, Test / Playback left out: (sci,
    com, date, time, conf, loc, confirmed = 1)."""
    con = db()
    try:
        return con.execute(f"""SELECT r.Sci_Name, com_name(r.Sci_Name), d.Date, d.Time, d.Confidence, d.Location, 1, d.File_Name
            FROM detection_reviews r JOIN detections d ON d.File_Name = r.File_Name
            WHERE r.Verdict = 'yes' AND d.Date BETWEEN ? AND ?{no_test('d.Location')} ORDER BY d.Date, d.Time""", (date_from, date_to)).fetchall()
    finally:
        con.close()


def confirmed_species(date_from, date_to):
    """The species with at least one sound confirmed by ear (Yes, also changed to it) between the dates: only they leave
    the station in a file, a pack or an e-mail (owner 2026-11-10)."""
    return {r[0] for r in confirmed(date_from, date_to)}


def effort(date_from, date_to):
    """{(date, loc): (first time, last time)} of every detection: the station listened at least that long."""
    con = db()
    try:
        return {(r[0], r[1]): (r[2], r[3]) for r in con.execute(
            f'SELECT Date, Location, MIN(Time), MAX(Time) FROM detections WHERE Date BETWEEN ? AND ?{no_test()} GROUP BY Date, Location',
            (date_from, date_to))}
    finally:
        con.close()


def organisms():
    """{sci: (class, English name)} of everything alive the model knows: the class column of the V3 labels (birds, frogs,
    mammals, insects); a noise or a label without a class is not in it. Empty without such labels."""
    out = {}
    for path in glob.glob(os.path.join(MODEL_PATH, '*_Labels.csv')):
        try:
            with open(path, encoding='utf-8') as f:
                for r in csv.DictReader(f, delimiter=';'):
                    if (r.get('class') or '').strip() and r.get('sci_name'):
                        out[r['sci_name']] = (r['class'].strip(), r.get('com_name') or '')
        except (OSError, csv.Error):
            pass
    return out


def birds():
    """{sci: English eBird name} of the birds the model knows (owner 2026-10-27: the eBird file holds birds only, an import
    stops at an insect, a frog or a noise): the class column of the V3 labels, else the eBird codes of scripts/ebird.php."""
    out = {sci: en for sci, (cls, en) in organisms().items() if cls == 'Aves'}
    if not out:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ebird.php'), encoding='utf-8') as f:
                out = {m.group(1): '' for m in re.finditer(r'"([^"]+)" => "([^"]+)"', f.read()) if m.group(2) != 'null'}
        except OSError:
            pass
    return out


def region(loc, lat, lon):
    """(state, country) codes of a location for eBird (State/Province "SP", Country Code "BR"): from its species list
    when that is a region (BR-SP), else from OpenStreetMap's reverse geocoding (kept in state/geocode.json), else blank."""
    code = str((loc or {}).get('species_list') or '')
    if re.fullmatch(r'[A-Z]{2}-[A-Z0-9]{1,3}', code):
        return code.split('-')[1], code.split('-')[0]
    key = f'{lat:.2f},{lon:.2f}'
    path = os.path.join(STATE, 'geocode.json')
    try:
        with open(path, encoding='utf-8') as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    if key not in cache:
        try:
            url = f'https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=5&lat={lat:.4f}&lon={lon:.4f}'
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=10) as r:
                a = json.load(r).get('address') or {}
            iso = a.get('ISO3166-2-lvl4') or a.get('ISO3166-2-lvl3') or ''
            cache[key] = [iso.split('-')[1] if '-' in iso else '', (a.get('country_code') or '').upper()]
            os.makedirs(STATE, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(cache, f)
        except Exception:  # noqa: BLE001  any error here is logged and the station goes on
            return '', ''
    return tuple(cache[key])


def loc_key(loc_id):
    """The key of a location in the page's edited names: its id, '' for detections without one."""
    return '' if loc_id is None else str(loc_id)


def place_loc(loc_id, locs, conf):
    """(location record, name) of a location id; the station's location when the database has no locations."""
    loc = next((x for x in locs if loc_id is not None and str(x.get('id')) == str(loc_id)), None) or locations.current(conf) or {}
    return loc, loc.get('name') or conf.get('SITE_NAME') or 'BirdSuite'


def place(loc_id, locs, conf):
    """(name, lat, lon, state, country) of a location id; the station's location when the database has no locations."""
    loc, name = place_loc(loc_id, locs, conf)
    lat, lon = float(loc.get('lat') or conf.get('LATITUDE') or 0), float(loc.get('lon') or conf.get('LONGITUDE') or 0)
    return (name, lat, lon, *region(loc, lat, lon))


def weather_day(lat, lon, date):
    """Hourly weather of a day at a point ({'temperature_2m': [...24], ...}) or None (no internet, no answer). A past
    day is kept in state/weather; today is asked again each time."""
    key = f'{lat:.2f}_{lon:.2f}_{date}.json'
    path = os.path.join(WEATHER_DIR, key)
    today = datetime.date.today().isoformat()
    if date < today:
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    age = (datetime.date.today() - datetime.date.fromisoformat(date)).days
    # the forecast API keeps about three months back; older days come from the archive
    host = 'api.open-meteo.com/v1/forecast' if age <= 80 else 'archive-api.open-meteo.com/v1/archive'
    url = (f'https://{host}?latitude={lat:.4f}&longitude={lon:.4f}&start_date={date}&end_date={date}&timezone=auto'
           '&hourly=temperature_2m,precipitation,weather_code,wind_speed_10m,cloud_cover')
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=10) as r:
            hourly = json.load(r).get('hourly') or None
    except Exception:  # noqa: BLE001  a network or service error of any kind: noted, the station goes on
        return None
    if hourly and date < today:
        try:
            os.makedirs(WEATHER_DIR, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(hourly, f)
        except OSError:
            pass
    return hourly


def _val(h, name, i):
    try:
        v = h[name][i]
        return None if v is None else float(v)
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def weather_hour(h, hhmm, english=False):
    """'18 °C, light rain, wind 9 km/h' at an hour, or N/A."""
    tr = t_en if english else t
    if not h:
        return 'N/A'
    i = min(23, max(0, int(hhmm[:2])))
    temp, code, wind = _val(h, 'temperature_2m', i), _val(h, 'weather_code', i), _val(h, 'wind_speed_10m', i)
    if temp is None:
        return 'N/A'
    parts = [f'{temp:.0f} °C']
    sky = wmo_text(int(code)) if code is not None else ''
    if sky:
        parts.append(tr(sky))
    if wind is not None:
        parts.append(tr('str_wind_km_h', v=f'{wind:.0f}'))
    return ', '.join(parts)


def weather_summary(h, english=False):
    """The day: '14–23 °C, rain 3 mm, mostly partly cloudy', or N/A."""
    tr = t_en if english else t
    if not h:
        return 'N/A'
    temps = [v for v in (h.get('temperature_2m') or []) if v is not None]
    if not temps:
        return 'N/A'
    parts = [f'{min(temps):.0f}–{max(temps):.0f} °C']
    rain = sum(v for v in (h.get('precipitation') or []) if v)
    parts.append(tr('str_rain_mm', v=f'{rain:.1f}' if english else fmt_num(rain, 1)) if rain >= 0.1 else tr('str_no_rain'))
    codes = [wmo_text(int(c)) for c in (h.get('weather_code') or [])[6:19] if c is not None]  # daylight hours
    codes = [c for c in codes if c]
    if codes:
        parts.append(tr(max(set(codes), key=codes.count)))
    return ', '.join(parts)


def min_conf():
    try:
        return max(0.0, min(0.99, float(str(get_settings().get('EBIRD_REPORT_MIN_CONF') or 0.8).strip('"\' '))))
    except ValueError:
        return 0.8


MODES = ('confirmed', 'minconf', 'all')


def setting_filter():
    """The filter of the scheduled e-mail (owner 2026-10-27): (mode, minimum confidence); mode confirmed = only the species
    confirmed by ear, minconf = every detection from the minimum confidence and the confirmed ones, all = every detection
    not answered No."""
    mode = str(get_settings().get('EBIRD_REPORT_SPECIES') or 'confirmed').strip('"\' ')
    return (mode if mode in MODES else 'confirmed', min_conf())


def arg_filter(argv, i):
    """(mode, minimum confidence) from the command line: ... [mode] [min]; the page's own filter."""
    mode = argv[i] if len(argv) > i and argv[i] in MODES else 'confirmed'
    try:
        minc = max(0.0, min(0.99, float(argv[i + 1]))) if len(argv) > i + 1 else min_conf()
    except ValueError:
        minc = min_conf()
    return (mode, minc)


def species_days(date_from, date_to, mode='confirmed', minc=0.0):
    """Per day, location and species of the filter: (sci, com, date, first time, best, lowest confidence, loc, confirmed,
    detections), counted by SQLite (a month of every detection is ~200k rows: read one by one it took the page over 2 s).
    confirmed = the detections answered Yes (also changed to this species); minconf / all = every detection not answered
    No with at least minc of confidence, or confirmed by ear at any confidence (owner 2026-10-27). Test / Playback is
    left out (US-16, no_test)."""
    con = db()
    try:
        if mode == 'confirmed':
            return con.execute(f"""SELECT r.Sci_Name, com_name(r.Sci_Name), d.Date, MIN(d.Time), MAX(d.Confidence), MIN(d.Confidence),
                d.Location, COUNT(*), COUNT(*) FROM detection_reviews r JOIN detections d ON d.File_Name = r.File_Name
                WHERE r.Verdict = 'yes' AND d.Date BETWEEN ? AND ?{no_test('d.Location')} GROUP BY d.Date, d.Location, r.Sci_Name""",
                               (date_from, date_to)).fetchall()
        return con.execute(f"""SELECT Sci_Name, com_name(Sci_Name), Date, MIN(Time), MAX(Confidence), MIN(Confidence), Location, SUM(ok), COUNT(*)
            FROM (SELECT Sci_Name, Date, Time, Confidence, Location,
                         File_Name IN (SELECT File_Name FROM detection_reviews WHERE Verdict = 'yes') AS ok
                  FROM detections WHERE Date BETWEEN ? AND ?{no_test()}
                  AND File_Name NOT IN (SELECT File_Name FROM detection_reviews WHERE Verdict = 'no'))
            WHERE Confidence >= ? OR ok GROUP BY Date, Location, Sci_Name""", (date_from, date_to, minc)).fetchall()
    finally:
        con.close()


def list_filter():
    """The station's species lists as the analysis uses them (utils/analysis.py run_analysis): a species counts when the
    active list (include) is empty or has it, or the whitelist has it, and the exclude list does not."""
    from utils.analysis import loadCustomSpeciesList
    base = core.BS_LISTS
    inc, exc, white = (set(loadCustomSpeciesList(os.path.join(base, f'{n}_species_list.txt'))) - {''}
                       for n in ('include', 'exclude', 'whitelist'))
    return lambda sci: (not inc or sci in inc or sci in white) and sci not in exc


def gather(date_from, date_to, with_weather=True, flt=('confirmed', 0.7), skip=(), lists=False, confirmed_in=()):
    """The species per day and location, with the weather: {(date, loc): {'species': {sci: {...}}, ...}}, of the filter
    (mode, minimum confidence), without the species of skip (unticked on the page, owner 2026-10-27) and, for the
    scheduled report (lists=True), without those the station's species lists leave out. Only the species with a sound
    confirmed by ear in the period (owner 2026-11-10) stay: confirmed_in = (from, to) of that period, () = these dates,
    None = every species (the page's table, which shows what is left to confirm)."""
    mode, minc = flt
    skip = set(skip)
    allowed = list_filter() if lists else (lambda sci: True)
    rows = species_days(date_from, date_to, mode, minc if mode == 'minconf' else 0.0)
    if confirmed_in is not None:
        # these dates: the rows count their Yes answers already
        same = not confirmed_in or tuple(confirmed_in) == (date_from, date_to)
        ok_sp = {r[0] for r in rows if r[7]} if same else confirmed_species(*confirmed_in)
        rows = [r for r in rows if r[0] in ok_sp]
    en = english_names()
    out = {}
    for sci, com, date, first, best, low, loc, ok, n in rows:
        if sci in skip or not allowed(sci):
            continue
        c = out.setdefault((date, loc), {'species': {}})
        c['species'][sci] = {'com': com, 'en': en.get(sci) or com, 'first': first, 'n': n, 'ok': int(ok or 0),
                             'best': float(best or 0), 'low': float(low or 0)}
    if not with_weather:
        return out  # the page's table: no weather, no place, no effort (no network, US-27)
    conf = get_settings()
    locs = locations.load()
    eff = effort(date_from, date_to)
    for (date, loc), c in out.items():
        c['place'] = place(loc, locs, conf)
        c['start'], c['end'] = eff.get((date, loc), (min(s['first'] for s in c['species'].values()),) * 2)
        c['weather'] = weather_day(c['place'][1], c['place'][2], date)
    return out


def ebird_csv(date_from, date_to, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None, confirmed_in=()):
    """The eBird file; every checklist takes one location name (owner 2026-11-05): loc_name (typed on the page), else
    EBIRD_LOCATION_NAME (the last one used there), else the name of the detections' location."""
    conf = get_settings()
    loc_name = loc_name or str(conf.get('EBIRD_LOCATION_NAME') or '').strip().strip('"\'')
    model = (conf.get('MODEL') or 'BirdNET').replace('_', ' ')
    aves = birds()
    buf = io.StringIO()
    # eBird takes no quotation marks and no line breaks (support.ebird.org, Upload spreadsheet data): the texts are
    # written without them, a comma inside a text becomes a semicolon, so no field needs quoting
    w = csv.writer(buf, lineterminator='\n', quoting=csv.QUOTE_NONE, escapechar='\\')

    def plain(v):
        return re.sub(r'\s+', ' ', str(v).replace('"', '').replace(',', ';').replace('–', '-')).strip()
    for (date, _loc), c in sorted(gather(date_from, date_to, flt=flt, skip=skip, lists=lists, confirmed_in=confirmed_in).items(),
                                  key=lambda x: (x[0][0], str(x[0][1]))):
        name, lat, lon, state, country = c['place']
        name = loc_name or name
        d = datetime.date.fromisoformat(date)
        t0 = datetime.datetime.strptime(c['start'][:5], '%H:%M')
        t1 = datetime.datetime.strptime(c['end'][:5], '%H:%M')
        minutes = max(1, min(1440, int((t1 - t0).total_seconds() // 60)))
        day = weather_summary(c['weather'], english=True)
        which = {'confirmed': 'only the species confirmed by ear are listed',
                 'minconf': f'species detected automatically from {round(100 * flt[1])}% confidence or confirmed by ear',
                 'all': 'every species detected automatically, at any confidence, or confirmed by ear'}[flt[0]]
        comments = (f'Acoustic monitoring station (BirdSuite, {model}); {which}. '
                    f'Weather: {day} (Open-Meteo).')
        for sci, s in sorted(c['species'].items(), key=lambda x: x[1]['first']):
            if sci not in aves:
                continue  # not a bird: eBird would refuse the whole import
            words = sci.split()
            sp_comment = (f"Heard first at {s['first'][:5]} ({weather_hour(c['weather'], s['first'], english=True)}); "
                          + (f"{s['n']} detection(s), {s['ok']} confirmed by ear" if flt[0] != 'confirmed' else f"{s['n']} detection(s) confirmed by ear")
                          + f", best confidence {round(100 * s['best'])}%.")
            # the species by its scientific name only (owner 2026-11-05): eBird matched no English common name of an
            # import ("20 species are unknown to us", Great Kiskadee included) and it takes either field; the scientific
            # name is the station's one index and the same in every language
            w.writerow(['', words[0] if words else '', ' '.join(words[1:]), 'X', plain(sp_comment), plain(name),
                        f'{lat:.5f}', f'{lon:.5f}', d.strftime('%m/%d/%Y'), c['start'][:5], plain(state), plain(country),
                        # complete (owner 2026-11-05: eBird asked "Are you submitting a complete checklist" on every import)
                        'Stationary', 1, minutes, 'Y', '', '', plain(comments)])
    return buf.getvalue()


INAT_HEADER = ('Taxon name', 'Date observed', 'Description', 'Place name', 'Latitude', 'Longitude', 'Tags', 'Geoprivacy')
INAT_GEOPRIVACY = ('obscured', 'private')


def inat_geoprivacy(value):
    """The Geoprivacy column: '' (the exact place is shown) only when asked as open, private, and obscured for anything
    else, so a call that does not say it never publishes the station's exact place."""
    value = str(value).strip().lower()
    return '' if value == 'open' else value if value in INAT_GEOPRIVACY else 'obscured'


def latin1(text):
    """A text as iNaturalist reads its CSV (ISO-8859-1): a letter outside it loses its accent, anything else left is ?."""
    out = []
    for ch in text:
        try:
            out.append(ch.encode('iso-8859-1'))
        except UnicodeEncodeError:
            base = ''.join(c for c in unicodedata.normalize('NFKD', ch) if not unicodedata.combining(c))
            out.append(base.encode('iso-8859-1', 'replace') if base else b'?')
    return b''.join(out)


def inat_csv(date_from, date_to, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None, geoprivacy='obscured'):
    """The iNaturalist file (owner 2026-11-09), as bytes: one observation per species, day and location of the filter, of
    everything alive the model names (birds, frogs, mammals, insects; without the V3 labels the birds of the eBird file),
    dated at the first detection, any period in one file. The place name as in the eBird file (loc_name, else
    EBIRD_LOCATION_NAME, else the location's own); geoprivacy = open (the exact place is shown), private, else obscured
    (inat_geoprivacy)."""
    conf = get_settings()
    loc_name = loc_name or str(conf.get('EBIRD_LOCATION_NAME') or '').strip().strip('"\'')
    model = (conf.get('MODEL') or 'BirdNET').replace('_', ' ')
    alive = organisms() or birds()
    geoprivacy = inat_geoprivacy(geoprivacy)
    buf = io.StringIO()
    # iNaturalist: a text with a comma between double quotes, and no double quote anywhere else
    w = csv.writer(buf, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)

    def plain(v):
        return re.sub(r'\s+', ' ', str(v).replace('"', '').replace('–', '-')).strip()
    w.writerow(INAT_HEADER)
    for (date, _loc), c in sorted(gather(date_from, date_to, flt=flt, skip=skip, lists=lists).items(), key=lambda x: (x[0][0], str(x[0][1]))):
        name, lat, lon, _state, _country = c['place']
        name = loc_name or name
        for sci, s in sorted(c['species'].items(), key=lambda x: x[1]['first']):
            if sci not in alive:
                continue  # a noise, or a name outside the model's labels: iNaturalist would refuse the whole import
            # only what is known: no empty weather brackets, no "0 confirmed", no confidence of a detection added by hand
            sky = weather_hour(c['weather'], s['first'], english=True).replace('N/A', '')
            if flt[0] == 'confirmed':
                count = f"{s['n']} detection(s) confirmed by ear"
            else:
                count = f"{s['n']} detection(s)" + (f", {s['ok']} confirmed by ear" if s['ok'] else '')
            best = f", best confidence {round(100 * s['best'])}%" if s['best'] > 0 else ''
            description = (f"Heard first at {s['first'][:5]}" + (f' ({sky})' if sky else '') + f'; {count}{best}. '
                           f'Acoustic monitoring station (BirdSuite, {model}).')
            w.writerow([plain(sci), f"{date} {s['first'][:5]}", plain(description), plain(name), f'{lat:.5f}', f'{lon:.5f}',
                        'BirdSuite', geoprivacy])
    return latin1(buf.getvalue())


PLACE_ROUNDED_M = 8000  # the farthest a point can be from its coordinates rounded to 0.1 degree (the equator)
PLACE_EXACT_M = 100     # the station hears about that far


def place_precision(value):
    """How a file gives the station's place: 'exact' only when asked so, 'rounded' for anything else, so a call that
    does not say it never publishes the station's exact point."""
    return 'exact' if str(value).strip().lower() == 'exact' else 'rounded'


def shown_point(lat, lon, precision):
    """(latitude, longitude, uncertainty in metres, note) as a file shows a point: the 5 decimals of the location, or
    rounded to 0.1 degree with a note saying so."""
    if place_precision(precision) == 'exact':
        return f'{lat:.5f}', f'{lon:.5f}', PLACE_EXACT_M, ''
    return f'{round(lat, 1):.1f}', f'{round(lon, 1):.1f}', PLACE_ROUNDED_M, 'Coordinates rounded to 0.1 degree'


def station_id():
    """The station's ID (the MAC of the Pi's own port, as in its WiFi name), '' when it cannot be read."""
    try:
        from field_net import mac_suffix
        return mac_suffix() or ''
    except Exception:  # noqa: BLE001  any error here is logged and the station goes on
        return ''


def local_iso(date, hhmm, tz=''):
    """A day and a time of the station as ISO 8601 with its offset (2026-11-10T06:12:00-03:00): the offset of the
    location's own zone when it has one (2026-11-16 review 4: a station that recorded in another zone exported those
    times with the zone of today), else the station's."""
    try:
        moment = datetime.datetime.strptime(f'{date} {hhmm[:5]}', '%Y-%m-%d %H:%M')
    except ValueError:
        return date
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return moment.replace(tzinfo=ZoneInfo(tz)).isoformat(timespec='seconds')
        except (ValueError, KeyError, OSError):
            pass  # an unknown zone: the station's
    return moment.astimezone().isoformat(timespec='seconds')


def occurrences(date_from, date_to, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None):
    """The lines of the Darwin Core and Observation.org files: one per species, day and location of the filter, of
    everything alive the model names (as the iNaturalist file), first heard first: (date, location id, place name, lat,
    lon, state, country, sci, class, species record, hour weather)."""
    conf = get_settings()
    loc_name = loc_name or str(conf.get('EBIRD_LOCATION_NAME') or '').strip().strip('"\'')
    alive = organisms() or {sci: ('Aves', en) for sci, en in birds().items()}
    out = []
    for (date, loc), c in sorted(gather(date_from, date_to, flt=flt, skip=skip, lists=lists).items(), key=lambda x: (x[0][0], str(x[0][1]))):
        name, lat, lon, state, country = c['place']
        for sci, s in sorted(c['species'].items(), key=lambda x: x[1]['first']):
            if sci not in alive:
                continue  # a noise, or a name outside the model's labels
            sky = weather_hour(c['weather'], s['first'], english=True).replace('N/A', '')
            out.append((date, loc, loc_name or name, lat, lon, state, country, sci, alive[sci][0], s, sky))
    return out


def counts_text(s, flt):
    """'N detection(s), K confirmed by ear, best confidence P%' with only what is known (as the iNaturalist file)."""
    if flt[0] == 'confirmed':
        count = f"{s['n']} detection(s) confirmed by ear"
    else:
        count = f"{s['n']} detection(s)" + (f", {s['ok']} confirmed by ear" if s['ok'] else '')
    return count + (f", best confidence {round(100 * s['best'])}%" if s['best'] > 0 else '')


DWC_HEADER = ('occurrenceID', 'basisOfRecord', 'eventDate', 'scientificName', 'vernacularName', 'kingdom', 'class', 'taxonRank',
              'occurrenceStatus', 'organismQuantity', 'organismQuantityType', 'decimalLatitude', 'decimalLongitude',
              'geodeticDatum', 'coordinateUncertaintyInMeters', 'dataGeneralizations', 'countryCode', 'stateProvince',
              'locality', 'recordedBy', 'identifiedBy', 'identificationVerificationStatus', 'identificationRemarks',
              'samplingProtocol', 'occurrenceRemarks', 'datasetName')
ANIMALS = ('Aves', 'Mammalia', 'Amphibia', 'Insecta', 'Reptilia')


def one_line(v):
    return re.sub(r'\s+', ' ', str(v).replace('–', '-')).strip()


def dwc_csv(date_from, date_to, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None, precision='rounded'):
    """The Darwin Core occurrence file (owner 2026-11-10): UTF-8, a header of Darwin Core terms, one occurrence per
    species, day and location of the filter. A detection is a MachineObservation: the model identifies, a person may have
    confirmed it by ear (identificationVerificationStatus). The coordinates are rounded to 0.1 degree unless precision is
    exact (place_precision)."""
    conf = get_settings()
    model = (conf.get('MODEL') or 'BirdNET').replace('_', ' ')
    sid = station_id()
    station = 'BirdSuite station' + (f' {sid}' if sid else '')
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
    w.writerow(DWC_HEADER)
    zones = {str(x.get('id')): str(x.get('timezone') or '') for x in locations.load()}
    for date, loc, name, lat, lon, state, country, sci, cls, s, sky in occurrences(date_from, date_to, flt, skip, lists, loc_name):
        la, lo, metres, note = shown_point(lat, lon, precision)
        words = sci.split()
        w.writerow([f"BirdSuite:{sid or 'station'}:{date}:{loc_key(loc) or '0'}:{'_'.join(words)}", 'MachineObservation',
                    local_iso(date, s['first'], zones.get(str(loc), '')), one_line(sci), one_line(s['en']), 'Animalia' if cls in ANIMALS else '', cls,
                    {1: 'genus', 2: 'species', 3: 'subspecies'}.get(len(words), ''), 'present', s['n'], 'detections', la, lo,
                    'WGS84', metres, note, one_line(country), one_line(state), one_line(name), station, one_line(model),
                    'confirmed by ear' if s['ok'] else 'unverified',
                    one_line(f'Identified automatically from sound by {model}; {counts_text(s, flt)}.'),
                    'passive acoustic monitoring', one_line(f"Heard first at {s['first'][:5]}" + (f' ({sky})' if sky else '') + '.'),
                    station])
    return buf.getvalue()


OBS_HEADER = ('Scientific name', 'English name', 'Date', 'Time', 'Number', 'Latitude', 'Longitude', 'Accuracy (m)', 'Location',
              'Method', 'Notes')


def observation_csv(date_from, date_to, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None, precision='rounded'):
    """The Observation.org file (owner 2026-11-10): the lines of the Darwin Core file as a plain UTF-8 table with a
    header, one observation per species, day and location, the number 1 (at least one animal heard), the detections in
    the notes. The coordinates as in the Darwin Core file (place_precision)."""
    conf = get_settings()
    model = (conf.get('MODEL') or 'BirdNET').replace('_', ' ')
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
    w.writerow(OBS_HEADER)
    for date, _loc, name, lat, lon, _state, _country, sci, _cls, s, sky in occurrences(date_from, date_to, flt, skip, lists, loc_name):
        la, lo, metres, note = shown_point(lat, lon, precision)
        notes = (f"Heard first at {s['first'][:5]}" + (f' ({sky})' if sky else '') + f'; {counts_text(s, flt)}. '
                 f'Acoustic monitoring station (BirdSuite, {model}).' + (f' {note}.' if note else ''))
        w.writerow([one_line(sci), one_line(s['en']), date, s['first'][:5], 1, la, lo, metres, one_line(name),
                    'heard (automatic recorder)', one_line(notes)])
    return buf.getvalue()


def week_days(any_date):
    d = datetime.date.fromisoformat(any_date)
    monday = d - datetime.timedelta(days=d.weekday())
    return [(monday + datetime.timedelta(days=i)).isoformat() for i in range(7)]


def table(days, flt=('confirmed', 0.7), skip=(), lists=False, with_weather=True):
    """Rows of the table: every species of the filter with its detections per day, the sounds confirmed by ear in the
    period ('ok') and the day's weather (the e-mail; the page's table has none: with_weather=False asks nothing of the
    network and draws at once). The e-mail lists only the species confirmed in the period; the page's table lists them
    all, so what is left to confirm shows (owner 2026-11-10)."""
    data = gather(days[0], days[-1], with_weather=with_weather, flt=flt, skip=skip, lists=lists,
                  confirmed_in=(days[0], days[-1]) if with_weather else None)
    rows = {}
    weather = {d: [] for d in days}
    # the locations of the period with the name the eBird file gives them (shown and editable on the page)
    conf, locs = get_settings(), locations.load()
    places = {loc_key(loc): place_loc(loc, locs, conf)[1] for (_date, loc) in data}
    for (date, _loc), c in data.items():
        if with_weather:
            weather[date].append(weather_summary(c['weather']))
        for sci, s in c['species'].items():
            r = rows.setdefault(sci, {'sci': sci, 'com': s['com'], 'en': s['en'], 'days': {d: 0 for d in days}, 'low': 1.0, 'ok': 0})
            r['days'][date] += s['n']
            r['ok'] += s['ok']
            r['low'] = min(r['low'], s['low'])
    return {'days': days, 'rows': sorted(rows.values(), key=lambda r: r['com'].lower()),
            'weather': {d: ' · '.join(sorted(set(v))) if v else '' for d, v in weather.items()},
            'places': [{'id': k, 'name': v} for k, v in sorted(places.items(), key=lambda x: x[1].lower())]}


def html_report(days, tab, flt=('confirmed', 0.7), attached=None, left=()):
    head = ''.join(f'<th style="padding:3px 6px">{datetime.date.fromisoformat(d).strftime("%d/%m")}</th>' for d in days)
    body = ''
    for r in tab['rows']:
        cells = ''.join(f'<td style="text-align:center;padding:3px 6px">{r["days"][d] or ""}</td>' for d in days)
        body += (f'<tr><td style="padding:3px 6px">{r["com"]}<br><i style="color:#666">{r["sci"]}</i></td>{cells}'
                 f'<td style="text-align:center;padding:3px 6px"><b>{sum(r["days"].values())}</b></td></tr>')
    wrow = ''.join(f'<td style="font-size:11px;color:#555;padding:3px 6px">{tab["weather"][d] or "N/A"}</td>' for d in days)
    n = len(tab['rows'])
    intro = {'confirmed': t('str_species_confirmed_by_ear_from_to', a=days[0], b=days[-1], n=n),
             'minconf': t('str_species_detected_from_to_from_help', a=days[0], b=days[-1], n=n, pct=round(100 * flt[1])),
             'all': t('str_species_detected_from_to_every_help', a=days[0], b=days[-1], n=n)}[flt[0]]
    import html as _html
    files = (t('str_attached_files', files=', '.join(attached)) if attached else t('str_no_file_attached_help')) if attached is not None else ''
    if left:
        files += '<br>' + t('str_files_too_big_for_the_e_mail', files=', '.join(left))
    return (f'<p>{intro}<br>{_html.escape(files).replace("&lt;br&gt;", "<br>")}</p>'
            f'<table border="1" cellspacing="0" style="border-collapse:collapse;font-family:sans-serif;font-size:13px">'
            f'<tr><th style="padding:3px 6px">{t("str_species")}</th>{head}<th style="padding:3px 6px">{t("str_total")}</th></tr>'
            f'{body}<tr><td style="padding:3px 6px"><b>{t("str_weather")}</b></td>{wrow}<td></td></tr></table>')


def report_name(date_from, date_to, conf=None):
    """EBIRD_REPORT_NAME with its fields (owner 2026-10-27): {start} and {end} (YYYY-MM-DD, or {start:YYYYMMDD} and any
    pattern of YYYY / YY / MM / DD), {week} (the week of the year of the start), {year}, {station} (its name), {id} (the
    station's ID, the MAC of the Pi's own port, as its WiFi name BirdSuite-<ID>), {location} (the current location); the
    e-mail subject and, made safe, the name of the attached file and of the downloads."""
    conf = conf or get_settings()
    tpl = str(conf.get('EBIRD_REPORT_NAME') or '').strip().strip('"\'') or '{start}_{end}_BirdSuite_eBird_{id}_{location}'
    a, b = datetime.date.fromisoformat(date_from), datetime.date.fromisoformat(date_to)

    def fmt(d, pattern):
        return (pattern.replace('YYYY', f'{d.year:04d}').replace('YY', f'{d.year % 100:02d}').replace('MM', f'{d.month:02d}')
                .replace('DD', f'{d.day:02d}'))

    def field(m):
        name, pattern = m.group(1), m.group(2) or 'YYYY-MM-DD'
        if name in ('start', 'end'):
            return fmt(a if name == 'start' else b, pattern)
        if name == 'id':
            return station_id() or 'BirdSuite'
        if name == 'location':
            return str((locations.current(conf) or {}).get('name') or '')
        return {'week': f'{a.isocalendar()[1]:02d}', 'year': str(a.isocalendar()[0]),
                'station': str(conf.get('SITE_NAME') or 'BirdSuite').strip('"\' ')}.get(name, m.group(0))
    return re.sub(r'\{(start|end|week|year|station|id|location)(?::([^}]*))?\}', field, tpl)


def file_name(date_from, date_to):
    return (re.sub(r'[^\w.\- ]+', '_', report_name(date_from, date_to)).strip(' ._') or 'ebird') + '.csv'


OTHER_FILES = {'inat': 'iNaturalist', 'dwc': 'DarwinCore', 'obs': 'Observation', 'xc': 'xeno-canto', 'wikiaves': 'WikiAves'}


def other_file_name(date_from, date_to, kind):
    """The name of a file for another platform: the report's, eBird in it replaced by the platform's name (added at the
    end when the report's name has no eBird in it)."""
    word = OTHER_FILES[kind]
    name = file_name(date_from, date_to)[:-4]
    return (re.sub(r'(?i)ebird', word, name) if re.search(r'(?i)ebird', name) else f'{name}_{word}') + '.csv'


def inat_file_name(date_from, date_to):
    """The name of the iNaturalist file (iNaturalist tags every observation with the file name and asks for one name per
    upload: the dates are in it)."""
    return other_file_name(date_from, date_to, 'inat')


def daily_files(days, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None):
    """One eBird file per day (owner 2026-11-05: a week or a month is exported day by day): [(file name, content)] of the
    days with a checklist; a species goes in when it has a sound confirmed by ear in the whole period (owner 2026-11-10)."""
    out = []
    for d in days:
        content = ebird_csv(d, d, flt, skip, lists, loc_name, confirmed_in=(days[0], days[-1]))
        if content:
            out.append((file_name(d, d), content))
    return out


def daily_zip(days, flt=('confirmed', 0.7), skip=(), loc_name=None):
    """The zip of the daily eBird files of those days (the page's download for a week or a month). A zip only for more
    than one file (owner 2026-11-10): one day with a checklist is that file as it is, to import directly."""
    import zipfile
    files = daily_files(days, flt, skip, False, loc_name)
    if len(files) == 1:
        return files[0][1].encode('utf-8')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, content in files:
            z.writestr(name, content.encode('utf-8'))
    return buf.getvalue()


EMAIL_MAX = 15 * 1024 * 1024  # the attachments of one e-mail: base64 makes them a third bigger, ~20 MB, under the 25 MB most servers take


def send(days, flt=None, skip=(), loc_name=None):
    import apprise
    from utils.notifications import _build_apobj, _channels
    _, chans = _channels('normal')
    lines = chans.get('email')
    if not lines:
        return t('str_e_mail_is_not_set_up_or_not_help')
    # the scheduled report (no filter given): the schedule's filter and the station's species lists
    lists = flt is None
    flt = flt or setting_filter()
    tab = table(days, flt, skip, lists)
    # the files chosen for the e-mail and the export (owner 2026-11-10: File formats and With sounds), each as it is
    # (an eBird file a day); together at most EMAIL_MAX bytes, the ones past it named in the body and left out
    import shutil
    folder = tempfile.mkdtemp(prefix='ebird-')
    try:
        paths, left, size = [], [], 0
        for name in period_files(days, folder):
            n = os.path.getsize(os.path.join(folder, name))
            if size + n > EMAIL_MAX:
                left.append(name)
                continue
            size += n
            paths.append(os.path.join(folder, name))
        ok = _build_apobj(lines).notify(title=report_name(days[0], days[-1]),
                                        body=html_report(days, tab, flt, [os.path.basename(p) for p in paths], left),
                                        body_format=apprise.NotifyFormat.HTML, attach=paths or None)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return 'OK' if ok else t('str_the_e_mail_did_not_go_out_check_help')


def last_full_week(now=None):
    today = (now or datetime.datetime.now()).date()
    return [(today - datetime.timedelta(days=7 - i)).isoformat() for i in range(7)]


def daily():
    """EBIRD_REPORT_FREQ (owner 2026-10-27): daily = every day the previous day, weekly = on its day the last seven days."""
    return str(get_settings().get('EBIRD_REPORT_FREQ') or 'weekly').strip('"\' ') == 'daily'


def period(now=None):
    today = (now or datetime.datetime.now()).date()
    return [(today - datetime.timedelta(days=1)).isoformat()] if daily() else last_full_week(now)


def due(now=None):
    """The periodic e-mail and the periodic export (owner 2026-11-10: each with its own switch, one schedule): each runs
    once for this period's due time, recorded only when it went through (else tried again by the next check)."""
    conf = get_settings()
    def on(k):
        return str(conf.get(k, '0')).strip('"\' ') == '1'
    mail, exp = on('EBIRD_REPORT_ENABLED'), on('EBIRD_EXPORT_ENABLED')
    if not (mail or exp):
        return
    now = now or datetime.datetime.now()
    try:
        day = int(conf.get('EBIRD_REPORT_DAY', 1))  # 1 = Monday ... 7 = Sunday
        hh, mm = (int(x) for x in str(conf.get('EBIRD_REPORT_TIME', '08:00')).strip('"\' ').split(':')[:2])
    except ValueError:
        return
    if daily():
        at = datetime.datetime.combine(now.date(), datetime.time(hh, mm))
    else:
        monday = now.date() - datetime.timedelta(days=now.weekday())
        at = datetime.datetime.combine(monday + datetime.timedelta(days=max(1, min(7, day)) - 1), datetime.time(hh, mm))
    if now < at:
        return
    try:
        with open(SENT, encoding='utf-8') as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    due_at = at.isoformat(timespec='minutes')

    def save():
        os.makedirs(STATE, exist_ok=True)
        with open(SENT + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(state, f)
        os.replace(SENT + '.tmp', SENT)
    # the period of this due time, not of the moment the check runs (2026-11-16 review: a weekly report sent a day late,
    # the station off on its day, covered Tuesday to Monday, and the Monday before went in no report)
    days = period(at)
    # a failed send waits 15, 30, 60 ... minutes, 6 hours at most, before the next try (it was built and tried again
    # at every 15-minute check, for days on a station without network)
    if state.get('mail_due') != due_at:
        state.pop('mail_tried', None)
        state.pop('mail_tries', None)
        state['mail_due'] = due_at
    tried = state.get('mail_tried', '')
    wait_min = min(15 * 2 ** int(state.get('mail_tries', 0)), 360)
    try:
        too_soon = bool(tried) and 0 <= (now - datetime.datetime.fromisoformat(tried)).total_seconds() < wait_min * 60
    except ValueError:
        too_soon = False
    if mail and state.get('at', '') < due_at and not too_soon:
        result = send(days)
        if result != 'OK':
            state.update({'mail_tried': now.isoformat(timespec='seconds'), 'mail_tries': int(state.get('mail_tries', 0)) + 1})
            save()
        if result == 'OK':
            state.pop('mail_tried', None)
            state.pop('mail_tries', None)
            # recorded at once (2026-11-14 review): an export that failed after it left the e-mail unrecorded, and the
            # next check, 15 minutes later, sent it again, and again
            state.update({'at': due_at, 'sent': now.isoformat(timespec='seconds')})
            save()
        print(result)
    if exp and state.get('export_at', '') < due_at:
        try:
            r = export(days, conf)
            state.update({'export_at': due_at, 'exported': now.isoformat(timespec='seconds'), 'export_folder': r['folder'],
                          'export_files': len(r['files']), 'export_upload': r['upload'], 'export_error': ''})
            print('exported', r['folder'], len(r['files']), r['upload'])
        except Exception as e:  # noqa: BLE001  any failure (disk, database, a sound) is kept for the page and tried again
            state['export_error'] = f'{now.isoformat(timespec="minutes")} {e}'[:300]
            print('export failed:', e)
        save()

def clips(date_from, date_to, flt=('confirmed', 0.7), skip=(), per=20, places=False, precision='rounded', loc_name=None):
    """The best detections confirmed by ear of every bird (owner 2026-10-27: the sounds for eBird's Add media; only a sound
    someone checked, whatever the page's filter), highest confidence first, up to per a species: [{sci, com, date, time,
    conf, file}]; the page keeps the first 5 still on disk. With places (the data sheets of the xeno-canto and WikiAves
    packs, owner 2026-11-10) each sound also has its English name, the name (loc_name, else EBIRD_LOCATION_NAME, else the
    location's own), state, country and point of its location (rounded unless precision is exact) and an English remark
    saying what it is."""
    rows = confirmed(date_from, date_to)
    aves, skip, best = birds(), set(skip), {}
    conf = get_settings() if places else {}
    locs = locations.load() if places else []
    en = english_names() if places else {}
    model = (conf.get('MODEL') or 'BirdNET').replace('_', ' ')
    loc_name = loc_name or str(conf.get('EBIRD_LOCATION_NAME') or '').strip().strip('"\'')
    spots = {}
    for sci, com, date, time, confidence, loc, _ok, fname in rows:
        if sci in aves and sci not in skip:
            c = {'sci': sci, 'com': com, 'date': date, 'time': time, 'conf': float(confidence or 0), 'file': fname}
            if places:
                if loc not in spots:
                    spots[loc] = place(loc, locs, conf)
                name, lat, lon, state, country = spots[loc]
                la, lo, _metres, note = shown_point(lat, lon, precision)
                c.update({'en': en.get(sci) or aves.get(sci) or '', 'place': loc_name or name, 'lat': la, 'lon': lo, 'state': state,
                          'country': country, 'note': note,
                          'remark': ('Automatic recording of an acoustic monitoring station (BirdSuite), not attended; '
                                     f'identified by {model}' + (f" with {round(100 * c['conf'])}% confidence" if c['conf'] > 0 else '')
                                     + ' and confirmed by ear.')})
            best.setdefault(sci, []).append(c)
    return [c for v in best.values() for c in sorted(v, key=lambda c: -c['conf'])[:per]]


# the README lines of the xeno-canto and WikiAves packs, one sentence a line (the catalogue keys, in the interface language)
XC_README = ('str_xc_readme_what', 'str_xc_readme_upload', 'str_pack_readme_listen', 'str_pack_readme_own', 'str_xc_readme_fields',
             'str_xc_readme_background', 'str_xc_readme_remark', None, 'str_xc_readme_rules')
WA_README = ('str_wa_readme_what', 'str_wa_readme_upload', 'str_pack_readme_listen', 'str_wa_readme_own', 'str_wa_readme_noise',
             'str_wa_readme_fields', 'str_wa_readme_brazil', 'str_wa_readme_rules')


def _convert(src, dst, cmds):
    """The first command of cmds (lists, {i} = src, {o} = dst) that makes a non-empty dst; False when none does."""
    import subprocess
    for cmd in cmds:
        try:
            ok = subprocess.run([c.format(i=src, o=dst) for c in cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=120, check=False).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if ok and os.path.isfile(dst) and os.path.getsize(dst) > 0:
            return True
    return False


def sound_pack(out, date_from, date_to, flt=('confirmed', 0.7), skip=(), per=None, kind='', precision='rounded', loc_name=None):
    """The zip of the sounds confirmed by ear written to the file out (owner 2026-11-10: one code for the page and the
    periodic export; was in ebird_page.php). kind '' = the eBird pack (16-bit WAV, the best 5 a species unless per, an older
    shifted copy counts), 'xc' / 'wikiaves' = the pack for xeno-canto or WikiAves (MP3, 1 a species unless per, only the
    clip as recorded, a data sheet and a README with the steps and the site's rules; no coordinates for WikiAves). Names
    date_HHhMM_common_scientific_confidence, _2, _3 when two clips share one. Returns the number of sounds."""
    import shutil
    import zipfile
    kind = kind if kind in ('xc', 'wikiaves') else ''
    per = max(1, min(20, int(per or (1 if kind else 5))))
    rows = clips(date_from, date_to, flt, skip, 20, places=bool(kind), precision=precision, loc_name=loc_name)
    root = core.BS_BY_DATE
    tmp = tempfile.mkdtemp(prefix='ebpack-')
    count, used, sheet, added = {}, set(), [], 0
    try:
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:  # audio does not compress
            for c in rows:
                if count.get(c['sci'], 0) >= per:
                    continue
                rel = os.path.join(c['date'], species_folder(c['sci']), c['file'])
                path = os.path.join(root, rel)
                if not os.path.isfile(path):
                    path = os.path.join(root, 'shifted', rel) if not kind else ''
                    if not path or not os.path.isfile(path):
                        continue  # cleaned up by the nightly purge
                name = f"{c['date']}_{c['time'][:5].replace(':', 'h')}_{name_safe(c['com'])}_{name_safe(c['sci'])}_{c['conf']:.2f}"
                base, i = name, 2
                while name in used:
                    name, i = f'{base}_{i}', i + 1
                used.add(name)
                ext = os.path.splitext(c['file'])[1].lstrip('.').lower()
                if kind:
                    # MP3 at the best rate; a clip already MP3 goes as it is; the clip as it is if nothing converts
                    mp3 = os.path.join(tmp, f'{len(used)}.mp3')
                    ok = ext != 'mp3' and _convert(path, mp3, (
                        ['sox', '{i}', '-C', '320', '{o}'], ['sox', '{i}', '{o}'],
                        ['ffmpeg', '-loglevel', 'error', '-y', '-i', '{i}', '-codec:a', 'libmp3lame', '-b:a', '320k', '{o}']))
                    name += '.mp3' if ok else '.' + ext
                    z.write(mp3 if ok else path, name)
                    hhmm = c['time'][:5]
                    sheet.append([name, c['sci'], c.get('en', ''), c['date'], hhmm, c.get('place', ''), c.get('state', ''), c.get('country', ''),
                                  c.get('lat', ''), c.get('lon', ''), '', '', c.get('remark', '')] if kind == 'xc'
                                 else [name, c['sci'], c['com'], c['date'] + ' ' + hhmm, c.get('place', ''), c.get('state', ''), c.get('remark', '')])
                else:
                    # WAV, the format the Macaulay Library takes for sure; the clip as it is if sox fails
                    wav = os.path.join(tmp, f'{len(used)}.wav')
                    ok = _convert(path, wav, (['sox', '{i}', '-b', '16', '{o}'],))
                    name += '.wav' if ok else '.' + ext
                    z.write(wav if ok else path, name)
                count[c['sci']] = count.get(c['sci'], 0) + 1
                added += 1
            if kind:
                # the data sheet, opened in a spreadsheet to copy from (UTF-8 with its mark, so Excel shows the accents)
                head = ([t('str_file'), t('str_scientific_name'), t('str_english_name'), t('str_date'), t('str_time'), t('str_location'),
                         t('str_state_lc'), t('str_country'), t('str_latitude'), t('str_longitude'), t('str_elevation_m_you_fill'),
                         t('str_sound_type_you_fill'), t('str_remarks')] if kind == 'xc'
                        else [t('str_file'), t('str_scientific_name'), t('str_common_name'), t('str_date_and_time'), t('str_location'),
                              t('str_state_lc'), t('str_remarks')])
                buf = io.StringIO()
                w = csv.writer(buf, lineterminator='\n')
                w.writerow(head)
                w.writerows(sheet)
                z.writestr('xeno-canto.csv' if kind == 'xc' else 'wikiaves.csv', '\ufeff' + buf.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
                lines = [k or ('str_pack_readme_exact' if place_precision(precision) == 'exact' else 'str_pack_readme_rounded')
                         for k in (XC_README if kind == 'xc' else WA_README)]
                if not added:
                    lines.insert(0, 'str_no_sound_confirmed_by_ear_is_help')
                z.writestr('README.txt', '\r\n'.join(t(k) for k in lines) + '\r\n', compress_type=zipfile.ZIP_DEFLATED)
            elif not added:
                z.writestr('README.txt', t('str_no_sound_confirmed_by_ear_is_help'), compress_type=zipfile.ZIP_DEFLATED)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return added


# The data file with its sounds (owner 2026-11-10: one flag "With sounds" on the page and in the export): the upload file
# of the platform and the sounds confirmed by ear in the format best for it, in one zip. eBird (the Macaulay Library),
# iNaturalist, Darwin Core and Observation.org take a lossless 16-bit WAV; xeno-canto and WikiAves are the MP3 packs of
# sound_pack (always with their sounds).
BUNDLE_PER = {'ebird': 5, 'inat': 1, 'dwc': 1, 'obs': 1}


def data_files(kind, date_from, date_to, flt=('confirmed', 0.7), skip=(), lists=False, loc_name=None, place='rounded'):
    """The upload file(s) of a platform: [(name, bytes)] with lines in them (an empty table is left out). place = the
    iNaturalist geoprivacy, or the precision of the Darwin Core and Observation.org point."""
    if kind == 'ebird':
        return [(n, c.encode('utf-8')) for n, c in daily_files(span(date_from, date_to), flt, skip, lists, loc_name)]
    if kind == 'inat':
        data = inat_csv(date_from, date_to, flt, skip, lists, loc_name, inat_geoprivacy(place))
        name = inat_file_name(date_from, date_to)
    else:
        data = (dwc_csv if kind == 'dwc' else observation_csv)(date_from, date_to, flt, skip, lists, loc_name, place_precision(place))
        data, name = data.encode('utf-8'), other_file_name(date_from, date_to, kind)
    return [(name, data)] if len(data.strip().splitlines()) > 1 else []


def bundle_name(date_from, date_to, kind):
    """The zip's name: the data file's name (the report's for eBird) with .zip."""
    name = file_name(date_from, date_to) if kind == 'ebird' else other_file_name(date_from, date_to, kind)
    return name[:-4] + '.zip'


def bundle(out, kind, date_from, date_to, flt=('confirmed', 0.7), skip=(), per=None, lists=False, loc_name=None, place='rounded'):
    """Writes to the file out the zip of the platform's upload file(s) and the sounds confirmed by ear as 16-bit WAV (per a
    species, BUNDLE_PER unless given). Returns (data files, sounds). A zip only when there is more than the data to send
    (owner 2026-11-10): with no sound left on the disk out is left empty, and the caller sends the data as without the
    flag (one file as it is, to import directly)."""
    import zipfile
    files = data_files(kind, date_from, date_to, flt, skip, lists, loc_name, place)
    sounds = sound_pack(out, date_from, date_to, flt, skip, per or BUNDLE_PER.get(kind, 1), '', loc_name=loc_name) if files else 0
    if not sounds:
        open(out, 'wb').close()
        return len(files), 0
    with zipfile.ZipFile(out, 'a') as z:
        for name, data in files:
            z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
    return len(files), sounds


# The periodic export (owner 2026-11-10): on the schedule of the e-mail, the files chosen written into a folder of the
# station, one subfolder a period named after the report, so a job can send them on; then, when asked, the owner's own
# job config/scripts/inaturalist-api-upload.sh <that folder> (owner 2026-11-10: the iNaturalist API upload, run only
# when the period's iNaturalist file was written). The schedule's filter and the station's lists, only the species
# confirmed in the period, the place rounded (iNaturalist obscured), the last location name used.
EXPORT_KINDS = ('ebird', 'inat', 'dwc', 'obs', 'xc', 'wikiaves')
UPLOAD_JOB = 'inaturalist-api-upload.sh'


def export_kinds(value):
    """The kinds of EBIRD_EXPORT_KINDS (comma separated), in their fixed order, unknown ones left out."""
    want = {k.strip() for k in str(value or '').strip('"\' ').split(',')}
    return [k for k in EXPORT_KINDS if k in want]


def export_dir(conf=None):
    conf = conf or get_settings()
    return str(conf.get('EBIRD_EXPORT_DIR') or '').strip().strip('"\'').rstrip('/') or core.BS_EXPORT


def export(days, conf=None):
    """Writes the period's files into <EBIRD_EXPORT_DIR>/<report name>/: {'folder', 'files', 'upload'} or raises OSError.
    A file with nothing in it (no species confirmed, no sound) is not written; a period with nothing at all leaves no
    folder and runs no upload job (a job must never send empty files)."""
    conf = conf or get_settings()
    sub = os.path.join(export_dir(conf), re.sub(r'[^\w.\- ]', '_', report_name(days[0], days[-1])))
    os.makedirs(sub, exist_ok=True)
    files = period_files(days, sub, conf)
    if not files:
        with contextlib.suppress(OSError):
            os.rmdir(sub)  # nothing to send this period
        return {'folder': '', 'files': [], 'upload': ''}
    out = {'folder': sub, 'files': files, 'upload': ''}
    job = os.path.join(core.BS_CONFIG_SCRIPTS, UPLOAD_JOB)
    if str(conf.get('EBIRD_EXPORT_UPLOAD', '0')).strip('"\' ') == '1' and any('_iNaturalist_' in f for f in files):
        out['upload'] = run_upload(job, sub)
    return out


def period_files(days, sub, conf=None):
    """The files of the periodic e-mail and export (owner 2026-11-10: one choice for both, EBIRD_EXPORT_KINDS and
    EBIRD_EXPORT_SOUNDS) written into the folder sub, each whole before it shows: their names, in the order of the kinds.
    The schedule's filter and the station's lists; a file with nothing in it is not written."""
    conf = conf or get_settings()
    flt = setting_filter()
    files = []

    def put(name, data):
        path = os.path.join(sub, name)
        with open(path + '.part', 'wb') as f:
            f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
        os.replace(path + '.part', path)  # a job reading the folder never sees half a file
        files.append(name)
    a, b = days[0], days[-1]
    def rows(data):  # more than the header
        return len((data.decode('latin-1') if isinstance(data, bytes) else data).strip().splitlines()) > 1
    sounds = str(conf.get('EBIRD_EXPORT_SOUNDS', '0')).strip('"\' ') == '1'
    # sounds of each species (owner 2026-11-11): EBIRD_EXPORT_SOUNDS_N 1 to 20, empty = 5 eBird / 1 the others
    n = str(conf.get('EBIRD_EXPORT_SOUNDS_N', '')).strip('"\' ')
    per = max(1, min(20, int(n))) if n.isdigit() else None
    for kind in export_kinds(conf.get('EBIRD_EXPORT_KINDS', '')):
        if sounds and kind in BUNDLE_PER:
            # the data file with its sounds in one zip (owner 2026-11-10), only when there is a data file
            name = bundle_name(a, b, kind)
            part = os.path.join(sub, name + '.part')
            if bundle(part, kind, a, b, flt, (), per, True)[1]:
                os.replace(part, os.path.join(sub, name))
                files.append(name)
                continue
            os.unlink(part)  # no sound left: the data file(s) as without the flag, below
        if kind == 'ebird':
            for name, content in daily_files(days, flt, (), True):
                put(name, content)
        elif kind == 'inat':
            data = inat_csv(a, b, flt, (), True)
            if rows(data):
                put(inat_file_name(a, b), data)
        elif kind in ('dwc', 'obs'):
            data = (dwc_csv if kind == 'dwc' else observation_csv)(a, b, flt, (), True)
            if rows(data):
                put(other_file_name(a, b, kind), data)
        else:
            name = other_file_name(a, b, kind)
            name = (name[:-4] if name.endswith('.csv') else name) + '_sounds.zip'
            part = os.path.join(sub, name + '.part')
            if sound_pack(part, a, b, flt, (), per, kind):
                os.replace(part, os.path.join(sub, name))
                files.append(name)
            else:
                os.unlink(part)
    return files


def run_upload(job, folder):
    """The owner's upload job: run only when it is a file of the station user that nobody else can change (the web never
    writes it); its exit status and the last line it printed are kept for the page."""
    import stat
    import subprocess
    try:
        st = os.stat(job)
    except OSError:
        return 'no job'
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return 'refused: the job must be a file of the station user that only it can change'
    try:
        r = subprocess.run(['bash', job, folder], capture_output=True, text=True, timeout=3600, cwd=folder, check=False)
    except subprocess.TimeoutExpired:
        return 'stopped after 1 hour'
    last = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or [''])[-1][:200]
    return f'exit {r.returncode}' + (f': {last}' if last else '')


def arg_skip(argv, i):
    """The species unticked on the page: scientific names joined by |."""
    return {x.strip() for x in argv[i].split('|') if x.strip()} if len(argv) > i else set()


def arg_name(argv, i):
    """The location name typed on the page: one line of at most 100 characters ('' = the saved one)."""
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', argv[i]).strip()[:100] if len(argv) > i else ''


DUE_LOCK_WAIT = 30  # seconds a send or export by hand waits for a scheduled one (T4-04)


@contextlib.contextmanager
def due_lock(wait):
    """The one lock of the scheduled check (due) and of a send or export by hand (2026-11-17 review 4, T4-04: by hand they
    raced the scheduled export in the same folder): wait = 0 leaves at once (exit 0) when it is held, else up to wait
    seconds, then exit 1 with the reason."""
    import fcntl
    import time
    os.makedirs(STATE, exist_ok=True)
    with open(os.path.join(STATE, 'ebird_due.lock'), 'a') as lock:
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    if wait:
                        print('busy: the scheduled e-mail or export is running, try again later', file=sys.stderr)
                    sys.exit(1 if wait else 0)
                time.sleep(1)
        yield


def span(a, b):
    a, b = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
    return [(a + datetime.timedelta(days=i)).isoformat() for i in range(max(1, min(31, (b - a).days + 1)))]


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'days' and len(sys.argv) > 3:
        print(json.dumps(table(span(sys.argv[2], sys.argv[3]), arg_filter(sys.argv, 4), with_weather=False)))
    elif cmd == 'csv' and len(sys.argv) > 3:
        sys.stdout.write(ebird_csv(sys.argv[2], sys.argv[3], arg_filter(sys.argv, 4), arg_skip(sys.argv, 6), loc_name=arg_name(sys.argv, 7)))
    elif cmd == 'zip' and len(sys.argv) > 3:
        sys.stdout.flush()
        sys.stdout.buffer.write(daily_zip(span(sys.argv[2], sys.argv[3]), arg_filter(sys.argv, 4), arg_skip(sys.argv, 6),
                                          arg_name(sys.argv, 7)))
    elif cmd == 'inat' and len(sys.argv) > 3:
        sys.stdout.flush()
        sys.stdout.buffer.write(inat_csv(sys.argv[2], sys.argv[3], arg_filter(sys.argv, 4), arg_skip(sys.argv, 6),
                                         loc_name=arg_name(sys.argv, 7), geoprivacy=sys.argv[8] if len(sys.argv) > 8 else 'obscured'))
    elif cmd in ('dwc', 'obs') and len(sys.argv) > 3:
        sys.stdout.flush()
        sys.stdout.buffer.write((dwc_csv if cmd == 'dwc' else observation_csv)(
            sys.argv[2], sys.argv[3], arg_filter(sys.argv, 4), arg_skip(sys.argv, 6), loc_name=arg_name(sys.argv, 7),
            precision=sys.argv[8] if len(sys.argv) > 8 else 'rounded').encode('utf-8'))
    elif cmd == 'pack' and len(sys.argv) > 4:
        # pack KIND FROM TO [mode] [min] [skip] [n] [exact] [name]: the zip on stdout (KIND = xc or wikiaves; ebird = the
        # sounds alone, for a test)
        fd, tmpzip = tempfile.mkstemp(suffix='.zip')
        os.close(fd)
        try:
            sound_pack(tmpzip, sys.argv[3], sys.argv[4], arg_filter(sys.argv, 5), arg_skip(sys.argv, 7),
                       int(sys.argv[8]) if len(sys.argv) > 8 and sys.argv[8].isdigit() else None,
                       '' if sys.argv[2] == 'ebird' else sys.argv[2], sys.argv[9] if len(sys.argv) > 9 else 'rounded', arg_name(sys.argv, 10))
            sys.stdout.flush()
            with open(tmpzip, 'rb') as f:
                shutil_copy = f.read()
            sys.stdout.buffer.write(shutil_copy)
        finally:
            os.unlink(tmpzip)
    elif cmd == 'bundle' and len(sys.argv) > 4:
        # bundle KIND FROM TO [mode] [min] [skip] [n] [place] [name]: the data file with its sounds, the zip on stdout
        # (KIND = ebird, inat, dwc or obs; place = the iNaturalist geoprivacy or the point's precision)
        fd, tmpzip = tempfile.mkstemp(suffix='.zip')
        os.close(fd)
        try:
            bundle(tmpzip, sys.argv[2] if sys.argv[2] in BUNDLE_PER else 'ebird', sys.argv[3], sys.argv[4], arg_filter(sys.argv, 5),
                   arg_skip(sys.argv, 7), int(sys.argv[8]) if len(sys.argv) > 8 and sys.argv[8].isdigit() else None,
                   place=sys.argv[9] if len(sys.argv) > 9 else 'rounded', loc_name=arg_name(sys.argv, 10))
            sys.stdout.flush()
            with open(tmpzip, 'rb') as f:
                sys.stdout.buffer.write(f.read())
        finally:
            os.unlink(tmpzip)
    elif cmd == 'export' and len(sys.argv) > 3:
        # export FROM TO: the periodic export of those days now (a test, or by hand), under the lock of due
        with due_lock(DUE_LOCK_WAIT):
            print(json.dumps(export(span(sys.argv[2], sys.argv[3]))))
    elif cmd == 'clips' and len(sys.argv) > 3:
        print(json.dumps(clips(sys.argv[2], sys.argv[3], arg_filter(sys.argv, 4), arg_skip(sys.argv, 6),
                               places=sys.argv[7:8] == ['places'], precision=sys.argv[8] if len(sys.argv) > 8 else 'rounded',
                               loc_name=arg_name(sys.argv, 9))))
    elif cmd == 'name' and len(sys.argv) > 3:
        kind = sys.argv[4] if len(sys.argv) > 4 else ''
        print(other_file_name(sys.argv[2], sys.argv[3], kind) if kind in OTHER_FILES else file_name(sys.argv[2], sys.argv[3]))
    elif cmd == 'send':
        with due_lock(DUE_LOCK_WAIT):
            print(send(period()))
    elif cmd == 'due':
        # one check at a time (2026-11-16 review 4): an export with its upload job may run past the next cron call (every
        # 15 min), which exported again into the same files and ran the job twice; a busy lock = the next check
        with due_lock(0):
            due()
    else:
        print(__doc__)
        sys.exit(2)
