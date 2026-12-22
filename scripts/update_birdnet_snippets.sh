#!/usr/bin/env bash
################################################################################
# scripts/update_birdnet_snippets.sh - THE UPDATE STEPS, AS ROOT
#
# PURPOSE:
#   The system steps: what only root can put into the system (owner 2026-11-15: root works only at the installation,
#   an update runs without root). The root helpers and the sudo rule, the PHP pool, the hardening, the system packages,
#   the cron lines, the units and their sandboxing, the udev rules, ownership and permissions. Run by hand, with root,
#   when an update says that the new version changed those files (scripts/system_fingerprint.sh):
#     sudo ~/BirdSuite/scripts/update_birdnet_snippets.sh
#   It runs from the station's program folder: whoever types the command with root trusts that folder, as at the
#   installation. At the end the steps of the station user (update_user_steps.sh) run as that user.
#
# DEPENDENCIES:
#   - scripts/install_helpers.sh
#   - scripts/paths.sh
#   - scripts/update_user_steps.sh
#   - scripts/system_fingerprint.sh
#   - newinstaller.sh
#
# USAGE:
#   sudo scripts/update_birdnet_snippets.sh
#   Referenced by scripts/update_user_steps.sh, scripts/system_fingerprint.sh, scripts/status.php
################################################################################

set -x
# Update BirdSuite
trap 'exit 1' SIGINT SIGHUP
# the station user: root's own record of the installation, else the owner of the program folder this file is in; root
# never takes it from the settings
if [ "$(id -u)" -ne 0 ]; then
	echo "the system steps need root: sudo $(readlink -f "${BASH_SOURCE[0]}")"
	exit 1
fi
BIRDNET_USER=$(cat /usr/local/lib/birdsuite/station_user 2>/dev/null)
[ -n "$BIRDNET_USER" ] || BIRDNET_USER=$(stat -c %U "$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")")
if [ -z "$BIRDNET_USER" ] || [ "$BIRDNET_USER" = root ] || ! HOME=$(getent passwd "$BIRDNET_USER" | cut -d: -f6) || [ -z "$HOME" ]; then
	echo "the station user is unknown"
	exit 1
fi
echo "BIRDNET_USER: ${BIRDNET_USER}"
USER=$BIRDNET_USER
export BS_HOME=$HOME
# the settings are read with the trace off: it wrote the stream password, the web password's hash and the API keys
# into the update log, which the log export hands out (2026-11-19 sweep)
{ set +x; } 2> /dev/null
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
set -x
# the code root runs is this file's own folder, the station's program folder (run by hand, as the installer)
my_dir=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
source "$my_dir/install_helpers.sh"
# root writes into the settings and the station's templates/ below: never through a link the station user could point
# anywhere (a link there is not something BirdSuite makes)
if [ -L "$BS_CONF" ] || [ -L "$BS_CONFIG" ] || [ -L "$BS_TEMPLATES" ] || [ -L "$BS_PROG" ]; then
	echo "the settings, config/, templates/ or the program folder is a link: the update stops (remove the link, then update again)"
	exit 1
