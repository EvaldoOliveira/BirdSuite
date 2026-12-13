<?php
################################################################################
# scripts/hardening.php - THE OPTIONAL HARDENING: STATE AND CHANGES (ENDPOINT)
#
# PURPOSE:
#   The endpoint of System › Hardening (owner 2026-12-13). GET ?status=1: the state of the three parts, whether a
#   change is running and the last change's output, as JSON. POST part=firewall|updates|ssh state=on|off: starts the
#   change in the background (birdsuite-root harden, root's own copy of the engine; one at a time) and answers at
#   once; the page polls the state until it ends. Same role as the page (admin), same-origin only (ensure_role).
#
# DEPENDENCIES:
#   - scripts/common.php, birdsuite-root (sudo helper, task harden)
#
# USAGE:
#   scripts/hardening.php?status=1 (GET) | scripts/hardening.php (POST part, state)
#   Referenced by scripts/hardening_page.php
################################################################################

require_once __DIR__ . '/common.php';
ensure_role(view_entry('Hardening')['open']);
session_write_close();
header('Content-Type: application/json');

// the helper's state line: firewall=1 updates=0 ssh=1 other_firewall=0 running=0
function hardening_state(&$msg) {
	$o = array();
	$rc = 1;
	exec('sudo -n ' . BS_ROOT_HELPER . ' harden status 2>&1', $o, $rc);
	$line = trim(implode(' ', $o));
	if ($rc !== 0 || !preg_match_all('~\b(firewall|updates|ssh|other_firewall|running)=([01])\b~', $line, $m, PREG_SET_ORDER)) {
		$msg = t('str_the_root_helper_does_not_know_help');
		return null;
	}
	$s = array();
	foreach ($m as $x) $s[$x[1]] = intval($x[2]);
	return $s;
}

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
	$part = (string)($_POST['part'] ?? '');
	$state = (string)($_POST['state'] ?? '');
	if (!in_array($part, array('firewall', 'updates', 'ssh'), true) || !in_array($state, array('on', 'off'), true)) {
		echo json_encode(array('ok' => false, 'msg' => 'bad request'));
		exit;
	}
	$msg = '';
	$s = hardening_state($msg);
	if ($s === null) { echo json_encode(array('ok' => false, 'msg' => $msg)); exit; }
	if ($s['running'] === 1) { echo json_encode(array('ok' => false, 'msg' => t('str_a_hardening_change_is_running_help'))); exit; }
	// in the background: the packages take a minute or two, the page polls the state
	exec('sudo -n ' . BS_ROOT_HELPER . ' harden ' . escapeshellarg($part) . ' ' . escapeshellarg($state) . ' > /dev/null 2>&1 &');
	echo json_encode(array('ok' => true));
	exit;
}

$msg = '';
$s = hardening_state($msg);
if ($s === null) { echo json_encode(array('ok' => false, 'msg' => $msg)); exit; }
$log = array();
exec('sudo -n ' . BS_ROOT_HELPER . ' harden log 2>/dev/null', $log);
// the last change only: from its "== date part state" line on
$start = 0;
foreach ($log as $i => $l) if (strncmp($l, '== ', 3) === 0 && strpos($l, '== end') !== 0) $start = $i;
echo json_encode(array('ok' => true, 'state' => $s, 'log' => implode("\n", array_slice($log, $start))));
