#!/usr/bin/env python3
################################################################################
# scripts/taxonomy_migrate.py - THE STATION'S NAMES TO AVILIST (US-168)
#
# PURPOSE:
#   Converts every scientific name the station keeps to AviList v2026, the taxonomy of BirdNET+ V3.0, with the one
#   conversion table model/taxonomy/clements_to_avilist.json (made by tools/avilist_table.py): the databases
#   (detections, deleted_detections, detection_reviews with Orig_Sci, the shadow database), the species folders of
#   the clips (By_Date/<date>/<Old_name>/ -> <New_name>/, merged when both exist; the clip files keep their names)
#   and the species lists (include, exclude, whitelist, night-only, species confidence, species minimum
#   probability, notification tiers, confirmed species and every saved list), sorted again by scientific name.
#   Lumps become the one AviList species. The owner's curated labels (the station layer in config/custom/) are
#   never changed: their keys that have an AviList name are only listed in the report.
#   Only names in the table are touched, so a second run changes nothing; it runs on every update (createdb.sh),
#   after a restore and an import (they run createdb.sh) and after the migration from BirdNET-Pi. The first run
#   that changes the database keeps a copy (config/data/birds.db.pre-avilist) and writes TAXONOMY=avilist-2026.
#
# DEPENDENCIES:
#   - scripts/utils/core.py
#
# USAGE:
#   python3 scripts/taxonomy_migrate.py [--dry-run] [--db <file>] [--root <BirdSongs dir>]
#   Referenced by scripts/createdb.sh
################################################################################

import argparse
import collections
import contextlib
import glob
import json
import os
import re
import shutil
import sqlite3
import sys

from utils import core
from utils.helpers import get_settings

TAXONOMY = 'avilist-2026'
TABLE = os.path.join(core.BS_MODEL, 'taxonomy', 'clements_to_avilist.json')
# the species folders of the clips, as utils/helpers.species_folder() names them
FOLDER = str.maketrans({"'": None, ' ': '_'})


def folder(sci):
    return sci.translate(FOLDER)


def keep_owner(path, tmp):
    """The new file with the mode and owner of the one it replaces (createdb.sh may run as root)."""
    with contextlib.suppress(OSError):
        st = os.stat(path)
        os.chmod(tmp, st.st_mode & 0o777)
        if os.geteuid() == 0:
            os.chown(tmp, st.st_uid, st.st_gid)


def load_table(path=TABLE):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    return {k: v['to'] for k, v in data['names'].items()}, data


def migrate_db(path, table, dry, report, label):
    """Every Sci_Name (and Orig_Sci) of the database in AviList, in one transaction. Rows changed per old name."""
    if not os.path.isfile(path):
        return 0
    con = sqlite3.connect(path, timeout=60)
    try:
        cols = {}
        for tb in ('detections', 'deleted_detections', 'detection_reviews'):
            names = [r[1] for r in con.execute(f'PRAGMA table_info({tb})')]
            cols[tb] = [c for c in ('Sci_Name', 'Orig_Sci') if c in names]
        old_names = list(table)
        found = collections.Counter()
        for tb, cs in cols.items():
            for c in cs:
                for i in range(0, len(old_names), 500):
                    part = old_names[i:i + 500]
                    q = f'SELECT {c}, COUNT(*) FROM {tb} WHERE {c} IN ({",".join("?" * len(part))}) GROUP BY {c}'
                    for name, n in con.execute(q, part):
                        found[(tb, c, name)] += n
        total = sum(found.values())
        for (tb, c, name), n in sorted(found.items()):
            report.append(f'{label}: {tb}.{c} {name} -> {table[name]}: {n} rows')
        if total and not dry:
            with con:
                for (tb, c, name) in found:
                    con.execute(f'UPDATE {tb} SET {c} = ? WHERE {c} = ?', (table[name], name))
        return total
    finally:
        con.close()


def migrate_folders(root, table, dry, report):
    """By_Date/<date>/<Old_name>/ -> <New_name>/ (merged when both exist). Folders moved."""
    by_folder = {folder(k): folder(v) for k, v in table.items()}
    moved = 0
    for day in sorted(glob.glob(os.path.join(root, 'By_Date', '*'))):
        if not os.path.isdir(day):
            continue
        for name in os.listdir(day):
            new = by_folder.get(name)
            src = os.path.join(day, name)
            if not new or not os.path.isdir(src) or os.path.islink(src):
                continue
            dst = os.path.join(day, new)
            moved += 1
            report.append(f'clips: {os.path.basename(day)}/{name} -> {new}')
            if dry:
                continue
            if not os.path.exists(dst):
                os.rename(src, dst)
                continue
            for f in os.listdir(src):
                if not os.path.exists(os.path.join(dst, f)):
                    os.rename(os.path.join(src, f), os.path.join(dst, f))
            with contextlib.suppress(OSError):
                os.rmdir(src)
    return moved


