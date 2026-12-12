################################################################################
# tests/helpers.py - HELPERS OF THE UNIT TESTS
#
# PURPOSE:
#   Helpers of the unit tests: the test data folder and a Settings stand-in.
#
# DEPENDENCIES:
#   - (none beyond the system)
#
# USAGE:
#   Referenced by scripts/birdnet_changeidentification.sh, scripts/disk_species_count.sh,
#   scripts/lib/clips.php, scripts/location_data.py, scripts/most_recent.sh, scripts/purge_protection.py,
#   scripts/purge_stage.py …
################################################################################

import os

TESTDATA = os.path.join(os.path.dirname(__file__), 'testdata')


class Settings(dict):
    # as the station's Settings (configparser): a missing key gives the fallback when one is passed
    def getint(self, key, fallback=None):
        value = self.get(key, fallback)
        return value if value is None else int(value)

    def getfloat(self, key, fallback=None):
        value = self.get(key, fallback)
        return value if value is None else float(value)

    @classmethod
    def with_defaults(cls):
        settings = {
            "OVERLAP": 0.0,
            "LATITUDE": 50,
            "LONGITUDE": 5,
            "CONFIDENCE": 0.7,
            "DATABASE_LANG": "en",
            "PRIVACY_THRESHOLD": 0.1,  # the filter on, cut-off at the top 10 predictions (0 = off)
            "EXTRACTION_LENGTH": 6,
            "MODEL": "BirdNET_GLOBAL_6K_V2.4_Model_FP16",
            "DATA_MODEL_VERSION": 1,
            "SENSITIVITY": 1.25,
            "SF_THRESH": 0.003,
            "APPRISE_NOTIFICATION_TITLE": "New backyard bird!",
            "APPRISE_NOTIFY_EACH_DETECTION": "0",
            "APPRISE_NOTIFY_NEW_SPECIES": "0",
            "APPRISE_NOTIFY_NEW_SPECIES_EACH_DAY": "0",
            "APPRISE_MIN_SEC_PER_SPECIES": "0"
        }
        return cls(settings)
