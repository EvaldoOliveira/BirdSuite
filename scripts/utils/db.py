################################################################################
# scripts/utils/db.py - THE DATABASE ACCESS OF THE PYTHON SIDE
#
# PURPOSE:
#   The database access of the Python side: the connection, the records of a file, the latest detection,
#   today's and the week's counts of a species, summaries.
#
# DEPENDENCIES:
#   - scripts/utils/helpers.py
#
# USAGE:
#   Called as scripts/utils/db.py
################################################################################

import sqlite3
import time as timeim
from datetime import datetime

from .helpers import DB_PATH, db_names

_DB = None


def get_db():
    global _DB
    if _DB is None:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        # com_name(Sci_Name): the species is its scientific name in the database, the common name is looked up
        _DB = db_names(con)
    return _DB


def get_records(select_sql, params=()):
    # values always go in as parameters, never into the SQL text (a species name with a quote broke the query)
    con = get_db()
    try:
        cur = con.execute(select_sql, params)
        records = cur.fetchall()
    except sqlite3.Error as e:
        print(e)
        timeim.sleep(2)
        records = []
    return records


def get_record(select_sql, params=()):
    records = get_records(select_sql, params)
    return dict(records[0]) if records else None


def get_latest():
    select_sql = "SELECT * FROM detections ORDER BY Date DESC, Time DESC LIMIT 1"
    return get_record(select_sql)


# date: the detection's own day (2026-11-16 review: a recording analysed after midnight, or a backlog after a restart, was
# counted against the day of the analysis); today when not given. loc: the location id of the detection (2026-11-17
# review 4, US-17/US-25: the pages count per location, so the Test / Playback playbacks or another place's birds no
# longer count against this one); None = every location. Each query is served by detections_Sci_Date_Time.
def _loc_sql(loc):
    return (" AND Location = ?", (int(loc),)) if loc is not None else ("", ())


def get_detection_location(file_name, date=None):
    """The Location of a detection by its clip name (and day), None when it is not found."""
    sql = "SELECT Location FROM detections WHERE File_Name = ?" + (" AND Date = ?" if date else "") + " LIMIT 1"
    records = get_records(sql, (file_name, str(date)) if date else (file_name,))
    return records[0][0] if records else None


def get_todays_count_for(sci_name, date=None, loc=None):
    today = date or datetime.now().strftime("%Y-%m-%d")
    where, args = _loc_sql(loc)
    select_sql = "SELECT COUNT(*) FROM detections WHERE Sci_Name = ? AND Date = DATE(?)" + where
    records = get_records(select_sql, (sci_name, today, *args))
    return records[0][0] if records else 0


def get_todays_count_before(sci_name, time_of_day, date=None, loc=None):
    # today's detections of the species earlier than a time of day (HH:MM:SS): 0 = that one is the first of today
    today = date or datetime.now().strftime("%Y-%m-%d")
    where, args = _loc_sql(loc)
    select_sql = "SELECT COUNT(*) FROM detections WHERE Sci_Name = ? AND Date = DATE(?) AND Time < ?" + where
    records = get_records(select_sql, (sci_name, today, str(time_of_day), *args))
    return records[0][0] if records else 0


def get_this_weeks_count_for(sci_name, date=None, loc=None):
    today = date or datetime.now().strftime("%Y-%m-%d")
    # the 7 days up to the detection's own day, as the pages' "Last 7 days" (D-6 to D; 2026-11-17 review 4: '-7 day' made
    # 8 days; 2026-11-16 review 3: a backlog of yesterday also counted today's)
    where, args = _loc_sql(loc)
    select_sql = "SELECT COUNT(*) FROM detections WHERE Sci_Name = ? AND Date >= DATE(?, '-6 day') AND Date <= DATE(?)" + where
    records = get_records(select_sql, (sci_name, today, today, *args))
    return records[0][0] if records else 0


