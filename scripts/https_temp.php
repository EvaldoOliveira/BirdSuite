<?php
################################################################################
# scripts/https_temp.php - HTTPS FOR A MOMENT
#
# PURPOSE:
#    https for a moment (owner 2026-10-29, US-126): the station runs on http; browsers give a page the device's GPS only over
#   https, so the GPS button of the location map switches https on here, reads the position in a small https window
#   (scripts/gps.php) and switches it off again. POST only, after the login.
#     POST https_temp.php?on=1     https on for 10 minutes at most (state/https_temp = the time it ends); answers at once,
#                                  the web server is rewritten and restarted in the background
#     POST https_temp.php?state=1  {ok: true} once https answers (the page asks every second, up to 30 s)
#     POST https_temp.php?off=1    https off (nothing changes with HTTPS_ALWAYS = 1 or 2: https always answers)
#   With HTTPS_ALWAYS off the web server listens on https only during that moment (owner 2026-12-11: the phone's question
#   about the station's own certificate confuses a new user), so on and off rewrite its configuration
#   (birdsuite-root caddyfile, run detached: its restart would cut this very request). The field service
#   (field_daemon.py) switches it off when the time is over and the page did not.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/field_daemon.py
#
# USAGE:
#   Referenced by homepage/static/location-picker.js, homepage/static/review-player.js,
#   scripts/field_daemon.py, scripts/lib/station.php, scripts/share.php, scripts/update_caddyfile.sh
################################################################################

require_once __DIR__ . '/common.php';
header('Content-Type: application/json');
if ($_SERVER['REQUEST_METHOD'] !== 'POST') { echo json_encode(array('ok' => false)); die(); }
// open to the First Run as the wizard itself: its map's GPS needs https (bug of the 2026-12-12 clean install)
ensure_authenticated_or_firstrun('str_you_must_change_the_settings_help');
session_write_close();  // the window's other requests are not held while the web server restarts
$flag = BS_HTTPS_TEMP;
$always = station_https_always();
// the web server's configuration written again and Caddy restarted, detached from this request
$apply = function () { exec('setsid nohup sh -c ' . escapeshellarg('sleep 1; sudo -n ' . BS_ROOT_HELPER . ' caddyfile') . ' > /dev/null 2>&1 &'); };
$answers = function () { $s = @stream_socket_client('tcp://127.0.0.1:443', $en, $es, 1); if ($s) { fclose($s); return true; } return false; };
if (isset($_GET['on'])) {
	if (!$always) {
		$was = is_file($flag);
		if (@file_put_contents($flag, (string)(time() + 600)) === false) { echo json_encode(array('ok' => false, 'error' => t('str_cannot_switch_https_on'))); die(); }
		if (!$was || !$answers()) $apply();
	}
	echo json_encode(array('ok' => true));
} elseif (isset($_GET['state'])) {
	echo json_encode(array('ok' => $answers()));
} elseif (isset($_GET['off'])) {
	if (!$always && is_file($flag)) { @unlink($flag); $apply(); }
	echo json_encode(array('ok' => true));
} else {
	echo json_encode(array('ok' => false));
}