def list_files():
    """The station's species lists: every .txt of config/species_lists and its saved lists, links and backups apart."""
    out = []
    for p in glob.glob(os.path.join(core.BS_LISTS, '**', '*.txt'), recursive=True):
        if '/.deleted/' in p or os.path.islink(p) or not os.path.isfile(p):
            continue
        out.append(p)
    return sorted(out)


NAME = re.compile(r'^([^=,#_]+?)(\s*[=,_].*)?$')


def migrate_list(path, table, dry, report):
    """The names of one list replaced and the lines sorted again; the first value of a lump's parts is kept."""
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = f.read().splitlines()
    out, seen, changed = [], set(), 0
    for line in lines:
        m = NAME.match(line.strip())
        if not m or not line.strip():
            out.append(line)
            continue
        name, rest = m.group(1).strip(), m.group(2) or ''
        new = table.get(name, name)
        if new != name:
            changed += 1
            report.append(f'list {os.path.relpath(path, core.BS_LISTS)}: {name} -> {new}')
        if new in seen:
            continue
        seen.add(new)
        out.append(new + rest)
    if not changed:
        return 0
    comments = [x for x in out if not x.strip() or x.lstrip().startswith('#')]
    names = sorted((x for x in out if x.strip() and not x.lstrip().startswith('#')), key=lambda x: x.casefold())
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write('\n'.join(comments + names) + '\n')
        keep_owner(path, tmp)
        os.replace(tmp, path)
    return changed


def curated_keys(table, report):
    """The keys of the owner's curated labels that have an AviList name: listed, never changed (US-168)."""
    n = 0
    for p in sorted(glob.glob(os.path.join(core.BS_CUSTOM, '*', 'model', 'l18n', 'labels_*.json'))):
        try:
            with open(p, encoding='utf-8') as f:
                keys = json.load(f).keys()
        except (OSError, ValueError):
            continue
        for k in sorted(keys):
            if k in table:
                n += 1
                report.append(f'curated {os.path.relpath(p, core.BS_CUSTOM)} (not changed, the owner decides): {k} -> {table[k]}')
    return n


def set_taxonomy(dry):
    conf = core.BS_CONF
    if dry or not os.path.isfile(conf):
        return
    with open(conf, encoding='utf-8') as f:
        text = f.read()
    if re.search(rf'^TAXONOMY={TAXONOMY}$', text, re.M):
        return
    text = re.sub(r'^TAXONOMY=.*\n?', '', text, flags=re.M).rstrip('\n') + f'\nTAXONOMY={TAXONOMY}\n'
    tmp = conf + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    keep_owner(conf, tmp)
    os.replace(tmp, conf)


def main():
    ap = argparse.ArgumentParser(description='The station names to AviList v2026 (US-168)')
    ap.add_argument('--dry-run', action='store_true', help='only report what would change')
    ap.add_argument('--db', default=core.BS_DB)
    ap.add_argument('--shadow-db', default=core.BS_SHADOW_DB)
    ap.add_argument('--root', default=None, help='the folder of By_Date (default: EXTRACTED of the settings)')
    a = ap.parse_args()
    if not os.path.isfile(TABLE):
        print(f'taxonomy_migrate: no conversion table {TABLE}', file=sys.stderr)
        return 1
    table, _ = load_table()
    report = []
    pre = a.db + '.pre-avilist'
    if not a.dry_run and os.path.isfile(a.db) and not os.path.exists(pre) and migrate_db(a.db, table, True, [], 'check'):
        # a copy before the first conversion, until the owner removes it (Data > Database)
        src = sqlite3.connect(a.db, timeout=60)
        dst = sqlite3.connect(pre)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        shutil.copymode(a.db, pre)
        keep_owner(a.db, pre)
    rows = migrate_db(a.db, table, a.dry_run, report, 'birds.db')
    rows += migrate_db(a.shadow_db, table, a.dry_run, report, 'birds_shadow.db')
    root = a.root
    if root is None:
        try:
            root = get_settings()['EXTRACTED']
        except Exception:  # noqa: BLE001  a station without settings has no clips to move
            root = os.path.join(core.BS_HOME, core.BS_DATA_DIR)
    folders = migrate_folders(root, table, a.dry_run, report)
    lines = sum(migrate_list(p, table, a.dry_run, report) for p in list_files())
    curated = curated_keys(table, report)
    set_taxonomy(a.dry_run)
    for line in report:
        print(line)
    own_db = os.path.realpath(a.db) == os.path.realpath(core.BS_DB)
    if rows + folders + lines > 0 and not a.dry_run and own_db:
        # the last report that converted something, for the owner (Status and the update log show its summary); the
        # curated label keys alone are listed on every run and would hide the real conversion record; a run on another
        # database (--db, a copy) never replaces the station's record
        with contextlib.suppress(OSError), open(os.path.join(core.BS_STATE, 'taxonomy_migrate.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(report) + '\n')
    verb = 'would change' if a.dry_run else 'changed'
    print(f'taxonomy_migrate: {TAXONOMY}: {verb} {rows} database rows, {folders} clip folders, {lines} list lines; '
          f'{curated} curated label keys listed for the owner')
    return 0


if __name__ == '__main__':
    sys.exit(main())
