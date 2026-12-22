################################################################################
# scripts/utils/notify_queue.py - OFFLINE NOTIFICATION QUEUE
#
# PURPOSE:
#   Offline notification queue (US-120, owner 2026-10-20): a notification made while the station has no
#   internet is kept in state/notify_queue.jsonl instead of being lost; the field service
#   (scripts/field_daemon.py) runs `notify_queue.py flush` as the station user once there is internet, and
#   every queued one goes out with its original time.
#
# DEPENDENCIES:
#   - scripts/utils/notifications.py
#   - scripts/field_daemon.py
#
# USAGE:
#   Referenced by scripts/doctor.php, scripts/field_daemon.py, scripts/notify_queue.py
################################################################################

"""Offline notification queue (US-120, owner 2026-10-20): a notification made while the station has no internet is kept
in state/notify_queue.jsonl instead of being lost; the field service (scripts/field_daemon.py) runs
`notify_queue.py flush` as the station user once there is internet, and every queued one goes out with its original time."""
import fcntl
import json
import os
import shutil
import socket
import tempfile
import time
from contextlib import contextmanager, suppress

from . import core

QUEUE = core.BS_NOTIFY_QUEUE
MAX_ITEMS = 500
# a failed send stays queued; the next try waits RETRY_SECONDS and an item is dropped after MAX_TRIES (2026-10-20)
RETRY_SECONDS = 300
MAX_TRIES = 12
# a flush stops sending after this and keeps the rest (the field service waits 300 s for it)
FLUSH_SECONDS = 240
ONLINE_TTL = 60

_online = {'at': 0.0, 'value': False}


def online(timeout=1.5, fresh=False):
    # any answer = online (a network may block one of them); IP literals only, so no DNS lookup can hang the
    # reporting path, and the answer is kept for a minute (offline every probe costs the timeouts) (2026-10-20)
    now = time.monotonic()
    if not fresh and _online['at'] and now - _online['at'] < ONLINE_TTL:
        return _online['value']
    value = False
    for host, port in (('1.1.1.1', 443), ('8.8.8.8', 53)):
        try:
            socket.create_connection((host, port), timeout=timeout).close()
            value = True
            break
        except OSError:
            continue
    _online.update(at=time.monotonic(), value=value)
    return value


