#!/usr/bin/env bash
################################################################################
# scripts/disk_check.sh - THE DISK CHECK: THRESHOLD, THE DAY'S LOW AND HIGH, THE MIGRATION TICK
#
# PURPOSE:
#   The disk check of cron: the disk use of the clips folder against PURGE_THRESHOLD and the purge when it is
#   over, the day's lowest and highest use for Status (US-133), and the tick of a migration from BirdNET-Pi
#   (scripts/migration.py). What it decides goes to syslog (tag birdsuite-disk_check).
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/disk_usage_log.sh
#   - scripts/migration.py
#   - scripts/clip_dispose.py
#   - scripts/stop_core_services.sh
#   - scripts/purge_protection.py
#
# USAGE:
#   bash scripts/disk_check.sh
#   Referenced by scripts/clip_dispose.py, scripts/disk_space.php, scripts/disk_usage_log.sh,
#   scripts/migration.py, scripts/purge_protection.py, templates/cleanup.cron
################################################################################

set -x

# the settings are read with the trace off: it wrote the stream password, the web password's hash and the API keys
# into the update log, which the log export hands out (2026-11-19 sweep)
{ set +x; } 2> /dev/null
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
set -x
used="$(df -h "${EXTRACTED}" | tail -n1 | awk '{print $5}')"
purge_threshold="${PURGE_THRESHOLD:-70}"
# cron throws the output away: what this check decides goes to syslog (tag birdsuite-disk_check)
log() { logger -t birdsuite-disk_check "$1"; }
# the day's lowest and highest disk use for Status (US-133), whatever the purge settings
"$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"/disk_usage_log.sh || true
# a migration from BirdNET-Pi on the same card (US-01): its import once the station has its location, and the
# notification at the end of the test period (scripts/migration.py tick; nothing to do without its record)
[ -f "$BS_MIGRATION" ] && "$BS_PYTHON" "$BS_SCRIPTS"/migration.py tick 2>&1 | logger -t birdsuite-migration
# 0 keeps everything (owner 2026-10-24): no purge and no stop for a full disk
[ "$purge_threshold" = 0 ] && exit 0

if [ "${used//%}" -ge "$purge_threshold" ]; then

	# FULL_DISK=external (US-128, owner 2026-10-29): the oldest sounds are moved to FULL_DISK_PATH instead of deleted
	# (clip_dispose.py); an external folder that cannot be used follows FULL_DISK_FALLBACK: keep stops the recording here,
	# purge deletes them (clip_dispose.py does that itself)
	dispose=("$BS_PYTHON" "$BS_SCRIPTS"/clip_dispose.py)
	if [ "$FULL_DISK" = external ] && ! why=$("${dispose[@]}" --check); then
		log "disk ${used} used (limit ${purge_threshold}%): external backup unavailable ($why), fallback keep - core services stopped"
		/usr/local/bin/stop_core_services.sh
		exit 1
	fi
	case $FULL_DISK in
		purge|external) echo "Removing oldest data"
				# PURGE_PROTECT_TOP_N=0 protects every clip (owner 2026-10-24: 0 keeps everything)
				if [ "${PURGE_PROTECT_TOP_N:-50}" = 0 ]; then
						log "disk ${used} used (limit ${purge_threshold}%): every clip protected (PURGE_PROTECT_TOP_N=0) - nothing deleted"
						exit 0
				fi
				# the loop below deletes */*/* of the current folder: never run it anywhere else
				cd "${EXTRACTED:?}"/By_Date/ || exit 1
				# the protection list is not rewritten while this purge reads it
				# in the station's state/, shared with play.php and purge_protection.py (2026-10-23 test run: a fixed /tmp name);
				# opened read-only, so a lock the web server created serves as well
				[ -e "$BS_STATE/purge.lock" ] || : > "$BS_STATE/purge.lock"
				exec 8< "$BS_STATE/purge.lock"
				# no wait for ever (2026-11-14 review: this check runs every 5 minutes and one more waited behind each long
				# purge that held the lock): this round is skipped, the next one tries again
				flock -w 240 8 || { log "disk ${used} used (limit ${purge_threshold}%): the purge lock is held, skipped this time"; exit 1; }
				# automatic purge protection (top N per species + confirmed reviews); no fresh list = no purge. Refreshed under
				# the lock, as disk_species_clean.sh does (2026-11-16 review 4: refreshed before a wait of up to 240 s, it
				# missed a Yes, Review later or padlock given meanwhile)
				if ! PURGE_LOCK_HELD=1 "$BS_PYTHON" "$BS_SCRIPTS"/purge_protection.py; then
						echo "purge protection could not be refreshed - nothing deleted"
						log "disk ${used} used (limit ${purge_threshold}%): purge refused, the protection list could not be refreshed - nothing deleted"
						exit 1
				fi
				if ! grep -qxFe \#\#start "$BS_DISK_EXCLUDE"; then
						log "disk ${used} used (limit ${purge_threshold}%): purge refused, no protection list - nothing deleted"
						exit
				fi
				dircount=$(find "${EXTRACTED}"/By_Date/* -maxdepth 0 -type d | wc -l)
				if [ "$dircount" -gt 0 ]; then
						filestodelete=$(($(find "${EXTRACTED}"/By_Date/* -type f | wc -l) / dircount))
						iter=0
						for i in */*/*; do
								if [ $iter -ge $filestodelete ]; then
										break
								fi
								# only what is handed over counts (2026-11-19 sweep: protected clips counted too, so once the oldest
								# entries were all protected nothing was deleted, in this round and in every later one, and the card filled)
								if ! grep -qxFe "$i" "$BS_DISK_EXCLUDE"; then
										printf '%s\n' "$i"
										((++iter))
								fi
						done | "${dispose[@]}" > "$BS_STATE/disk_check.out" 2>&1
						log "disk ${used} used (limit ${purge_threshold}%, full disk = ${FULL_DISK}): oldest files: $(head -c 300 "$BS_STATE/disk_check.out" | tr '\n' ' ')(protected clips kept)"
				else
						echo "No By_Date directories found, skipping per-directory purge"
						log "disk ${used} used (limit ${purge_threshold}%): nothing to purge in By_Date"
				fi
				find "$BS_RECS"/ -type d -empty -mtime +90 -delete
				find "${EXTRACTED}"/By_Date/ -empty -type d -delete;;

			#rm -drfv "$(find ${EXTRACTED}/By_Date/* -maxdepth 1 -type d -prune \
				# | sort -r | tail -n1)";;
		keep) echo "Stopping Core Services"
			log "disk ${used} used (limit ${purge_threshold}%, full disk = keep): core services stopped"
			/usr/local/bin/stop_core_services.sh;;
	esac
fi
sleep 1
used="$(df -h "${EXTRACTED}" | tail -n1 | awk '{print $5}')"
if [ "${used//%}" -ge "$purge_threshold" ]; then
	case $FULL_DISK in
		purge|external) echo "Removing more data"
			log "disk still ${used} used after the purge: processed recordings deleted"
			rm -rfv "${PROCESSED:?}"/*;;  # never /* when PROCESSED is unset
		keep) echo "Stopping Core Services"
			log "disk ${used} used (limit ${purge_threshold}%, full disk = keep): core services stopped"
			/usr/local/bin/stop_core_services.sh;;
	esac
fi
