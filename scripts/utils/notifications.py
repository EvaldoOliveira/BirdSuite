################################################################################
# scripts/utils/notifications.py - NOTIFICATIONS OF A DETECTION
#
# PURPOSE:
#   Notifications of a detection through Apprise: the channels and their tokens, the tiers (normal, rare,
#   silenced), quiet hours, the templates, what counts as a new or a rare species, the queue.
#
# DEPENDENCIES:
#   - scripts/utils/db.py
#   - scripts/utils/helpers.py
#   - scripts/utils/i18n.py
#   - scripts/utils/rarity.py
#   - scripts/utils/notify_queue.py
#   - scripts/send_test_notification.py
#   - scripts/utils/notify_channels.py
#   - scripts/field_net.py
#
# USAGE:
#   python3 scripts/utils/notifications.py <arguments> (see main)
#   Referenced by scripts/email_setup.py, scripts/lib/station.php
################################################################################

import contextlib
import datetime
import html
import logging
import os
import re
import shutil
import socket
import tempfile
import time
import unicodedata
import urllib.parse
import warnings

import apprise
import requests

from . import core, locations, notify_channels, token_store
from .db import get_detection_location, get_this_weeks_count_for, get_todays_count_before, get_todays_count_for
from .helpers import common_name, get_settings, station_name
from .i18n import fmt_num, sentence_lines, t
from .rarity import region_rare_reason

userDir = core.BS_HOME
APPRISE_CONFIG = os.path.join(core.BS_NOTIFY, 'apprise.txt')
APPRISE_BODY = os.path.join(core.BS_NOTIFY, 'body.txt')
log = logging.getLogger(__name__)
NOTIFICATION_TIERS = os.path.join(core.BS_LISTS, 'notification_tiers.txt')
APPRISE_CONFIG_RARE = os.path.join(core.BS_NOTIFY, 'apprise-rare.txt')
APPRISE_BODY_RARE = os.path.join(core.BS_NOTIFY, 'body-rare.txt')
APPRISE_TOKENS = os.path.join(core.BS_NOTIFY, 'apprise-tokens.txt')

apobjs = {}
# False only for a test send (send_test_notification.py): the test is what confirms a channel, so the gate below must
# not hold it back (2026-10-26: the e-mail test said sent while nothing left)
CHANNEL_GATE = True
images = {}
# when each species was last notified, on the monotonic clock: a step of the station clock (NTP at boot, the phone's time
# in the field) neither holds a species back for the length of the step nor lets it through early (2026-11-16 review 3)
species_last_notified = {}



def _min_prob(sci_name, station):
    # the minimum probability in force for the species: the station's, or the species' own when higher
    # (species_min_prob.txt, owner 2026-10-22; the analysis drops a detection below either)
    try:
        station = float(station)
    except (TypeError, ValueError):
        station = 0.0
    try:
        with open(os.path.join(core.BS_LISTS, 'species_min_prob.txt'), encoding='utf-8') as f:
            for line in f:
                name, _, value = line.strip().partition('=')
                if name == sci_name:
                    return max(station, float(value))
    except (OSError, ValueError):
        pass
    return station

def _has_config(path):
    return os.path.exists(path) and os.path.getsize(path) > 0


def has_channels(tier='normal'):
    # at least one channel that would send now: set up (no $name left unresolved) and confirmed by the user (2026-10-26);
    # none = nothing is sent nor queued
    return bool(_channels(tier)[1])


def _load_apprise_tokens():
    # Station-private token store (name=value per line, mode 600): the apprise
    # config boxes carry only $name placeholders, never the secrets themselves.
    tokens = {}
    # what Alerts › Telegram / E-mail saved is put back when anything else changed it (owner 2026-10-31: perpetual)
    restored = token_store.heal()
    if restored:
        log.warning('notification secrets put back from the saved copy: %s', ', '.join(restored))
    try:
        with open(APPRISE_TOKENS) as f:
            for line in f:
                name, _, value = line.strip().partition('=')
                if name and value:
                    tokens[name] = value
    except OSError:
        pass
    return tokens


