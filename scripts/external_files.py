#!/usr/bin/env python3
################################################################################
# scripts/external_files.py - EXTERNAL FILES
#
# PURPOSE:
#   External files (US-119, owner 2026-10-20): the species in the audio of any folder, with the station's
#   model.
#
# DEPENDENCIES:
#   - scripts/utils/i18n.py
#   - scripts/utils/analysis.py
#   - scripts/utils/classes.py
#   - scripts/utils/helpers.py
#   - scripts/utils/reporting.py
#   - scripts/utils/core.py
#   - scripts/raw_recording.sh
#
# USAGE:
#   python3 scripts/external_files.py action folder [--lat] [--lon] [--loc-id] [--loc-name] [--mode]
#   [--resume]
#   Referenced by scripts/external_files.php, scripts/raw_recording.php
################################################################################

"""External files (US-119, owner 2026-10-20): the species in the audio of any folder, with the station's model.

  external_files.py analyze <folder> --lat LAT --lon LON --loc-id ID --loc-name NAME [--resume]
      Every audio file of the folder (not its subfolders) is analysed with the station's model, confidence, species
      thresholds, include/exclude/whitelist lists and the location model at LAT/LON for the week of each file. Long
      files are read in blocks, so a recording of hours does not fill the memory. NOTHING enters the station's base:
      the results are written beside the audio —
        birdsuite-external.json           status, progress, model, location, settings (read by the web page)
        birdsuite-external-detections.csv file, start/end in the file, date, time, species, confidence
        birdsuite-external-species.csv    per species: count, best confidence, first and last time, files

  external_files.py pause | continue | cancel <folder>
      Pause freezes the analysis (nothing lost); Continue thaws it, or after a restart starts a new one that skips the
      files already done (the results are written after every file); Cancel stops it, keeping what was found.

  external_files.py run <folder> --lat LAT --lon LON --loc-id ID --loc-name NAME
      Analyse, then import at once with --mode keep (Field › Raw Recording › Analysis: the model run on a raw session).

  external_files.py import <folder> --mode copy|move|keep
      The detections of a finished analysis enter the station's base at the analysis location (its Lat/Lon, so the
      location filter files them there): a clip and its spectrogram per detection in By_Date, like the live ones, with
      EXT in the name (removable as a batch), no notification, no upload. The audio files go to
      External/<folder name>/ of the data folder — copied (the folder stays as it is) or moved; keep leaves them where they
      are (a raw session: its WAV files stay in the session folder).

Date and time of a file: from its name (AudioMoth 20251020_063000, BirdNET 2025-10-20-birdnet-06:30:00 /
2025-10-20_06h30m00s, field recorder 2025.10.20_06h30m00s, generic 2025-10-20 06-30-00), else the file's date. An
AudioMoth name is in the zone its comment states ("(UTC-3)"), UTC without one, and becomes the station's local time.
Run by scripts/external_files.php as the station user, at low priority.
"""
import argparse
import contextlib
import csv
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from utils.i18n import t  # the page's language (US-122)
except Exception:  # noqa: BLE001  never in the way of an analysis: the messages stay in English
    def t(text, **values):
        for k, v in values.items():
            text = text.replace('{' + k + '}', str(v))
        return text

AUDIO_EXT = ('.wav', '.flac', '.mp3', '.ogg', '.m4a', '.aac', '.opus', '.wma', '.aif', '.aiff')
STATUS = 'birdsuite-external.json'
DET_CSV = 'birdsuite-external-detections.csv'
SPECIES_CSV = 'birdsuite-external-species.csv'
# the names before 2026-12-10 (owner: the product is BirdSuite): a folder analysed then takes the new names at its next use
LEGACY_NAMES = {STATUS: 'birdnet-external.json', DET_CSV: 'birdnet-external-detections.csv',
                SPECIES_CSV: 'birdnet-external-species.csv'}
BLOCK_S = 60  # seconds read at a time
from utils import core  # noqa: E402  the folder layout (core.env)

DB_PATH = core.BS_DB


def audio_files(folder):
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(AUDIO_EXT) and os.path.isfile(os.path.join(folder, f)))


