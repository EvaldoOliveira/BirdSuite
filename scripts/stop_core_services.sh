#!/usr/bin/env bash
################################################################################
# scripts/stop_core_services.sh - STOP OF THE CORE SERVICES
#
# PURPOSE:
#   Stops the core services (recording, analysis and the ones around them) and removes the unprocessed audio;
#   the Stop core services button of Status and the steps that need the station quiet.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#
# USAGE:
#   bash scripts/stop_core_services.sh
#   Referenced by homepage/views.php, scripts/backup_data.sh, scripts/cleanup.sh, scripts/disk_check.sh,
#   scripts/status.php
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
services=("$BS_SVC_RECORDING.service"
"$BS_SVC_ANALYSIS.service"
"$BS_SVC_SPECTROGRAM.service")

# an old note of units stopped goes first: an append made its lines look fresh
find "$BS_STATE/services_were_running" -mmin +120 -delete 2> /dev/null
for i in  "${services[@]}";do
	# for restart_services.sh, only when the caller will restart (the restore sets BS_NOTE_RUNNING; the owner's own Stop
	# core services does not): a unit switched off yet running comes back with the others. An enabled one needs no note
	if [ -n "${BS_NOTE_RUNNING:-}" ] && systemctl is-active --quiet "${i}"; then
		case "$(systemctl is-enabled "${i}" 2> /dev/null)" in disabled | masked | masked-runtime) echo "${i}" >> "$BS_STATE/services_were_running" ;; esac
	fi
	sudo -n "$BS_SVC_HELPER" stop "${i}"
done
rm -rf "${RECS_DIR:?}"/"$(date +%B-%Y/%d-%A)"/*
