#!/usr/bin/env bash
################################################################################
# scripts/createdb.sh - THE STATION DATABASE
#
# PURPOSE:
#   The station database (config/data/birds.db): the one schema, every table, column, index and trigger the
#   code uses. Idempotent: what exists is left as it is (the installer and Clear all data run it).
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/utils/locations.py
#
# USAGE:
#   bash scripts/createdb.sh
#   Referenced by scripts/backup_data.sh, scripts/clear_all_data.sh, scripts/install_services.sh,
#   scripts/lib/db.php, scripts/update_birdnet_snippets.sh, scripts/utils/locations.py,
#   scripts/utils/shadow.py …
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
mkdir -p "$BS_DATA"
# One index only (owner 2026-11-05): a species is its scientific name; the common and English names are presentation,
# looked up by the pages (common.php common_name()) and never stored. A database of an older version loses its
# Com_Name / Orig_Com columns once, after a copy of it (birds.db.before-sci-only): the indexes that held them first,
# then DROP COLUMN (SQLite 3.35+); the indexes are made again without them below.
if [ -f "$BS_DB" ] && sqlite3 -cmd ".timeout 60000" "$BS_DB" "PRAGMA table_info(detections);" | cut -d'|' -f2 | grep -qx Com_Name; then
	[ -f "$BS_DB.before-sci-only" ] || sqlite3 -cmd ".timeout 60000" "$BS_DB" ".backup '$BS_DB.before-sci-only'" || exit 1
	sqlite3 -cmd ".timeout 60000" "$BS_DB" << 'EOF' && echo "createdb.sh: the common names left the database (copy in $BS_DB.before-sci-only)"
DROP INDEX IF EXISTS detections_Com_Name;
DROP INDEX IF EXISTS detections_Location_species;
DROP INDEX IF EXISTS detections_Sci_Date_Location;
ALTER TABLE detections DROP COLUMN Com_Name;
ALTER TABLE deleted_detections DROP COLUMN Com_Name;
ALTER TABLE detection_reviews DROP COLUMN Com_Name;
ALTER TABLE detection_reviews DROP COLUMN Orig_Com;
EOF
	REANALYZE=1
fi
# the indexes of run 22 (2026-11-18) replace two older ones: the statistics are made again once for them (below)
if [ -f "$BS_DB" ] && sqlite3 -cmd ".timeout 60000" "$BS_DB" "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name IN ('detections_Sci_Date_Location', 'detections_File_Name') UNION ALL SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = 'detections_Location_Date_Time');" | grep -q 1; then
	REANALYZE=1
fi
sqlite3 -cmd ".timeout 60000" "$BS_DB" << 'EOF'
-- the detections: the analysis settings in force (Cutoff, Sens, Overlap, Loc_Thresh, Rec_Length, Sp_Override), the
-- location (Location) and its biome and land cover (US-27, written by the triggers below), the microphone it was
-- recorded with, the USB port it was plugged into and its capture gain in % (Mic, Mic_Port, Mic_Gain, owner 2026-11-04),
-- and the rest of the scene, so a study can rebuild it later (owner 2026-11-04): the time zone and UTC offset of Date /
-- Time, the model, the BirdSuite version, the species list in force, the audio lost by the recorder in that recording
-- (count and ms; NULL = not known), sample rate and channels, and Scenario = the id of config/data/scenarios/<id>.json
-- (every setting without secrets, the contents of the lists in force, model, version, time zone, microphone)
CREATE TABLE IF NOT EXISTS detections (
  Date DATE,
  Time TIME,
  Sci_Name VARCHAR(100) NOT NULL,
  Confidence FLOAT,
  Lat FLOAT,
  Lon FLOAT,
  Cutoff FLOAT,
  Week INT,
  Sens FLOAT,
  Overlap FLOAT,
  File_Name VARCHAR(100) NOT NULL,
  Loc_Thresh FLOAT,
  Rec_Length INT,
  Sp_Override FLOAT,
  Location INTEGER,
  Biome TEXT,
  Ecoregion TEXT,
  Biome_BR TEXT,
  Land_Cover TEXT,
  Built_Up INTEGER,
  Setting TEXT,
  Built_Up_500 INTEGER,
  Mic TEXT,
  Mic_Port TEXT,
  Mic_Gain REAL,
  Tz TEXT,
  Utc_Offset TEXT,
  Model TEXT,
  Software TEXT,
  Species_List TEXT,
  Audio_Loss_N INTEGER,
  Audio_Loss_Ms REAL,
  Sample_Rate INTEGER,
  Channels INTEGER,
  Scenario TEXT,
  Sound_Type TEXT,
  Type_Conf FLOAT);
