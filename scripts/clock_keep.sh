#!/usr/bin/env bash
################################################################################
# scripts/clock_keep.sh - THE CLOCK OF A STATION WITHOUT A REAL-TIME CLOCK (ROOT)
#
# PURPOSE:
#   clock_keep.sh load|save [force] (owner 2026-11-17, T4-01: a Pi without a clock battery started every time at the
#   image's fixed time, and the first recordings of each start were dated 2026-04-13 16:38). Run as root by systemd
#   only, from root's own copy BS_CLOCK_KEEP (installed with the root helpers; the copy in scripts/ is the source):
#     load  early at start (BS_UNIT_CLOCK, before the time services): a clock behind the saved time is set to it plus
#           5 minutes (a save is at most that old); unless a battery clock kept the time, BS_CLOCK_ESTIMATED is made,
#           so the recorder waits a moment for the network time (scripts/clock_wait.sh). A clock already ahead of the
#           saved time is an estimate too (2026-11-17 factory card): systemd itself starts a Pi without a battery clock
#           at the time of the last clean stop (/var/lib/systemd/timesync/clock), however long it was off
#     save  the time now into BS_CLOCK_FILE (seconds since 1970, written whole: a new file renamed over the old one), every
#           5 minutes (BS_UNIT_CLOCK_SAVE.timer) and at a clean shutdown (BS_UNIT_CLOCK stopping). Never an earlier time
#           than the saved one (a start that missed the load), unless the network time is synchronised or "force" (the
#           phone's time, birdsuite-root settime). With the network time synchronised the estimated-clock flag goes.
#
# DEPENDENCIES:
#   - BS_LIB/core.sh and BS_LIB/core.env (root's own copies, beside this one)
#   - date, timedatectl
#
# USAGE:
#   clock_keep.sh load | save [force]
#   Run by templates/units/UNIT_CLOCK.service and UNIT_CLOCK_SAVE.service (UNIT_CLOCK_SAVE.timer) and by birdsuite-root
#   settime; installed by scripts/install_helpers.sh install_root_helpers
################################################################################

set -u
[ "$(id -u)" = 0 ] || { echo "clock_keep.sh: run by systemd as root" >&2; exit 2; }
# root's copy of the core definitions beside this file; the fixed values when it is missing (the clock comes first)
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
if [ -r "$here/core.sh" ] && [ -r "$here/core.env" ]; then
	# shellcheck disable=SC1091
	source "$here/core.sh"
fi
file=${BS_CLOCK_FILE:-/var/lib/birdsuite/clock}
flag=${BS_CLOCK_ESTIMATED:-/run/birdsuite/clock_estimated}

# the saved time: ten digits after 2025-01-01, else nothing
saved_time() {
	local v
	v=$(head -c 32 "$file" 2> /dev/null | tr -cd '0-9')
	[[ $v =~ ^[0-9]{10}$ ]] && [ "$v" -gt 1735689600 ] && echo "$v"
}

case "${1:-}" in
	load)
		[ $# -eq 1 ] || exit 2
		saved=$(saved_time)
		now=$(date +%s)
		# a battery clock that kept the time while off (it is at or after the saved time) is trusted; a Pi 5 without its
		# battery has the clock device but starts it from zero, and a Pi 4 has none
		rtc=$(head -c 32 /sys/class/rtc/rtc0/since_epoch 2> /dev/null | tr -cd '0-9')
		[[ $rtc =~ ^[0-9]{10}$ ]] && [ "$rtc" -ge "${saved:-1735689600}" ] && exit 0
		if [ -n "$saved" ] && [ "$now" -lt "$saved" ]; then
			date -s "@$((saved + 300))" > /dev/null || { echo "clock_keep.sh: the clock could not be set" >&2; exit 1; }
			echo "no clock kept while off: set to the time saved before plus 5 minutes, $(date '+%F %T'), until the network or the phone gives the time"
		else
			echo "no clock kept while off: $(date '+%F %T') is an estimate until the network or the phone gives the time"
		fi
		mkdir -p "$(dirname "$flag")"
		: > "$flag"
		exit 0 ;;
	save)
		[ $# -le 2 ] && [ "${2:-force}" = force ] || exit 2
		now=$(date +%s)
		saved=$(saved_time)
		synced=$(timedatectl show -p NTPSynchronized --value 2> /dev/null)
		if [ "${2:-}" = force ] || [ "$synced" = yes ] || [ -z "$saved" ] || [ "$now" -ge "$saved" ]; then
			mkdir -p "$(dirname "$file")" && chmod 0755 "$(dirname "$file")"
			printf '%s\n' "$now" > "$file.new" && chmod 0644 "$file.new" && mv -f "$file.new" "$file"
		fi
		# a clock the network set is trusted: the recorder no longer waits (the phone's time removes it in birdsuite-root)
		[ "$synced" = yes ] && rm -f "$flag"
		exit 0 ;;
	*)
		echo "usage: clock_keep.sh load | save [force]" >&2
		exit 2 ;;
esac
