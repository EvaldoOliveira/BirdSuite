#!/usr/bin/env bash
################################################################################
# scripts/backup_data.sh - BACKUP AND RESTORE A BIRDSUITE STATION
#
# PURPOSE:
#   Backup and restore a BirdSuite station (owner 2026-10-22): the archive holds the folder config/ (settings,
#   species lists, notifications, locations, the database, the station layer) and, in full mode, the audio
#   (the data folder's Extracted/By_Date). -m settings (owner 2026-10-24, Data › Backup/Import › Settings):
#   config/ without the database (the detections go by Backup / Export). Not saved: state/ (running state) and
#   config/factory_defaults.conf (it ships with the program). A restore replaces config/ (and the audio when
#   the archive has it); an archive without the database keeps the station's own. A restore ends the first-run
#   wizard (state/firstrun_pending removed). The archive is a tar compressed with xz at its best (-9e, owner
#   2026-11-08: backups always compressed, tar kept for the permissions, the links and the streamed restore);
#   a restore takes a .tar.xz or an older plain .tar, from a file or from stdin.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/install_language_label.sh
#   - scripts/createdb.sh
#   - scripts/restart_services.sh
#   - scripts/stop_core_services.sh
#
# USAGE:
#   bash scripts/backup_data.sh
#   Referenced by scripts/backup.php, scripts/doctor.php, scripts/factory_settings.sh, scripts/restore.php
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
my_dir=$BS_SCRIPTS

if [ "$EUID" == 0 ]
	then echo "Please run as a non-root user."
	exit
fi

usage() { echo "Usage: $0 -a backup|restore|size -f <backup_file> [-m full|config|settings]" 1>&2; exit 1; }

unset -v ACTION
unset -v ARCHIVE
unset -v QUIET
MODE=full
while getopts "a:f:m:" o; do
	case "${o}" in
		a)
			ACTION=${OPTARG}
			[ "$ACTION" == "backup" ] || [ "$ACTION" == "restore" ] || [ "$ACTION" == "size" ] || usage
			;;
		f)
			ARCHIVE=${OPTARG}
			;;
		m)
			MODE=${OPTARG}
			[ "$MODE" == "full" ] || [ "$MODE" == "config" ] || [ "$MODE" == "settings" ] || usage
			;;
		*)
			usage
			;;
	esac
done

[ -z "$ACTION" ] && usage && exit 1
if [ "$ACTION" != "size" ]; then
	[ -z "$ARCHIVE" ] && usage && exit 1
	[ "$ARCHIVE" == '-' ] && [ "$ACTION" == "backup" ] && QUIET=1
fi

MEG=1048576
UNPACK="$BS_RECS/tmp"
EXTRACTED_DIR="$BS_EXTRACTED"
AUDIO=(By_Date)

log() {
	# always 0: as the last command of backup() its status is the script's (Gitea #105: the silent stdout mode, the web
	# download, ended with 1 and every settings backup was logged as interrupted)
	[ -z "$QUIET" ] && echo "$1"
	return 0
}

# the parts of the archive: config/ always, the audio in full mode
parts() {
	echo "$BS_CONFIG"
	if [ "$MODE" == "full" ]; then
		for a in "${AUDIO[@]}"; do [ -e "$EXTRACTED_DIR/$a" ] && echo "$EXTRACTED_DIR/$a"; done
	fi
}

backup_check() {
	[ -f "$BS_CONF" ] || { echo "No settings file $BS_CONF: nothing to back up"; exit 1; }
	if [ "$ARCHIVE" != '-' ]; then
		[ -f "$ARCHIVE" ] && echo "$ARCHIVE already exists" && exit 1
		estimated_backup_size
		AVAILABLE=$(df --output=avail --block-size=1 "$(dirname "$ARCHIVE")" | grep '[[:digit:]]')
		log "Estimated space needed: $((ESTIMATED / MEG))M ($ESTIMATED), space available: $((AVAILABLE / MEG))M ($AVAILABLE)"
		[ "$ESTIMATED" -gt "$AVAILABLE" ] && echo "Not enough space available on $(dirname "$ARCHIVE")" && exit 1
	fi
}