-- the search walks the name pairs; the period cards and charts and the per-species counts read the covering indexes
-- alone; a detection is looked up by its file everywhere (reviews, delete, restore)
CREATE INDEX IF NOT EXISTS detections_Date_Time ON detections (Date DESC, Time DESC);
CREATE INDEX IF NOT EXISTS detections_Location_cover ON detections (Location, Date, Sci_Name, Time, Confidence, File_Name);
CREATE INDEX IF NOT EXISTS detections_Location_species ON detections (Location, Sci_Name, Confidence, File_Name);
-- a species in date and time order (2026-11-18 run 22: with Location between Date and Time the name search sorted every
-- row of the species, 2.6 s at a million rows, 1 ms now; the per-location counts keep their plan)
CREATE INDEX IF NOT EXISTS detections_Sci_Date_Time ON detections (Sci_Name, Date, Time, Location, Confidence, File_Name);
DROP INDEX IF EXISTS detections_Sci_Date_Location;
-- a detection by its file, with what the counts joined to the reviews read (run 22: one row lookup per answer, 460-700 ms
-- at a million rows, 90-140 ms now)
CREATE INDEX IF NOT EXISTS detections_File_cover ON detections (File_Name, Sci_Name, Date, Location);
-- the newest detections of one location in time order (run 22 re-verify: with more than one location the Now list sorted
-- every row of the day through detections_Location_cover, 57 ms with 11k rows a day and growing; 8 ms with this one)
CREATE INDEX IF NOT EXISTS detections_Location_Date_Time ON detections (Location, Date, Time);
DROP INDEX IF EXISTS detections_File_Name;

-- one answer per detection (Review): Reason = the cause of a "not this bird" (human, noise, ignore) or 'changed';
-- Orig_Sci = the species before Change species
CREATE TABLE IF NOT EXISTS detection_reviews (
  File_Name VARCHAR(100) PRIMARY KEY,
  Sci_Name VARCHAR(100),
  Date DATE,
  Confidence FLOAT,
  Verdict TEXT NOT NULL CHECK (Verdict IN ('yes','no','unsure')),
  Reviewed_At TEXT,
  Reason TEXT,
  Orig_Sci VARCHAR(100));
CREATE INDEX IF NOT EXISTS reviews_Verdict ON detection_reviews (Verdict, File_Name);
CREATE INDEX IF NOT EXISTS reviews_Reviewed_At ON detection_reviews (Reviewed_At);

-- the removed detections, restorable until purged
CREATE TABLE IF NOT EXISTS deleted_detections (
  Date DATE,
  Time TIME,
  Sci_Name VARCHAR(100) NOT NULL,
  Confidence FLOAT,
  Lat FLOAT,
  Lon FLOAT,
  Cutoff FLOAT,
  Week INT,
  Sens FLOAT,
  Overlap FLOAT,
  File_Name VARCHAR(100) NOT NULL,
  Deleted_At TEXT,
  Loc_Thresh FLOAT,
  Rec_Length INT,
  Sp_Override FLOAT,
  Location INTEGER,
  Biome TEXT,
  Ecoregion TEXT,
  Biome_BR TEXT,
  Land_Cover TEXT,
  Built_Up INTEGER,
  Setting TEXT,
  Built_Up_500 INTEGER,
  Mic TEXT,
  Mic_Port TEXT,
  Mic_Gain REAL,
  Tz TEXT,
  Utc_Offset TEXT,
  Model TEXT,
  Software TEXT,
  Species_List TEXT,
  Audio_Loss_N INTEGER,
  Audio_Loss_Ms REAL,
  Sample_Rate INTEGER,
  Channels INTEGER,
  Scenario TEXT,
  Sound_Type TEXT,
  Type_Conf FLOAT);
CREATE INDEX IF NOT EXISTS deleted_File_Name ON deleted_detections (File_Name);
CREATE INDEX IF NOT EXISTS deleted_Sci_Name ON deleted_detections (Sci_Name);

