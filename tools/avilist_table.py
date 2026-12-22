#!/usr/bin/env python3
################################################################################
# tools/avilist_table.py - THE CONVERSION TABLE TO AVILIST (US-168)
#
# PURPOSE:
#   Builds model/taxonomy/clements_to_avilist.json: every scientific name an older station, a BirdNET-Pi
#   database, the BirdNET V2.4 / 6K labels, the BirdNET+ V3.0 preview labels or a curated labels file may hold,
#   with its AviList v2026 name (the BirdNET+ Taxonomy v0.5-Nov2026, the taxonomy of BirdNET+ V3.0). A name is
#   matched, in this order, and only when the match is the only one:
#     1. a scientific_name_aliases entry of the taxonomy (several targets = a split);
#     2. its eBird code (Clements 2024) to the taxonomy's ebird_code;
#     3. one of its common names (English, Portuguese, aliases) to one AviList bird;
#     4. a genus move: the same epithet in a single AviList bird.
#   A name the taxonomy already holds is not in the table; a name with no single match goes to "undecided"
#   (decided by the owner in "owner", which this tool keeps from the existing table).
#   Kinds: rename, lump (two or more Clements species become one), split (parts listed).
#
# DEPENDENCIES:
#   - Python 3 standard library
#
# USAGE:
#   python3 tools/avilist_table.py --taxonomy <BirdNET+_Taxonomy_*.csv> --ebird <eBird_taxonomy_codes_2024E.json>
#       [--labels <file>...] [--out model/taxonomy/clements_to_avilist.json]
#   --labels: any "Sci_Common" labels .txt, a V3 labels .csv or a labels_<lang>.json whose names must be covered
################################################################################

import argparse
import collections
import csv
import json
import os
import re

csv.field_size_limit(10**8)
BINOMIAL = re.compile(r'^[A-Z][a-z]+ [a-z-]+( [a-z-]+)?$')


def label_names(path):
    """{scientific name: set of common names} of a labels file of any of the known formats."""
    out = collections.defaultdict(set)
    if path.endswith('.json'):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        for k, v in data.items():
            out[k.split('_')[0]].add(v)
    elif path.endswith('.csv'):
        with open(path, encoding='utf-8-sig') as f:
            sep = ';' if ';' in f.readline() else ','
            f.seek(0)
            for r in csv.DictReader(f, delimiter=sep):
                sci = r.get('sci_name') or r.get('scientific_name') or ''
                if sci:
                    out[sci].add(r.get('com_name') or r.get('common_name') or '')
    else:
        with open(path, encoding='utf-8') as f:
            for line in f:
                sci, _, com = line.strip().partition('_')
                if sci:
                    out[sci].add(com)
    return out


def main():  # noqa: C901  one pass over the sources, in the order of the header
    ap = argparse.ArgumentParser()
    ap.add_argument('--taxonomy', required=True)
    ap.add_argument('--ebird', required=True)
    ap.add_argument('--labels', nargs='*', default=[])
    ap.add_argument('--out', default=os.path.join(os.path.dirname(__file__), '..', 'model', 'taxonomy', 'clements_to_avilist.json'))
    a = ap.parse_args()

    cur, bycode, byname, alias = {}, collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    with open(a.taxonomy, encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if r['record_type'] != 'species':
            continue
        cur[r['scientific_name']] = r
        if r['taxon_group'] == 'Aves':
            for e in [r['common_name'], r.get('common_name_en', ''), r.get('common_name_pt', ''), *r.get('common_name_aliases', '').split('|')]:
                if e.strip():
                    byname[e.strip().casefold()].add(r['scientific_name'])
        if r['ebird_code']:
            bycode[r['ebird_code']].add(r['scientific_name'])
        for x in filter(None, r['scientific_name_aliases'].split('|')):
            alias[x.strip()].add(r['scientific_name'])
    clem, names = {}, collections.defaultdict(set)
    with open(a.ebird, encoding='utf-8') as f:
        ebird = json.load(f)
    for k, v in ebird.items():
        if '_' in k:
            sci, com = k.split('_', 1)
            clem[sci] = v
            names[sci].add(com)
    for path in a.labels:
        for sci, coms in label_names(path).items():
            names[sci] |= coms
    # a lump: two or more Clements 2024 species become one AviList species (plain synonyms do not count)
    into = collections.defaultdict(set)
    for x, ts in alias.items():
        if x in clem and len(ts) == 1:
            into[next(iter(ts))].add(x)
    by_epithet = collections.defaultdict(set)
    for n, r in cur.items():
        p = n.split()
        if r['taxon_group'] == 'Aves' and len(p) == 2:
            by_epithet[p[1]].add(n)

    def one(targets):
        t = sorted(targets)
        if len(t) == 1:
            return {'to': t[0], 'kind': 'lump' if len(into[t[0]]) > 1 else 'rename'}
        if len(t) > 1:
            return {'to': t[0], 'kind': 'split', 'parts': t}
        return None

    old = {}
    if os.path.exists(a.out):
        with open(a.out, encoding='utf-8') as f:
            old = json.load(f).get('owner', {})
    table, undecided = {}, {}
    for n in sorted(set(alias) | set(clem) | set(names)):
        if n in cur or not BINOMIAL.match(n) or n.startswith(('Human ', 'Power tools')):
            continue
        e = one(alias.get(n, ())) or one(bycode.get(clem.get(n, ''), ()))
        if e is None:
            t = set().union(*[byname.get(c.casefold(), set()) for c in names.get(n, ()) if c] or [set()])
            e = one(t) if len(t) == 1 else None
        if e is None and len(n.split()) == 2 and len(by_epithet.get(n.split()[1], ())) == 1:
            e = one(by_epithet[n.split()[1]])
        if e is None:
            undecided[n] = sorted(names.get(n, ()))
        else:
            table[n] = e
    for n, to in old.items():
        if to in cur:
            table[n] = {'to': to, 'kind': 'rename'}
            undecided.pop(n, None)
    data = {
        'taxonomy': 'avilist-2026',
        'source': os.path.basename(a.taxonomy) + ' (BirdNET+ Taxonomy, CC BY-SA 4.0, AviList v2026); eBird/Clements 2024 codes',
        'names': table,
        'owner': old,
        'undecided': undecided,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write('\n')
    os.replace(a.out + '.tmp', a.out)
    kinds = collections.Counter(e['kind'] for e in table.values())
    print(f'{len(table)} names to AviList ({dict(kinds)}), {len(undecided)} undecided -> {a.out}')


if __name__ == '__main__':
    main()
