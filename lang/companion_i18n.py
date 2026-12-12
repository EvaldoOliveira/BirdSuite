################################################################################
# lang/companion_i18n.py - TEXTS OF THE PHONE COMPANION
#
# PURPOSE:
#   The phone companion (homepage/companion/) works offline once installed and speaks the phone's language, so it
#   carries its texts in every language in one file: homepage/companion/i18n.js, made from lang/<code>/companion.json
#   plus the menu names it shows (Station, Access, Network). lang/check.py fails while the file is not up to date.
#
# DEPENDENCIES:
#   - lang/<code>/*.json
#
# USAGE:
#   python3 lang/companion_i18n.py          write homepage/companion/i18n.js
#   python3 lang/companion_i18n.py --check  exit 1 when the file differs from what would be written
#   Referenced by lang/check.py, homepage/companion/index.html
################################################################################
"""The phone companion's texts in every language (homepage/companion/i18n.js), made from lang/<code>/companion.json."""
import glob
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(BASE), 'homepage', 'companion', 'i18n.js')
MENU = ('str_station_menu', 'str_access', 'str_network')


def build():
    langs = {}
    for d in sorted(glob.glob(os.path.join(BASE, '*', 'companion.json'))):
        code = os.path.basename(os.path.dirname(d))
        cat = {}
        for f in sorted(glob.glob(os.path.join(os.path.dirname(d), '*.json'))):
            with open(f, encoding='utf-8') as fh:
                cat.update(json.load(fh))
        with open(d, encoding='utf-8') as fh:
            keys = list(json.load(fh))
        langs[code] = {k: cat[k] for k in sorted(set(keys) | set(MENU)) if k in cat}
    return ('// made by lang/companion_i18n.py from lang/<code>/companion.json: do not edit\n'
            'var BS_COMPANION_I18N = ' + json.dumps(langs, ensure_ascii=False, sort_keys=True, indent=1) + ';\n')


def main():
    text = build()
    if '--check' in sys.argv[1:]:
        try:
            with open(OUT, encoding='utf-8') as fh:
                return 0 if fh.read() == text else 1
        except OSError:
            return 1
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
