#!/usr/bin/env bash
################################################################################
# scripts/clear_all_data.sh - REMOVAL OF ALL COLLECTED DATA
#
# PURPOSE:
#   This script removes all data that has been collected. It is tantamount to starting all data-collection
#   from scratch. Only run this if you are sure you are okay will losing all the data that you've collected
#   and processed so far.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/createdb.sh
#   - scripts/restart_services.sh
#
# USAGE:
#   bash scripts/clear_all_data.sh
#   Referenced by homepage/views.php, scripts/danger_run.php, scripts/station_backup.php
################################################################################

set -x
# the settings are read with the trace off: it wrote the stream password, the web password's hash and the API keys
# into the update log, which the log export hands out (2026-11-19 sweep)
{ set +x; } 2> /dev/null
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
set -x
USER=${BIRDNET_USER}
HOME=$BS_HOME
my_dir=$BS_SCRIPTS
# as the station user: directly when this runs as that user (the pages, least privilege), through sudo -u when root
asu() { if [ "$(id -un)" = "$USER" ]; then "$@"; else sudo -u "$USER" "$@"; fi; }
echo "Stopping services"
sudo -n "$BS_SVC_HELPER" stop "$BS_SVC_RECORDING.service"
sudo -n "$BS_SVC_HELPER" stop "$BS_SVC_ANALYSIS.service"
echo "Removing all data . . . "
rm -drf "${RECS_DIR:?}"
rm -f "$BS_DATA/BirdDB.txt"

echo "Re-creating necessary directories"
[ -d ${EXTRACTED} ] || asu mkdir -p ${EXTRACTED}
[ -d ${EXTRACTED}/By_Date ] || asu mkdir -p ${EXTRACTED}/By_Date
[ -d ${PROCESSED} ] || asu mkdir -p ${PROCESSED}
# the live spectrogram stays a link into StreamData, the RAM drive (2026-11-14 review: after Clear ALL data it was drawn
# as a file on the card)
[ -d "$BS_STREAMDATA" ] || asu mkdir -p "$BS_STREAMDATA"
[ -L ${EXTRACTED}/spectrogram.png ] || asu ln -sf "$BS_STREAMDATA/spectrogram.png" ${EXTRACTED}/spectrogram.png

asu ln -fs $(dirname $my_dir)/homepage/* ${EXTRACTED}
asu ln -fs $(dirname $my_dir)/model/labels.txt ${my_dir}
asu ln -fs $my_dir ${EXTRACTED}
asu ln -fs $my_dir/play.php ${EXTRACTED}
asu ln -fs $my_dir/spectrogram.php ${EXTRACTED}
asu ln -fs $my_dir/overview.php ${EXTRACTED}
asu ln -fs $my_dir/todays_detections.php ${EXTRACTED}
asu ln -fs "$(dirname "$my_dir")/homepage/images/favicon.ico" ${EXTRACTED}
asu ln -fs ${HOME}/phpsysinfo ${EXTRACTED}
asu ln -fs $(dirname $my_dir)/templates/phpsysinfo.ini ${HOME}/phpsysinfo/
asu ln -fs $(dirname $my_dir)/templates/green_bootstrap.css ${HOME}/phpsysinfo/templates/
asu ln -fs $(dirname $my_dir)/templates/index_bootstrap.html ${HOME}/phpsysinfo/templates/html
chmod -R g+rw $my_dir
chmod -R g+rw ${RECS_DIR}


# every table goes (detections, reviews, removed ones): the database file is created anew; the settings stay
# (owner 2026-10-24: Clear ALL data = the sounds and the database; Factory settings is its own button)
echo "Dropping and re-creating database"
asu rm -f "$BS_DB" "$BS_DB-wal" "$BS_DB-shm"
# the second model's detections go with them (2026-12-11 run 23, #132); written again by the analysis when it is on
asu rm -f "$BS_SHADOW_DB" "$BS_SHADOW_DB-wal" "$BS_SHADOW_DB-shm"
asu "$my_dir/createdb.sh"
# the page counts kept per month (state/cache) were counted from the database just removed: a month whose change counter
# is the same in the new one showed them again (2026-11-16 review 3)
rm -f "$BS_CACHE"/past-*.json "$BS_CACHE/location-counts.json"
echo "Re-generating BirdDB.txt"
echo "Date;Time;Sci_Name;Com_Name;Confidence;Lat;Lon;Cutoff;Week;Sens;Overlap" > "$BS_DATA/BirdDB.txt"
chown $USER:$USER "$BS_DATA/BirdDB.txt" && chmod g+rw "$BS_DATA/BirdDB.txt"
echo "Restarting services"
restart_services.sh