# an AudioMoth names its files YYYYMMDD_HHMMSS (optionally after its 16-digit device id) and writes the zone of that time
# in its WAV comment: "Recorded at 06:30:00 20/10/2025 (UTC)" or "(UTC-3)" / "(UTC+5:30)" with the local-time option
AUDIOMOTH_NAME = re.compile(r'(?:[0-9A-Fa-f]{16}_)?\d{8}_\d{6}')
AUDIOMOTH_ZONE = re.compile(r'\(UTC(?:([+-])(\d{1,2})(?::(\d{2}))?)?\)')


def audiomoth_offset(path, name):
    """The UTC offset of a file's name time (2026-11-17 review 4, T3-06, US-15): the one its comment states
    "(UTC±h[:mm])"; a file named as an AudioMoth without such a comment is UTC (the AudioMoth default); None = any
    other file, its name is the station's local time."""
    comment = ''
    with contextlib.suppress(Exception):
        comment = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format_tags=comment', '-of',
                                  'default=nw=1:nk=1', path], check=False, capture_output=True, text=True, timeout=30).stdout
    m = AUDIOMOTH_ZONE.search(comment)
    if m:
        mins = int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
        return datetime.timedelta(minutes=-mins if m.group(1) == '-' else mins)
    return datetime.timedelta(0) if AUDIOMOTH_NAME.fullmatch(name) else None


def file_datetime(path):
    """The start of a file in the station's local time, and where it came from ('name', 'name (UTC±h)', 'file date')."""
    name = os.path.splitext(os.path.basename(path))[0]
    pats = [
        (r'(\d{4})(\d{2})(\d{2})[_T-](\d{2})(\d{2})(\d{2})', 'audiomoth'),             # AudioMoth
        (r'(\d{4})[-.](\d{2})[-.](\d{2})[ _T-]+(?:birdnet-)?(\d{2})[:hH_.-](\d{2})[:mM_.-](\d{2})', None),  # BirdNET, recorder, generic
    ]
    for pat, kind in pats:
        m = re.search(pat, name)
        if m:
            try:
                dt = datetime.datetime(*[int(x) for x in m.groups()])
            except ValueError:
                continue
            off = audiomoth_offset(path, name) if kind else None
            if off is None:
                return dt, 'name'
            # that zone's time, converted to the station's local time (DST of the day included)
            local = dt.replace(tzinfo=datetime.timezone(off)).astimezone().replace(tzinfo=None)
            mins = int(off.total_seconds()) // 60
            zone = f'UTC{"+" if mins > 0 else "-"}{abs(mins) // 60}' + (f':{abs(mins) % 60:02d}' if mins % 60 else '') if mins else 'UTC'
            return local, f'name ({zone})'
    return datetime.datetime.fromtimestamp(os.path.getmtime(path)), 'file date'


def adopt_legacy_names(folder):
    """The results of an analysis made before 2026-12-10 renamed to the BirdSuite names (never over a newer file)."""
    for new, old in LEGACY_NAMES.items():
        if not os.path.exists(os.path.join(folder, new)) and os.path.isfile(os.path.join(folder, old)):
            with contextlib.suppress(OSError):
                os.replace(os.path.join(folder, old), os.path.join(folder, new))


class Status:
    def __init__(self, folder):
        adopt_legacy_names(folder)
        self.path = os.path.join(folder, STATUS)
        self.data = {}
        if os.path.isfile(self.path):
            try:
                with open(self.path, encoding='utf-8') as f:
                    self.data = json.load(f)
            except (OSError, ValueError):
                self.data = {}

    def save(self, **kw):
        self.data.update(kw)
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)


FIELDS = ['file', 'start', 'end', 'date', 'time', 'date_from', 'sci_name', 'com_name', 'confidence']


