#!/usr/bin/env bash
################################################################################
# scripts/prepare_image.sh - PREPARE THIS STATION'S SD CARD TO BE CLONED FOR A FLEET
#
# PURPOSE:
#   Prepare this station's SD card to be cloned for a fleet (US-120, owner 2026-10-20).
#   Run on a working station, as its user, then shut down and copy the card. Every clone starts as a new
#   station: - identity cleared: station name empty (each board shows BirdSuite-<its MAC>), location list
#   reset (Home), hostname 'birdsuite' (each board renames itself birdsuite-<its whole MAC>), SSH host keys
#   and machine-id regenerated - data cleared: detections, reviews, removed detections, clips, recordings,
#   station list, queues, logs - the first-run setup pending again (firstrun_pending): the station WiFi comes
#   up until the setup is done - field access set: the fleet phone hotspot (name + password asked here, lowest
#   priority) and the station WiFi password (each board names it BirdSuite-<its whole MAC>); then print the QR
#   label on each station - kept: the model, the settings (thresholds, species lists,
#   include/exclude/whitelist), unless asked otherwise Options: --dry-run (show, change nothing)  --yes (no
#   confirmation)  --keep-wifi (keep this card's known WiFis) --keep-notifications (keep apprise targets)
#   --keep-password (keep the web password)
#
# DEPENDENCIES:
#   - scripts/core.sh
#   - scripts/field_net.py
#   - scripts/utils/token_store.py
#
# USAGE:
#   bash scripts/prepare_image.sh
################################################################################

set -e
DRY=0; YES=0; KEEP_WIFI=0; KEEP_NOTIF=0; KEEP_PWD=0
for a in "$@"; do
	case "$a" in
		--dry-run) DRY=1 ;; --yes) YES=1 ;; --keep-wifi) KEEP_WIFI=1 ;; --keep-notifications) KEEP_NOTIF=1 ;; --keep-password) KEEP_PWD=1 ;;
		# the banner above as the help, whatever its length (2026-11-14 review: fixed line numbers cut it short)
		*) awk 'NR > 2 && /^####/ { exit } NR > 2' "$0"; exit 2 ;;
	esac
done
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/core.sh"
HERE=$BS_PROG
CONF=$BS_CONF
run() { if [ "$DRY" = 1 ]; then echo "  would: $*"; else eval "$@"; fi; }

echo "Preparing $(hostname) for cloning$( [ "$DRY" = 1 ] && echo ' (dry run: nothing changes)')"
if [ "$DRY" = 0 ] && [ "$YES" = 0 ]; then
	echo "This ERASES every detection, clip and recording of this station and its identity."
	read -r -p "Type PREPARE to go on: " ok
	[ "$ok" = "PREPARE" ] || { echo "Stopped."; exit 1; }
fi

# field access for the fleet
if [ "$DRY" = 0 ]; then
	read -r -p "Fleet phone hotspot name [BirdSuite]: " FLEET_SSID; FLEET_SSID=${FLEET_SSID:-BirdSuite}
	read -r -s -p "Fleet phone hotspot password (8-63 characters): " FLEET_PSK; echo
	read -r -s -p "Station WiFi password (8-63, empty = the same): " AP_PSK; echo
	AP_PSK=${AP_PSK:-$FLEET_PSK}
	printf '%s\n' "$FLEET_PSK" | sudo python3 "$HERE/scripts/field_net.py" set-fleet "$FLEET_SSID" > /dev/null
	printf '%s\n' "$AP_PSK" | sudo python3 "$HERE/scripts/field_net.py" set-ap > /dev/null
	echo "  fleet hotspot '$FLEET_SSID' and station WiFi password set"
else
	echo "  would: ask the fleet hotspot name/password and the station WiFi password (scripts/field_net.py set-fleet / set-ap)"
fi
if [ "$KEEP_WIFI" = 0 ]; then
	nmcli -t -f NAME,TYPE connection show | while IFS=: read -r name type; do
		[ "$type" = "802-11-wireless" ] || continue
		case "$name" in birdsuite-fleet|birdsuite-ap) continue ;; esac
		# %q: a WiFi name with an apostrophe (John's iPhone) broke the command and stopped the whole run (2026-11-14 review)
		run "sudo nmcli connection delete $(printf '%q' "$name") > /dev/null"
	done
fi

echo "Stopping the station"
for s in "$BS_SVC_RECORDING" "$BS_SVC_ANALYSIS" "$BS_SVC_SPECTROGRAM" "$BS_SVC_LIVESTREAM" "$BS_SVC_BLE" "$BS_SVC_FIELD"; do
	run "sudo systemctl stop $s.service 2> /dev/null || true"
done

echo "Clearing data"
run "sqlite3 '$HERE/config/data/birds.db' 'DELETE FROM detections; VACUUM;'"
for t in detection_reviews deleted_detections; do
	run "sqlite3 '$HERE/config/data/birds.db' \"DELETE FROM $t;\" 2> /dev/null || true"
