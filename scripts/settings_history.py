#!/usr/bin/env python3
################################################################################
# scripts/settings_history.py - SETTINGS HISTORY
#
# PURPOSE:
#   Settings history (owner 2026-10-31): every change of config/BirdSuite.conf, whoever wrote it (a page, a
#   saved set of System > Defaults, the update, a service, the command line), becomes one line of
#   state/settings_history.log:
#
# DEPENDENCIES:
#   - scripts/utils/core.py, scripts/utils/secret_settings.py
#
# USAGE:
#   python3 scripts/settings_history.py <arguments> (see main)
#   Referenced by scripts/install_services.sh, scripts/update_caddyfile.sh,
#   templates/units/SVC_SETTINGS_HISTORY.service
################################################################################

"""Settings history (owner 2026-10-31): every change of config/BirdSuite.conf, whoever wrote it (a page, a saved set of
System > Defaults, the update, a service, the command line), becomes one line of state/settings_history.log:

  2026-10-31 16:54:12 -0300 | FIELD_WIFI_MODE | off -> always | POST /scripts/settings_set.php from 192.168.1.20

Run by the settings history path unit whenever the file changes. The previous content is kept in
state/settings_history.snapshot; the origin is the last request of the web server's access log
(/var/log/caddy/access.log) in the seconds before the change, else "not from the web". Passwords, tokens and
notification addresses are written as ***. state/ is running state, outside the backup (owner 2026-10-31).
Standard library only.
"""
import contextlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from utils import core
from utils.secret_settings import is_secret

CONF = core.BS_CONF
STATE = core.BS_STATE
LOG = core.BS_SETTINGS_HISTORY_LOG
SNAPSHOT = os.path.join(STATE, 'settings_history.snapshot')
ACCESS_LOG = '/var/log/caddy/access.log'
MAX_BYTES = 1024 * 1024
ORIGIN_WINDOW = 10  # seconds before the change a web request counts as its origin
# the secret settings: the one list of utils/secret_settings.py, shared with the station report (#134)


def parse_text(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)=(.*)$', line)
        if m:
            out.setdefault(m.group(1), m.group(2))
    return out


def parse(path):
    try:
        with open(path, 'rb') as fh:
            return parse_text(fh.read().decode('utf-8', 'replace'))
    except OSError:
        return {}


def shown(key, value):
    if value is None:
        return '(none)'
    if value.strip('"\'') and is_secret(key):
        return '***'
    return value


def origin(changed_at):
    """The page request that wrote the change (state/settings_origin.json, written by lib/settings.php conf_set_many),
    else the last web request that writes (not a GET) before it in Caddy's JSON access log, else not from the web."""
    try:
        with open(os.path.join(STATE, 'settings_origin.json'), encoding='utf-8') as fh:
            o = json.load(fh)
        if changed_at - ORIGIN_WINDOW <= float(o.get('ts', 0)) <= changed_at + 1:
            return '{} {} from {}'.format(o.get('method', '?'), o.get('uri', '?'), o.get('ip', '?'))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        with open(ACCESS_LOG, 'rb') as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 256 * 1024))
            lines = fh.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return 'origin unknown (no web server log)'
    best = None
    for line in lines:
        try:
            e = json.loads(line)
            ts = float(e.get('ts', 0))
            req = e.get('request', {})
        except (ValueError, AttributeError, TypeError):
            continue
        uri = req.get('uri', '').split('?')[0]
        if not uri.startswith('/scripts/') and uri not in ('/', '/views.php'):
            continue
        # a page that is only open asks with GET (polls): never the origin of a change (run 25, US03-09)
        if changed_at - ORIGIN_WINDOW <= ts <= changed_at + 1 and req.get('method') not in ('GET', 'HEAD'):
            best = '{} {} from {}'.format(req.get('method', '?'), uri, req.get('client_ip') or req.get('remote_ip', '?'))
    return best or 'not from the web (update, service or command line)'


def rotate():
    try:
        if os.path.getsize(LOG) > MAX_BYTES:
            os.replace(LOG, LOG + '.1')
    except OSError:
        pass


def main():
    os.makedirs(STATE, exist_ok=True)
    # read once: the snapshot is the very text compared here (2026-11-16 review: read again for the snapshot, a change
    # saved in between went into it unseen and was never written to the history)
    try:
        with open(CONF, 'rb') as fh:
            raw = fh.read()
    except OSError:
        raw = b''
    new = parse_text(raw.decode('utf-8', 'replace'))
    if not new:
        return 0  # the file is being rewritten or missing: the next change event compares again
    # the station's zone as it is now (the service runs for days: a location in another zone changed it under it and
    # the lines mixed two clocks, run 25), with its offset so lines across a zone change still read in order
    time.tzset()
    stamp = time.strftime('%Y-%m-%d %H:%M:%S %z')
    lines = []
    if not os.path.exists(SNAPSHOT):
        lines.append(f'{stamp} | (start) | {len(new)} settings recorded | settings history started')
    else:
        old = parse(SNAPSHOT)
        try:
            changed_at = os.path.getmtime(CONF)
        except OSError:
            changed_at = time.time()
        where = None
        for key in sorted(set(old) | set(new)):
            if old.get(key) != new.get(key):
                where = where or origin(changed_at)
                lines.append(f'{stamp} | {key} | {shown(key, old.get(key))} -> {shown(key, new.get(key))} | {where}')
    if lines:
        rotate()
        with open(LOG, 'a', encoding='utf-8') as fh:
            fh.write('\n'.join(lines) + '\n')
    tmp = SNAPSHOT + '.tmp'
    old_mask = os.umask(0o077)  # made private, not opened to everyone until the chmod below (2026-11-16 review)
    try:
        with open(tmp, 'wb') as dst:
            dst.write(raw)
    finally:
        os.umask(old_mask)
    os.replace(tmp, SNAPSHOT)
    for f in (SNAPSHOT, LOG):  # the snapshot holds the passwords of the settings: the station user only
        with contextlib.suppress(OSError):
            os.chmod(f, 0o600)
    return 0


if __name__ == '__main__':
    sys.exit(main())