def write_results(folder, rows):
    """The detections and the per-species summary beside the audio; written after every file, so a paused or cancelled
    analysis keeps what it found and Continue (after a restart) skips the files already done."""
    dets = [r for r in rows if 'sci_name' in r]
    tmp = os.path.join(folder, DET_CSV + '.tmp')
    with open(tmp, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(dets)
    os.replace(tmp, os.path.join(folder, DET_CSV))
    species = {}
    for r in dets:
        sp = species.setdefault(r['sci_name'], {'sci_name': r['sci_name'], 'com_name': r['com_name'], 'count': 0, 'best': 0.0,
                                                 'first': None, 'last': None, 'files': set()})
        sp['count'] += 1
        sp['best'] = max(sp['best'], float(r['confidence']))
        stamp = r['date'] + ' ' + r['time']
        sp['first'] = min(sp['first'] or stamp, stamp)
        sp['last'] = max(sp['last'] or stamp, stamp)
        sp['files'].add(r['file'])
    tmp = os.path.join(folder, SPECIES_CSV + '.tmp')
    with open(tmp, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['sci_name', 'com_name', 'count', 'best_confidence', 'first', 'last', 'files'])
        for sp in sorted(species.values(), key=lambda x: (-x['count'], x['com_name'])):
            w.writerow([sp['sci_name'], sp['com_name'], sp['count'], sp['best'], sp['first'], sp['last'], len(sp['files'])])
    os.replace(tmp, os.path.join(folder, SPECIES_CSV))
    return dets, species


def analyze(folder, lat, lon, loc_id, loc_name, resume=False):
    import librosa
    from utils.analysis import filter_humans, load_global_model, loadCustomSpeciesList, loadSpeciesConfidence, splitSignal
    from utils.classes import week48
    from utils.helpers import get_language, get_settings
    from utils.models import is_human

    st = Status(folder)
    files = audio_files(folder)
    conf = get_settings()
    # Continue after a restart (owner 2026-10-20): the files already done and their detections are kept
    done_files, rows, seconds_done = [], [], 0
    if resume:
        done_files = [f for f in st.data.get('done_files', []) if f in files]
        if os.path.isfile(os.path.join(folder, DET_CSV)):
            with open(os.path.join(folder, DET_CSV), encoding='utf-8') as f:
                rows = [r for r in csv.DictReader(f) if r.get('file') in done_files]
        rows += [e for e in st.data.get('errors', []) if e.get('file') in done_files]
        seconds_done = int((st.data.get('progress') or {}).get('seconds_done', 0))
        lat, lon = lat if lat is not None else st.data['location']['lat'], lon if lon is not None else st.data['location']['lon']
        loc_id, loc_name = loc_id or st.data['location']['id'], loc_name or st.data['location']['name']
    st.save(status='running', pid=os.getpid(), finished='', error='', imported=None, done_files=done_files,
            started=st.data.get('started') if resume and st.data.get('started') else time.strftime('%Y-%m-%d %H:%M:%S'),
            location={'id': loc_id, 'name': loc_name, 'lat': lat, 'lon': lon}, model=conf.get('MODEL'),
            settings={'confidence': conf.get('CONFIDENCE'), 'sensitivity': conf.get('SENSITIVITY'),
                      'overlap': conf.get('OVERLAP'), 'location_threshold': conf.get('SF_THRESH')},
            progress={'files_done': 0, 'files_total': len(files), 'current': '', 'seconds_done': 0})
    model = load_global_model()
    names = get_language(conf['DATABASE_LANG'])
    include = loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'include_species_list.txt'))
    exclude = loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'exclude_species_list.txt'))
    white = loadCustomSpeciesList(os.path.join(core.BS_LISTS, 'whitelist_species_list.txt'))
    thresholds = loadSpeciesConfidence(os.path.join(core.BS_LISTS, 'species_confidence.txt'))
    min_conf = conf.getfloat('CONFIDENCE')
    overlap = conf.getfloat('OVERLAP')
    step = model.chunk_duration - overlap
    for k, fname in enumerate(files):
        if fname in done_files:
            continue
        path = os.path.join(folder, fname)
        st.save(progress={'files_done': k, 'files_total': len(files), 'current': fname, 'seconds_done': seconds_done})
        try:
            start_dt, date_src = file_datetime(path)
            duration = librosa.get_duration(path=path)
        except Exception as e:  # noqa: BLE001  unreadable file: noted, the others go on
            rows.append({'file': fname, 'error': str(e)[:200]})
            continue
        model.set_meta_data(lat, lon, week48(start_dt))
        expected = model.get_species_list()
        off = 0.0
        while off < duration:
            try:
                sig, rate = librosa.load(path, sr=model.sample_rate, mono=True, offset=off,
                                         duration=BLOCK_S + model.chunk_duration, res_type='soxr_hq')
            except Exception as e:  # noqa: BLE001  any error here is logged and the station goes on
                rows.append({'file': fname, 'error': str(e)[:200]})
                break
            chunks = splitSignal(sig, rate, overlap, seconds=model.chunk_duration)
            # windows starting inside this block only (the extra seconds read finish the last window)
            n = sum(1 for i in range(len(chunks)) if i * step < BLOCK_S)
            preds = filter_humans([model.predict(c) for c in chunks[:n]])
            for i, entries in enumerate(preds):
                t0 = off + i * step
                for sci, score in entries:
                    if is_human(sci) or score < thresholds.get(sci, min_conf):
                        continue
                    if (include and sci not in include) or sci in exclude or (expected and sci not in expected and sci not in white):
                        continue
                    when = start_dt + datetime.timedelta(seconds=t0)
                    com = names.get(sci) or getattr(model, 'common_names', {}).get(sci, sci)
                    rows.append({'file': fname, 'start': round(t0, 2), 'end': round(t0 + model.chunk_duration, 2),
                                 'date': when.strftime('%Y-%m-%d'), 'time': when.strftime('%H:%M:%S'), 'date_from': date_src,
                                 'sci_name': sci, 'com_name': com, 'confidence': round(float(score), 4)})
            seconds_done += min(BLOCK_S, duration - off)
            off += BLOCK_S
            st.save(progress={'files_done': k, 'files_total': len(files), 'current': fname, 'seconds_done': round(seconds_done)})
        # checkpoint: this file is done
        done_files.append(fname)
        dets, _ = write_results(folder, rows)
        st.save(done_files=done_files, detections=len(dets), errors=[r for r in rows if 'error' in r][:20])
    dets = [r for r in rows if 'sci_name' in r]
    errors = [r for r in rows if 'error' in r]
    dets, species = write_results(folder, rows)
    st.save(status='done', finished=time.strftime('%Y-%m-%d %H:%M:%S'), detections=len(dets), species=len(species),
            errors=errors[:20], progress={'files_done': len(files), 'files_total': len(files), 'current': '', 'seconds_done': round(seconds_done)})


