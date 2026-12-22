#!/usr/bin/env python3
################################################################################
# scripts/create_model.py - CREATE MODEL ENGINE (US-165)
#
# PURPOSE:
#   Trains the station's own classes (species and sound types, noises) on top of BirdNET+ V3: reads the training
#   sounds (~/Custom/BirdSongs/<class>/ and the clips answered Yes in Review), takes the V3 embedding of every 3 s
#   window (cached), trains a softmax classifier with numpy and writes one ONNX file: V3 plus the custom classes as
#   a third output. Also the sound-type triage (suggested groups, assign, remove) and the models (versions, delete).
#
# DEPENDENCIES:
#   - scripts/utils/custom_model.py, scripts/utils/helpers.py
#   - onnxruntime, onnx, librosa, numpy (the station venv)
#
# USAGE:
#   create_model.py scan | status | cancel | models
#   create_model.py train <name>          (run by Station › Create model in the background, nice 19)
#   create_model.py groups <species> [k]  (suggested groups of a species' clips)
#   create_model.py assign | remove       (JSON on stdin: {"species", "type", "clips": [...]} / {"clips": [...]})
#   create_model.py delete <name> | restore <name> <version> | send
################################################################################

"""Create model (US-165): a classifier on the BirdNET+ V3 embeddings, trained on the station."""

import contextlib
import datetime
import glob
import hashlib
import json
import os
import random
import re
import shutil
import sqlite3
import sys
import time

import numpy as np

# the station's scripts/ on the path (utils as a package)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from utils import core
from utils import custom_model as cu
from utils.helpers import DB_PATH, MODEL_PATH, common_name, english_name, get_settings, species_folder, station_name

AUDIO = ('.wav', '.flac', '.mp3', '.ogg', '.m4a', '.aac', '.opus', '.wma', '.aif', '.aiff')
SR, WIN = 32000, 96000
CANCEL = os.path.join(core.BS_STATE, 'custom_model_cancel')
MIN_FILES, MIN_DAYS, FEW_FILES = 5, 3, 20
VERSIONS = 3
DATE_RE = re.compile(r'(\d{4}-\d{2}-\d{2})')


# ---- paths and small helpers --------------------------------------------------------------------------------------

def conf():
    return get_settings()


def songs_dir(c=None):
    return os.path.join(cu.root(c), 'BirdSongs')


def extracted(c=None):
    return (c or conf())['EXTRACTED']


def out(data):
    print(json.dumps(data, ensure_ascii=False))


def state(**kw):
    s = read_state()
    s.update(kw, updated=time.strftime('%Y-%m-%d %H:%M:%S'))
    tmp = cu.TRAIN_STATE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False)
    os.replace(tmp, cu.TRAIN_STATE)