-- the biome and land cover of each location (scripts/utils/locations.py biomes); every new detection and every
-- detection moved to another location takes those of its location
CREATE TABLE IF NOT EXISTS location_biomes (
  Location INTEGER PRIMARY KEY,
  Biome TEXT,
  Ecoregion TEXT,
  Biome_BR TEXT,
  Land_Cover TEXT,
  Built_Up INTEGER,
  Setting TEXT,
  Built_Up_500 INTEGER);
-- dropped and made again on every run (2026-11-08): IF NOT EXISTS kept an older body on the stations (Built_Up_500
-- was never copied on a move)
DROP TRIGGER IF EXISTS detections_biome_insert;
CREATE TRIGGER detections_biome_insert AFTER INSERT ON detections WHEN NEW.Biome IS NULL AND NEW.Location IS NOT NULL BEGIN
  UPDATE detections SET
    Biome = (SELECT Biome FROM location_biomes WHERE Location = NEW.Location),
    Ecoregion = (SELECT Ecoregion FROM location_biomes WHERE Location = NEW.Location),
    Biome_BR = (SELECT Biome_BR FROM location_biomes WHERE Location = NEW.Location),
    Land_Cover = (SELECT Land_Cover FROM location_biomes WHERE Location = NEW.Location),
    Built_Up = (SELECT Built_Up FROM location_biomes WHERE Location = NEW.Location),
    Setting = (SELECT Setting FROM location_biomes WHERE Location = NEW.Location),
    Built_Up_500 = (SELECT Built_Up_500 FROM location_biomes WHERE Location = NEW.Location)
  WHERE rowid = NEW.rowid;
END;
DROP TRIGGER IF EXISTS detections_biome_move;
CREATE TRIGGER detections_biome_move AFTER UPDATE OF Location ON detections WHEN NEW.Location IS NOT OLD.Location BEGIN
  UPDATE detections SET
    Biome = (SELECT Biome FROM location_biomes WHERE Location = NEW.Location),
    Ecoregion = (SELECT Ecoregion FROM location_biomes WHERE Location = NEW.Location),
    Biome_BR = (SELECT Biome_BR FROM location_biomes WHERE Location = NEW.Location),
    Land_Cover = (SELECT Land_Cover FROM location_biomes WHERE Location = NEW.Location),
    Built_Up = (SELECT Built_Up FROM location_biomes WHERE Location = NEW.Location),
    Setting = (SELECT Setting FROM location_biomes WHERE Location = NEW.Location),
    Built_Up_500 = (SELECT Built_Up_500 FROM location_biomes WHERE Location = NEW.Location)
  WHERE rowid = NEW.rowid;
END;

-- a counter per month, raised when a detection of a day before today is removed, restored, imported or changed
-- (species, location): the pages keep their counts per month and compute again only the months whose counter moved
-- (common.php cached_past_months)
CREATE TABLE IF NOT EXISTS past_changes (Month TEXT PRIMARY KEY, N INTEGER NOT NULL DEFAULT 0);
CREATE TRIGGER IF NOT EXISTS past_changes_ins AFTER INSERT ON detections WHEN NEW.Date < date('now', 'localtime') BEGIN
  INSERT INTO past_changes (Month, N) VALUES (substr(NEW.Date, 1, 7), 1) ON CONFLICT(Month) DO UPDATE SET N = N + 1;
END;
CREATE TRIGGER IF NOT EXISTS past_changes_del AFTER DELETE ON detections WHEN OLD.Date < date('now', 'localtime') BEGIN
  INSERT INTO past_changes (Month, N) VALUES (substr(OLD.Date, 1, 7), 1) ON CONFLICT(Month) DO UPDATE SET N = N + 1;
END;
CREATE TRIGGER IF NOT EXISTS past_changes_upd AFTER UPDATE ON detections
  WHEN OLD.Date < date('now', 'localtime') OR NEW.Date < date('now', 'localtime') BEGIN
  INSERT INTO past_changes (Month, N) VALUES (substr(OLD.Date, 1, 7), 1) ON CONFLICT(Month) DO UPDATE SET N = N + 1;
  INSERT INTO past_changes (Month, N) VALUES (substr(NEW.Date, 1, 7), 1) ON CONFLICT(Month) DO UPDATE SET N = N + 1;