@contextmanager
def _locked(suffix='.lock', blocking=True):
    # every read-modify-write of the queue under one flock, so an enqueue running beside a flush is never lost
    fd = os.open(QUEUE + suffix, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True
    finally:
        os.close(fd)


def _read(path=None):
    items = []
    try:
        with open(path or QUEUE, encoding='utf-8') as f:
            for line in f:
                try:
                    items.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return items


def _write(items, path=None):
    path = path or QUEUE
    items = items[-MAX_ITEMS:]
    if not items:
        with suppress(OSError):
            os.remove(path)
        return
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.writelines(json.dumps(it) + '\n' for it in items)
    os.replace(tmp, path)


# the clip and the photo of a queued notification are copied here when it is queued (Gitea #141: they were temporary
# copies, gone when the queue was sent, so every queued message went out without them); a file no item names any more
# (sent, dropped after its tries, cut by MAX_ITEMS) is removed after each flush
FILES = QUEUE + '.files'
MAX_FILE = 20 * 1024 * 1024


def _keep_files(attached):
    parts = attached if isinstance(attached, (list, tuple)) else str(attached or '').split(',')
    kept = []
    for p in (str(x) for x in parts if x):
        if p.startswith(('http://', 'https://')) or not os.path.isfile(p) or os.path.getsize(p) > MAX_FILE:
            kept.append(p)
            continue
        try:
            os.makedirs(FILES, mode=0o700, exist_ok=True)
            fd, dst = tempfile.mkstemp(dir=FILES, prefix='q', suffix=os.path.splitext(p)[1])
            os.close(fd)
            shutil.copyfile(p, dst)
            kept.append(dst)
        except OSError:
            kept.append(p)
    return ','.join(kept)


def _prune_files():
    # under the queue lock: the files of the items still waiting (the queue and a flush in progress) stay
    try:
        names = os.listdir(FILES)
    except OSError:
        return
    used = set()
    for it in _read() + _read(QUEUE + '.sending'):
        att = it.get('attached') or ''
        used.update(os.path.basename(a) for a in (att if isinstance(att, list) else str(att).split(',')) if a.startswith(FILES))
    for n in names:
        if n not in used:
            with suppress(OSError):
                os.remove(os.path.join(FILES, n))


def enqueue(body, title, attached='', tier='normal'):
    attached = _keep_files(attached)
    with _locked():
        _write([*_read(), {'body': body, 'title': title, 'attached': attached, 'tier': tier, 'at': time.strftime('%Y-%m-%d %H:%M')}])


def flush():
    sending = QUEUE + '.sending'
    if not os.path.isfile(QUEUE) and not os.path.isfile(sending):
        return 0
    retry = QUEUE + '.retry'
    try:
        # (a mark from the future is a clock stepped back since, NTP or the phone's time in the field: it waited for the
        # clock to catch up, 2026-11-16 review 3)
        if 0 <= time.time() - os.path.getmtime(retry) < RETRY_SECONDS:
            return 0
    except OSError:
        pass
    if not online(fresh=True):
        return 0
    from .notifications import notify
    # one flush at a time; the queue lock is held only to take the items and to put the failed ones back
    with _locked('.flush', blocking=False) as got:
        if not got:
            return 0
        # what the flush takes moves to a file of its own, queue.sending, and leaves it only when the flush is over
        # (2026-11-19 sweep: the queue was emptied first, so a stop or a power cut during the up to 4 minutes of a flush
        # lost every queued notification). A flush that was cut left that file: its items come back first, and those
        # already sent in it go out once more, which is the lesser harm
        with _locked():
            items = _read(sending) + _read()
            _write(items, sending)
            _write([])
        sent = 0
        failed = []
        deadline = time.monotonic() + FLUSH_SECONDS
        for k, it in enumerate(items):
            if time.monotonic() > deadline:
                failed.extend(items[k:])
                break
            attached = it.get('attached') or ''
            parts = attached if isinstance(attached, list) else str(attached).split(',')
            # a temporary clip copy may be gone by now: sent without it (an image URL stays)
            attached = [p for p in parts if p and (p.startswith(('http://', 'https://')) or os.path.exists(p))]
            try:
                ok = notify(it['body'], '({}) {}'.format(it.get('at', ''), it['title']), attached, tier=it.get('tier', 'normal'), queue=False)
            except Exception:  # noqa: BLE001  a network or service error of any kind: noted, the station goes on
                ok = False
            # None = no channel in force for this item's tier (a failed send just disabled it, or none is set up): nothing
            # was sent, so it waits like a failed one and ages like one (it was counted as sent and dropped: one refusal
            # of the service at the head of a long queue lost all of it); the items of another tier go on
            if ok is None:
                # a channel switched off by a failed send comes back when its test is confirmed: the items wait for it,
                # a week of rounds at most (2016 x 5 minutes), and the 12 tries stay for real failed sends
                it['waits'] = it.get('waits', 0) + 1
                if it['waits'] < 2016:
                    failed.append(it)
            elif ok is False:
                # kept as it was (its original time); dropped after MAX_TRIES
                it['tries'] = it.get('tries', 0) + 1
                if it['tries'] < MAX_TRIES:
                    failed.append(it)
            else:
                sent += 1
        # the failed ones first, then what was queued meanwhile: the order stays by time
        with _locked():
            _write(failed + _read())
            _write([], sending)
            _prune_files()
        if failed:
            with open(retry, 'w'):
                pass
        else:
            with suppress(OSError):
                os.remove(retry)
    return sent
