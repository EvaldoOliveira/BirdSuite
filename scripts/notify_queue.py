#!/usr/bin/env python3
################################################################################
# scripts/notify_queue.py - SEND THE NOTIFICATIONS QUEUED WHILE THE STATION WAS OFFLINE
#
# PURPOSE:
#   Send the notifications queued while the station was offline (utils/notify_queue.py), and the BirdWeather
#   uploads kept meanwhile (utils/bw_outbox.py). Usage:
#   notify_queue.py flush | notify_queue.py add TITLE BODY (queued, sent by the next flush once there is
#   internet; nothing is queued while no channel is configured)
#
# DEPENDENCIES:
#   - scripts/utils/notifications.py
#   - scripts/utils/notify_queue.py
#   - scripts/utils/bw_outbox.py
#
# USAGE:
#   python3 scripts/notify_queue.py <arguments> (see main)
#   Referenced by scripts/doctor.php, scripts/field_daemon.py, scripts/utils/notify_queue.py
################################################################################

"""Send the notifications queued while the station was offline (utils/notify_queue.py), and the BirdWeather uploads kept
meanwhile (utils/bw_outbox.py, flush).
Usage: notify_queue.py flush | notify_queue.py add TITLE BODY (queued, sent by the next flush once there is internet;
nothing is queued while no channel is configured)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils.notifications import has_channels
from utils.notify_queue import enqueue, flush

if __name__ == '__main__' and sys.argv[1:] == ['flush']:
    print('sent', flush())
    # the BirdWeather uploads kept while offline (US-57, utils/bw_outbox.py, 2026-11-17 review 4)
    from utils import bw_outbox
    print('birdweather sent', bw_outbox.flush())
elif __name__ == '__main__' and len(sys.argv) == 4 and sys.argv[1] == 'add' and has_channels():
    enqueue(sys.argv[3], sys.argv[2])