def _build_apobj(lines):
    # One Apprise object for a list of service URLs (already token-resolved);
    # None when the list is empty.
    if not lines:
        return None
    asset = apprise.AppriseAsset(
        plugin_paths=[
            userDir + "/.apprise/plugins",
            userDir + "/.config/apprise/plugins",
        ]
    )
    apobj = apprise.Apprise(asset=asset)
    config = apprise.AppriseConfig()
    config.add_config("\n".join(lines) + "\n", format='text')
    apobj.add(config)
    return apobj


def _channels(tier):
    """(stamp, {channel: [resolved service lines]}) of the box in force for the tier: a line whose $names are not all
    known (e-mail without a recipient, Telegram without its token) is not set up and left out, and so is a disabled
    channel (utils/notify_channels.py: sends only after the user confirmed a test; an error disables it) (2026-10-26)."""
    # Rare species use their own channel file when it is configured;
    # an empty/missing apprise-rare.txt falls back to the normal channels.
    config_path = APPRISE_CONFIG
    if tier == 'rare' and _has_config(APPRISE_CONFIG_RARE):
        config_path = APPRISE_CONFIG_RARE
    # rebuilt when the box, the tokens or the channel states change (the E-mail and Telegram pages rewrite them while this process runs)
    def mtime(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0
    # $email comes from BirdSuite.conf, so a new address rebuilds too (2026-10-20)
    email = (get_settings().get('NOTIFICATION_EMAIL') or '').strip()
    stamp = (config_path, mtime(config_path), mtime(APPRISE_TOKENS), mtime(notify_channels.STATE), email, CHANNEL_GATE)
    try:
        with open(config_path) as f:
            content = f.read()
    except OSError:
        content = ''
    tokens = _load_apprise_tokens()
    # one pass over the $names (2026-10-22): a whole name is replaced, so $token2 never clips $token20;
    # $email_recipient resolves from the settings (NOTIFICATION_EMAIL: an address is
    # configuration, not a secret), URL-encoded as it sits in a URL (user+tag@x or an & would change the query);
    # $user / $hostname keep e.g. from=$user@$hostname.local generic per station
    names = dict(tokens)
    if email:
        names['email_recipient'] = urllib.parse.quote(email, safe='@')
    names.setdefault('hostname', socket.gethostname())
    names.setdefault('user', os.path.basename(userDir))
    out = {}
    set_up = 0
    for raw in content.splitlines():
        if not raw.strip() or raw.lstrip().startswith('#'):
            continue
        ln = re.sub(r'\$([A-Za-z][A-Za-z0-9_]*)', lambda m: names.get(m.group(1), m.group(0)), raw.rstrip())
        ch = notify_channels.channel_of(ln)
        if re.search(r'\$[A-Za-z]', ln):
            continue
        set_up += 1
        if CHANNEL_GATE and not notify_channels.enabled(ch):
            continue
        out.setdefault(ch, []).append(ln)
    if tier == 'rare' and config_path == APPRISE_CONFIG_RARE and not set_up:
        # a Rare box with nothing set up in it (only a Telegram line without its Rare group, as Settings > Telegram wrote
        # it for "no Rare group" until 2026-11-16) is as an empty one: the rare species go to the Normal channels instead
        # of nowhere (2026-11-16 review)
        return _channels('normal')
    return stamp, out


def notify(body, title, attached="", tier='normal', queue=True):
    # one sentence per line, as the pages (2026-11-17 review 4, T5-R-02: the help texts went to Telegram and e-mail as one line)
    body = sentence_lines(body)
    stamp, chans = _channels(tier)
    # nothing set up, or no channel confirmed by the user: nothing is sent and nothing is queued (owner 2026-10-26)
    if not chans:
        return
    # offline (no internet, e.g. in the field): kept and sent later by the field service (US-120, owner 2026-10-20)
    if queue:
        from .notify_queue import enqueue, online
        if not online():
            enqueue(body, title, attached, tier)
            return
    cached = apobjs.get(tier)
    objs = cached[1] if cached and cached[0] == stamp else None
    if objs is None:
        objs = {ch: _build_apobj(lines) for ch, lines in chans.items()}
        apobjs[tier] = (stamp, objs)

    # True when every service took it: apprise returns False on a failed send, it does not raise
    ok = True
    failed = []
    for ch, apobj in objs.items():
        if apobj is None:
            continue
        if ch == 'telegram':
            # Telegram is driven apart from the other services (e-mail, ...): with
            # attachments, apprise turns the text into the caption of the FIRST
            # attachment and the last message in the chat is a bare photo, so the
            # phone pop-up read "Photo" instead of the bird. Telegram therefore
            # gets the media first and the text as its own LAST message, whose
            # first line is the title (species + confidence). Owner 2026-09-30.
            # a media file that did not go (2026-10-26: a connection error on the clip while the text went out) does
            # not disable the channel: the notification reached the user; only the text decides
            if attached:
                apobj.notify(body='', title='', attach=attached)
            # plain text, escaped by apprise for Telegram's HTML (2026-11-16 review 4: a "<" or "&" in a station or
            # location name was sent as HTML, Telegram refused it and the channel was disabled)
            good = bool(apobj.notify(body=body, title=title, body_format=apprise.NotifyFormat.TEXT))
        elif attached:
            good = bool(apobj.notify(body=body, title=title, attach=attached))
        else:
            good = bool(apobj.notify(body=body, title=title))
        if not good:
            failed.append(ch)
            ok = False
    if failed:
        from .notify_queue import enqueue, online
        if not online(fresh=True):
            # the connection went down after the online check (cached for a minute): kept for later
            if queue:
                enqueue(body, title, attached, tier)
        else:
            # a failure while online is a service or setting problem: that channel is disabled until the user tests
            # it on its page and confirms it arrived (owner 2026-10-26)
            for ch in failed:
                notify_channels.disable(ch, 'failed')
    return ok


def in_quiet_hours(tier, now=None):
    # APPRISE_QUIET_START_<TIER> / _END_<TIER> (HH:MM, Settings > Notifications): no notification of that tier inside
    # the window, which may cross midnight (22:00 - 06:00); empty or equal times = no quiet hours
    conf = get_settings()
    suffix = 'RARE' if tier == 'rare' else 'NORMAL'
    start = (conf.get(f'APPRISE_QUIET_START_{suffix}') or '').strip('" ')
    end = (conf.get(f'APPRISE_QUIET_END_{suffix}') or '').strip('" ')
    try:
        s_h, s_m = (int(x) for x in start.split(':'))
        e_h, e_m = (int(x) for x in end.split(':'))
    except ValueError:
        return False
    s_min, e_min = s_h * 60 + s_m, e_h * 60 + e_m
    if s_min == e_min:
        return False
    lt = now or time.localtime()
    cur = lt.tm_hour * 60 + lt.tm_min
    return s_min <= cur < e_min if s_min < e_min else (cur >= s_min or cur < e_min)


def tier_listed(sci_name):
    # True when the species has its own line in the tiers file (an explicit choice on Species Management)
    try:
        with open(NOTIFICATION_TIERS) as f:
            return any(line.strip().partition('=')[0] == sci_name for line in f)
    except OSError:
        return False


def get_notification_tier(sci_name):
    # Species tiers set on the Species Management page: one 'Sci_Name=tier' line
    # per non-normal species (muted/rare); a species not listed gets the
    # NOTIFICATION_DEFAULT_TIER setting (normal when absent/invalid).
    try:
        with open(NOTIFICATION_TIERS) as f:
            for line in f:
                name, _, tier = line.strip().partition('=')
                if name == sci_name:
                    return tier.lower() or 'normal'
    except OSError:
        pass
    default = (get_settings().get('NOTIFICATION_DEFAULT_TIER') or 'normal').lower()
    return default if default in ('muted', 'normal', 'rare') else 'normal'


def _location_name():
    """The name of the current location, as $location shows it (the built-in ones translated)."""
    loc = locations.current(get_settings())
    loc_name = ''
    if loc:
        b = loc.get('builtin', '')
        builtin = {'home': 'Home', 'test': 'Test / Playback'}.get(b)  # the English name the data keeps until a rename
        loc_name = t({'home': 'str_home', 'test': 'str_test_playback'}[b]) if builtin and loc.get('name') == builtin else str(loc.get('name', ''))
    return loc_name


# the station's name: one function for every Python part (utils/helpers.py station_name, 2026-12-11 run 23, #165)
_station_name = station_name


def _pct(v, digits=0):
    try:
        return fmt_num(float(v) * 100, digits) + '%'  # the station locale's decimal separator (owner 2026-10-23)
    except (TypeError, ValueError):
        return '-'


def _num(v, dec):
    """A number in the station locale's format (US-17, 2026-11-16 review 4); the value as it is when it is no number."""
    try:
        return fmt_num(float(v), dec)
    except (TypeError, ValueError):
        return str(v)


def _manual_confidence(sci_name):
    """The species' own threshold from species_confidence.txt, else None."""
    manual = None
    try:
        with open(os.path.join(core.BS_LISTS, 'species_confidence.txt'), encoding='utf-8') as f:
            for line in f:
                s_name, _, value = line.strip().partition('=')
                if s_name == sci_name and value:
                    manual = float(value)
    except (OSError, ValueError):
        pass
    return manual


def _occurrence_probability(sci_name, date):
    """The location model's probability of the species in the date's week, else None."""
    prob = None
    try:
        from .rarity import get_profile
        d = datetime.datetime.strptime(str(date), '%Y-%m-%d')
        w48 = min(48, (d.month - 1) * 4 + min(4, (d.day - 1) // 7 + 1))  # the 48-week index of the location model
        series = ((get_profile() or {}).get('data') or {}).get(sci_name)
        prob = series[w48 - 1] if series else None
    except Exception:  # noqa: BLE001  any error here is logged and the station goes on
        prob = None
    return prob


def _notification_tier(sci_name, com_name, date):
    """(tier, region-rare reason) of a detection that is to be notified, None when it is not."""
    tier = get_notification_tier(sci_name)
    # muted on purpose (own line in the tiers file) = never; muted only by NOTIFICATION_DEFAULT_TIER may still be
    # promoted by region-rare below — an unexpected species is exactly the one nobody listed
    if tier == 'muted' and tier_listed(sci_name):
        return None
    # region-rare (APPRISE_NOTIFY_REGION_RARE): a species the location model does not expect here — in no week
    # (vagrant) or not now (out of season) — goes to the Rare channel with that reason, once per Repetition limit
    region_reason = None
    if tier != 'rare' and get_settings().get('APPRISE_NOTIFY_REGION_RARE') == '1':
        try:
            region_reason = region_rare_reason(sci_name, datetime.date.fromisoformat(str(date)))
        except Exception as e:  # noqa: BLE001  any error here is logged and the station goes on
            log.warning('region rarity not available: %s', e)
        if region_reason:
            if too_soon(sci_name):
                return None
            tier = 'rare'
    if tier == 'muted':
        return None
    if in_quiet_hours(tier):
        log.info('quiet hours (%s): no notification for %s', tier, com_name)
        return None

    if tier == 'rare':
        # Rare species notify on every recording file with a detection (upstream
        # apprise() dedups per file), with the audio clip attached, bypassing
        # the name filters and the per-species rate limit.
        if not (_has_config(APPRISE_CONFIG) or _has_config(APPRISE_CONFIG_RARE)):
            return None
    elif not should_notify(sci_name):
        return None
    return tier, region_reason


def _local_get(path, **kw):
    """A page of the station itself, asked on http://localhost. A station set to https only (HTTPS_ALWAYS=1) answers with a
    redirect to https://localhost, whose certificate comes from the station's own CA: followed without checking it, as it
    is this very station (2026-11-16 review 3: no photo in any notification there; as scripts/cache_warm.sh curl -L -k)."""
    import urllib3
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', urllib3.exceptions.InsecureRequestWarning)
        return requests.get('http://localhost' + path, verify=False, **kw)


def _image_url(sci_name, com_name):
    """The species photo address from the station's image API (remembered per species, by its scientific name)."""
    # remembered an hour only: the station may change from drawings to photos or back (NOW_DRAWINGS, owner 2026-11-18)
    kept = images.get(sci_name)
    if kept is None or time.monotonic() - kept[1] > 3600:
        try:
            resp = _local_get(f"/api/v1/image/{sci_name}", timeout=10)
            # 404 = the station has no picture of this species: an answer, remembered as such (an old address, e.g. a
            # drawing after the station went back to photos, was used without end and asked again at every notification)
            url = '' if resp.status_code == 404 else resp.json()['data']['image_url']
            kept = images[sci_name] = (url, time.monotonic())
        except Exception as e:  # noqa: BLE001  a network or service error of any kind: noted, the old address stays
            print("IMAGE API ERROR:", e)
    return kept[0] if kept else ""


def _attach_audio(file_path, com_name, attachments, temp_attachments):
    # Attach a temp COPY named send-timestamp + species: the raw
    # extraction name carries colons, which mail clients mangle
    # (apprise's ?name= override proved unreliable). The copy is
    # removed in the finally block of sendAppriseNotifications.
    ext = os.path.splitext(file_path)[1] or '.flac'
    stamp = time.strftime('%Y-%m-%d_%Hh%Mm%Ss')
    # ASCII-only: apprise's email plugin RFC2047-encodes the whole
    # Content-Disposition header on non-ASCII names (accented species
    # like "Pica-pau-de-cabeça-amarela") and Gmail then shows "noname".
    safe_name = unicodedata.normalize('NFKD', com_name).encode('ascii', 'ignore').decode('ascii')
    safe_name = safe_name.replace(' ', '_').replace("'", '').replace('/', '-')  # "a/b" made a folder (2026-11-16 review 4)
    named_copy = os.path.join(tempfile.gettempdir(), stamp + '_' + safe_name + ext)
    try:
        shutil.copy2(file_path, named_copy)
        temp_attachments.append(named_copy)
        attachments.append(named_copy)
    except OSError:
        attachments.append(file_path)


def _as_jpeg(path, temp_attachments):
    """A JPEG copy of the picture on a white background; the picture itself when it cannot be converted."""
    try:
        from PIL import Image  # here, not at the top: the notifications work without Pillow, with the WebP as it is
        with Image.open(path) as src:
            rgba = src.convert('RGBA')
            flat = Image.new('RGB', rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.split()[3])
        out = path[:-len('.webp')] + '.jpg'
        temp_attachments.append(out)  # before the save: one that failed half way (disk full) left the file behind
        flat.save(out, 'JPEG', quality=88)
        return out
    except Exception as e:  # noqa: BLE001  any error here is logged and the picture goes as it came
        log.warning('picture not converted to JPEG (%s): %s', path, e)
        return path


def _attach_photo(image_url, attachments, temp_attachments):
    # the photo downloaded here and attached as a file (2026-10-22): handed over as a link, Apprise encoded the
    # address again (%2C -> %252C) and Wikimedia answered 404, so the picture never came
    try:
        ua = {'User-Agent': 'BirdSuite station (+https://github.com/EvaldoOliveira/BirdSuite)'}
        if image_url.startswith('/'):
            # a picture the station keeps comes as a path of its own site (/scripts/species_image.php?...): asked there, as
            # the image API itself is (2026-11-14 review: "No scheme supplied", no picture in any notification)
            r = _local_get(image_url, timeout=15, stream=True, headers=ua)
        else:
            r = requests.get(image_url, timeout=15, stream=True, headers=ua)
        r.raise_for_status()
        kind = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        ext = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif', 'image/webp': '.webp'}.get(kind, '')
        if ext:
            fd, photo = tempfile.mkstemp(suffix=ext, prefix='birdsuite_photo_')
            temp_attachments.append(photo)  # before the download: a broken connection left the file behind
            size = 0
            with os.fdopen(fd, 'wb') as f:
                for chunk in r.iter_content(65536):
                    size += len(chunk)
                    if size > 10 * 1024 * 1024:  # a photo larger than 10 MB is left out
                        break
                    f.write(chunk)
            if size <= 10 * 1024 * 1024:
                # a WebP picture (the drawings, owner 2026-11-18) goes out as a JPEG on white: mail programs and some
                # services do not show WebP, and the drawings have a transparent background
                if ext == '.webp':
                    photo = _as_jpeg(photo, temp_attachments)
                attachments.append(photo)
    except Exception as e:  # noqa: BLE001  any error here is logged and the station goes on
        log.warning('photo not attached (%s): %s', image_url, e)


def _normal_reasons(settings_dict, sci_name, time_of_day=None, date=None, loc=None):
    """Every reason a Normal-tier detection is notified for (empty: not notified); counted on the detection's own day, at
    its own location (loc: the location id; the pages count per place, Test / Playback never counts for another one)."""
    reasons = []
    # first of today = none of today earlier than this one: every detection of the recording is in the database before
    # the notification, so a species heard twice or more in its first recording of the day had a count of 2 and was never
    # announced (2026-11-14 review)
    if settings_dict.get('APPRISE_NOTIFY_NEW_SPECIES_EACH_DAY') == "1":
        today_n = get_todays_count_for(sci_name, date, loc)
        if today_n == 1 or (today_n > 1 and time_of_day and get_todays_count_before(sci_name, time_of_day, date, loc) == 0):
            reasons.append(t('str_first_time_today'))
    if settings_dict.get('APPRISE_NOTIFY_NEW_SPECIES') == "1":
        numberDetections = get_this_weeks_count_for(sci_name, date, loc)
        if 0 < numberDetections <= 5:
            reasons.append(t('str_only_seen_times_in_last_7d', n=numberDetections))
    if not reasons and settings_dict.get('APPRISE_NOTIFY_EACH_DETECTION') == "1":
        reasons.append(t('str_detection_lc'))
    return reasons


def sendAppriseNotifications(sci_name, com_name, confidence, confidencepct, path, date, time_of_day, week, latitude, longitude,
                             cutoff, sens, overlap, file_path=""):
    # the common name is presentation only (owner 2026-11-05): looked up from the scientific name when none is given
    com_name = com_name or common_name(sci_name)
    # the location the detection was recorded at (owner 2026-10-21): $location in the texts; a text without the tag
    # gets a Location line under its first line, so every message names the place
    loc_name = _location_name()

    # the station's name (owner 2026-10-22): $station in the texts; SITE_NAME, else BirdSuite-<board's MAC> as the header shows
    station_name = _station_name()

    # the thresholds of this detection, written as on the detection lists (owner 2026-10-22): Min. Conf., Manual Conf.
    # (species_confidence.txt), Prob. (the location model's probability of occurrence this week), Min. Prob. (SF_THRESH),
    # the recording length
    conf_now = get_settings()
    pct = _pct
    manual = _manual_confidence(sci_name)
    prob = _occurrence_probability(sci_name, date)
    extra = {'conf_min_pct': pct(cutoff), 'conf_manual_pct': pct(manual) if manual is not None else t('str_none_lc'),
             'occurrence_probability': pct(prob, 1) if prob is not None else '-',
             'occurrence_probability_min': pct(_min_prob(sci_name, conf_now.get('SF_THRESH'))),
             'recording_length': f"{conf_now.get('RECORDING_LENGTH') or '-'} s"}

    def render_template(template, reason="", title=False):
        if loc_name and not title and "$location" not in template and template.strip():
            first, sep, rest = template.partition("\n")
            template = first + "\n" + t('str_location_name', name="$location") + (sep + rest if sep else "")
        # one pass over the $names (owner 2026-10-22, the names of the app's columns): a whole name is replaced, so a short
        # one never clips a longer one ($conf inside $conf_min)
        values = {
            'common_name': com_name, 'scientific_name': sci_name,
            'conf_pct': str(confidencepct), 'conf': _num(confidence, 4),
            'conf_min_pct': extra['conf_min_pct'], 'conf_min': _num(cutoff, 2),
            'conf_manual_pct': extra['conf_manual_pct'],
            'occurrence_probability': extra['occurrence_probability'],
            'occurrence_probability_min': extra['occurrence_probability_min'],
            'sigmoid_sensitivity': _num(sens, 2), 'overlap': _num(overlap, 1), 'recording_length': extra['recording_length'],
            'station': station_name, 'location': loc_name,
            'date': str(date), 'time': str(time_of_day), 'calendar_week': str(week),
            'latitude': str(latitude), 'longitude': str(longitude), 'reason': reason,
            'listen_url': listenurl, 'listen_link_markdown': friendlyurl,
            'image': '', 'audio': '',  # the photo and the clip go as attachments (US-17), the text keeps nothing
        }
        ret = re.sub(r'\$([A-Za-z][A-Za-z0-9_]*)', lambda m: values.get(m.group(1), m.group(0)), template)
        return ret

    decided = _notification_tier(sci_name, com_name, date)
    if decided is None:
        return
    tier, region_reason = decided

    settings_dict = get_settings()
    title = html.unescape(settings_dict.get('APPRISE_NOTIFICATION_TITLE') or '')
    with open(APPRISE_BODY) as f:
        body = f.read()

    if tier == 'rare':
        # Rare species may carry their own title/body; empty falls back to Normal
        rare_title = settings_dict.get('APPRISE_NOTIFICATION_TITLE_RARE')
        if rare_title:
            title = html.unescape(rare_title)
        if _has_config(APPRISE_BODY_RARE):
            with open(APPRISE_BODY_RARE) as f:
                body = f.read()

    websiteurl = settings_dict.get('BIRDNETPI_URL')
    if websiteurl is None or len(websiteurl) == 0:
        # http unless HTTPS_ALWAYS=1 (US-126, owner 2026-10-29; https everywhere from 2026-10-25)
        websiteurl = f"{'https' if str(settings_dict.get('HTTPS_ALWAYS', '0')) == '1' else 'http'}://{socket.gethostname()}.local"

    listenurl = f"{websiteurl}?filename={path}"
    friendlyurl = f"[{t('str_listen_here')}]({listenurl})"

    image_url = _image_url(sci_name, com_name) if "$image" in body else ""

    # The $audio tag in the body template is the ONLY thing that attaches the
    # detection clip — identical behavior on every tier (owner rule 2026-09-02).
    attach_audio = "$audio" in body
    temp_attachments = []

    def build_attachments():
        attachments = []
        if attach_audio and file_path and os.path.isfile(file_path):
            _attach_audio(file_path, com_name, attachments, temp_attachments)
        if image_url:
            _attach_photo(image_url, attachments, temp_attachments)
        return attachments

    try:
        if tier == 'rare':
            reason = region_reason or t('str_rare_species_lc')
            notify_body = render_template(body, reason)
            notify_title = render_template(title, reason, title=True)
            notify(notify_body, notify_title, build_attachments(), tier='rare')
            species_last_notified[sci_name] = time.monotonic()
            return

        # one message per detection with every reason that applies (owner 2026-10-22: with "each detection" on, the
        # first of the day and the infrequent ones came two or three times)
        # the detection's own location (its row; the current one when it is not found): the counts are per place
        loc = get_detection_location(path, date) if path else None
        if loc is None:
            loc = locations.current_id(settings_dict)
        reasons = _normal_reasons(settings_dict, sci_name, time_of_day, str(date) if date else None, loc)
        if reasons:
            reason = ', '.join(reasons)
            notify_body = render_template(body, reason)
            notify_title = render_template(title, reason, title=True)
            notify(notify_body, notify_title, build_attachments())
            species_last_notified[sci_name] = time.monotonic()

    finally:
        for tmp in temp_attachments:
            with contextlib.suppress(OSError):
                os.remove(tmp)

def too_soon(sci_name):
    # the Repetition limit (APPRISE_MIN_SEC_PER_SPECIES) on its own, by the scientific name (a language change keeps it)
    limit = get_settings().get('APPRISE_MIN_SEC_PER_SPECIES') or "0"
    try:
        return limit != "0" and sci_name in species_last_notified and time.monotonic() - species_last_notified[sci_name] < int(limit)
    except ValueError:
        return False


def should_notify(sci_name):
    settings_dict = get_settings()
    if not (os.path.exists(APPRISE_CONFIG) and os.path.getsize(APPRISE_CONFIG) > 0):
        return False

    # is it still too soon?
    APPRISE_MIN_SEC_PER_SPECIES = settings_dict.get('APPRISE_MIN_SEC_PER_SPECIES')
    if APPRISE_MIN_SEC_PER_SPECIES != "0" and species_last_notified.get(sci_name) is not None:
        try:
            if time.monotonic() - species_last_notified[sci_name] < int(APPRISE_MIN_SEC_PER_SPECIES):
                return False
        except Exception as e:  # noqa: BLE001  any error here is logged and the station goes on
            print("APPRISE NOTIFICATION EXCEPTION: " + str(e))
            return False

    return True


if __name__ == "__main__":
    print("notfications")
