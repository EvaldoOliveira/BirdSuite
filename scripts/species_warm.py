#!/usr/bin/env python3
################################################################################
# scripts/species_warm.py - THE XENO-CANTO SONOGRAM AND THE PICTURE OF A SPECIES, KEPT AT ITS DETECTION
#
# PURPOSE:
#   Started by the analysis when a species is detected (owner 2026-11-08: at the detection, not at the visit):
#   when the species has no answer Yes yet (its identification is not confirmed) and its xeno-canto sonogram or its
#   picture copy is not kept (or the xeno-canto entry expired), it asks the station for them, as the species page
#   would on a visit: species_page.php?xcbest (the best xeno-canto recording and its sonogram, state/xc) and
#   species_image.php (the picture copy, state/cache/species). One at a time (a lock), lowest priority, ten seconds
#   between two species, so the analysis and the sites are never pressed. Detached by the analysis, never waited for.
#
# DEPENDENCIES:
#   - scripts/utils/core.py
#   - scripts/species_page.php, scripts/species_image.php
#
# USAGE:
#   python3 scripts/species_warm.py <scientific name>
#   Referenced by scripts/birdnet_analysis.py, scripts/cache_warm.sh
################################################################################

import contextlib
import fcntl
import json
import os
import re
import sqlite3
import ssl
import sys
import time
import urllib.parse
import urllib.request

from utils import core
from utils.helpers import get_settings

WARM = os.path.join(core.BS_STATE, 'warm')
GAP_SECONDS = 10


def confirmed(sci):
    """True when one of its detections was answered Yes (Change species too)."""
    try:
        con = sqlite3.connect(f'file:{core.BS_DB}?mode=ro', uri=True, timeout=10)
        try:
            return con.execute("SELECT 1 FROM detection_reviews WHERE Sci_Name = ? AND Verdict = 'yes' LIMIT 1", (sci,)).fetchone() is not None
        finally:
            con.close()
    except sqlite3.Error:
        return True  # unknown: leave it to the visit


def kept(sci):
    """True when the xeno-canto entry is fresh (any country) and the picture copy is there."""
    try:
        with open(os.path.join(core.BS_STATE, 'xc_best.json'), encoding='utf-8') as f:
            xc = json.load(f)
    except (OSError, ValueError):
        xc = {}
    fresh = any(k.startswith(sci + '|') and time.time() - v.get('at', 0) < (30 * 86400 if v.get('nr') else 86400) for k, v in xc.items())
    name = sci.replace(' ', '_').replace("'", '')
    photo = os.path.isfile(os.path.join(core.BS_STATE, 'cache', 'species', name))
    return fresh and (photo or drawing(sci, name))


def drawing(sci, name):
    """True when the station has a drawing of the species (state/drawings, owner 2026-11-18): the picture is then the
    drawing and no photo is downloaded for it."""
    folder = os.path.join(core.BS_STATE, 'drawings')
    if not os.path.isfile(os.path.join(folder, 'CREDIT.txt')):
        return False
    # only while the station shows drawings (NOW_DRAWINGS, 1 from the factory): with photos chosen the photo is kept
    # ahead as before, or an offline station would have none
    try:
        if get_settings().getint('NOW_DRAWINGS', fallback=1) != 1:
            return False
    except Exception:  # noqa: BLE001  settings not readable: as the factory value
        pass
    if os.path.isfile(os.path.join(folder, name + '.webp')):
        return True
    try:
        with open(os.path.join(folder, 'aliases.json'), encoding='utf-8') as f:
            alias = json.load(f).get(sci)
    except (OSError, ValueError, AttributeError):
        return False
    return isinstance(alias, str) and os.path.isfile(os.path.join(folder, alias + '.webp'))


def ask(path, sci, lookup=False):
    url = f'http://localhost/scripts/{path}?' + urllib.parse.urlencode({'lookup': '1', 'sci': sci} if lookup else {'sci': sci})
    # a station set to https only (HTTPS_ALWAYS=1) sends http://localhost on to https://localhost, whose certificate comes
    # from the station's own CA: not checked for this very station (2026-11-16 review 3: nothing was warmed there; as
    # scripts/cache_warm.sh curl -L -k)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    # the site or the network is not there: tried again at the next detection of the day after
    with contextlib.suppress(Exception):
        urllib.request.urlopen(urllib.request.Request(url.replace('?', '?xcbest=1&', 1) if path == 'species_page.php' else url), timeout=30,
                               context=ctx).read(1)


def main():
    if len(sys.argv) != 2 or not re.match(r"^[A-Za-z][A-Za-z .()'-]{1,80}$", sys.argv[1]):
        raise SystemExit(__doc__)
    sci = sys.argv[1]
    os.makedirs(WARM, exist_ok=True)
    with open(os.path.join(WARM, '.lock'), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one species at a time
        if confirmed(sci) or kept(sci):
            return
        ask('species_page.php', sci)
        # the photo only for a species without a drawing; lookup=1, or the copy was made only when a page had asked
        # Wikipedia for the species before (2026-11-18 deep test)
        if not drawing(sci, sci.replace(' ', '_').replace("'", '')):
            ask('species_image.php', sci, lookup=True)
        time.sleep(GAP_SECONDS)


if __name__ == '__main__':
    main()