IMPORT_FLAGS = {'pause': False, 'cancel': False}


def import_signal(signum, frame):
    """Import control (owner 2026-10-20): USR1 = pause, USR2 = continue, TERM = cancel — acted on between two detections."""
    import signal
    if signum == signal.SIGUSR1:
        IMPORT_FLAGS['pause'] = True
    elif signum == signal.SIGUSR2:
        IMPORT_FLAGS['pause'] = False
    else:
        IMPORT_FLAGS['cancel'], IMPORT_FLAGS['pause'] = True, False


def import_checkpoint(st, con):
    """Wait here while paused (database committed: the station keeps writing); True when cancelled."""
    if IMPORT_FLAGS['pause'] and not IMPORT_FLAGS['cancel']:
        con.commit()
        st.save(status='import_paused', paused_at=time.strftime('%Y-%m-%d %H:%M:%S'))
        while IMPORT_FLAGS['pause'] and not IMPORT_FLAGS['cancel']:
            time.sleep(0.5)
        if not IMPORT_FLAGS['cancel']:
            st.save(status='importing')
    if IMPORT_FLAGS['cancel']:
        con.commit()
        st.save(status='import_cancelling')
        return True
    return False


def _import_undo(con, st, mode, new_names, new_files, audio_done, prev_status, prev_loc):
    """Cancel = nothing changes: the rows and clips this import added go, the audio goes back, the analysis stays."""
    for n, nm in enumerate(new_names):
        con.execute('DELETE FROM detections WHERE File_Name = ?', (nm,))
        if n % 200 == 0:
            con.commit()
    con.commit()
    con.close()
    for f in new_files:
        for x in (f, f + '.png', f + '.jpg'):
            with contextlib.suppress(OSError):
                os.remove(x)
        with contextlib.suppress(OSError):
            os.rmdir(os.path.dirname(f))
    for src, target in audio_done:
        try:
            if mode == 'move':
                shutil.move(target, src)
            else:
                os.remove(target)
        except OSError:
            pass
    st.save(status=prev_status, location=prev_loc, import_pid=None,
            import_note=t('str_import_cancelled_the_detections_help',
                          time=time.strftime('%Y-%m-%d %H:%M:%S'), n=len(new_names)))
    sys.exit(0)


