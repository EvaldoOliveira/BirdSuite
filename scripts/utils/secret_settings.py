################################################################################
# scripts/utils/secret_settings.py - THE ONE LIST OF SECRET SETTINGS
#
# PURPOSE:
#   The settings whose values never leave the station in a report and never enter the settings history (owner
#   2026-12-12, #134: the station report and the settings history had a list each, and they disagreed). One list, with
#   everything either of them hid: passwords, tokens, keys, notification addresses and chat ids, e-mail, the BirdWeather
#   id, the web server's user, the camera address (RTSP_STREAM often carries its user and password), every URL and
#   link (HEARTBEAT_URL carries its key), and the address of the central sound repository (SOUND_REPO_REMOTE).
#   A name is matched anywhere and without case, so a new setting named like these is hidden from the start.
#
# DEPENDENCIES:
#   - scripts/utils/secret_settings.txt (the pattern)
#
# USAGE:
#   from utils.secret_settings import is_secret; is_secret('APPRISE_URL') -> True
#   Referenced by scripts/utils/reporting.py (the scenario of each detection) and scripts/settings_history.py;
#   the same pattern is read by scripts/lib/settings.php secret_setting() and scripts/install_firstrun.sh
################################################################################
"""The one list of secret settings (#134): their values never leave the station and never enter the history."""
import os
import re

# the pattern lives in secret_settings.txt beside this file, read by the PHP pages and the installer too
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'secret_settings.txt'), encoding='utf-8') as _f:
    SECRET_SETTINGS = re.compile(next(line.strip() for line in _f if line.strip() and not line.startswith('#')), re.I)


def is_secret(key):
    """True when the setting's value is a secret (or may hold one)."""
    return bool(SECRET_SETTINGS.search(key or ''))
