################################################################################
# scripts/utils/bw_outbox.py - BIRDWEATHER UPLOAD OUTBOX
#
# PURPOSE:
#   BirdWeather upload outbox (US-57, 2026-11-17 review 4): a recording whose upload cannot go (no network, or the
#   uploads paused after a network failure) is kept in state/outbox/birdweather/ instead of being lost, and the field
#   service (scripts/field_daemon.py) sends it once there is internet, oldest first, with its original time. Bounded: 7
#   days or 2000 recordings, the oldest dropped first; the soundscape (FLAC) is kept only while a clip of its detections
#   still exists (a clip deleted or purged takes its upload with it), and nothing is queued on a disk with less than
#   1 GB free.
#
# DEPENDENCIES:
#   - scripts/utils/core.py
#   - scripts/utils/notify_queue.py
#
# USAGE:
#   Referenced by scripts/utils/reporting.py (enqueue, the POSTs), scripts/notify_queue.py (flush)
################################################################################

"""BirdWeather upload outbox (US-57): enqueue() keeps a recording's upload, flush() sends what is kept once online."""
import fcntl
import json
import logging
import os
import shutil
import time
from contextlib import contextmanager, suppress

import requests

from . import core

log = logging.getLogger(__name__)

OUTBOX = os.path.join(core.BS_STATE, 'outbox', 'birdweather')
MAX_ITEMS = 2000
MAX_AGE = 7 * 86400
MIN_FREE = 1 << 30  # bytes free on the disk of the state folder below which nothing is queued
MAX_TRIES = 12  # a recording the service refuses (not a network failure) is dropped after this many flushes
FLUSH_SECONDS = 240
RETRY_SECONDS = 300  # after a flush that could not send everything, the next one waits this long
CONNECT_SEC = 5
API = 'https://app.birdweather.com/api/v1/stations/'


class NetworkDown(Exception):
    """A connection error or timeout: the rest waits for the next flush."""


def _no_token(e, token):
    """The error's text without the station's BirdWeather token: requests puts the whole address into it, and the text
    goes to the log at every failure (2026-11-19 sweep)."""
    return str(e).replace(str(token), '<token>') if token else str(e)


def post_soundscape(token, timestamp, flac_data):
    """The soundscape of a recording: its id, None when the service refused it; NetworkDown without a network."""
    try:
        response = requests.post(url=f'{API}{token}/soundscapes?timestamp={timestamp}', data=flac_data,
                                 timeout=(CONNECT_SEC, 30), headers={'Content-Type': 'audio/flac'})
        log.info('Soundscape POST Response Status - %d', response.status_code)
        # the service's gateway answering 5xx (an HTML page, not JSON) is the service being away, not a refusal: the
        # recording waits in the outbox as without a network (it was dropped)
        if response.status_code >= 500:
            raise NetworkDown(f'HTTP {response.status_code}')
        sdata = response.json()
    except NetworkDown:
        raise  # not for the catch-all below, which turned it into "dropped" again
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
        raise NetworkDown(_no_token(e, token)) from e
    except Exception as e:  # noqa: BLE001  a service error of any kind: noted
        log.error('Cannot POST soundscape: %s', e)
        return None
    if not sdata.get('success'):
        log.error(sdata.get('message'))
        return None
    return sdata['soundscape']['id']


def post_detection(token, data):
    """One detection of a soundscape; NetworkDown without a network (a service error is noted, not retried)."""
    try:
        response = requests.post(f'{API}{token}/detections', json=data, timeout=(CONNECT_SEC, 20))
        log.info('Detection POST Response Status - %d', response.status_code)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
        raise NetworkDown(_no_token(e, token)) from e
    except Exception as e:  # noqa: BLE001  a service error of any kind: noted, the station goes on
        log.error('Cannot POST detection: %s', e)


