################################################################################
# tests/test_apprise_notifications.py - UNIT TESTS OF THE NOTIFICATIONS
#
# PURPOSE:
#   Unit tests of the Apprise notifications: the channels, the tiers and the texts sent.
#
# DEPENDENCIES:
#   - scripts/utils/notifications.py
#
# USAGE:
#   python3 tests/test_apprise_notifications.py <arguments> (see main)
################################################################################

import os
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch

from scripts.utils import db, notifications
from scripts.utils.notifications import sendAppriseNotifications
from tests.helpers import Settings


class TestAppriseNotifications(unittest.TestCase):

    def setUp(self):
        db.DB_PATH = self.db_file

    @classmethod
    def setUpClass(cls):
        cls.db_file = "test.db"
        cls.apprise_body_file = "test_apprise_body"
        cls.apprise_config_file = "test_apprise_config"

    def create_test_db(self):
        """ create a database connection to a SQLite database """
        conn = None
        try:
            conn = sqlite3.connect(self.db_file)
            sql_create_detections_table = """ CREATE TABLE IF NOT EXISTS detections (
                                            id integer PRIMARY KEY,
                                            Sci_Name text NOT NULL,
                                            Date date NOT NULL,
                                            Time time NULL,
                                            File_Name text NULL,
                                            Location integer NULL
                                        ); """
            cur = conn.cursor()
            cur.execute(sql_create_detections_table)
            # the species by its scientific name only (owner 2026-11-05): the common name is passed to the
            # notification, never stored
            # (2026-11-17 review 4) with its clip name and location: the counts are per location; a detection of the same
            # species at another location (Test / Playback) does not count
            sql = ''' INSERT INTO detections(Sci_Name, Date, File_Name, Location)
                  VALUES(?,?,?,?) '''

            today = datetime.now().strftime("%Y-%m-%d")  # SQLite stores date as YYYY-MM-DD
            cur.execute(sql, ["Myiarchus crinitus", today, "filename", 1])
            cur.execute(sql, ["Myiarchus crinitus", today, "playback", 3])
            conn.commit()

        except Exception as e:  # noqa: BLE001  the test reports any error as a failed check
            print(e)
        finally:
            if conn:
                conn.close()

    def create_apprise_config(self):
        with open(self.apprise_body_file, 'w') as f:
            f.write('A $common_name ($scientific_name) was just detected with a confidence of $conf_pct ($reason)')
        with open(self.apprise_config_file, 'w') as f:
            f.write('a dummy config')
        notifications.APPRISE_BODY = self.apprise_body_file
        notifications.APPRISE_CONFIG = self.apprise_config_file

    def tearDown(self):
        if os.path.exists(self.db_file):
            os.remove(self.db_file)
        if os.path.exists(self.apprise_body_file):
            os.remove(self.apprise_body_file)
        if os.path.exists(self.apprise_config_file):
            os.remove(self.apprise_config_file)

    def get_default_params(self):
        return {
            "sci_name": "Myiarchus crinitus",
            "com_name": "Great Crested Flycatcher",
            "confidence": "0.91",
            "confidencepct": "91",
            "path": "filename",
            # the detection's own day, the one its database row has: the counts are of that day (2026-11-16 review)
            "date": datetime.now().strftime("%Y-%m-%d"),
            "time_of_day": "06:06:06",
            "week": "06",
            "latitude": "-1",
            "longitude": "-1",
            "cutoff": "0.7",
            "sens": "1.25",
            "overlap": "0.0"
        }

    @patch('scripts.utils.helpers._load_settings')
    @patch('scripts.utils.notifications.notify')
    def test_notifications(self, mock_notify, mock_load_settings):
        self.create_test_db()
        self.create_apprise_config()
        notifications.DB_PATH = self.db_file
        settings_dict = Settings.with_defaults()

        mock_load_settings.return_value = settings_dict
        sendAppriseNotifications(**self.get_default_params())

        # No active apprise notifications configured. Confirm no notifications.
        self.assertEqual(mock_notify.call_count, 0)

        # Add daily notification.
        mock_notify.reset_mock()
        settings_dict["APPRISE_NOTIFY_NEW_SPECIES_EACH_DAY"] = "1"
        mock_load_settings.return_value = settings_dict
        sendAppriseNotifications(**self.get_default_params())

        self.assertEqual(mock_notify.call_count, 1)
        self.assertEqual(
            mock_notify.call_args_list[0][0][0],
            "A Great Crested Flycatcher (Myiarchus crinitus) was just detected with a confidence of 91 (first time today)"
        )

        # Add new species notification.
        mock_notify.reset_mock()
        settings_dict["APPRISE_NOTIFY_NEW_SPECIES"] = "1"
        mock_load_settings.return_value = settings_dict
        sendAppriseNotifications(**self.get_default_params())

        # one message per detection with every reason that applies (BirdSuite: the reasons are joined)
        self.assertEqual(mock_notify.call_count, 1)
        self.assertEqual(
            mock_notify.call_args_list[0][0][0],
            "A Great Crested Flycatcher (Myiarchus crinitus) was just detected with a confidence of 91 "
            "(first time today, only seen 1 times in last 7d)"
        )

        # Add each species notification: it only applies when no other reason does, so still one message.
        mock_notify.reset_mock()
        settings_dict["APPRISE_NOTIFY_EACH_DETECTION"] = "1"
        mock_load_settings.return_value = settings_dict
        sendAppriseNotifications(**self.get_default_params())

        self.assertEqual(mock_notify.call_count, 1)


if __name__ == '__main__':
    unittest.main()