def read_state():
    try:
        with open(cu.TRAIN_STATE, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def running():
    s = read_state()
    pid = s.get('pid')
    if s.get('phase') in ('done', 'error', 'cancelled', None) or not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def v3_labels():
    """The scientific names of the base model in output order (AviList), and their index."""
    from utils.helpers import avilist_name, get_model_labels
    labels = [avilist_name(x) for x in get_model_labels(cu.BASE_MODEL)]
    return labels, {name: i for i, name in enumerate(labels)}


def custom_names(lang):
    try:
        with open(os.path.join(MODEL_PATH, 'l18n', f'custom_names_{lang}.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def file_day(path, side=None):
    if side and side.get('date'):
        return str(side['date'])[:10]
    m = DATE_RE.search(os.path.basename(path))
    if m:
        return m.group(1)
    return datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def sidecar(path):
    try:
        with open(path + '.json', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def excluded(c=None):
    path = os.path.join(cu.root(c), 'excluded.txt')
    try:
        with open(path, encoding='utf-8') as f:
            return {line.strip() for line in f if line.strip()}
    except OSError:
        return set()


# ---- the training sounds -------------------------------------------------------------------------------------------

def folder_files(c=None):
    """(classes, unrecognised): class -> list of file dicts of ~/Custom/BirdSongs."""
    base = songs_dir(c)
    classes, bad = {}, []
    if not os.path.isdir(base):
        return classes, bad
    for entry in sorted(os.listdir(base)):
        d = os.path.join(base, entry)
        if not os.path.isdir(d) or entry.startswith('.'):
            continue
        p = cu.parse_folder(entry)
        files = sorted(f for f in glob.glob(os.path.join(d, '*')) if f.lower().endswith(AUDIO))
        if p is None:
            bad.append({'folder': entry, 'files': len(files)})
            continue
        for f in files:
            side = sidecar(f)
            classes.setdefault(p['cls'], []).append({
                'id': 'f:' + os.path.relpath(f, cu.root(c)), 'path': f, 'source': 'station' if (side or {}).get('source') == 'station' else 'folder',
                'day': file_day(f, side), 'folder': entry, **{k: p[k] for k in ('kind', 'species', 'type')}})
    return classes, bad


def station_clips(c=None, species=None):
    """The clips answered Yes in Review, present on disk, not excluded and not already in a folder (by file name)."""
    c = c or conf()
    taken = {os.path.basename(f['path']) for files in folder_files(c)[0].values() for f in files}
    skip = excluded(c)
    out_ = []
    try:
        con = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=30)
        sql = ('SELECT d.Sci_Name, d.Date, d.File_Name FROM detection_reviews r JOIN detections d ON d.File_Name = r.File_Name '
               "WHERE r.Verdict = 'yes'")
        args = ()
        if species:
            sql += ' AND d.Sci_Name = ?'
            args = (species,)
        rows = con.execute(sql, args).fetchall()
        con.close()
    except sqlite3.Error:
        return out_
    for sci, date, name in rows:
        rel = os.path.join('By_Date', str(date), species_folder(sci), name)
        path = os.path.join(extracted(c), rel)
        if name in taken or rel in skip or not os.path.isfile(path):
            continue
        out_.append({'id': 's:' + rel, 'path': path, 'source': 'station', 'day': str(date), 'kind': 'bird', 'species': sci,
                     'type': cu.UNTYPED, 'folder': ''})
    return out_


def all_classes(c=None):
    c = c or conf()
    classes, bad = folder_files(c)
    for clip in station_clips(c):
        classes.setdefault(f"{clip['species']}_{cu.UNTYPED}", []).append(clip)
    return classes, bad


def status_of(files):
    days = len({f['day'] for f in files})
    if len(files) < MIN_FILES or days < MIN_DAYS:
        return 'too_few'
    return 'few' if len(files) < FEW_FILES else 'ok'


def scan():
    c = conf()
    classes, bad = all_classes(c)
    _, index = v3_labels()
    names = custom_names('en')
    names.update(custom_names(c.get('DATABASE_LANG') or 'en'))
    rows = []
    for cls, files in sorted(classes.items()):
        kind, species, stype = cu.class_of(cls)
        new = kind == 'bird' and species not in index
        rows.append({'cls': cls, 'kind': kind, 'species': species, 'com': common_name(species) if species else '',
                     'en': english_name(species) if species else '', 'type': stype, 'files': len(files),
                     'station': sum(f['source'] == 'station' for f in files), 'folder': sum(f['source'] == 'folder' for f in files),
                     'days': len({f['day'] for f in files}), 'windows': cached_windows(files), 'status': status_of(files),
                     'new_species': new, 'has_names': (not new) or species in names, 'params': cu.class_params(cls, conf=c)})
    return {'root': cu.root(c), 'classes': rows, 'unrecognised': bad, 'running': running(), 'state': read_state()}


# ---- embeddings (cached per file) ---------------------------------------------------------------------------------

_SESSION = None


def session():
    global _SESSION
    if _SESSION is None:
        import onnxruntime as ort
        from utils.models import BirdNETPlusV30
        BirdNETPlusV30.ensure_model(BirdNETPlusV30.__new__(BirdNETPlusV30))  # the base model's files are on the station
        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        _SESSION = ort.InferenceSession(os.path.join(MODEL_PATH, f'{cu.BASE_MODEL}.onnx'), o, providers=['CPUExecutionProvider'])
    return _SESSION


def cache_path(path):
    # by the file's name, size and date, not its folder: a clip moved to another type folder keeps its embeddings
    return os.path.join(cu.root(), '.embeddings', hashlib.sha1(f'{os.path.basename(path)}:{cache_key(path)}'.encode()).hexdigest() + '.npz')


def cache_key(path):
    st = os.stat(path)
    return f'{st.st_size}:{int(st.st_mtime)}'


def cached(path):
    cp = cache_path(path)
    try:
        with np.load(cp) as z:
            if str(z['key']) == cache_key(path):
                return {'emb': z['emb'].astype('float32'), 'top_i': z['top_i'], 'top_s': z['top_s']}
    except (OSError, KeyError, ValueError):
        pass
    return None


def cached_windows(files):
    n = 0
    for f in files:
        e = cached(f['path'])
        n += 0 if e is None else len(e['emb'])
    return n


def windows(path):
    import librosa
    sig, _ = librosa.load(path, sr=SR, mono=True, res_type='soxr_hq')
    chunks = []
    for i in range(0, max(len(sig), 1), WIN):
        part = sig[i:i + WIN]
        if len(part) < SR * 1.5 and chunks:
            break
        chunks.append(np.pad(part, (0, WIN - len(part))) if len(part) < WIN else part)
    return np.array(chunks, dtype='float32')


def embed(path):
    """The V3 embedding of every 3 s window of a file and the 10 best V3 classes of each window (cached)."""
    e = cached(path)
    if e is not None:
        return e
    chunks = windows(path)
    pred, emb = session().run(['predictions', 'embeddings'], {'input': chunks})
    top_i = np.argsort(-pred, axis=1)[:, :10].astype('int32')
    top_s = np.take_along_axis(pred, top_i, axis=1).astype('float32')
    cp = cache_path(path)
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    with open(cp + '.tmp', 'wb') as f:
        np.savez(f, emb=emb.astype('float16'), top_i=top_i, top_s=top_s, key=np.array(cache_key(path)))
    os.replace(cp + '.tmp', cp)
    return {'emb': emb.astype('float32'), 'top_i': top_i, 'top_s': top_s}


def pick_windows(e, species_ix):
    """The windows of a file that hold the sound: for a species V3 knows, those where V3 scores it at least half its best
    in the file; otherwise (new species, noise, V3 silent) every window."""
    if species_ix is None:
        return e['emb']
    score = np.array([s[list(i).index(species_ix)] if species_ix in i else 0.0 for i, s in zip(e['top_i'], e['top_s'], strict=True)])
    best = float(score.max()) if len(score) else 0.0
    if best < 0.05:
        return e['emb']
    return e['emb'][score >= best * 0.5]


def synthetic_quiet():
    """V3 embeddings of quiet windows no recording of the station has: silence, silence with a short faint part (a
    padded end), white noise at -80 to -50 dB; three groups of four windows."""
    rng = np.random.default_rng(11)
    zero = np.zeros(WIN, dtype='float32')
    half = zero.copy()
    half[: WIN // 3] = rng.normal(0, 3e-4, WIN // 3)
    faint = [rng.normal(0, a, WIN).astype('float32') for a in (1e-4, 3e-4, 1e-3, 3e-3)]
    chunks = np.array([zero, zero, half, half, *faint, *(np.clip(f * 0.5, -1, 1) for f in faint)], dtype='float32')
    emb = session().run(['embeddings'], {'input': chunks})[0].astype('float16')
    return [emb[0:4], emb[4:8], emb[8:12]]


def file_vector(e, species_ix):
    w = pick_windows(e, species_ix)
    return w.mean(axis=0)


# ---- training ------------------------------------------------------------------------------------------------------

def cancelled():
    return os.path.exists(CANCEL)


def other_clips(c, species, limit):
    """The station's clips of species that have no class: what the model must answer 'none of mine' to."""
    try:
        con = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=30)
        marks = ','.join('?' * len(species)) or "''"
        rows = con.execute(f'SELECT Sci_Name, Date, File_Name FROM detections WHERE Sci_Name NOT IN ({marks}) '
                           'ORDER BY random() LIMIT ?', (*species, limit * 3)).fetchall()
        con.close()
    except sqlite3.Error:
        return []
    out_ = []
    for sci, date, name in rows:
        path = os.path.join(extracted(c), 'By_Date', str(date), species_folder(sci), name)
        if os.path.isfile(path):
            out_.append({'id': 'o:' + name, 'path': path, 'source': 'station', 'day': str(date), 'kind': 'other', 'species': sci,
                         'type': '', 'folder': ''})
        if len(out_) >= limit:
            break
    return out_


def softmax_train(x, y, n_cls, epochs=300, lr=0.05, l2=1e-3):
    """Class-balanced softmax regression, full batch, Adam (numpy)."""
    rng = np.random.default_rng(1)
    w = rng.normal(0, 0.01, (x.shape[1], n_cls)).astype('float32')
    b = np.zeros(n_cls, dtype='float32')
    counts = np.bincount(y, minlength=n_cls).astype('float32')
    weight = (len(y) / (n_cls * np.maximum(counts, 1)))[y]
    onehot = np.eye(n_cls, dtype='float32')[y]
    mw, vw, mb, vb = (np.zeros_like(w), np.zeros_like(w), np.zeros_like(b), np.zeros_like(b))
    for step in range(1, epochs + 1):
        z = x @ w + b
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        p /= p.sum(axis=1, keepdims=True)
        g = (p - onehot) * weight[:, None] / weight.sum()
        gw = x.T @ g + l2 * w
        gb = g.sum(axis=0)
        for prm, grd, m, v in ((w, gw, mw, vw), (b, gb, mb, vb)):
            # in place: the arrays of the model and of Adam's moments
            m[...] = 0.9 * m + 0.1 * grd
            v[...] = 0.999 * v + 0.001 * grd * grd
            prm[...] = prm - lr * (m / (1 - 0.9 ** step)) / (np.sqrt(v / (1 - 0.999 ** step)) + 1e-8)
    return w, b


def predict_files(w, b, mean, std, vectors):
    z = ((vectors - mean) / std) @ w + b
    return z.argmax(axis=1)


def build_onnx(path, w, b, mean, std):
    """V3 plus MatMul, Add and Softmax on its embeddings: a third output 'custom' (the standardisation folded in)."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    model = onnx.load(os.path.join(MODEL_PATH, f'{cu.BASE_MODEL}.onnx'))
    wf = (w / std[:, None]).astype('float32')
    bf = (b - (mean / std) @ w).astype('float32')
    g = model.graph
    g.initializer.extend([numpy_helper.from_array(wf, 'custom_w'), numpy_helper.from_array(bf, 'custom_b')])
    g.node.extend([helper.make_node('MatMul', ['embeddings', 'custom_w'], ['custom_mm']),
                   helper.make_node('Add', ['custom_mm', 'custom_b'], ['custom_logits']),
                   helper.make_node('Softmax', ['custom_logits'], ['custom'], axis=-1)])
    g.output.append(helper.make_tensor_value_info('custom', TensorProto.FLOAT, ['batch_size', w.shape[1]]))
    onnx.save(model, path + '.tmp')
    os.replace(path + '.tmp', path)


def reload_if_in_use(name):
    """The analysis keeps its model loaded: a Custom model in use (official or shadow) that was created again or restored
    is applied by restarting the analysis service (the station user's sudo helper; recording goes on)."""
    c = conf()
    if name not in (c.get('MODEL'), c.get('SHADOW_MODEL_NAME')):
        return
    import subprocess
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(['sudo', '-n', '/usr/local/sbin/birdsuite-svc', 'restart', 'birdsuite_analysis'], timeout=120, check=False,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install_version(name, tmpdir):
    """tmpdir becomes model/<name>; the previous one model/<name>.1 (then .2, .3; the last 3 kept)."""
    cur = cu.model_dir(name)
    if os.path.isdir(cur):
        oldest = f'{cur}.{VERSIONS}'
        if os.path.isdir(oldest):
            shutil.rmtree(oldest)
        for i in range(VERSIONS - 1, 0, -1):
            if os.path.isdir(f'{cur}.{i}'):
                os.rename(f'{cur}.{i}', f'{cur}.{i + 1}')
        os.rename(cur, f'{cur}.1')
    os.rename(tmpdir, cur)
    write_labels(name)
    reload_if_in_use(name)


def write_labels(name):
    """model/<name>_Labels.txt: the base model's lines, then the new species of the Custom model (the station's labels)."""
    with open(os.path.join(MODEL_PATH, f'{cu.BASE_MODEL}_Labels.txt'), encoding='utf-8') as f:
        lines = [line.rstrip('\n') for line in f if line.strip()]
    known = {line.split('_', 1)[0] for line in lines}
    names = custom_names('en')
    for row in cu.read_classes(name)['classes']:
        if row.get('kind') == 'bird' and row['species'] not in known:
            known.add(row['species'])
            lines.append(f"{row['species']}_{names.get(row['species'], row['species'])}")
    with open(os.path.join(MODEL_PATH, f'{name}_Labels.txt.tmp'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(os.path.join(MODEL_PATH, f'{name}_Labels.txt.tmp'), os.path.join(MODEL_PATH, f'{name}_Labels.txt'))


def train(name):
    if not cu.NAME_RE.match(name or ''):
        raise SystemExit('the name takes letters, digits, - and _')
    name = cu.PREFIX + name if not name.startswith(cu.PREFIX) else name
    with contextlib.suppress(OSError):
        os.remove(CANCEL)
    c = conf()
    state(phase='scan', name=name, pid=os.getpid(), done=0, total=0, error='', started=time.strftime('%Y-%m-%d %H:%M:%S'))
    try:
        _train(name, c)
    except Exception as e:
        state(phase='error', error=str(e)[:500])
        raise


def _train(name, c):
    classes, _ = all_classes(c)
    use = {cls: files for cls, files in classes.items() if status_of(files) != 'too_few'}
    if len([k for k in use if cu.class_of(k)[0] in ('bird', 'noise')]) < 1:
        raise RuntimeError('str_no_class_has_enough_examples_help')
    _labels, index = v3_labels()
    bird_species = sorted({cu.class_of(k)[1] for k in use if cu.class_of(k)[0] == 'bird'})
    mean_files = int(np.mean([len(v) for v in use.values()]))
    use[cu.OTHER] = other_clips(c, bird_species, max(100, 2 * mean_files))
    names = [*sorted(k for k in use if k != cu.OTHER), cu.OTHER]
    todo = [(k, f) for k in names for f in use[k]]
    state(phase='embeddings', total=len(todo), done=0)
    vectors, y, groups, days = [], [], [], []
    for n, (cls, f) in enumerate(todo, 1):
        if cancelled():
            state(phase='cancelled')
            return
        try:
            e = embed(f['path'])
        except Exception as ex:  # noqa: BLE001  an unreadable file is left out and counted
            print(f'skipped {f["path"]}: {ex}', file=sys.stderr)
            continue
        kind, species, _ = cu.class_of(cls)
        # the station's other clips teach every window, the bird and the quiet around it: the background of the place
        # is 'none of my classes', never the closest noise class
        vectors.append(e['emb'] if kind == 'other' else pick_windows(e, index.get(species) if kind == 'bird' else None))
        y.append(names.index(cls))
        groups.append(f['id'])
        days.append(f['day'])
        if n % 10 == 0 or n == len(todo):
            state(done=n)
    # digital silence and very faint sound, never in a station clip, teach '_other' too: the padded end of a recording
    # (zeros) went to the closest noise class (a brown-noise motor folder) at 1.00
    quiet = synthetic_quiet()
    vectors += quiet
    y += [names.index(cu.OTHER)] * len(quiet)
    groups += [f'synthetic:{i}' for i in range(len(quiet))]
    days += ['synthetic'] * len(quiet)
    state(phase='training')
    # held-out report: 20 % of the files of each class (at least one), file-level answers
    rng = random.Random(7)
    test = set()
    for k in range(len(names)):
        idx = [i for i, yy in enumerate(y) if yy == k]
        rng.shuffle(idx)
        test.update(idx[:max(1, len(idx) // 5)] if len(idx) >= 2 else [])

    def stack(sel):
        xs = [vectors[i] for i in sel]
        return np.concatenate(xs), np.concatenate([[y[i]] * len(vectors[i]) for i in sel]).astype('int64')

    train_ix = [i for i in range(len(y)) if i not in test]
    x_tr, y_tr = stack(train_ix)
    mean, std = x_tr.mean(axis=0), x_tr.std(axis=0) + 1e-6
    w, b = softmax_train((x_tr - mean) / std, y_tr, len(names))
    test_ix = sorted(test)
    pred = predict_files(w, b, mean, std, np.array([vectors[i].mean(axis=0) for i in test_ix])) if test_ix else np.array([])
    truth = np.array([y[i] for i in test_ix])
    per, conf_pairs = [], {}
    for k, cls in enumerate(names):
        sel = truth == k
        mine = [i for i, yy in enumerate(y) if yy == k]
        per.append({'cls': cls, 'files': len(mine), 'days': len({days[i] for i in mine}), 'test_files': int(sel.sum()),
                    'accuracy': round(float((pred[sel] == k).mean()), 3) if sel.any() else None})
    for t_, p_ in zip(truth, pred, strict=True):
        if t_ != p_:
            key = f'{names[t_]} -> {names[p_]}'
            conf_pairs[key] = conf_pairs.get(key, 0) + 1
    if cancelled():
        state(phase='cancelled')
        return
    # the model itself: every file
    x_all, y_all = stack(range(len(y)))
    mean, std = x_all.mean(axis=0), x_all.std(axis=0) + 1e-6
    w, b = softmax_train((x_all - mean) / std, y_all, len(names))
    state(phase='writing')
    tmpdir = cu.model_dir(name) + '.new'
    shutil.rmtree(tmpdir, ignore_errors=True)
    os.makedirs(tmpdir)
    build_onnx(os.path.join(tmpdir, f'{name}.onnx'), w, b, mean, std)
    rows = []
    for k, cls in enumerate(names):
        kind, species, stype = cu.class_of(cls)
        sel = [i for i, yy in enumerate(y) if yy == k]
        rows.append({'cls': cls, 'kind': kind if kind != 'bird' or species in index else 'new_species', 'species': species,
                     'type': stype, 'files': len(sel), 'windows': int(sum(len(vectors[i]) for i in sel)),
                     'days': len({days[i] for i in sel}), 'status': 'ok' if cls == cu.OTHER else status_of(use[cls])})
    for r in rows:
        if r['kind'] == 'new_species':
            r['kind'] = 'bird'
            r['new_species'] = True
    with open(os.path.join(tmpdir, 'classes.json'), 'w', encoding='utf-8') as f:
        json.dump({'name': name, 'base': cu.BASE_MODEL, 'classes': rows}, f, ensure_ascii=False, indent=1)
    # the classifier alone (the weights on the raw embeddings), for the type suggestion of the triage
    np.savez(os.path.join(tmpdir, 'head.npz'), w=(w / std[:, None]).astype('float32'), b=(b - (mean / std) @ w).astype('float32'))
    acc = float((pred == truth).mean()) if len(truth) else None
    report = {'date': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': cu.BASE_MODEL, 'scope': 'local', 'station': station_name(c),
              'accuracy': None if acc is None else round(acc, 3), 'per_class': per, 'confusions':
              sorted(({'pair': k, 'n': v} for k, v in conf_pairs.items()), key=lambda r: -r['n'])[:10],
              'files': len(y), 'windows': int(sum(len(v) for v in vectors))}
    with open(os.path.join(tmpdir, 'report.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    install_version(name, tmpdir)
    state(phase='done', done=len(todo), accuracy=report['accuracy'])


# ---- suggested groups (k-means on the embeddings) ------------------------------------------------------------------

def kmeans(x, k, seed=3, iters=50, starts=5):
    """k-means++ with a few starts; the run with the smallest spread."""
    best = None
    for s in range(starts):
        rng = np.random.default_rng(seed + s)
        centers = [x[rng.integers(len(x))]]
        for _ in range(1, k):
            d = np.min([((x - c_) ** 2).sum(axis=1) for c_ in centers], axis=0)
            centers.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0 else x[rng.integers(len(x))])
        centers = np.array(centers)
        lab = np.zeros(len(x), dtype=int)
        for _ in range(iters):
            lab = ((x[:, None, :] - centers[None]) ** 2).sum(axis=2).argmin(axis=1)
            new = np.array([x[lab == j].mean(axis=0) if (lab == j).any() else centers[j] for j in range(k)])
            if np.allclose(new, centers):
                break
            centers = new
        inertia = float(((x - centers[lab]) ** 2).sum())
        if best is None or inertia < best[2]:
            best = (lab, centers, inertia)
    return best


def silhouette(x, lab):
    d = np.sqrt(((x[:, None, :] - x[None]) ** 2).sum(axis=2))
    s = []
    for i in range(len(x)):
        same = lab == lab[i]
        if same.sum() < 2:
            s.append(0.0)
            continue
        a = d[i, same].sum() / (same.sum() - 1)
        b = min(d[i, lab == j].mean() for j in set(lab.tolist()) if j != lab[i])
        s.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(s))


def reduce(vectors, dims=10):
    """Each clip's mean embedding, unit length, on its main directions (PCA): the grouping follows the sound, not the
    loudness or the few dimensions with the largest spread."""
    x = np.array(vectors, dtype='float64')
    x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-9
    x -= x.mean(axis=0)
    u, s, _ = np.linalg.svd(x, full_matrices=False)
    return u[:, :min(dims, len(x) - 1)] * s[:min(dims, len(x) - 1)]


def species_files(species, c=None):
    c = c or conf()
    files = [f for files in folder_files(c)[0].values() for f in files if f['species'] == species]
    return files + station_clips(c, species)


def groups(species, k=None):
    c = conf()
    files = species_files(species, c)
    _, index = v3_labels()
    vec, keep = [], []
    for f in files:
        try:
            vec.append(file_vector(embed(f['path']), index.get(species)))
            keep.append(f)
        except Exception:  # noqa: BLE001  an unreadable file is left out of the grouping
            continue
    result = {'species': species, 'files': [clip_info(f, c) for f in files], 'groups': [], 'k': 0}
    # the type a Custom model gives each untyped clip (its windows that hold the sound): a suggestion, never applied by itself
    suggest = suggester(species, c)
    if suggest is not None:
        by_id = {r['id']: r for r in result['files']}
        for f in keep:
            if f['type'] == cu.UNTYPED:
                with contextlib.suppress(Exception):
                    hit = suggest(pick_windows(embed(f['path']), index.get(species)))
                    if hit:
                        by_id[f['id']].update(suggest=hit[0], suggest_score=round(hit[1], 3))
    if len(keep) < 3:
        return result
    x = reduce(vec)
    top = min(8, len(keep) - 1)
    if k:
        k = max(2, min(int(k), top))
        lab, centers, _ = kmeans(x, k)
    else:
        # the number of groups with the best silhouette (how much closer each clip is to its group than to the next one)
        # among the groupings whose every group holds at least a tenth of the clips (3 at least): tiny groups are outliers
        runs = {kk: kmeans(x, kk) for kk in range(2, top + 1)}
        least = max(3, len(keep) // 10)
        fair = [kk for kk in runs if np.bincount(runs[kk][0], minlength=kk).min() >= least] or [2]
        k = max(fair, key=lambda kk: silhouette(x, runs[kk][0]))
        lab, centers, _ = runs[k]
    for j in range(k):
        members = [i for i in range(len(keep)) if lab[i] == j]
        members.sort(key=lambda i: float(((x[i] - centers[j]) ** 2).sum()))
        result['groups'].append({'clips': [keep[i]['id'] for i in members], 'examples': [keep[i]['id'] for i in members[:4]]})
    result['k'] = k
    return result


def clip_info(f, c=None):
    return {'id': f['id'], 'type': f['type'], 'source': f['source'], 'day': f['day'], 'name': os.path.basename(f['path'])}


def load_head(name):
    """(weights, bias, classes) of a Custom model's classifier on the raw V3 embeddings: head.npz, or read from the ONNX of
    a model trained before it was kept apart; None when the model cannot be read."""
    d = cu.model_dir(name)
    try:
        classes = [r['cls'] for r in cu.read_classes(name)['classes']]
        if os.path.isfile(os.path.join(d, 'head.npz')):
            h = np.load(os.path.join(d, 'head.npz'))
            return h['w'], h['b'], classes
        import onnx
        from onnx import numpy_helper
        init = {i.name: i for i in onnx.load(os.path.join(d, f'{name}.onnx')).graph.initializer if i.name in ('custom_w', 'custom_b')}
        return numpy_helper.to_array(init['custom_w']), numpy_helper.to_array(init['custom_b']), classes
    except (OSError, ValueError, KeyError, ImportError):
        return None


def suggester(species, c=None):
    """A function of a clip's embeddings giving (type, score) for an untyped clip of the species, from the Custom model in
    use or else the newest one that has typed classes of it; None when no model has."""
    c = c or conf()
    names = [str(c.get('MODEL') or ''), *sorted(cu.list_models(), key=lambda n: os.path.getmtime(cu.model_dir(n)), reverse=True)]
    for name in dict.fromkeys(n for n in names if cu.is_custom(n)):
        head = load_head(name)
        if head is None:
            continue
        w, b, classes = head
        mine = [i for i, cls in enumerate(classes) if cu.class_of(cls)[0] == 'bird' and cu.class_of(cls)[1] == species
                and cu.class_of(cls)[2] != cu.UNTYPED]
        if not mine:
            continue

        def suggest(windows, w=w, b=b, classes=classes, mine=mine):
            # among the species' typed classes only: an untyped clip the model learnt as untyped still gets the type it is
            # closest to (softmax of those classes' scores, averaged over the windows that hold the sound)
            z = (windows.astype('float32') @ w + b)[:, mine]
            p = np.exp(z - z.max(axis=1, keepdims=True))
            p = (p / p.sum(axis=1, keepdims=True)).mean(axis=0)
            best = int(p.argmax())
            return cu.class_of(classes[mine[best]])[2], float(p[best])
        return suggest
    return None


# ---- triage: assign and remove -------------------------------------------------------------------------------------

def resolve(clip_id, c=None):
    c = c or conf()
    kind, _, rel = str(clip_id).partition(':')
    if '..' in rel.split('/') or rel.startswith('/'):
        raise ValueError('str_that_clip_is_not_a_training_clip')
    if kind == 's':
        path = os.path.join(extracted(c), rel)
    elif kind == 'f':
        # only a training sound (BirdSongs/<class>/...): never excluded.txt, Removed/ or the cache
        if not rel.startswith('BirdSongs/'):
            raise ValueError('str_that_clip_is_not_a_training_clip')
        path = os.path.join(cu.root(c), rel)
    else:
        raise ValueError('str_that_clip_is_not_a_training_clip')
    if not os.path.isfile(path):
        raise ValueError('str_that_clip_is_no_longer_there')
    return kind, rel, path


def station_row(name):
    con = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    row = con.execute('SELECT d.*, r.Verdict, r.Reviewed_At FROM detections d LEFT JOIN detection_reviews r ON r.File_Name = d.File_Name '
                      'WHERE d.File_Name = ?', (name,)).fetchone()
    con.close()
    return dict(row) if row else {}


def make_sidecar(path, species, stype, c, row=None, source='station'):
    row = row or {}
    with open(path, 'rb') as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    day = row.get('Date') or file_day(path)
    week = row.get('Week')
    if week is None:
        with contextlib.suppress(ValueError):
            week = datetime.date.fromisoformat(day).isocalendar()[1]
    side = {'class': cu.folder_name(species, stype), 'scientific_name': species, 'sound_type': '' if stype == cu.UNTYPED else stype,
            'review': row.get('Verdict') or '', 'reviewed_at': row.get('Reviewed_At') or '', 'station': station_name(c),
            'latitude': row.get('Lat', c.get('LATITUDE')), 'longitude': row.get('Lon', c.get('LONGITUDE')), 'date': day,
            'time': row.get('Time') or '', 'week': week, 'confidence': row.get('Confidence'), 'model': row.get('Model') or '',
            'biome': row.get('Biome') or '', 'ecoregion': row.get('Ecoregion') or '', 'biome_br': row.get('Biome_BR') or '',
            'land_cover': row.get('Land_Cover') or '', 'source': source, 'file': row.get('File_Name') or '',
            'sha256': digest, 'taxonomy': 'avilist-2026', 'updated': datetime.datetime.now().isoformat(timespec='seconds')}
    with open(path + '.json', 'w', encoding='utf-8') as f:
        json.dump(side, f, ensure_ascii=False, indent=1)


def set_sound_type(file_name, stype):
    con = sqlite3.connect(DB_PATH, timeout=60)
    value = None if stype == cu.UNTYPED else stype
    for tb in ('detections', 'deleted_detections'):
        con.execute(f'UPDATE {tb} SET Sound_Type = ?, Type_Conf = NULL WHERE File_Name = ?', (value, file_name))
    con.commit()
    con.close()


def clean_type(stype):
    stype = re.sub(r'\s+', '-', str(stype or '').strip().lower())
    stype = re.sub(r'[^\w-]', '', stype)[:40]
    if not stype:
        raise ValueError('str_select_clips_and_write_the_type')
    return stype


def assign(data):
    c = conf()
    if not data.get('clips'):
        raise ValueError('str_select_clips_and_write_the_type')  # nothing picked: no folder is made
    parsed = cu.parse_folder(str(data.get('species') or ''))
    stype = clean_type(data.get('type'))
    # a species name only (genus and epithet, no type part): the folder is built from the parsed name and must stay in
    # the training folder
    if not parsed or parsed['kind'] != 'bird' or parsed['type'] != cu.UNTYPED:
        raise ValueError('str_not_a_species')
    species = parsed['species']
    base = os.path.realpath(songs_dir(c))
    target = os.path.join(base, cu.folder_name(species, stype))
    if not os.path.realpath(target).startswith(base + os.sep):
        raise ValueError('str_not_a_species')
    os.makedirs(target, exist_ok=True)
    done = 0
    for clip in data.get('clips') or []:
        kind, _rel, path = resolve(clip, c)
        name = os.path.basename(path)
        dest = os.path.join(target, name)
        if kind == 's':
            shutil.copy2(path, dest)
            row = station_row(name)
            make_sidecar(dest, species, stype, c, row)
            set_sound_type(name, stype)
        else:
            if os.path.dirname(path) == target:
                continue
            shutil.move(path, dest)
            side = sidecar(path)
            if side is not None:
                shutil.move(path + '.json', dest + '.json')
                side.update({'class': cu.folder_name(species, stype), 'scientific_name': species,
                             'sound_type': '' if stype == cu.UNTYPED else stype,
                             'updated': datetime.datetime.now().isoformat(timespec='seconds')})
                with open(dest + '.json', 'w', encoding='utf-8') as f:
                    json.dump(side, f, ensure_ascii=False, indent=1)
                if side.get('file'):
                    set_sound_type(side['file'], stype)
            else:
                make_sidecar(dest, species, stype, c, source='folder')
            with contextlib.suppress(OSError):
                os.rmdir(os.path.dirname(path))  # an emptied type folder goes
        done += 1
    return {'assigned': done, 'class': cu.folder_name(species, stype)}


def remove(data):
    c = conf()
    done = 0
    for clip in data.get('clips') or []:
        kind, rel, path = resolve(clip, c)
        if kind == 's':
            with open(os.path.join(cu.root(c), 'excluded.txt'), 'a', encoding='utf-8') as f:
                f.write(rel + '\n')
        else:
            dest = os.path.join(cu.root(c), 'Removed', os.path.relpath(path, songs_dir(c)))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(path, dest)
            if os.path.exists(path + '.json'):
                shutil.move(path + '.json', dest + '.json')
        done += 1
    return {'removed': done}


# ---- models --------------------------------------------------------------------------------------------------------

def model_info(path):
    name = os.path.basename(path)
    info = {'dir': name, 'date': '', 'accuracy': None, 'classes': 0}
    with contextlib.suppress(OSError, ValueError):
        with open(os.path.join(path, 'report.json'), encoding='utf-8') as f:
            r = json.load(f)
        info.update(date=r.get('date', ''), accuracy=r.get('accuracy'), scope=r.get('scope', 'local'),
                    report={'per_class': r.get('per_class', []), 'confusions': r.get('confusions', [])})
    with contextlib.suppress(OSError, ValueError), open(os.path.join(path, 'classes.json'), encoding='utf-8') as f:
        info['classes'] = sum(1 for r in json.load(f)['classes'] if r['cls'] != cu.OTHER)
    return info


def models():
    in_use = conf().get('MODEL')
    shadow = conf().get('SHADOW_MODEL_NAME')
    out_ = []
    for name in cu.list_models():
        m = model_info(cu.model_dir(name))
        m.update(name=name, in_use=name in (in_use, shadow),
                 versions=[{**model_info(f'{cu.model_dir(name)}.{i}'), 'version': i} for i in range(1, VERSIONS + 1)
                           if os.path.isdir(f'{cu.model_dir(name)}.{i}')])
        out_.append(m)
    return out_


def delete(name):
    if name in (conf().get('MODEL'), conf().get('SHADOW_MODEL_NAME')):
        raise ValueError('str_the_model_in_use_cannot_be_deleted')
    if not cu.is_custom(name) or not cu.NAME_RE.match(name):
        raise ValueError('str_not_a_custom_model')
    for d in [cu.model_dir(name)] + [f'{cu.model_dir(name)}.{i}' for i in range(1, VERSIONS + 1)]:
        shutil.rmtree(d, ignore_errors=True)
    with contextlib.suppress(OSError):
        os.remove(os.path.join(MODEL_PATH, f'{name}_Labels.txt'))
    return {'deleted': name}


def restore(name, version):
    """An older version becomes the current one; the current one takes its place."""
    if not cu.is_custom(name) or not cu.NAME_RE.match(name):
        raise ValueError('str_not_a_custom_model')
    cur, old = cu.model_dir(name), f'{cu.model_dir(name)}.{int(version)}'
    if not os.path.isdir(old):
        raise ValueError('str_no_such_version')
    os.rename(cur, cur + '.swap')
    os.rename(old, cur)
    os.rename(cur + '.swap', old)
    # the ONNX keeps its name inside the folder
    write_labels(name)
    reload_if_in_use(name)
    return {'restored': name, 'version': int(version)}


# ---- main ----------------------------------------------------------------------------------------------------------

def main(argv):
    cmd = argv[1] if len(argv) > 1 else 'scan'
    try:
        if cmd == 'scan':
            out(scan())
        elif cmd == 'status':
            out({**read_state(), 'running': running()})
        elif cmd == 'cancel':
            open(CANCEL, 'w').close()
            out({'cancel': True})
        elif cmd == 'train':
            if running():
                raise RuntimeError('str_a_training_is_already_running')
            train(argv[2])
        elif cmd == 'groups':
            out(groups(argv[2], argv[3] if len(argv) > 3 else None))
        elif cmd == 'assign':
            out(assign(json.load(sys.stdin)))
        elif cmd == 'remove':
            out(remove(json.load(sys.stdin)))
        elif cmd == 'models':
            out(models())
        elif cmd == 'delete':
            out(delete(argv[2]))
        elif cmd == 'restore':
            out(restore(argv[2], argv[3]))
        else:
            raise SystemExit(__doc__)
    except (ValueError, RuntimeError) as e:
        # a text key (str_...) the page shows through t() (scripts/create_model_api.php); anything else as it came
        out({'error': str(e)})
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
