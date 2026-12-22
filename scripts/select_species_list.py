################################################################################
# scripts/select_species_list.py - SPECIES LISTS OF THE STATION
#
# PURPOSE:
#   Species lists of the station: config/species_lists/custom/<name>.txt of the program folder, one of them
#   active.
#
# DEPENDENCIES:
#   - scripts/utils/helpers.py
#   - scripts/utils/core.py
#   - scripts/utils/analysis.py
#
# USAGE:
#   python3 scripts/select_species_list.py <arguments> (see main)
#   Referenced by scripts/birdnet_analysis.py, scripts/install_language_label.sh, scripts/lib/locations.php,
#   scripts/lib/species.php, scripts/locations.php, scripts/setup_wizard.php, scripts/species_lists.php …
################################################################################

"""Species lists of the station: config/species_lists/custom/<name>.txt of the program folder, one of them active.

The active list is include_species_list.txt (what the analysis applies and Tools > Included edits); it is
a link to the chosen file, so editing it edits that list and switching lists loses nothing.
SPECIES_LIST in BirdSuite.conf (Settings > Location > Species list filter):
  ''       None — no list, the model's species distribution (location filter) decides
  BR-<UF>  a Brazilian state: built once in species_lists/ from model/include_lists/BR-<UF>.txt (birds
           with WikiAves records, CBRO names) plus every non-bird class of the model, then yours to edit
  <name>   any other file of species_lists/
A hand-made include_species_list.txt that is not a link is saved first as species_lists/custom.txt.

Usage: select_species_list.py [--if-needed]
  --if-needed  complete a state list built before the model's non-bird classes were known
               (V3 is downloaded on first use) and fix a missing link; nothing else
"""
import contextlib
import fcntl
import json
import os
import sys

from utils import core
from utils.custom_model import location_model_name
from utils.helpers import MODEL_PATH, get_settings, read_v3_labels

LIST_DIR = core.BS_CUSTOM_LISTS
ACTIVE = os.path.join(core.BS_LISTS, 'include_species_list.txt')
STATE = os.path.join(LIST_DIR, '.built.json')


# a species is its scientific name only (owner 2026-11-05, one index only): a list line is the scientific name; an
# older <Sci>_<Com> line is read by the part before the '_', as the analysis does (utils/analysis.py loadCustomSpeciesList)
def _read(path):
    if not os.path.isfile(path):
        return set()
    with open(path, encoding='utf-8') as f:
        return {line.strip().partition('_')[0] for line in f} - {''}


def _write(path, entries):
    # the real file replaced (a link stays a link), its mode kept (2026-11-16 review 4, T4-08: as write_list_atomic of
    # scripts/lib/species.php)
    path = os.path.realpath(path)
    tmp = f'{path}.tmp{os.getpid()}'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.writelines(f'{sci}\n' for sci in sorted(entries))
    with contextlib.suppress(OSError):
        os.chmod(tmp, os.stat(path).st_mode & 0o777)
    os.replace(tmp, path)


def _non_birds(model):
    path = os.path.join(MODEL_PATH, f'{model}_Labels.csv')
    out = set()
    if os.path.isfile(path):
        for row in read_v3_labels(path):
            if row['species'] and row['cls'] and row['cls'] != 'Aves' and row['sci'] != 'Homo sapiens':
                out.add(row['sci'])
    return out


def _complete(model):
    # only models fetched on first use (BirdNET+ V3) tell bird from non-bird classes
    return not model.startswith('BirdNET-Plus') or os.path.isfile(os.path.join(MODEL_PATH, f'{model}_Labels.csv'))


def _built():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def build_state(region, conf, keep=None):
    entries = set(keep or ()) | _read(os.path.join(MODEL_PATH, 'include_lists', f'{region}.txt')) | _non_birds(location_model_name(conf['MODEL']))
    _write(os.path.join(LIST_DIR, f'{region}.txt'), entries)
    built = _built()
    built[region] = {'model': conf['MODEL'], 'complete': _complete(location_model_name(conf['MODEL']))}
    with open(STATE, 'w') as f:
        json.dump(built, f)
    print(f'Species list {region} built: {len(entries)} species')


