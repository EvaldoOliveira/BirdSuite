<?php
################################################################################
# scripts/danger_run.php - THE DANGER ZONE COMMANDS ON A SCREEN OF THEIR OWN, AS THE UPDATE
#
# PURPOSE:
#   The danger zone commands on a screen of their own, as the update (owner 2026-10-26): ?start (POST, cmd =
#   clear_all_data.sh or factory_settings.sh, or restore_settings with file = a settings archive the station can
#   read: Restore of Backup/Import and of the first-run wizard, owner 2026-11-08) runs it detached from the web
#   request (setsid: a restart of the
#   web server would end a request that waited for it), its output in state/web_danger.log; ?log&from=N
#   answers what was added since byte N and, at the end, the exit code (as status.php ?update=log); ?restore_log
#   answers the log of the last upload restore (scripts/restore.php). The restore of a settings backup may run
#   before the station has a password, from the first-run wizard (firstrun_open, owner 2026-11-08).
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/clear_all_data.sh
#   - scripts/factory_settings.sh
#
# USAGE:
#   Referenced by scripts/station_backup.php
################################################################################

require_once __DIR__ . '/common.php';
$dir = BS_STATE;
@mkdir($dir, 0775, true);
$log = $dir . '/web_danger.log';
$mark = '__BIRDSUITE_DANGER_EXIT__';
// the first-run wizard restores a settings backup before the station has a password (firstrun_open): the restore and its
// log go without the login then; the restore ends the first run (and may bring a password), so its log stays readable
// for an hour after it started from the wizard (state/firstrun_restore)
$fr_mark = $dir . '/firstrun_restore';
$fr_recent = is_file($fr_mark) && filemtime($fr_mark) > time() - 3600;
if (isset($_GET['start']) && ($_POST['cmd'] ?? '') === 'restore_settings') ensure_authenticated_or_firstrun(t('str_you_must_change_the_settings_help'));
elseif (!isset($_GET['start']) && $fr_recent) {
	// the two log reads of that hour need only to come from the station's own pages (2026-11-19 sweep: the rule above
	// was not what the code did; as soon as the restored settings held a password the wizard's own reads got 401 and
	// the run screen asked for the login every 2 s for ever)
	if (!firstrun_open() && !is_same_origin_request()) { header('HTTP/1.0 403 Forbidden'); echo t('str_refused_the_request_came_from_help'); exit; }
	if (firstrun_open()) ensure_authenticated_or_firstrun();
}
else ensure_authenticated(t('str_you_must_change_the_settings_help'));
header('Content-Type: application/json');
// ?restore_log: the log of the last upload restore (scripts/restore.php writes it), for the wizard
if (isset($_GET['restore_log'])) {
	echo json_encode(array('text' => preg_replace('/\e\[[0-9;?]*[A-Za-z]/', '', (string)@file_get_contents(BS_RECS . '/restore.log'))));
	die();
}
if (isset($_GET['start']) && $_SERVER['REQUEST_METHOD'] === 'POST') {
	$cmd = (string)($_POST['cmd'] ?? '');
	if (!in_array($cmd, array('clear_all_data.sh', 'factory_settings.sh', 'restore_settings'), true)) { echo json_encode(array('ok' => false)); die(); }
	$run = escapeshellarg(BS_SCRIPTS . '/' . $cmd);
	if ($cmd === 'restore_settings') {
		$f = settings_archive_file($_POST['file'] ?? '');
		if ($f === false) { echo json_encode(array('ok' => false, 'error' => t('str_not_a_settings_backup'))); die(); }
		$cmd = 'backup_data.sh -a restore -f ' . basename($f);
		$run = station_prefix() . escapeshellarg(BS_SCRIPTS . '/backup_data.sh') . ' -a restore -f ' . escapeshellarg($f);
	}
	$txt = (string)@file_get_contents($log);
	if ($txt !== '' && strpos($txt, $mark) === false && filemtime($log) > time() - 1800) { echo json_encode(array('ok' => false, 'busy' => true)); die(); }
	if (firstrun_open()) @touch($fr_mark);
	file_put_contents($log, '$ ' . $cmd . "\n");
	shell_exec('setsid -f sh -c ' . escapeshellarg($run . '; echo "' . $mark . ' $?"')
		. ' >> ' . escapeshellarg($log) . ' 2>&1 < /dev/null');
	echo json_encode(array('ok' => true));
	die();
}
$from = max(0, intval($_GET['from'] ?? 0));
$txt = (string)@file_get_contents($log);
$new = substr($txt, min($from, strlen($txt)));
$code = preg_match('/' . $mark . ' (\d+)/', $txt, $m) ? intval($m[1]) : null;
$new = preg_replace('/' . $mark . ' \d+\s*/', '', preg_replace('/\e\[[0-9;?]*[A-Za-z]/', '', $new));
echo json_encode(array('text' => $new, 'size' => strlen($txt), 'done' => $code !== null, 'code' => $code));
