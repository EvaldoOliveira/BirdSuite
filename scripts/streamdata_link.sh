#!/usr/bin/env bash
################################################################################
# scripts/streamdata_link.sh - STREAMDATA ON THE RAM DRIVE OR ON THE CARD
#
# PURPOSE:
#   Run as the station user before the recording and the analysis start (2026-11-17 review 4, T1-01). The RAM drive
#   is a tmpfs on a root-owned path, BS_STREAMDATA_RAM (its mount unit, on or off for the next start: System › Status);
#   it is never mounted in the station user's own folders any more, where StreamData could be swapped for a link to a
#   system folder between systemd's check and the mount. Here StreamData follows it:
#   - the RAM drive mounted: StreamData is a link to it; a folder there before (the drive was off) gives its waiting
#     recordings to the drive first (all of them or none: one that cannot be moved keeps the folder this time)
#   - not mounted: StreamData is a folder (a link of ours to the drive becomes one)
#   - StreamData itself a mount point (the drive of before, until the next start) or a link of the owner's own: left
#   One run at a time (both services may start together); always exits 0 (the service starts in any case).
#
# DEPENDENCIES:
#   - scripts/core.sh
#   - mountpoint, flock
#
# USAGE:
#   streamdata_link.sh
#   Run by templates/units/SVC_RECORDING.service and SVC_ANALYSIS.service (ExecStartPre)
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/core.sh"
sd=$BS_STREAMDATA
ram=$BS_STREAMDATA_RAM
[ -n "$sd" ] && [ -n "$ram" ] || exit 0
mkdir -p "$BS_STATE" 2> /dev/null
exec 9>> "$BS_STATE/streamdata_link.lock" && flock -w 60 9
# the drive of before, mounted on StreamData itself: it stays until the next start
if [ ! -L "$sd" ] && mountpoint -q "$sd" 2> /dev/null; then
	exit 0
fi
if mountpoint -q "$ram" 2> /dev/null && [ -d "$ram" ] && [ -w "$ram" ]; then
	if [ -L "$sd" ]; then
		[ "$(readlink "$sd")" = "$ram" ] && exit 0
		# a link to another place is the owner's own
		echo "StreamData is a link to $(readlink "$sd"): left as it is, the RAM drive is not used"
		exit 0
	fi
	if [ -d "$sd" ]; then
		moved=()
		shopt -s nullglob dotglob
		for f in "$sd"/*; do
			if mv -f -- "$f" "$ram/"; then
				moved+=("$ram/$(basename "$f")")
			else
				# all or none: what went to the drive comes back, the folder stays (a part copied of the one that failed
				# goes; its whole file is still in the folder)
				[ -e "$f" ] && rm -f -- "$ram/$(basename "$f")"
				for m in "${moved[@]}"; do mv -f -- "$m" "$sd/"; done
				echo "StreamData: $(basename "$f") could not go to the RAM drive: the recordings stay on the card this time"
				exit 0
			fi
		done
		shopt -u nullglob dotglob
		rmdir -- "$sd" || exit 0
		[ "${#moved[@]}" -gt 0 ] && echo "StreamData: ${#moved[@]} waiting files moved to the RAM drive"
	fi
	ln -s -- "$ram" "$sd" && echo "StreamData: on the RAM drive ($ram)"
	exit 0
fi
# the drive is off at this start
if [ -L "$sd" ] && [ "$(readlink "$sd")" = "$ram" ]; then
	rm -f -- "$sd"
	echo "StreamData: the RAM drive is off, a folder on the card"
fi
[ -e "$sd" ] || [ -L "$sd" ] || mkdir -p -- "$sd"
exit 0