def _clip_name(d, r, conf, claimed):
    """The clip name of an imported detection (claimed: clip name -> the source file it was cut from)."""
    name = f'{d.clip_prefix}-{d.date}_{d.time_safe}-EXT-birdnet-conf-{d.confidence_pct}.{conf["AUDIOFMT"]}'
    # two recorders in one folder, same species, second and confidence: the second one gets a short tag of its
    # source file (in the RTSP_id slot, -conf-NN. stays last), so it is not skipped as a duplicate; the CSV order
    # decides who keeps the plain name, so a re-import maps every detection to the same name (2026-10-20)
    if claimed.setdefault(name, r['file']) != r['file']:
        tag = hashlib.sha1(r['file'].encode('utf-8')).hexdigest()[:6]
        name = f'{d.clip_prefix}-{d.date}_{d.time_safe}-EXT-{tag}-birdnet-conf-{d.confidence_pct}.{conf["AUDIOFMT"]}'
    return name


def session_mic(folder):
    """(name, port, gain %) of the microphone a raw session of this station was recorded with, from its .recording
    file (raw_recording.sh, owner 2026-11-04); (None, None, None) for any other folder (a recorder, a phone)."""
    name = port = gain = None
    for f in glob.glob(os.path.join(folder, '*.recording')):
        try:
            with open(f, encoding='utf-8', errors='replace') as fh:
                for line in fh:
                    k, _, v = line.strip().partition(' ')
                    v = v.strip()
                    if k == 'MICROPHONE_NAME' and v:
                        name = v
                    elif k == 'MICROPHONE_PORT' and v:
                        port = v.removeprefix('USB ').split(' ')[0]
                    elif k == 'MICROPHONE_GAIN':
                        m = re.search(r'percent=(\d+)', v)
                        gain = int(m.group(1)) if m else gain
        except OSError:
            continue
        break
    return (name, port, gain)


def session_tz(folder):
    """The time zone a raw session of this station was recorded in (its .recording TIMEZONE line), else ''."""
    for f in glob.glob(os.path.join(folder, '*.recording')):
        try:
            with open(f, encoding='utf-8', errors='replace') as fh:
                for line in fh:
                    if line.startswith('TIMEZONE '):
                        return line.split()[1]
        except (OSError, IndexError):
            pass
    return ''


def _cut_clip(src, out, start, stop, spacer, d, conf, loc, mic=(None, None, None)):
    """Cut one detection clip from its source file, with its tags and spectrogram."""
    from utils.reporting import clip_tags, sensitivity_sox_opts, spectrogram
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ['ffmpeg', '-v', 'error', '-y', '-ss', str(max(0.0, start - spacer)), '-t', str(stop - start + 2 * spacer), '-i', src, '-ac', '1']
    for tag in clip_tags(d, conf, loc, mic=mic):
        cmd += ['-metadata', tag]
    try:
        subprocess.run([*cmd, out], check=True)
    except BaseException:
        # a clip cut half-way (ffmpeg failed, a full disk, a Cancel) must not stay: the next import took it as already
        # there and filed the detection with a broken clip and no picture (2026-11-16 review)
        with contextlib.suppress(OSError):
            os.remove(out)
        raise
    # the picture is optional, the detection is not (as the live analysis, utils/reporting.py extract_detection): it
    # can be drawn again from the clip; an error here ended the import and left the clip without its picture for good
    try:
        spectrogram(out, d.common_name, out.replace(os.path.expanduser('~/'), ''), conf['RAW_SPECTROGRAM'],
                    conf.get('SPECTROGRAM_PALETTE', 'turbo'), sensitivity_sox_opts(conf))
    except Exception as e:  # noqa: BLE001  any error here is noted and the import goes on
        print(f'spectrogram not drawn for {os.path.basename(out)}: {e}', file=sys.stderr)


