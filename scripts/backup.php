<?php
################################################################################
# scripts/backup.php - DOWNLOAD OF A SETTINGS BACKUP
#
# PURPOSE:
#   Sends the settings backup as a file: made now, or one kept on the station (?saved=<path>: a settings archive of
#   the folder of Backup settings or of ~/BirdSuite-Backup/config, where Factory settings saves one first). POST ?save=1
#   (owner 2026-11-08) makes the settings backup straight into the folder of the Settings section
#   (BACKUP_SETTINGS_DIR, else ~/BirdSuite-Backup/config) and answers JSON {ok, file} or {error}: no download, nothing
#   for the browser to keep or lose. Needs the login.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/backup_data.sh
#   - birdsuite-svc (sudo helper)
#
# USAGE:
#   Referenced by scripts/backup_import_page.php, scripts/station_backup.php
################################################################################

define('__ROOT__', dirname(dirname(__FILE__)));
require_once(__ROOT__.'/scripts/common.php');

$user = get_user();
$home = get_home();
ensure_authenticated(t('str_you_must_download_backup_help'));
session_write_close();  // a streamed backup takes minutes: the other pages of this browser do not wait for it

set_timezone();
$date = new DateTime();
$date_str = $date->format("Ymd\\THis");

// POST ?save=1: the settings backup written into the folder of the Settings section, as the station user (the archive
// holds the passwords and tokens of the station: only its user may read it)
if (isset($_GET['save'])) {
	header('Content-Type: application/json');
	if ($_SERVER['REQUEST_METHOD'] !== 'POST') { http_response_code(405); echo json_encode(array('error' => 'POST')); exit(); }
	$dir = backup_dir('BACKUP_SETTINGS_DIR');
	if (root_folder($dir) === false) { echo json_encode(array('error' => t('str_the_folder_cannot_be_opened', array('folder' => $dir)))); exit(); }
	$name = "backup-settings-$date_str.tar.xz";
	set_time_limit(0);
	exec(station_prefix() . 'sh -c ' . escapeshellarg('umask 077 && "$1" -a backup -f "$2" -m settings') . ' _ ' . escapeshellarg(BS_SCRIPTS . '/backup_data.sh')
		. ' ' . escapeshellarg("$dir/$name") . ' 2>&1', $out, $err);
	$ok = $err === 0 && station_user_is_file("$dir/$name");
	@file_put_contents(BS_STATE . '/backup_last.txt', date('c') . ' settings backup ' . ($ok ? "complete ($dir/$name)" : 'FAILED (exit ' . intval($err) . ')') . "\n");
	syslog($ok ? LOG_INFO : LOG_ERR, "BirdSuite settings backup to $dir " . ($ok ? 'complete' : 'failed'));
	echo json_encode($ok ? array('ok' => true, 'file' => "$dir/$name") : array('error' => trim(implode("\n", array_slice($out, -3))) ?: t('str_the_backup_failed')));
	exit();
}

header("Content-Description: File Transfer");
header("Content-Type: application/octet-stream");
// ?saved=<path>: a settings backup kept on the station (owner 2026-10-24: Factory settings saves one first in
// ~/BirdSuite-Backup/config; 2026-11-08: those of Backup settings in its folder); a bare name = ~/BirdSuite-Backup/config
if (isset($_GET['saved'])) {
	$s = (string)$_GET['saved'];
	$f = settings_archive_file(strpos($s, '/') === false ? BS_BACKUPS_CONFIG . "/$s" : $s);
	if ($f === false) { http_response_code(404); die(); }
	header('Content-Disposition: attachment; filename="' . basename($f) . '"');
	passthru(station_prefix() . 'cat ' . escapeshellarg($f));
	exit();
}
// ?mode=settings: the settings, lists, notifications and locations without the database (owner 2026-10-24); ?mode=config
// with the database; else everything with the audio (owner 2026-10-22)
$mode = in_array($_GET['mode'] ?? '', array('config', 'settings'), true) ? $_GET['mode'] : 'full';
header("Content-Disposition: attachment; filename=\"backup-" . ($mode !== 'full' ? $mode . '-' : '') . "$date_str.tar.xz\"");

$err=null;
set_time_limit(0);
ignore_user_abort(true);  // the end of this script still runs (lock removed, outcome logged) when the browser stops
// while the archive streams, php-fpm and caddy are not restarted (birdsuite-svc defers it): a restart cut the download
// and the browser kept a truncated archive without a word (2026-10-23 destructive phase NEW-REL-01)
$state = BS_STATE;
@file_put_contents("$state/backup_running", getmypid() . "\n" . date('c') . "\n");
passthru(station_prefix() . BS_SCRIPTS . "/backup_data.sh -a backup -f - -m $mode", $err);
@unlink("$state/backup_running");
$outcome = ($err === 0 && !connection_aborted()) ? 'complete' : ('INTERRUPTED (exit ' . intval($err) . (connection_aborted() ? ', browser disconnected' : '') . ')');
@file_put_contents("$state/backup_last.txt", date('c') . " $mode backup $outcome\n");
syslog($err === 0 ? LOG_INFO : LOG_ERR, "BirdSuite $mode backup download $outcome");
// the restarts asked while it streamed
$deferred = "$state/backup_deferred";
if (is_file($deferred)) {
	$lines = array_unique(array_filter(array_map('trim', file($deferred))));
	@unlink($deferred);
	foreach ($lines as $l) {
		if (preg_match('/^(restart|stop|disable-now)( [A-Za-z0-9@._-]+)+$/', $l)) exec('sudo -n ' . BS_SVC_HELPER . ' ' . $l . ' > /dev/null 2>&1 &');
	}
}
exit();