def add_classes(region, conf, path):
    """The model changed (Station > Model) since the state list was built: the non-bird classes of the new model join it,
    nothing else changes (2026-11-16 review 3: a list built with V2.4, whose labels hold no classes, was recorded complete,
    and after the switch to BirdNET+ V3 its frogs, mammals and insects were never detected)."""
    entries = _read(path)
    new = _non_birds(location_model_name(conf['MODEL'])) - entries
    if new:
        _write(path, entries | new)
    built = _built()
    built[region] = {'model': conf['MODEL'], 'complete': True}
    with open(STATE, 'w') as f:
        json.dump(built, f)
    print(f'Species list {region}: {len(new)} species of {conf["MODEL"]} added')


def save_unsaved():
    """A regular (not linked) non-empty include_species_list.txt is the user's own list: keep it."""
    if os.path.islink(ACTIVE) or not os.path.isfile(ACTIVE) or os.path.getsize(ACTIVE) == 0:
        return None
    content = _read(ACTIVE)
    for name in os.listdir(LIST_DIR):
        if name.endswith('.txt') and _read(os.path.join(LIST_DIR, name)) == content:
            return name[:-4]
    target, n = 'custom', 1
    while os.path.exists(os.path.join(LIST_DIR, f'{target}.txt')):
        n += 1
        target = f'custom-{n}'
    _write(os.path.join(LIST_DIR, f'{target}.txt'), content)
    print(f'Previous Included species list saved as species_lists/{target}.txt')
    return target


def activate(name):
    tmp = ACTIVE + '.tmp'
    if os.path.lexists(tmp):
        os.remove(tmp)
    if name:
        os.symlink(os.path.join(LIST_DIR, f'{name}.txt'), tmp)
    else:
        open(tmp, 'w').close()  # None: an empty list = no filter
    os.replace(tmp, ACTIVE)


def main():
    # the lists are read, changed and written under the lock of the pages (scripts/lib/species.php species_lists_locked,
    # state/lists.lock; 2026-11-16 review 4, T4-08): a save on Species Management at the same moment is not lost
    try:
        os.makedirs(core.BS_STATE, exist_ok=True)
        lock = open(os.path.join(core.BS_STATE, 'lists.lock'), 'a')  # noqa: SIM115  held until the end of the run
    except OSError:
        return _main()  # no lock file to be had: the list is still made (the analysis waits for it)
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _main()


def _main():
    if_needed = '--if-needed' in sys.argv
    os.makedirs(LIST_DIR, exist_ok=True)
    conf = get_settings()
    name = (conf.get('SPECIES_LIST') or '').strip()
    if name and not all(c.isalnum() or c in '-_' for c in name):
        print(f'Invalid species list name: {name}', file=sys.stderr)
        return 1
    is_state = len(name) == 5 and name.startswith('BR-') and \
        os.path.isfile(os.path.join(MODEL_PATH, 'include_lists', f'{name}.txt'))
    path = os.path.join(LIST_DIR, f'{name}.txt') if name else ''

    if if_needed:
        rec = _built().get(name, {})
        if is_state and os.path.isfile(path) and not rec.get('complete', True) \
                and _complete(location_model_name(conf['MODEL'])):
            build_state(name, conf, keep=_read(path))   # add the non-bird classes, keep the user's edits
        elif is_state and os.path.isfile(path) and rec.get('model', conf['MODEL']) != conf['MODEL'] and _complete(location_model_name(conf['MODEL'])):
            add_classes(name, conf, path)
        current = os.path.realpath(ACTIVE) if os.path.islink(ACTIVE) else None
        if name and os.path.isfile(path) and current != os.path.realpath(path):
            save_unsaved()
            activate(name)
        return 0

    save_unsaved()
    if not name:
        activate('')
        print('Species list filter: None (model distribution)')
        return 0
    if not os.path.isfile(path):
        if not is_state:
            print(f'No species list {name} in species_lists/', file=sys.stderr)
            return 1
        build_state(name, conf)
    activate(name)
    print(f'Species list filter: {name}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