def _import_audio(folder, mode, conf, st, con, undo, audio_done):
    """The audio files of an imported folder into the station: External/<folder name>/ of the data folder (keep: they
    stay where they are). Each file moved or copied is added to audio_done (undone by a cancel); returns the folder."""
    dest = folder if mode == 'keep' else os.path.join(os.path.dirname(conf['EXTRACTED'].rstrip('/')), 'External', os.path.basename(os.path.normpath(folder)))
    os.makedirs(dest, exist_ok=True)
    for fname in (audio_files(folder) if mode != 'keep' else []):
        if import_checkpoint(st, con):
            undo()
        target = os.path.join(dest, fname)
        if mode == 'move' and not os.path.exists(target):
            shutil.move(os.path.join(folder, fname), target)
            audio_done.append((os.path.join(folder, fname), target))
        elif mode == 'move':
            # a file of that name is there already (another card's folder with the same name and schedule): the one
            # being imported stays where it is, the other's audio is not written over
            print(f'{fname} is already in {dest}: left in its folder', file=sys.stderr, flush=True)
        elif not os.path.exists(target):
            shutil.copy2(os.path.join(folder, fname), target)
            audio_done.append((os.path.join(folder, fname), target))
    return dest


def import_folder(folder, mode, loc_override=None):
    from utils.classes import Detection
    from utils.helpers import common_name, get_settings
    from utils.reporting import species_override

    st = Status(folder)
    if st.data.get('status') not in ('done', 'imported'):
        raise SystemExit(t('str_the_analysis_of_this_folder_is_help'))
    conf = get_settings()
    prev_status, prev_loc = st.data.get('status'), st.data.get('location')
    loc = st.data.get('location') or {}
    if loc_override:  # the location chosen at import (owner 2026-10-20), kept as the analysis location too
        loc = loc_override
        st.save(location=loc)
    with open(os.path.join(folder, DET_CSV), encoding='utf-8') as f:
        dets = list(csv.DictReader(f))
    st.save(status='importing', import_pid=os.getpid(), import_progress={'done': 0, 'total': len(dets)}, import_error='', import_note='')
    new_names, new_files, audio_done = [], [], []  # what this import added, undone by a cancel

    def undo():
        _import_undo(con, st, mode, new_names, new_files, audio_done, prev_status, prev_loc)

    try:
        ex_len = conf.getint('EXTRACTION_LENGTH')
    except ValueError:
        ex_len = 6
    spacer = max(0.0, (ex_len - 3) / 2)
    con = sqlite3.connect(DB_PATH, timeout=30)
    added = 0
    claimed = {}  # clip name -> the source file it was cut from
    mic = session_mic(folder)
    tz = session_tz(folder)
    from utils.reporting import SCENE_COLS, scene_values
    skipped = 0
    first_skipped = ''
    for k, r in enumerate(dets):
        if import_checkpoint(st, con):
            undo()
        src = os.path.join(folder, r['file'])
        start, stop = float(r['start']), float(r['end'])
        when = datetime.datetime.strptime(r['date'] + ' ' + r['time'], '%Y-%m-%d %H:%M:%S')
        # the common name of the results file is presentation (the clip's tags, the spectrogram): the database keeps
        # the scientific name only (owner 2026-11-05)
        d = Detection(when, 0, stop - start, r['sci_name'], r.get('com_name') or common_name(r['sci_name']), r['confidence'])
        name = _clip_name(d, r, conf, claimed)
        out = os.path.join(conf['EXTRACTED'], 'By_Date', d.date, d.clip_folder, name)
        if not (os.path.isfile(out) and os.path.getsize(out) > 0):  # an empty clip is cut again (as utils/reporting.py)
            try:
                _cut_clip(src, out, start, stop, spacer, d, conf, loc, mic)
            except subprocess.CalledProcessError:
                # this detection's audio cannot be cut (its file gone, renamed or damaged): counted and passed over (it
                # ended the import, and every later Import stopped at the same detection, so the rest never came in)
                skipped += 1
                first_skipped = first_skipped or r['file']
                continue
            new_files.append(out)
        cur = con.execute(
            "INSERT INTO detections (Date, Time, Sci_Name, Confidence, Lat, Lon, Cutoff, Week, Sens, Overlap, File_Name, "
            "Loc_Thresh, Rec_Length, Sp_Override, Location, Mic, Mic_Port, Mic_Gain, " + ', '.join(SCENE_COLS) + ") "
            "SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ? "
            "WHERE NOT EXISTS (SELECT 1 FROM detections WHERE File_Name = ?)",
            (d.date, d.time, d.scientific_name, d.confidence, loc.get('lat'), loc.get('lon'), conf['CONFIDENCE'],
             str(d.week), conf['SENSITIVITY'], conf['OVERLAP'], name, conf.get('SF_THRESH'), conf.get('RECORDING_LENGTH'),
             species_override(d.scientific_name), int(loc['id']) if str(loc.get('id') or '').isdigit() else None, *mic,
             # the scene (owner 2026-11-04): the session's own time zone, the analysis' model, version and lists; the
             # audio lost is not known for a file recorded elsewhere
             *scene_values(types.SimpleNamespace(RTSP_id='', file_name=src), d, conf, mic=mic, tz=tz or None), name))
        added += cur.rowcount
        if cur.rowcount:
            new_names.append(name)
        # committed at once: the next clip is cut (ffmpeg, maybe from the NAS) with no write lock held, so the live
        # analysis can always write its detections
        con.commit()
        if k % 20 == 0:
            st.save(import_progress={'done': k + 1, 'total': len(dets)})
    con.commit()
    dest = _import_audio(folder, mode, conf, st, con, undo, audio_done)
    con.close()
    st.save(status='imported', import_pid=None,
            imported={'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'added': added, 'mode': mode, 'audio_to': dest, 'skipped': skipped},
            # shown under the result (import_note): the detections whose audio could not be cut are not in the station
            import_note=(t('str_n_without_a_clip_not_imported', n=skipped, file=first_skipped) if skipped else ''),
            import_progress={'done': len(dets), 'total': len(dets)})


def job_pid(folder, st):
    """The process analysing this folder: the pid it recorded, else found by its command line (older analyses)."""
    pid = st.data.get('pid')
    try:
        # the recorded pid only while it is still this script (after a reboot it can be another process)
        if pid and b'external_files.py' in Path(f'/proc/{pid}/cmdline').read_bytes():
            return int(pid)
    except OSError:
        pass
    for d in os.listdir('/proc'):
        if not d.isdigit():
            continue
        try:
            cmd = Path(f'/proc/{d}/cmdline').read_bytes().split(b'\0')
        except OSError:
            continue
        args = [c.decode('utf-8', 'replace') for c in cmd]
        # the Python process itself (not the sudo / nohup that started it, which belong to another user)
        if args and 'python' in os.path.basename(args[0]) and any(a_.endswith('external_files.py') for a_ in args) and 'analyze' in args \
                and folder in [os.path.realpath(x) for x in args if x.startswith('/')]:
            return int(d)
    return None


def control(action, folder):
    """Pause (the process is frozen: nothing lost), continue (thawed; after a restart a new process skips the files
    already done), cancel (stopped; the results of the files done stay)."""
    import signal
    st = Status(folder)
    if st.data.get('status') in ('importing', 'import_paused'):  # an import: the process acts on the signal itself
        pid = int(st.data.get('import_pid') or 0)
        try:
            ours = pid and b'external_files.py' in Path(f'/proc/{pid}/cmdline').read_bytes()
        except OSError:
            ours = False
        if not ours:
            raise SystemExit(t('str_the_import_is_not_running'))
        os.kill(pid, {'pause': signal.SIGUSR1, 'continue': signal.SIGUSR2, 'cancel': signal.SIGTERM}[action])
        print(json.dumps({'ok': True, 'status': st.data.get('status')}))
        return
    pid = job_pid(folder, st)
    if action == 'pause':
        if not pid:
            raise SystemExit(t('str_no_analysis_running_in_this_folder'))
        os.kill(pid, signal.SIGSTOP)
        st.save(status='paused', pid=pid, paused_at=time.strftime('%Y-%m-%d %H:%M:%S'))
    elif action == 'continue':
        if pid:
            os.kill(pid, signal.SIGCONT)
            st.save(status='running', pid=pid)
        else:
            subprocess.Popen([sys.executable, os.path.abspath(__file__), 'analyze', folder, '--resume'], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=lambda: os.nice(19))  # noqa: PLW1509  single-threaded here; the analysis runs at the lowest priority
            st.save(status='running')
    elif action == 'cancel':
        if pid:
            os.kill(pid, signal.SIGTERM)
            os.kill(pid, signal.SIGCONT)  # a frozen process handles the TERM once thawed
            for _ in range(20):
                if not os.path.exists(f'/proc/{pid}'):
                    break
                time.sleep(0.5)
        if Status(folder).data.get('status') in ('running', 'paused'):
            Status(folder).save(status='cancelled', finished=time.strftime('%Y-%m-%d %H:%M:%S'))
    print(json.dumps({'ok': True, 'status': Status(folder).data.get('status')}))


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['analyze', 'run', 'import', 'pause', 'continue', 'cancel'])
    ap.add_argument('folder')
    ap.add_argument('--lat', type=float)
    ap.add_argument('--lon', type=float)
    ap.add_argument('--loc-id', type=int, default=0)
    ap.add_argument('--loc-name', default='')
    ap.add_argument('--mode', choices=['copy', 'move', 'keep'], default='copy')
    ap.add_argument('--resume', action='store_true', help='continue an analysis: skip the files already done')
    return ap.parse_args()


