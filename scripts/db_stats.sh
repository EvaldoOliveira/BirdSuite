#!/usr/bin/env bash
################################################################################
# scripts/db_stats.sh - THE PLANNER'S STATISTICS KEPT CURRENT
#
# PURPOSE:
#   SQLite chooses its query plans from sqlite_stat1. PRAGMA optimize analyses a table again only when its rows
#   changed by a factor of ten, so a station that grows steadily keeps old numbers for months (run 23, 2026-12-11:
#   461,863 detections in the statistics, 1,027,422 in the table). This runs a full ANALYZE when the detections
#   counted in the statistics are more than 25 % away from the real count, or missing; PRAGMA optimize otherwise.
#
# DEPENDENCIES:
#   - scripts/paths.sh (BS_DB), sqlite3
#
# USAGE:
#   scripts/db_stats.sh [-f]     (-f: a full ANALYZE whatever the drift)
#   Referenced by scripts/disk_species_clean.sh (nightly), scripts/createdb.sh (every update)
################################################################################
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
db=${BS_DB:?}
q() { sqlite3 -cmd ".timeout 60000" "$db" "$1" 2> /dev/null; }

full=""
[ "${1:-}" = "-f" ] && full=1
if [ -z "$full" ]; then
	stat=$(q "SELECT CAST(substr(stat, 1, instr(stat || ' ', ' ') - 1) AS INTEGER) FROM sqlite_stat1 WHERE tbl = 'detections' LIMIT 1;")
	real=$(q "SELECT COUNT(*) FROM detections;")
	if [ -z "$real" ]; then
		echo "statistics not checked (database busy or missing)"
		exit 1
	fi
	# no statistics yet, or more than 25 % away (in either direction)
	if [ -z "$stat" ] || [ "$stat" -le 0 ] || [ $((real * 4)) -gt $((stat * 5)) ] || [ $((real * 5)) -lt $((stat * 4)) ]; then
		full=1
		echo "statistics stale (${stat:-none} detections counted, $real in the table)"
	fi
fi
if [ -n "$full" ]; then
	start=$SECONDS
	q "ANALYZE;" > /dev/null || { echo "ANALYZE failed"; exit 1; }
	echo "statistics rebuilt in $((SECONDS - start)) s"
else
	q "PRAGMA optimize;" > /dev/null || { echo "PRAGMA optimize failed"; exit 1; }
	echo "statistics current, optimised"
fi
