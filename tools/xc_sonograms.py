#!/usr/bin/env python3
################################################################################
# tools/xc_sonograms.py - THE XENO-CANTO SONOGRAM OF EVERY SPECIES, FOR BIRDSUITE-ASSETS
#
# PURPOSE:
#   Builds the folder of sonograms the species page shows (owner 2026-12-17, US-29, Gitea #185): for each species of
#   the model's labels, the best recording on xeno-canto (quality A first, the preferred country first among equals)
#   and its sonogram as <Genus_species>.webp, plus index.json (sci -> XC number, recordist, licence, country, quality)
#   and CREDIT.txt. The folder goes into birdsuite-assets (xc/) and stations install it with scripts/xc_install.sh, so
#   a station never asks xeno-canto (its search page is behind a visitor check since 2026-12, its API needs a key).
#   Asks the xeno-canto API v3 with the maintainer's key (XENO_CANTO_TOKEN in the environment, never printed, never
#   on the command line); one request at a time with a pause between them. Resumable: what is done is kept in
#   progress.json, a species without a recording is asked again after --retry-days. --probe prints the field names
#   of one answer (to check the API's format), never the key.
#
# DEPENDENCIES:
#   - python3; Pillow for webp (without it the PNG is kept as it came)
#
# USAGE:
#   XENO_CANTO_TOKEN=... python3 tools/xc_sonograms.py --labels <V3 Labels.txt> --out <folder>
#       [--prefer-country Brazil] [--prefer-list <file of scientific names>] [--limit N] [--delay 1.0]
#       [--retry-days 90] [--probe]
#   Run on netsrv by maint/do-maint-xc-sonograms.sh (Mesh), which reads the key from the token file
################################################################################
import argparse
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = 'https://xeno-canto.org/api/3/recordings'
USER_AGENT = 'BirdSuite sonogram assets builder'
QUALITY = {'A': 0, 'B': 1, 'C': 2, 'D': 3, 'E': 4}


################################################################################
# helpers
################################################################################
def say(msg):
    print(msg, flush=True)


def get(url, timeout=30):
    """Body of a GET; (status, bytes). The address may hold the key: it is never printed."""
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() if hasattr(exc, 'read') else b''
    except (urllib.error.URLError, OSError, ValueError):
        return 0, b''


def ask(query, key, page=1):
    """One search of the API v3; the answer's JSON or None. A refused key stops the run."""
    url = API + '?' + urllib.parse.urlencode({'query': query, 'page': page, 'per_page': 100, 'key': key})
    status, body = get(url)
    if status in (400, 401, 403):
        try:
            msg = json.loads(body.decode('utf-8', 'replace')).get('message', '')
        except ValueError:
            msg = ''
        if 'key' in msg.lower() or status in (401, 403):
            sys.exit('xeno-canto refuses the key (HTTP %d): copy it again from https://xeno-canto.org/account' % status)
        return None
    if status != 200:
        return None
    try:
        return json.loads(body.decode('utf-8', 'replace'))
    except ValueError:
        return None


def sono_url(rec):
    """The medium sonogram (486x241, the page's size; 'large' is the whole recording, up to 30,000 px wide), else the
    small one (the API gives addresses that may start with //)."""
    sono = rec.get('sono') or {}
    for size in ('med', 'small'):
        u = sono.get(size) or ''
        if u:
            return 'https:' + u if u.startswith('//') else u
    return ''


def best(recs, country):
    """Quality first (A best, no rating last), then the preferred country, then the order of the answer."""
    ok = [r for r in recs if sono_url(r)]
    if not ok:
        return None
    return min(enumerate(ok), key=lambda ir: (QUALITY.get(str(ir[1].get('q', '')).upper(), 9),
                                              0 if country and str(ir[1].get('cnt', '')).lower() == country.lower() else 1,
                                              ir[0]))[1]


def labels(path):
    """(scientific, English) of each line 'Genus species_English name' of the model's labels."""
    out = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or '_' not in line:
            continue
        sci, en = line.split('_', 1)
        if len(sci.split()) == 2:
            out.append((sci, en))
    return out


def save_image(png, path):
    """The sonogram as webp (Pillow), else the PNG as it came; the file is written whole (temporary name, rename)."""
    tmp = path + '.tmp'
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(png))
        img.save(tmp, 'WEBP', quality=70, method=6)
    except Exception:
        path = path[:-5] + '.png'
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(png)
    os.replace(tmp, path)
    return os.path.basename(path)


def write_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write('\n')
    os.replace(tmp, path)


