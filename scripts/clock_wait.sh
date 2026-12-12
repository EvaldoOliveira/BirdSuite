#!/usr/bin/env bash
################################################################################
# scripts/clock_wait.sh - WAIT A MOMENT FOR A TRUSTED CLOCK BEFORE RECORDING
#
# PURPOSE:
#   clock_wait.sh [SECONDS] (owner 2026-11-17, T4-01): before the recorder starts. Returns at once when the clock is
#   trusted (no BS_CLOCK_ESTIMATED: a real-time clock, a clock already set since the start). Otherwise the clock is the
#   estimate scripts/clock_keep.sh set at the start (the time saved before plus 5 minutes): it waits until the network
#   time is synchronised (timedatectl NTPSynchronized; chrony reports it to the kernel through rtcsync) or the flag is
#   gone (the phone's time, birdsuite-root settime), at most SECONDS (default 120), then the recording starts anyway
#   with the estimated clock (a station in the field without network still records). A synchronisation seen here
#   removes the flag (its folder, /run/birdsuite, is the station user's: the field service's runtime folder; when it is
#   not, clock_keep.sh save removes it within 5 minutes). Always exits 0.
#
# DEPENDENCIES:
#   - scripts/core.sh
#   - timedatectl
#
# USAGE:
#   clock_wait.sh [SECONDS]
#   Run by templates/units/SVC_RECORDING.service (ExecStartPre)
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/core.sh"
flag=${BS_CLOCK_ESTIMATED:-/run/birdsuite/clock_estimated}
limit=${1:-120}
[[ $limit =~ ^[0-9]{1,4}$ ]] || limit=120
[ -e "$flag" ] || exit 0
echo "the clock is an estimate (the time saved before the last stop): waiting up to $limit s for the network time"
# counted in steps, not by the clock, which the network time may move by months meanwhile
for ((i = 0; i < limit; i += 2)); do
	[ -e "$flag" ] || exit 0
	if [ "$(timedatectl show -p NTPSynchronized --value 2> /dev/null)" = yes ]; then
		rm -f "$flag" 2> /dev/null
		echo "the network time is there: $(date '+%F %T')"
		exit 0
	fi
	sleep 2
done
echo "no network time after $limit s: recording with the estimated clock ($(date '+%F %T'))"
exit 0