END;
EOF
# a database made by an older version gets the columns added since (CREATE TABLE IF NOT EXISTS leaves an existing
# table as it is): each one once, empty on the old rows
for tb in detections deleted_detections; do
	for cd in Mic:TEXT Mic_Port:TEXT Mic_Gain:REAL Tz:TEXT Utc_Offset:TEXT Model:TEXT Software:TEXT Species_List:TEXT \
			Audio_Loss_N:INTEGER Audio_Loss_Ms:REAL Sample_Rate:INTEGER Channels:INTEGER Scenario:TEXT \
			Sound_Type:TEXT Type_Conf:FLOAT; do
		IFS=: read -r col typ <<< "$cd"
		if ! sqlite3 -cmd ".timeout 60000" "$BS_DB" "PRAGMA table_info($tb);" | cut -d'|' -f2 | grep -qx "$col"; then
			sqlite3 -cmd ".timeout 60000" "$BS_DB" "ALTER TABLE $tb ADD COLUMN $col $typ;" && echo "createdb.sh: $tb.$col added"
		fi
	done
done
# the detections that have a sound type (a module's model): only those rows, so the types the filters offer and the
# filters themselves read a few rows, never the whole table
sqlite3 -cmd ".timeout 60000" "$BS_DB" "CREATE INDEX IF NOT EXISTS detections_Sound_Type ON detections (Sound_Type, Type_Conf) WHERE Sound_Type IS NOT NULL;"
# the species page's Sound types table (US-165): the types of one species and the best clip of each, without walking the
# typed rows of every species
sqlite3 -cmd ".timeout 60000" "$BS_DB" "CREATE INDEX IF NOT EXISTS detections_Sci_Sound_Type ON detections (Sci_Name, Sound_Type, Type_Conf) WHERE Sound_Type IS NOT NULL;"
# a detection keeps the model's confidence after Change species (2026-11-17 review 4, T5-X-02, US-30): until then the
# change wrote 0 (Worst 0 %, Lowest Conf. 0.0 %, a lower Mean, a confirmed detection listed as Uncertain). Such a line takes
# the confidence its 'changed' answer kept, else the conf-NN of its clip name (NN / 100); once, as the lines are found
# (the live and the trashed ones; a line answered otherwise keeps a 0 only when its name has no conf-NN)
for tb in detections deleted_detections; do
	n=$(sqlite3 -cmd ".timeout 60000" "$BS_DB" "
UPDATE $tb SET Confidence = (SELECT r.Confidence FROM detection_reviews r WHERE r.File_Name = $tb.File_Name)
 WHERE Confidence = 0 AND File_Name IN (SELECT File_Name FROM detection_reviews WHERE Reason = 'changed' AND Confidence > 0);
SELECT changes();
UPDATE $tb SET Confidence = CAST(substr(File_Name, instr(File_Name, '-conf-') + 6) AS INTEGER) / 100.0
 WHERE Confidence = 0 AND instr(File_Name, '-conf-') > 0
 AND CAST(substr(File_Name, instr(File_Name, '-conf-') + 6) AS INTEGER) BETWEEN 1 AND 100;
SELECT changes();" 2> /dev/null | awk '{ s += $1 } END { print s + 0 }')
	[ "$n" -gt 0 ] 2> /dev/null && echo "createdb.sh: $tb: the model's confidence back on $n lines changed by Change species"
done
# every scientific name in AviList v2026 (US-168): the databases, the clip folders and the lists, with the one conversion
# table; only names in the table are touched, so it changes nothing once done (also after a restore or an import)
if [ -x "$BS_PYTHON" ] && [ -f "$BS_MODEL/taxonomy/clements_to_avilist.json" ]; then
	out=$(cd "$BS_SCRIPTS" && "$BS_PYTHON" taxonomy_migrate.py 2>&1 | tail -1)
	case "$out" in
		*" changed 0 database rows, 0 clip folders, 0 list lines"*) ;;
		*) echo "createdb.sh: $out"; REANALYZE=1 ;;
	esac
fi
# the planner's statistics of the indexes made again after the migration (without them the pages took 4 to 20 s on the
# pilot, 2026-11-05); on every other update when they drifted (scripts/db_stats.sh)
"$BS_SCRIPTS"/db_stats.sh ${REANALYZE:+-f} > /dev/null || true
# write-ahead log: the pages read while the analysis writes, without "database is locked"
sqlite3 -cmd ".timeout 10000" "$BS_DB" "PRAGMA journal_mode=WAL;" > /dev/null || true
if [ "$(id -u)" -eq 0 ]; then chown "$USER:$USER" "$BS_DB"; fi
chmod g+w "$BS_DB"