backup() {
	log "Starting backup ($MODE), this might take a while"
	# the database through SQLite's own backup: a consistent copy while the station runs
	local snap
	# on the data disk, not in /tmp: that is memory on a Pi (half the RAM), and a large database did not fit there or took
	# the memory from the analysis (2026-11-19 sweep)
	# a folder of its own beside the recordings, never inside the restore's $BS_RECS/tmp, which a restore clears whole
	# one a backup that was killed (kill -9, a power cut) left there, a day old, goes first: nothing else clears it
	find "$BS_RECS" -maxdepth 1 -type d -name '.backup-snap.*' -mmin +1440 -exec rm -rf {} + 2> /dev/null || true
	snap=$(mktemp -d "$BS_RECS/.backup-snap.XXXXXX")
	# stopped half way (2026-11-14 review: the database copy stayed in /tmp, the RAM drive, and the cut archive stayed in
	# the backups folder looking like a backup; the trap of the restore below restarted the services for a backup)
	trap 'rm -rf "$snap"; [ "$ARCHIVE" != "-" ] && rm -f "$ARCHIVE"; exit 1' SIGINT SIGTERM SIGABRT SIGHUP SIGPIPE
	# messages to stderr: with -f - the archive itself goes to stdout (the web download)
	if [ "$MODE" == "settings" ]; then
		: > "$snap/.settings"
	else
		sqlite3 "$BS_DB" ".backup '$snap/birds.db'" || { rm -rf "$snap"; echo "Database copy failed" >&2; exit 1; }
		# the second model's database (2026-12-11 run 23, #132), copied the same way when there is one
		if [ -f "$BS_SHADOW_DB" ]; then
			sqlite3 "$BS_SHADOW_DB" ".backup '$snap/birds_shadow.db'" || { rm -rf "$snap"; echo "Database copy failed" >&2; exit 1; }
		fi
	fi
	# --hard-dereference: files are stored as themselves, never as hard links (2026-10-23 test restore: a clip written while
	# the backup ran reused the inode of a settings file rewritten meanwhile, tar stored it as a link to that file and the
	# clip was lost on a partial restore)
	local args=(--create --hard-dereference -f - --exclude=config/factory_defaults.conf --exclude='config/data/birds.db*' --exclude='config/data/birds_shadow.db*')
	if [ "$MODE" == "settings" ]; then
		args+=(--exclude='config/data' -C "$BS_PROG" config)
	else
		args+=(-C "$BS_PROG" config -C "$snap" --transform 's|^\(birds\(_shadow\)\?\.db\)$|config/data/\1|' birds.db)
		[ -f "$snap/birds_shadow.db" ] && args+=(birds_shadow.db)
	fi
	if [ "$MODE" == "full" ]; then
		for a in "${AUDIO[@]}"; do [ -e "$EXTRACTED_DIR/$a" ] && args+=(-C "$EXTRACTED_DIR" "$a"); done
	fi
	# the data of the installed modules (scripts/modules/<id>/backup.sh export <folder>: what it keeps, put there by the
	# module itself, linked rather than copied where it can), beside config/ in the archive as modules/<id>/
	if [ "$MODE" != "settings" ]; then
		local mb
		# Create model (part of the program since 2026-12-21) in the same place as the old module's: modules/create_model/
		mkdir -p "$snap/modules/create_model"
		bash "$BS_SCRIPTS/create_model_backup.sh" export "$snap/modules/create_model" >&2 || log "The data of Create model was left out"
		for mb in "$BS_SCRIPTS"/modules/*/backup.sh; do
			[ -f "$mb" ] || continue
			[ "$(basename "$(dirname "$mb")")" = create_model ] && continue
			mkdir -p "$snap/modules/$(basename "$(dirname "$mb")")"
			bash "$mb" export "$snap/modules/$(basename "$(dirname "$mb")")" >&2 || log "The data of module $(basename "$(dirname "$mb")") was left out"
		done
		[ -d "$snap/modules" ] && args+=(-C "$snap" modules)
	fi
	# compressed at xz's best (-9e); every core (-T0: a big archive is split in blocks), at most half the memory (a small
	# Pi lowers the level by itself rather than fail)
	local out=/dev/stdout
	[ "$ARCHIVE" != '-' ] && out=$ARCHIVE
	tar "${args[@]}" | xz -9e -T0 --memlimit-compress=50% > "$out"
	local st=("${PIPESTATUS[@]}")
	local rc=${st[0]}
	if [ "${st[1]}" -ne 0 ]; then
		[ "$ARCHIVE" != '-' ] && rm -f "$ARCHIVE"
		rc=2
	fi
	rm -rf "$snap"
	trap - SIGINT SIGTERM SIGABRT SIGHUP SIGPIPE
	# 1 = a file changed while read (BirdDB.txt, new clips: the station keeps running): the archive is complete
	# a failed one does not stay in the backups folder (2026-11-14 review)
	[ $rc -le 1 ] || { [ "$ARCHIVE" != '-' ] && rm -f "$ARCHIVE"; echo "Backup failed" >&2; logger -t birdsuite-backup "backup ($MODE) failed"; exit 1; }
	# when and what: the Doctor (System › Status) shows the age of the last backup
	mkdir -p "$BS_STATE" && date '+%Y-%m-%d %H:%M:%S '"$MODE" > "$BS_STATE/last_backup"
	logger -t birdsuite-backup "backup ($MODE) done"
	log "Backup done"
}

estimated_backup_size() {
	ESTIMATED=$(du -s -c -b $(parts) 2> /dev/null | grep total | cut -f 1)
}

# xz's magic number: the archive (a file, or the first bytes of stdin) is compressed
is_xz() { [ "$(od -An -N6 -tx1 "$1" 2> /dev/null | tr -d ' \n')" = "fd377a585a00" ]; }

# stdin as a plain tar: decompressed when it starts with xz's magic number, else passed as it is (an older .tar); the
# first six bytes read one by one, so nothing past them is taken from the pipe
plain_tar_stdin() {
	local head
	head=$(mktemp)
	dd bs=1 count=6 status=none of="$head"
	if is_xz "$head"; then cat "$head" - | xz -dc; else cat "$head" -; fi
	rm -f "$head"
}

restore_check() {
	if [ "$ARCHIVE" != '-' ]; then
		[ ! -f "$ARCHIVE" ] && echo "$ARCHIVE" not found && exit 1
		AVAILABLE=$(df --output=avail --block-size=1 "$BS_HOME/" | grep '[[:digit:]]')
		ESTIMATED=$(( $(du -s -b "$ARCHIVE" | cut -f 1) * 1005 / 1000 ))  # integers: the locale may use a decimal comma
		# a compressed archive takes its unpacked size
		if is_xz "$ARCHIVE"; then ESTIMATED=$(( $(xz --robot --list "$ARCHIVE" | awk '$1 == "totals" {print $5}') * 1005 / 1000 )); fi
		log "Estimated space needed: $((ESTIMATED / MEG))M ($ESTIMATED), space available: $((AVAILABLE / MEG))M ($AVAILABLE)"
		[ "$ESTIMATED" -gt "$AVAILABLE" ] && echo "Not enough space available on $BS_HOME/" && exit 1
		log "Checking backup file"
		tar --list -f "$ARCHIVE" config/BirdSuite.conf &> /dev/null \
			|| { echo "Missing config/BirdSuite.conf: not a BirdSuite backup?"; exit 1; }
	fi
}

late_restore_check() {
	[ -e "${UNPACK}/config/BirdSuite.conf" ] || { echo "Missing 'config/BirdSuite.conf': not a BirdSuite backup?"; rm -rf "${UNPACK}"; exit 1; }
	# the archive's settings are data (2026-11-16 review 4: the station's scripts source this file, and a restore went
	# around the rules of the pages): only the lines the pages and the installer write pass (a bare word, "text" without
	# $( ${ ` \ ", 'single-quoted', a comment); any other line is dropped and named in the log
	local f="${UNPACK}/config/BirdSuite.conf" ok
	ok=$(grep -E -e '^[[:space:]]*(#.*)?$' \
		-e "^[A-Za-z_][A-Za-z0-9_]*=([A-Za-z0-9._:,/+@%=-]*|\"([^\"\`\\\\\$]|\\\$[A-Za-z_])*\"|'[^']*')[[:space:]]*\$" "$f")
	if [ "$ok" != "$(cat "$f")" ]; then
		log "Settings lines the shell would run were left out: $(grep -vxF -f <(printf '%s\n' "$ok") "$f" | cut -d= -f1 | tr '\n' ' ')"
		printf '%s\n' "$ok" > "$f"
	fi
	# an archive made before the sound repository was BirdSuiteNest (2026-12-21) holds its old keys
	sed -i -e 's/ACTIVATE_BIRDDB\|ACTIVATE_SOUNDNET\|ACTIVATE_SOUNDNEST/ACTIVATE_BIRDSUITENEST/g' -e 's/BIRDDB_ENABLED\|SOUNDNET_ENABLED\|SOUNDNEST_ENABLED/BIRDSUITENEST_ENABLED/g' -e 's/BirdDB-Br\|SoundNet\b\|SoundNest/BirdSuiteNest/g' "$f"
}

unpack() {
	log "Starting unpacking, this might take a while"
	# a restore stopped where no trap runs (power loss, kill -9) between setting the station's database aside and putting
	# config/ back left it in this folder: it goes back before the folder is emptied (2026-11-16 review 4)
	KEPT_DATA=1 KEPT_CUSTOM=1 restore_put_back
	rm -fr "${UNPACK}"
	mkdir "${UNPACK}"
	# a file: tar finds the compression itself; stdin (the upload): plain_tar_stdin
	if [ "$ARCHIVE" == '-' ]; then plain_tar_stdin | tar --extract -p -f - -C "${UNPACK}"; else tar --extract -p -f "$ARCHIVE" -C "${UNPACK}"; fi
}

# a restore that stops: the station's own database and station layer, moved into the unpacked archive above, go back
# into config/ (2026-11-14 review: they stayed in the unpack folder, which the next restore deletes first)
restore_put_back() {
	# stopped between the two moves of config/: the old folder back in place first
	if [ ! -e "$BS_CONFIG" ] && [ -d "$BS_CONFIG.old" ]; then mv "$BS_CONFIG.old" "$BS_CONFIG"; fi
	[ -d "$BS_CONFIG" ] || return 0
	[ -n "${KEPT_DATA:-}" ] && [ -d "${UNPACK}/config/data" ] && [ ! -e "$BS_DATA" ] && mv "${UNPACK}/config/data" "$BS_DATA"
	# config/data is there again (an update or Clear all data made a new, empty one after a restore died): what was set
	# aside may be the station's detections, so it is kept beside it, never deleted with the unpack folder
	if [ -n "${KEPT_DATA:-}" ] && [ -f "${UNPACK}/config/data/birds.db" ] && [ -e "$BS_DATA" ]; then
		# beside the recordings, not inside config/: the restore that follows this replaces config/ whole
		aside="$BS_RECS/database.set-aside-$(date +%Y-%m-%d_%Hh%Mm%Ss)"
		mv "${UNPACK}/config/data" "$aside" && log "A database left by a restore that had stopped was kept in $aside (the station has a newer config/data; it may be this station's detections or those of the archive that was being restored): compare the two and remove the one not wanted"
	fi
	[ -n "${KEPT_CUSTOM:-}" ] && { [ -e "${UNPACK}/config/custom" ] || [ -L "${UNPACK}/config/custom" ]; } \
		&& [ ! -e "$BS_CONFIG/custom" ] && [ ! -L "$BS_CONFIG/custom" ] && mv "${UNPACK}/config/custom" "$BS_CONFIG/custom"
	return 0
}

restore() {
	log "Starting restore"
	# config/: the archive's, with this installation's factory defaults; the station layer of this installation stays
	# when the archive has none
	cp -p "$BS_CONFIG/factory_defaults.conf" "${UNPACK}/config/" 2> /dev/null
	# (also when the archive only has a link to a layer that is not on this device)
	if { ! [ -e "${UNPACK}/config/custom" ]; } && { [ -e "$BS_CONFIG/custom" ] || [ -L "$BS_CONFIG/custom" ]; }; then
		rm -f "${UNPACK}/config/custom" 2> /dev/null
		mv "$BS_CONFIG/custom" "${UNPACK}/config/custom" && KEPT_CUSTOM=1
	fi
	# a settings archive has no database: the station keeps its own (the detections, config/data)
	if [ ! -e "${UNPACK}/config/data/birds.db" ] && [ -d "$BS_DATA" ]; then
		log "Settings only: the detections of this station stay"
		rm -rf "${UNPACK}/config/data"
		# (2026-11-16 review 4: a failed move went on, and the database stayed in config.old, which is deleted below)
		if ! mv "$BS_DATA" "${UNPACK}/config/data"; then
			restore_put_back
			echo "Restore failed: the database could not be set aside, config/ left as it was" >&2
			"$my_dir/restart_services.sh" &> /dev/null
			exit 1
		fi
		KEPT_DATA=1
	fi
	# a settings archive leaves the detections here: what describes them follows them, not the archive (2026-11-16 review 4:
	# the padlocks set since the archive were dropped, so those clips became purgeable; the locations made since left
	# their detections without a place, and the next new location took their id; the species confirmed since by a Yes
	# left the Confirmed list)
	if [ -n "${KEPT_DATA:-}" ]; then
		"$BS_PYTHON" - "$BS_CONFIG" "${UNPACK}/config" << 'PY' || log "The padlocks, locations and confirmed species of this station could not be kept"
import json, os, sqlite3, sys
cur, new = sys.argv[1:3]
def manual(path):
    try:
        text = open(path, encoding='utf-8').read()
    except OSError:
        return [], None
    return (text.split('##end', 1)[1].strip('\n').splitlines() if '##end' in text else []), text
mine, _ = manual(os.path.join(cur, 'scripts', 'disk_check_exclude.txt'))
theirs, text = manual(os.path.join(new, 'scripts', 'disk_check_exclude.txt'))
add = [x for x in mine if x and x not in theirs]
if add:
    path = os.path.join(new, 'scripts', 'disk_check_exclude.txt')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    head = '##start\n##end\n' if text is None or '##end' not in text else ('' if text.endswith('\n') else '\n')
    with open(path, 'a', encoding='utf-8') as f:
        f.write(head + ''.join(x + '\n' for x in add))
db = os.path.join(new, 'data', 'birds.db')
con = sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=30)
used = {r[0] for r in con.execute('SELECT DISTINCT Location FROM detections UNION SELECT DISTINCT Location FROM deleted_detections') if r[0] is not None}
con.close()
def load(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        return None
here, there = load(os.path.join(cur, 'locations', 'locations.json')), load(os.path.join(new, 'locations', 'locations.json'))
if here and there is not None:
    ids = {int(x['id']) for x in there}
    keep = [x for x in here if int(x['id']) in used and int(x['id']) not in ids]
    if keep:
        path = os.path.join(new, 'locations', 'locations.json')
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(there + keep, f, ensure_ascii=False, indent=4)
        os.replace(path + '.tmp', path)
def lines(path):
    try:
        return [x.strip() for x in open(path, encoding='utf-8') if x.strip()]
    except OSError:
        return []
conf_here = lines(os.path.join(cur, 'species_lists', 'confirmed_species_list.txt'))
conf_there = lines(os.path.join(new, 'species_lists', 'confirmed_species_list.txt'))
if set(conf_here) - set(conf_there):
    with open(os.path.join(new, 'species_lists', 'confirmed_species_list.txt'), 'w', encoding='utf-8') as f:
        f.write(''.join(x + '\n' for x in sorted(set(conf_here) | set(conf_there))))
PY
	fi
	# the old folder aside until the new one is in place (a failed move must not leave the station without config/)
	rm -rf "$BS_CONFIG.old"
	# (a stopped restore also starts the services again: they were stopped for it)
	mv "$BS_CONFIG" "$BS_CONFIG.old" || { restore_put_back; echo "Cannot set the old config/ aside" >&2; "$my_dir/restart_services.sh" &> /dev/null; exit 1; }
	if ! mv "${UNPACK}/config" "$BS_CONFIG"; then
		mv "$BS_CONFIG.old" "$BS_CONFIG"
		restore_put_back
		echo "Restore failed: config/ left as it was" >&2
		"$my_dir/restart_services.sh" &> /dev/null
		exit 1
	fi
	rm -rf "$BS_CONFIG.old"
	for a in "${AUDIO[@]}"; do
		if [ -e "${UNPACK}/$a" ]; then
			rm -rf "${EXTRACTED_DIR:?}/$a"
			mv "${UNPACK}/$a" "$EXTRACTED_DIR/"
		fi
	done
	# the data of the modules, given back to each module installed here (scripts/modules/<id>/backup.sh import <folder>)
	local md
	for md in "${UNPACK}"/modules/*/; do
		[ -d "$md" ] || continue
		if [ "$(basename "$md")" = create_model ]; then
			bash "$BS_SCRIPTS/create_model_backup.sh" import "$md" || log "The data of Create model was not restored"
		elif [ -f "$BS_SCRIPTS/modules/$(basename "$md")/backup.sh" ]; then
			bash "$BS_SCRIPTS/modules/$(basename "$md")/backup.sh" import "$md" || log "The data of module $(basename "$md") was not restored"
		else
			log "The archive holds data of module $(basename "$md"), not installed here: install it and restore again to get it back"
		fi
	done
	log "Fixing up the settings for this installation"
	local old_user
	old_user=$(sed -n 's/^BIRDNET_USER=//p' "$BS_CONF" | tr -d '"')
	if [ -n "$old_user" ] && [ "$old_user" != "$BIRDNET_USER" ]; then
		sed -i "s/^BIRDNET_USER=.*/BIRDNET_USER=$BIRDNET_USER/" "$BS_CONF"
		# the old home sits next to this one (the same parent folder of the homes)
		sed -i "s|$(dirname "$BS_HOME")/$old_user/|$BS_HOME/|g" "$BS_CONF"
	fi
	# the list in force is a link into species_lists/custom: point it at this installation
	local active="$BS_LISTS/include_species_list.txt"
	if [ -L "$active" ]; then
		ln -sfn "$BS_CUSTOM_LISTS/$(basename "$(readlink "$active")")" "$active"
	fi
	chmod -R g+rwX "$BS_CONFIG"
	# the named users and their password hashes stay the station user's own (#136, US-56: 0600)
	[ -f "$BS_CONFIG/users.json" ] && chmod u=rw,go= "$BS_CONFIG/users.json"
	"$my_dir/install_language_label.sh"
	# the database schema of this version (createdb.sh, idempotent): a backup of an older version loses its common
	# names (one index only, owner 2026-11-05: the species is its scientific name, the names are looked up when shown)
	log "Database: the schema of this version"
	"$my_dir/createdb.sh" || log "Database schema not updated"
	# the page counts kept per month (state/cache) belong to the database they were counted from: a month whose change
	# counter is the same in both databases (0 for a station that only recorded live) showed the counts of the replaced
	# one (2026-11-16 review 3); built again by the pages and the nightly cache_warm.sh
	rm -f "$BS_CACHE"/past-*.json "$BS_CACHE/location-counts.json"
	# the web server takes the restored web login, accounts, access and https settings (2026-11-16 review 3: it kept the
	# ones of before until another change wrote its configuration again)
	sudo -n "$BS_ROOT_HELPER" caddyfile > /dev/null 2>&1 || log "The web server configuration could not be written again"
	rm -fr "${UNPACK}"
	# a restored station is a configured one (owner 2026-11-08: the first-run wizard can start from a settings backup):
	# the wizard is not shown again
	rm -f "$BS_FIRSTRUN"
	log "Restore done"
}

[ "$ACTION" == "backup" ] && backup_check
[ "$ACTION" == "restore" ] && restore_check
if [ "$ACTION" == "size" ]; then
	estimated_backup_size
	echo "$ESTIMATED"
	exit
fi

cleanup() {
	# the station's own database and station layer first, when the restore had moved them into the unpack folder
	restore_put_back
	rm -fr "${UNPACK}"
	"$my_dir/restart_services.sh" &> /dev/null
	exit
}
# the restore only: a backup changes nothing and stops no service (its own trap, in backup())
# a closed terminal or a closed pipe too (2026-11-19 sweep: a restore over ssh whose connection dropped died after the
# services were stopped and nothing started them again)
[ "$ACTION" == "restore" ] && trap cleanup SIGINT SIGTERM SIGABRT SIGHUP SIGPIPE

[ "$ACTION" == "restore" ] && unpack
[ "$ACTION" == "restore" ] && late_restore_check

if [ "$ACTION" == "backup" ]; then
	backup
else
	log "Stopping services"
	BS_NOTE_RUNNING=1 "$my_dir/stop_core_services.sh"
	restore
	log "Restarting services"
	"$my_dir/restart_services.sh" &> /dev/null
fi