fi
find "$BS_TEMPLATES" -maxdepth 1 -type l -delete 2>/dev/null
# the unit files older installers made in the station's templates/ (the units come from templates/units now); a file
# this version ships there (the avahi service) stays
for t in "$BS_TEMPLATES"/*.service "$BS_TEMPLATES"/*.mount "$BS_TEMPLATES"/*.timer "$BS_TEMPLATES"/*.path; do
	[ -f "$t" ] && [ ! -e "$BS_TPL/$(basename "$t")" ] && rm -f "$t"
done

# least privilege helpers (owner 2026-10-23): the named root steps of the station (birdsuite-svc, birdsuite-root) and
# the core definitions they read, copied root-owned on every update so the station user cannot change them; the sudo rule
install_root_helpers
# the installer's own rule of every command without the password, left by an installation that did not reach its end:
# the station keeps only the rule of the two helpers
rm -f "/etc/sudoers.d/zz-birdsuite-${USER}-nopasswd"
# the pages as the station user and no sudo rule for the web server (a station installed before 2026-10-23 is brought in line)
install_php_pool
# the hardening is optional (scripts/harden.sh, owner 2026-12-13): only the parts the station has are refreshed, so an
# update never hardens a station whose owner did not choose it
[ -f /etc/ssh/sshd_config.d/50-birdsuite.conf ] && install_ssh_hardening
[ -f /etc/modprobe.d/birdsuite-unused-protocols.conf ] && install_extra_hardening
# the phone finds the station over Bluetooth quickly (#167)
install_ble_advertising
# the automatic updates: refreshed where the station turned them on (its package, not one the machine already had)
if dpkg -s unattended-upgrades > /dev/null 2>&1 && ! bs_had_package unattended-upgrades; then install_unattended_upgrades; fi
# the station user's tools by name for its cron lines and units (run as that user; root never calls them by these links);
# a link left by an older version that points to nothing in the station user's home goes
install_script_links
for l in "$BS_BIN"/*; do
	[ -L "$l" ] && [ ! -e "$l" ] && [[ $(readlink "$l") == "$BS_HOME"/* ]] && rm -f "$l"
done
systemctl daemon-reload
install_polkit_rule
# Icecast's relay and admin passwords no longer the stream's source password (2026-11-17 review 4, T1-S05); the stream
# reconnects by itself after the restart
icecast_own_passwords && systemctl try-restart "$BS_SVC_ICECAST.service"
# Sets proper permissions and ownership
find "$BS_PROG" "$BS_RECS" -type f ! -perm -g+wr -exec chmod g+wr {} + 2>/dev/null
find "$BS_PROG" "$BS_RECS" -not -user $USER -execdir sudo -E chown $USER:$USER {} \+
# nothing writable by every account (2026-10-23 security run: every file was a+w, also the scripts two services run as
# root); the web server (caddy) is in the station user's group, so group write is enough for the pages
find "$BS_PROG" "$BS_RECS" -path "$BS_VENV" -prune -o -perm /o=w ! -type l -exec chmod g+rwX,o-w {} + 2>/dev/null
chmod g+r $HOME
# the program folder entered by the web server (a station installed on 2026-11-03 got it u=rwx,g=rw: pages without
# pictures, stylesheets or scripts; newinstaller.sh)
chmod g+rx "$BS_PROG"
# the named users and their password hashes stay the station user's own (#136, US-56: 0600): the group write above,
# which the pages need on the rest of config/, made it readable by the web server
# (as the station user, never as root: a link put in its place would send root's chmod to a system file)
[ -f "$BS_CONFIG/users.json" ] && [ ! -L "$BS_CONFIG/users.json" ] && runuser -u "$USER" -- chmod u=rw,go= "$BS_CONFIG/users.json"

# remove world-writable perms
chmod -R o-w "$BS_TEMPLATES"/*

APT_UPDATED=0
# what did not work in this run (2026-11-19 sweep: the steps were recorded as done whatever failed, e.g. the packages
# on a station without internet, so Status stopped asking and no later update tried again)
steps_failed=

ensure_apt_updated () {
	[[ $APT_UPDATED != "UPDATED" ]] && apt-get update && APT_UPDATED="UPDATED"
}


# update snippets below
# the database's folder hands its group to the files SQLite creates in it (2026-10-29: on a station whose web pages run as
# another user, caddy, the -shm and -wal files came out caddy's; the analysis and Optimise, as the station user, got
# "attempt to write a readonly database"); the web user is in the station user's group, so both keep writing
if [ -d "$BS_DATA" ]; then
	chmod g+s "$BS_DATA"
	# never through a link (2026-11-14 review: chgrp and chmod follow one, and the station user could name any file
	# of the system birds.db-x)
	for f in "$BS_DATA"/birds.db*; do
		[ -f "$f" ] && [ ! -L "$f" ] || continue
		chgrp -h "$(stat -c %G "$BS_DATA")" "$f" 2>/dev/null || true
		chmod g+rw "$f" 2>/dev/null || true
	done
fi
# the locations file is the station user's
[ -d "$BS_LOCATIONS" ] && chown -R "$(stat -c %U:%G "$BS_CONFIG")" "$BS_LOCATIONS"
if ! which inotifywait &>/dev/null;then
	ensure_apt_updated
	apt-get -y install inotify-tools
	which inotifywait &> /dev/null || steps_failed="$steps_failed inotify-tools"
fi
# rclone: the upload of the BirdSuiteNest contribution (US-18, sound_repo_upload.sh)
if ! which rclone &>/dev/null; then
	ensure_apt_updated
	apt-get -y install rclone
	which rclone &> /dev/null || steps_failed="$steps_failed rclone"
fi
# the compressors of the backups (owner 2026-11-08): settings .tar.xz, detections .tar.zst
if ! which xz &>/dev/null || ! which zstd &>/dev/null; then
	ensure_apt_updated
	apt-get -y install xz-utils zstd
	{ which xz &> /dev/null && which zstd &> /dev/null; } || steps_failed="$steps_failed xz-utils/zstd"
fi

if ! [ -L /etc/avahi/services/http.service ];then
	# symbolic link does not work here, so just copy
	cp -f "$BS_TPL/http.service" /etc/avahi/services/
	systemctl restart avahi-daemon.service
fi

# the station's cron lines = the templates/*.cron of this version (install_helpers.sh install_cron)
install_cron

# the system in step with what this version ships (owner 2026-11-02, install_helpers.sh): the station's systemd units
# are the templates/units of this version (a unit no longer shipped is stopped, disabled and removed, a new one
# installed; a renamed unit keeps the state of the one it replaces), root-owned copies; the udev rules of templates/udev
# (its exit code says only whether a unit changed; a template it refused keeps the old unit and is a step that failed)
units_out=$(install_units --start) || true
[ -n "$units_out" ] && printf '%s\n' "$units_out"
case "$units_out" in *"unit template refused"*) steps_failed="$steps_failed units" ;; esac
apply_ramdisk_policy
install_udev_rules
# the services' systemd sandboxing (install_helpers.sh, 2026-10-23 run 3): written or refreshed; the reload and the
# restart below apply it
if install_unit_hardening; then
	echo "systemd: service sandboxing updated"
	# the restart below covers the recording chain only: the field, Bluetooth, terminal and files services take a new
	# sandbox only when restarted (bug #61: they kept running without it); try-restart leaves a stopped one stopped
	systemctl daemon-reload
	systemctl try-restart "$BS_SVC_FIELD.service" "$BS_SVC_BLE.service" "$BS_SVC_TERMINAL.service" "$BS_SVC_FILES.service" 2> /dev/null || true
fi

# the firewall rules follow their template (2026-11-19 sweep: copied once at installation, so a fix of the template,
# such as the station WiFi's 10.42.0.0/16 of 2026-11-14, never reached a station already installed); only where the
# firewall was installed, and the new rules are checked before they replace the old
if [ -f /etc/birdsuite-firewall.nft ] && ! cmp -s "$my_dir/../templates/birdsuite-firewall.nft" /etc/birdsuite-firewall.nft; then
	if nft -c -f "$my_dir/../templates/birdsuite-firewall.nft" 2> /dev/null; then
		# the rules in use are kept beside the new ones (a port the owner added by hand is found there), and a firewall
		# the owner switched off stays off: only a running one loads the new rules
		cp -p /etc/birdsuite-firewall.nft "/etc/birdsuite-firewall.nft.before-$(date +%Y-%m-%d)"
		install -o root -g root -m 0644 "$my_dir/../templates/birdsuite-firewall.nft" /etc/birdsuite-firewall.nft
		if systemctl is-active --quiet birdsuite-firewall.service; then systemctl reload birdsuite-firewall.service 2> /dev/null || true; fi
	else
		echo "the new firewall rules did not pass the check: the old ones stay" >&2
	fi
fi

# update snippets above

systemctl daemon-reload
# what was installed now, for the updates to compare with (scripts/system_fingerprint.sh): root's own record; not when
# a step failed, so that Status keeps asking and the next run tries again
if [ -z "$steps_failed" ]; then
	record_system_steps
else
	echo "System steps NOT recorded as done, these failed:$steps_failed. Run this script again (with internet for the packages)." >&2
fi
# then the steps of the station user (packages, settings, database, web server configuration, restart), as that user
# (the working copy's: run from root's copy by a station's older helper, that copy's own would take itself for the program
# folder, sudo drops BS_HOME; 2026-11-16 review 3)
exec sudo -u "$USER" -H "$BS_SCRIPTS/update_user_steps.sh"