done
[ -f "$HERE/config/data/birds_shadow.db" ] && run "sqlite3 '$HERE/config/data/birds_shadow.db' 'DELETE FROM detections; VACUUM;' 2> /dev/null || true"
# (StreamData may be a link to the RAM drive since 2026-11-17: "dir/" makes find go into it)
for d in "$BS_BY_DATE" "$BS_REMOVED" "$BS_STREAMDATA" "$BS_PROCESSED" "$BS_RECS/External"; do
	[ -d "$d" ] && run "find '$d/' -mindepth 1 -delete"
done
for f in config/stations.json config/locations state/location_job.json state/location_switch.json state/notify_queue.jsonl state/notify_queue.jsonl.sending state/notify_queue.jsonl.retry \
				 state/mic_reconnected.json state/.mic_removed state/location_check.json state/last_backup state/last_backup_detections \
				 state/recording_watchdog.json analyzing_now.txt; do
	[ -e "$HERE/$f" ] && run "rm -rf '$HERE/$f'"
done
# the confirmed species are this station's: emptied
[ -f "$HERE/config/species_lists/confirmed_species_list.txt" ] && run ": > '$HERE/config/species_lists/confirmed_species_list.txt'"
[ "$KEEP_NOTIF" = 0 ] && for f in apprise.txt apprise-rare.txt apprise-tokens.txt telegram_groups.json; do [ -e "$HERE/config/notifications/$f" ] && run ": > '$HERE/config/notifications/$f'"; done  # the bot token and the app password too
[ "$KEEP_NOTIF" = 0 ] && [ -e "$HERE/state/apprise-tokens.keep" ] && run "rm -f '$HERE/state/apprise-tokens.keep'"  # their kept copy (utils/token_store.py) would put them back

echo "Clearing the identity"
run "sudo sed -i 's/^SITE_NAME=.*/SITE_NAME=\"\"/' $CONF"
[ "$KEEP_PWD" = 0 ] && run "sudo sed -i 's/^CADDY_PWD=.*/CADDY_PWD=\"\"/' $CONF"
# the other web accounts (Station › Access, users: config/users.json) are web passwords as well, and the BirdWeather id is this
# station's own token: every clone posted as this station (2026-11-16 review 3)
[ "$KEEP_PWD" = 0 ] && [ -e "$HERE/config/users.json" ] && run "rm -f '$HERE/config/users.json'"
run "sudo sed -i 's/^BIRDWEATHER_ID=.*/BIRDWEATHER_ID=/' $CONF"
# the web server takes the cleared login (2026-11-16 review 3: it kept this station's password, which the clones then
# asked for, while their settings had none)
run "sudo -n $BS_ROOT_HELPER caddyfile > /dev/null 2>&1 || echo '  the web server configuration could not be written again'"
run "mkdir -p '$HERE/state' && touch '$HERE/state/firstrun_pending'"
# the old name read before it changes (2026-11-14 review: read after, /etc/hosts kept the old name)
old_host=$(hostname)
run "sudo hostnamectl set-hostname birdsuite"
run "sudo sed -i 's/\\b${old_host}\\b/birdsuite/g' /etc/hosts"
run "sudo rm -f /etc/ssh/ssh_host_*"
if systemctl list-unit-files regenerate_ssh_host_keys.service > /dev/null 2>&1; then
	run "sudo systemctl enable regenerate_ssh_host_keys.service"
else
	# no Raspberry Pi OS helper: new keys at the next boot
	run "printf '[Unit]\nDescription=New SSH host keys (cloned card)\nBefore=ssh.service\nConditionPathExistsGlob=!/etc/ssh/ssh_host_*_key\n[Service]\nType=oneshot\nExecStart=/usr/bin/ssh-keygen -A\n[Install]\nWantedBy=multi-user.target\n' | sudo tee /etc/systemd/system/birdsuite-sshkeys.service > /dev/null && sudo systemctl enable birdsuite-sshkeys.service"
fi
run "sudo truncate -s 0 /etc/machine-id && sudo rm -f /var/lib/dbus/machine-id"

echo "Clearing logs"
run "sudo journalctl --rotate > /dev/null 2>&1 && sudo journalctl --vacuum-time=1s > /dev/null 2>&1 || true"
run "rm -f '$HERE'/*.log 2> /dev/null || true"
run "history -c 2> /dev/null || true; rm -f '$HOME/.bash_history'"

echo
echo "Done$( [ "$DRY" = 1 ] && echo ' (dry run)'). Now: sudo shutdown -h now — then copy this card. Each clone comes up as"
echo "BirdSuite-<its MAC> at Home, with its station WiFi on until the setup is done; print its QR label in Station › Network."