################################################################################
# main
################################################################################
def main():
    ap = argparse.ArgumentParser(description='The xeno-canto sonogram of every species of the model, for birdsuite-assets')
    ap.add_argument('--labels', required=True, help="the model's labels (Genus species_English name per line)")
    ap.add_argument('--out', required=True, help='the folder built (resumable)')
    ap.add_argument('--prefer-country', default='Brazil', help='among equal quality, a recording of this country first')
    ap.add_argument('--prefer-list', default='', help='file of scientific names asked first (one per line)')
    ap.add_argument('--limit', type=int, default=0, help='stop after N species asked in this run (0 = all)')
    ap.add_argument('--delay', type=float, default=1.0, help='seconds between two requests to xeno-canto')
    ap.add_argument('--retry-days', type=int, default=90, help='a species without a recording is asked again after this')
    ap.add_argument('--probe', action='store_true', help='print the field names of one answer and stop')
    a = ap.parse_args()

    key = os.environ.get('XENO_CANTO_TOKEN', '')
    if not key:
        sys.exit('XENO_CANTO_TOKEN is not set (the xeno-canto API v3 key, https://xeno-canto.org/account)')

    if a.probe:
        ans = ask('sp:"Turdus rufiventris"', key)
        if not ans:
            sys.exit('no usable answer from xeno-canto')
        recs = ans.get('recordings') or []
        say('top-level fields: ' + ', '.join(sorted(ans)))
        say('recordings: %d' % len(recs))
        if recs:
            say('recording fields: ' + ', '.join(sorted(recs[0])))
            say('sono: ' + json.dumps(recs[0].get('sono')))
        return 0

    os.makedirs(a.out, exist_ok=True)
    idx_path = os.path.join(a.out, 'index.json')
    prog_path = os.path.join(a.out, 'progress.json')
    index = json.load(open(idx_path, encoding='utf-8')) if os.path.exists(idx_path) else {}
    prog = json.load(open(prog_path, encoding='utf-8')) if os.path.exists(prog_path) else {}
    today = dt.date.today()

    species = labels(a.labels)
    if a.prefer_list and os.path.exists(a.prefer_list):
        # lines are 'Genus species' or 'Genus species_Common name' (the station's lists)
        first = {s.split('_', 1)[0].strip() for s in open(a.prefer_list, encoding='utf-8') if s.strip()}
        species.sort(key=lambda se: 0 if se[0] in first else 1)

    asked = found = 0
    for sci, en in species:
        name = sci.replace(' ', '_')
        if sci in index and any(os.path.exists(os.path.join(a.out, name + ext)) for ext in ('.webp', '.png')):
            continue
        p = prog.get(sci) or {}
        if p.get('none') and (today - dt.date.fromisoformat(p['none'])).days < a.retry_days:
            continue
        if a.limit and asked >= a.limit:
            break
        asked += 1
        # by the scientific name; xeno-canto may file the species under another one (a split, a new genus): then by
        # its English name
        rec = None
        for query in ('sp:"%s"' % sci, 'en:"%s"' % en.replace('"', '')):
            ans = ask(query, key)
            time.sleep(a.delay)
            if ans is None:
                rec = False   # no answer: try again in the next run, never "none"
                break
            rec = best(ans.get('recordings') or [], a.prefer_country)
            if rec:
                break
        if rec is False:
            continue
        if not rec:
            prog[sci] = {'none': today.isoformat()}
            write_json(prog_path, prog)
            continue
        status, png = get(sono_url(rec))
        time.sleep(a.delay)
        if status != 200 or not png.startswith(b'\x89PNG'):
            continue
        fname = save_image(png, os.path.join(a.out, name + '.webp'))
        index[sci] = {'nr': str(rec.get('id', '')), 'by': rec.get('rec', ''), 'lic': rec.get('lic', ''),
                      'cnt': rec.get('cnt', ''), 'q': rec.get('q', ''), 'file': fname}
        prog.pop(sci, None)
        found += 1
        if found % 25 == 0:
            write_json(idx_path, index)
            write_json(prog_path, prog)
            say('%d asked, %d found in this run, %d in the folder' % (asked, found, len(index)))
    write_json(idx_path, index)
    write_json(prog_path, prog)
    with open(os.path.join(a.out, 'CREDIT.txt'), 'w', encoding='utf-8') as f:
        f.write('Sonograms of recordings on xeno-canto (https://xeno-canto.org).\n'
                'Each recording keeps its recordist and its licence: index.json gives, per species, the XC number '
                '(https://xeno-canto.org/<nr>), the recordist (by) and the licence (lic).\n')
    say('done: %d asked, %d found in this run; %d species in the folder, %d without a recording on xeno-canto'
        % (asked, found, len(index), sum(1 for v in prog.values() if v.get('none'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
