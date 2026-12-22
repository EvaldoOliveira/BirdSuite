#!/usr/bin/env python3
################################################################################
# tools/drawings_aliases.py - THE NAMES OF THE STATION'S SPECIES, TO THEIR DRAWINGS
#
# PURPOSE:
#   Builds aliases.json of the drawings folder (US-22, owner 2026-11-18): the drawings are filed under the
#   scientific names of AviList v2026 (the huashu-bird-sticker collection), while the station's models and lists
#   use other names for some birds (another genus, another ending, a species the collection files as a
#   subspecies). Every bird name the station knows (the labels of both models, the regional lists, the
#   taxonomy file) that has no drawing under its own name is matched, in this order, and only when the match
#   is the only one:
#     1. a name the collection itself knew before (previous_ioc_ids), its own drawing when it has one;
#     2. the same English name;
#     3. the same genus and the same epithet but for its ending (caeruleus / coeruleus is not caught: see 2);
#     4. the same epithet but for its ending, in the same family (a genus that was split or merged).
#   Before the rules, the few names set by hand in MANUAL below (the rules cannot decide them and the answer is
#   plain); a name that has a drawing under its own name is never changed.
#   A name matched by nothing is listed, never guessed. Run on the development machine when the collection or
#   the models change; the result goes into birdsuite-assets (drawings/aliases.json).
#
# DEPENDENCIES:
#   - the collection's data/species.csv, the flat drawings folder, the program's model folder
#
# USAGE:
#   python3 tools/drawings_aliases.py <collection>/data/species.csv <drawings folder> <model folder> [--write]
#   Without --write it only reports.
################################################################################

import collections
import csv
import glob
import json
import os
import re
import sys


# names the rules leave open although the drawing is plain: checked one by one against the collection's data
MANUAL = {
    # the cattle egret of the Americas and Africa; the collection files it in Ardea (the eastern one is Ardea coromanda)
    'Bubulcus ibis': 'Ardea_ibis',
    # Serra do Mar Bristle Tyrant; the family has another difficilis (Empidonax), so rule 4 finds two
    'Phylloscartes difficilis': 'Pogonotriccus_difficilis',
}


def norm(text):
    return re.sub(r'[^a-z]', '', text.lower().replace('grey', 'gray'))


def stem(epithet):
    return re.sub(r'(orum|arum|ius|ia|ii|us|um|is|ae|er|ra|a|e|i)$', '', epithet)


def main():
    args = [a for a in sys.argv[1:] if a != '--write']
    if len(args) != 3:
        sys.exit(__doc__ or 'usage: drawings_aliases.py <species.csv> <drawings folder> <model folder> [--write]')
    species_csv, drawings, model = args
    files = {f[:-5] for f in os.listdir(drawings) if f.endswith('.webp')}
    with open(species_csv, encoding='utf-8') as fh:
        coll = [r for r in csv.DictReader(fh) if r['id'] in files]

    by_en, by_genus, by_family = {}, collections.defaultdict(list), collections.defaultdict(list)
    for r in coll:
        by_en.setdefault(norm(r['name_en']), []).append(r['id'])
        genus, epithet = r['id'].split('_', 1)
        by_genus[(genus, stem(epithet))].append(r['id'])
        by_family[(r['family'], stem(epithet))].append(r['id'])

    alias, how = {}, {}
    # 1. the collection's own former names
    for r in coll:
        for prev in re.split(r'[;|, ]+', r.get('previous_ioc_ids') or ''):
            if not prev or prev == r['id'] or prev in files or '_' not in prev:
                continue
            epithet = prev.split('_', 1)[1]
            own = sorted(f for f in files if f.startswith(r['id'] + '.') and f.endswith('.' + epithet))
            alias[prev.replace('_', ' ')] = own[0] if own else r['id']
            how[prev.replace('_', ' ')] = 'former name of the collection'

    # the names set by hand, over everything: they can correct a rule and a former name of the collection
    for sci, target in MANUAL.items():
        if target in files and sci.replace(' ', '_') not in files:
            alias[sci], how[sci] = target, 'set by hand (MANUAL)'

    # the station's names: which are birds, their English names and families
    kind, english, family = {}, {}, {}
    for path in glob.glob(os.path.join(model, '*_Labels.csv')):
        with open(path, encoding='utf-8') as fh:
            for r in csv.DictReader(fh, delimiter=';'):
                kind[r['sci_name']] = r['class'] == 'Aves'
                english.setdefault(r['sci_name'], r['com_name'])
    info = os.path.join(model, 'species_info.csv')
    if os.path.isfile(info):
        with open(info, encoding='utf-8') as fh:
            for r in csv.DictReader(fh, delimiter=';'):
                kind.setdefault(r['sci_name'], r['type'] == 'bird')
    tax = os.path.join(model, 'taxonomy_order.csv')
    if os.path.isfile(tax):
        with open(tax, encoding='utf-8') as fh:
            for r in csv.DictReader(fh, delimiter=';'):
                family[r['sci_name']] = r['family']
    en_file = os.path.join(model, 'l18n', 'labels_en.json')
    if os.path.isfile(en_file):
        with open(en_file, encoding='utf-8') as fh:
            for sci, name in json.load(fh).items():
                english.setdefault(sci, name)
    names = set(family) | {s for s, bird in kind.items() if bird}
    for path in glob.glob(os.path.join(model, '*Labels.txt')) + glob.glob(os.path.join(model, 'include_lists', '*.txt')):
        with open(path, encoding='utf-8') as fh:
            names |= {line.split('_')[0].strip() for line in fh if line.strip()}
    names = {s for s in names if kind.get(s, True) and re.fullmatch(r"[A-Z][a-z-]+ [a-z'-]+", s)}

    none = []
    for sci in sorted(names):
        if sci.replace(' ', '_').replace("'", '') in files or sci in alias:
            continue
        genus, epithet = sci.split(' ')
        found = None
        for rule, cand in (('same English name', by_en.get(norm(english.get(sci, '')), []) if english.get(sci) else []),
                           ('same genus, another ending', by_genus.get((genus, stem(epithet)), [])),
                           ('same family, another genus', by_family.get((family.get(sci, ''), stem(epithet)), []))):
            if len(cand) == 1:
                found = (cand[0], rule)
                break
        if found:
            alias[sci], how[sci] = found
        elif sci in kind or sci in family:
            none.append(sci)

    count = collections.Counter(how.values())
    print(f'{len(names)} bird names of the station, {len(files)} drawings')
    for rule, n in count.most_common():
        print(f'  {n:5d}  {rule}')
    print(f'  {len(none):5d}  no drawing found:')
    for sci in none:
        print(f'         {sci} | {english.get(sci, "")} | {family.get(sci, "")}')
    if '--write' in sys.argv:
        with open(os.path.join(drawings, 'aliases.json'), 'w', encoding='utf-8') as fh:
            json.dump(alias, fh, ensure_ascii=False, indent=0, sort_keys=True)
        print(f'{len(alias)} names written to aliases.json')


if __name__ == '__main__':
    main()
