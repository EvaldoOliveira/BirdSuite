#!/usr/bin/env bash
################################################################################
# scripts/factory_settings.sh - FACTORY SETTINGS
#
# PURPOSE:
#   Factory settings (owner 2026-10-24, Data › Backup/Import › Danger zone): the settings go back to the
#   factory defaults, after a settings backup (backup_data.sh -m settings) saved in
#   ~/BirdSuite-Backup/config/settings-<time>.tar.xz, which Data › Backup/Import (Backup Settings) offers to download and Restore
#   settings takes back. Every key of config/factory_defaults.conf takes its default value; the station's own
#   keys stay (name, coordinates, passwords, paths, Common name Language, update branch), as do the
#   detections, the recordings, the locations, the species lists and the notifications.
#
# DEPENDENCIES:
#   - scripts/backup_data.sh
#   - scripts/paths.sh
#   - scripts/restart_services.sh
#
# USAGE:
#   bash scripts/factory_settings.sh
#   Referenced by homepage/views.php, scripts/danger_run.php, scripts/station_backup.php
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
# as the station user (the page runs it as the web server's user)
if [ "$(id -un)" != "$BIRDNET_USER" ]; then exec sudo -n -u "$BIRDNET_USER" "$(readlink -f "$0")" "$@"; fi
set -e
my_dir=$BS_SCRIPTS
dir=$BS_BACKUPS_CONFIG
mkdir -p "$dir"
f=$dir/settings-$(date +%Y%m%dT%H%M%S).tar.xz
echo "Saving the settings to $f"
"$my_dir/backup_data.sh" -a backup -m settings -f "$f"
echo "Setting the factory defaults"
python3 - "$BS_DEFAULTS" "$BS_CONF" << 'PY'
import re, sys
defaults, conf = sys.argv[1], sys.argv[2]
key = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)=')
vals = {}
for line in open(defaults, encoding='utf-8'):
    m = key.match(line)
    if m:
        vals[m.group(1)] = line.rstrip('\n')
out, seen = [], set()
for line in open(conf, encoding='utf-8'):
    m = key.match(line)
    if m and m.group(1) in vals:
        out.append(vals[m.group(1)] + '\n')
        seen.add(m.group(1))
    else:
        out.append(line)
out += [v + '\n' for k, v in vals.items() if k not in seen]
open(conf + '.tmp', 'w', encoding='utf-8').writelines(out)
PY
mv "$BS_CONF.tmp" "$BS_CONF"
# the web server takes the factory web login, access and https settings (2026-11-16 review 3: it kept the ones of before,
# so an open station stayed open, or https stayed on, while the settings said otherwise)
sudo -n "$BS_ROOT_HELPER" caddyfile > /dev/null 2>&1 || echo "The web server configuration could not be written again"
echo "Restarting services"
"$my_dir/restart_services.sh" > /dev/null 2>&1 || true
echo "Factory settings done. The former settings: $f"