def import_signals():
    import signal
    for sig in (signal.SIGUSR1, signal.SIGUSR2, signal.SIGTERM):
        signal.signal(sig, import_signal)


def mark_cancelled(folder):
    Status(folder).save(status='cancelled', finished=time.strftime('%Y-%m-%d %H:%M:%S'))


def run_job(a, folder):
    """analyze, run (analyse, then import at the same location, the audio kept where it is: a raw session) or import."""
    if a.action == 'analyze':
        analyze(folder, a.lat, a.lon, a.loc_id, a.loc_name, resume=a.resume)
    elif a.action == 'run':
        try:
            analyze(folder, a.lat, a.lon, a.loc_id, a.loc_name, resume=a.resume)
        except SystemExit as e:
            if 'SIGTERM' in str(e.code):
                mark_cancelled(folder)
                return
            raise
        if Status(folder).data.get('status') != 'done':
            return
        import_signals()
        import_folder(folder, 'keep', {'id': a.loc_id, 'name': a.loc_name, 'lat': a.lat, 'lon': a.lon})
    else:
        override = {'id': a.loc_id, 'name': a.loc_name, 'lat': a.lat, 'lon': a.lon} if a.lat is not None and a.lon is not None else None
        import_folder(folder, a.mode, override)


def job_failed(a, folder, e):
    """A job that ended with an error: True when it was a Cancel (recorded), else the error is recorded (the caller
    raises it again)."""
    msg = f'{type(e).__name__}: {e}'[:500]
    if a.action == 'analyze' and 'SIGTERM' in msg:
        mark_cancelled(folder)
        return True
    # run = analyse, then import: while its analysis runs a failure is the analysis' (2026-11-14 review: it was recorded as
    # an analysis done with an import error, and the half results could be imported)
    if a.action == 'analyze' or (a.action == 'run' and Status(folder).data.get('status') == 'running'):
        Status(folder).save(status='error', error=msg, finished=time.strftime('%Y-%m-%d %H:%M:%S'))
    else:  # a failed import keeps the analysis: it can be imported again (rows already in are not added twice)
        Status(folder).save(status='done', import_error=msg)
    return False


def main():
    import signal
    # Cancel = SIGTERM: the results of the files already done stay; the page shows the analysis as cancelled
    def cancelled(signum, frame):
        raise SystemExit('cancelled (SIGTERM)')
    signal.signal(signal.SIGTERM, cancelled)
    a = parse_args()
    folder = os.path.realpath(a.folder)
    if a.action == 'import':
        import_signals()
    if a.action in ('pause', 'continue', 'cancel'):
        try:
            control(a.action, folder)
        except (SystemExit, OSError) as e:
            print(json.dumps({'ok': False, 'error': str(e)}))
            sys.exit(1)
        return
    try:
        run_job(a, folder)
    except SystemExit as e:
        if a.action == 'import' and not e.code:
            return  # a cancelled import, undone
        if a.action == 'analyze' and 'SIGTERM' in str(e.code):
            # Cancel: recorded here, the page does not have to see the process end
            mark_cancelled(folder)
            return
        raise
    except BaseException as e:
        if job_failed(a, folder, e):
            return
        raise

if __name__ == '__main__':
    main()