@contextmanager
def _locked(blocking=False):
    """The outbox lock: one flush or clean-up at a time (an enqueue only adds files and never waits for it)."""
    os.makedirs(OUTBOX, exist_ok=True)
    fd = os.open(os.path.join(OUTBOX, '.lock'), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True
    finally:
        os.close(fd)


def _items():
    """The kept uploads, oldest first: [(name without extension, path of its .json)]."""
    try:
        names = sorted(f[:-5] for f in os.listdir(OUTBOX) if f.endswith('.json') and not f.startswith('.'))
    except OSError:
        return []
    return [(n, os.path.join(OUTBOX, n + '.json')) for n in names]


def _drop(name):
    for ext in ('.json', '.flac'):
        with suppress(OSError):
            os.remove(os.path.join(OUTBOX, name + ext))


def _write_json(name, item):
    tmp = os.path.join(OUTBOX, f'.{name}.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(item, f)
    os.replace(tmp, os.path.join(OUTBOX, name + '.json'))


def _clip_left(item):
    return any(os.path.exists(c) for c in item.get('clips') or [])


def pending():
    """True when an upload is kept (the field service flushes only then)."""
    return bool(_items())


def enqueue(token, timestamp, detections, clips, flac_data=None, soundscape_id=None):
    """Keep a recording's upload: the soundscape (its FLAC, or its id when it already went) and its detections (the POST
    bodies without soundscapeId), with the clips that keep it alive. Never raises: the analysis goes on."""
    try:
        os.makedirs(OUTBOX, exist_ok=True)
        if flac_data is not None and shutil.disk_usage(OUTBOX).free < MIN_FREE:
            log.warning('BirdWeather upload not kept: less than 1 GB free')
            return
        name = f'{time.time_ns():020d}'
        if flac_data is not None:
            tmp = os.path.join(OUTBOX, f'.{name}.flac.tmp')
            with open(tmp, 'wb') as f:
                f.write(flac_data)
            os.replace(tmp, os.path.join(OUTBOX, name + '.flac'))
        _write_json(name, {'token': token, 'timestamp': timestamp, 'soundscape_id': soundscape_id, 'detections': detections,
                           'clips': list(clips), 'queued': time.time(), 'tries': 0})
        log.info('BirdWeather upload kept for later (%d detections)', len(detections))
        with _locked() as got:
            if got:
                prune()
    except Exception as e:  # noqa: BLE001  a full or read-only disk: the upload is lost, the station goes on
        log.error('BirdWeather upload not kept: %s', e)


def prune(now=None):
    """The bounds: older than 7 days, beyond 2000 (the oldest first), or whose clips are all gone: dropped (under the
    lock). A queue time from the future (a clock stepped back since) counts as now."""
    now = now or time.time()
    items = _items()
    for k, (name, path) in enumerate(items):
        try:
            with open(path, encoding='utf-8') as f:
                item = json.load(f)
        except (OSError, ValueError):
            _drop(name)
            continue
        if k < len(items) - MAX_ITEMS or now - min(now, float(item.get('queued') or now)) > MAX_AGE or not _clip_left(item):
            _drop(name)


def _send(name, path):
    """One kept upload: True when it went (or is dropped), False when the service refused it (kept for a later flush);
    NetworkDown without a network."""
    try:
        with open(path, encoding='utf-8') as f:
            item = json.load(f)
    except (OSError, ValueError):
        return True
    if not item.get('soundscape_id'):
        try:
            with open(os.path.join(OUTBOX, name + '.flac'), 'rb') as f:
                flac = f.read()
        except OSError:
            return True
        sid = post_soundscape(item['token'], item['timestamp'], flac)
        if sid is None:
            item['tries'] = int(item.get('tries') or 0) + 1
            if item['tries'] >= MAX_TRIES:
                return True
            _write_json(name, item)
            return False
        # the soundscape went: never posted twice, even when a detection waits for the next flush
        item['soundscape_id'] = sid
        _write_json(name, item)
        with suppress(OSError):
            os.remove(os.path.join(OUTBOX, name + '.flac'))
    while item['detections']:
        post_detection(item['token'], dict(item['detections'][0], soundscapeId=item['soundscape_id']))
        item['detections'].pop(0)
        _write_json(name, item)
    return True


def flush(online=None):
    """Send the kept uploads, oldest first, until the network fails again or FLUSH_SECONDS pass: the number sent."""
    if not pending():
        return 0
    retry = os.path.join(OUTBOX, '.retry')
    with suppress(OSError):
        # (a mark from the future is a clock stepped back since: not waited for)
        if 0 <= time.time() - os.path.getmtime(retry) < RETRY_SECONDS:
            return 0
    if online is None:
        from .notify_queue import online as _online
        online = _online(fresh=True)
    if not online:
        return 0
    sent = 0
    with _locked() as got:
        if not got:
            return 0
        prune()
        deadline = time.monotonic() + FLUSH_SECONDS
        for name, path in _items():
            if time.monotonic() > deadline:
                break
            try:
                done = _send(name, path)
            except NetworkDown as e:
                log.error('BirdWeather outbox: network down again (%s), the rest waits', e)
                break
            if done:
                _drop(name)
                sent += 1
        if pending():
            with open(retry, 'w'):
                pass
        else:
            with suppress(OSError):
                os.remove(retry)
    return sent
