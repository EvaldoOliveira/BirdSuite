################################################################################
# scripts/utils/classes.py - DATA CLASSES OF THE ANALYSIS
#
# PURPOSE:
#   The data classes of the analysis: Detection, ParseFileName (a recording's name into date, time and
#   location) and the 48-week calendar the location models were trained on.
#
# DEPENDENCIES:
#   - tests/helpers.py
#
# USAGE:
#   Referenced by scripts/lib/locations.php, scripts/species.py
################################################################################

import datetime
import os
import re
from zoneinfo import ZoneInfo

from tzlocal import get_localzone


def station_zone():
    """The station's time zone, read again at each call (TZ, else the /etc/localtime link): a location in another zone
    changes it while the analysis runs, and tzlocal keeps the zone it read first (2026-11-16 review 4). None when unknown."""
    tz = os.environ.get('TZ', '').lstrip(':')
    path = tz if tz.startswith('/') else (os.path.join('/usr/share/zoneinfo', tz) if tz else '/etc/localtime')
    try:
        p = os.path.realpath(path)
        return ZoneInfo(p.split('zoneinfo/', 1)[1]) if 'zoneinfo/' in p else None
    except (OSError, ValueError, KeyError):
        return None


def localize(naive, file_name=None):
    """A recording's wall time (its name) as an aware time of the station's zone. In the repeated hour of a DST end the
    two candidates are an hour apart: the one nearest to the file's own time (its mtime, the end of the recording) is
    taken; without the file, the first. The naive time comes back when the zone is unknown (2026-11-16 review 4)."""
    zone = station_zone()
    if zone is None:
        return naive
    first, second = naive.replace(tzinfo=zone, fold=0), naive.replace(tzinfo=zone, fold=1)
    if first.utcoffset() == second.utcoffset() or not file_name:
        return first
    try:
        mtime = os.path.getmtime(file_name)
    except OSError:
        return first
    return min((first, second), key=lambda a: abs(mtime - a.timestamp()))


def week48(date):
    """Week number the BirdNET location models were trained on: 4 weeks per month, 1-48
    (BirdNET-Analyzer --week, BirdNET Live GeoModel.dateTimeToWeek). Not the ISO week, which
    runs to 53 and drifts from the month; the database keeps the ISO week."""
    return (date.month - 1) * 4 + min(4, (date.day - 1) // 7 + 1)

class Detection:
    def __init__(self, file_date, start_time, stop_time, scientific_name, common_name, confidence):
        self.start = float(start_time)
        self.stop = float(stop_time)
        if file_date.tzinfo is not None:
            # counted in UTC and put back in the zone: a recording over a DST change gives its real wall time (the naive
            # sum gave 02:00:02 on a day without that hour, and the two 02:30 of a repeated hour the same offset)
            moment = (file_date.astimezone(datetime.UTC) + datetime.timedelta(seconds=self.start)).astimezone(file_date.tzinfo)
        else:
            moment = file_date + datetime.timedelta(seconds=self.start)
        self.datetime = moment.replace(tzinfo=None)  # the wall time the database keeps
        self.date = self.datetime.strftime("%Y-%m-%d")
        self.time = self.datetime.strftime("%H:%M:%S")
        # colon-free variant for FILE NAMES (colons are illegal on SMB/Windows
        # and get mangled by CIFS); the DB keeps the standard %H:%M:%S above
        self.time_safe = self.datetime.strftime("%Hh%Mm%Ss")
        self.iso8601 = moment.isoformat() if moment.tzinfo is not None else moment.astimezone(get_localzone()).isoformat()
        off = moment.strftime('%z') if moment.tzinfo is not None else ''
        self.utc_offset = f'{off[:3]}:{off[3:]}' if off else ''  # this moment's own offset (utils/reporting.py scene_values)
        self.week = self.datetime.isocalendar()[1]
        self.confidence = round(float(confidence), 4)
        self.confidence_pct = round(self.confidence * 100)
        self.species = scientific_name
        self.scientific_name = scientific_name
        self.common_name = common_name
        self.common_name_safe = self.common_name.replace("'", "").replace(" ", "_")
        # the clip's folder and the start of its name: the scientific name only (owner 2026-10-24: the common name
        # depends on the language): By_Date/<date>/<Sci_safe>/<Sci_safe>-... (helpers.py species_folder)
        self.clip_folder = self.scientific_name.replace("'", "").replace(" ", "_")
        self.clip_prefix = self.clip_folder
        self.file_name_extr = None
        # the sound type a module's model gave and its score (lib/modules.php); None for the other models
        self.sound_type = None
        self.type_conf = None

    def __str__(self):
        return f'Detection({self.species}, {self.common_name}, {self.confidence}, {self.iso8601})'


class ParseFileName:
    def __init__(self, file_name):
        self.file_name = file_name
        name = os.path.splitext(os.path.basename(file_name))[0]
        date_created = re.search('^[0-9]+-[0-9]+-[0-9]+', name).group()
        # accepts both 14:13:09 (legacy) and 14h13m09s (colon-free) names,
        # anywhere in the name (new format: <date>_<time>-birdnet)
        time_created = re.search('[0-9]+h[0-9]+m[0-9]+s|[0-9]+:[0-9]+:[0-9]+', name).group()
        time_norm = re.sub('[hm]', ':', time_created).rstrip('s')
        self.file_date = localize(datetime.datetime.strptime(f'{date_created}T{time_norm}', "%Y-%m-%dT%H:%M:%S"), file_name)
        self.root = name

        ident_match = re.search("RTSP_[0-9]+-", file_name)
        self.RTSP_id = ident_match.group() if ident_match is not None else ""

    @property
    def iso8601(self):
        current_iso8601 = (self.file_date if self.file_date.tzinfo is not None else self.file_date.astimezone(get_localzone())).isoformat()
        return current_iso8601

    @property
    def week(self):
        week = self.file_date.isocalendar()[1]
        return week

    @property
    def week48(self):
        return week48(self.file_date)
