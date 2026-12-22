<?php
################################################################################
# scripts/location_data.php - THE DATA JOBS: ENDPOINTS AND THE PER-LOCATION ROWS OF DATA AND BACKUP/IMPORT
#
# PURPOSE:
#   The endpoints behind Data › Data and Data › Backup/Import (the job state, the import peek, the disk
#   settings, the period preview, the job controls and the job start), and ld_rows(), the per-location rows
#   both pages show. The work runs in the background as the station user (scripts/location_data.py), one job
#   at a time. The pages themselves are data_page.php and backup_import_page.php (owner 2026-11-06: one file
#   served both).
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/location_data.py (the engine), scripts/disk_species_count.sh, scripts/clip_dispose.py
#
# USAGE:
#   Requested directly: ?job ?peek=<folder> ?period=1&from=&to=[&sci=] ?disk_count=1, POST ?disk=1
#   ?ctl=pause|continue|cancel ?run=1
#   Included by the pages (require_once): the functions only, no endpoint runs.
################################################################################

require_once __DIR__ . '/common.php';

$home = get_home();
$user = get_user();
$job_file = BS_STATE . '/location_job.json';

// a folder of the station user's home or a mounted share, seen with the station user's own rights (owner 2026-10-23)
function ld_folder($p) {
	return root_folder($p);
}
// a backup to import or peek: a folder, or a backup archive (.tar.zst, owner 2026-11-08) the station user can read
function ld_backup($p) {
	$p = (string)$p;
	if (preg_match('/\.tar\.zst$/', $p)) {
		$d = root_folder(dirname($p));
		return $d !== false && station_user_is_file("$d/" . basename($p)) ? "$d/" . basename($p) : false;
	}
	return root_folder($p);
}
function ld_job() {
	global $job_file;
	$j = json_decode((string)@file_get_contents($job_file), true) ?: array();
	// a job whose process is gone (station restarted, process killed) is shown as stopped, so a new one can start
	if (in_array($j['status'] ?? '', array('running', 'paused', 'cancelling'), true)
			&& strpos((string)@file_get_contents('/proc/' . intval($j['pid'] ?? 0) . '/cmdline'), 'location_data.py') === false) {
		$j['status'] = 'error';
		$j['error'] = t('str_interrupted_the_job_was_help');
		$j['finished'] = $j['finished'] ?? '';
	}
	return $j;
}

// the rows of the two pages: per location its detections, removed ones, first and last day, format; the removed
// detections per species (Restore), the orphans (outside every location), the species of Remove by period
function ld_rows($ld_mode) {
	// per location: detections, removed ones, first and last day (main tables: the header filter does not apply).
	// 2026-11-03 destructive phase SCL-13 (3.2 s at ten times the station's data): a COUNT walks every detection of the
	// location, so the days before today are counted once and kept in the state folder until a past change (the
	// past_changes counters, kept by triggers: removal, restore, move, import) or a new day; today is counted live from
	// the (Location, Date) index; first and last day are two index lookups
	$db = new SQLite3(BS_DB, SQLITE3_OPEN_READONLY);
	$db->busyTimeout(5000);
	// PHP's day (set_timezone): SQLite's 'localtime' keeps php-fpm's first zone (2026-11-16 review 4, T3-01)
	$today = date('Y-m-d');
	$past_sig = (string)$db->querySingle("SELECT group_concat(Month || ':' || N) FROM (SELECT Month, N FROM past_changes ORDER BY Month)");
	$past_file = BS_STATE . '/cache/location-counts.json';
	$past = is_file($past_file) ? (json_decode((string)@file_get_contents($past_file), true) ?: array()) : array();
	$past_key = md5($today . '|' . $past_sig);
	if (($past['key'] ?? '') !== $past_key) $past = array('key' => $past_key, 'n' => array());
	$past_changed = false;
	$rows = array();
	$n_answers = intval($db->querySingle('SELECT MAX(rowid) FROM detection_reviews'));
	$answers_per_loc = null;
	foreach (locations_load() as $l) {
		$w = location_sql($l);
		$id = (string)intval($l['id']);
		if (!isset($past['n'][$id])) {
			$past['n'][$id] = intval($db->querySingle("SELECT COUNT(*) FROM main.detections WHERE $w AND Date < '" . SQLite3::escapeString($today) . "'"));
			$past_changed = true;
		}
		$n_today = intval($db->querySingle("SELECT COUNT(*) FROM main.detections WHERE $w AND Date >= '" . SQLite3::escapeString($today) . "'"));
		$l['n'] = $past['n'][$id] + $n_today;
		$l['first'] = (string)$db->querySingle("SELECT MIN(Date) FROM main.detections WHERE $w");
		$l['last'] = (string)$db->querySingle("SELECT MAX(Date) FROM main.detections WHERE $w");
		$l['removed'] = 0;
		// the review columns of Data (owner 2026-11-08): Confirmed (answered Yes), To review (Review later), Ignored (the
		// ignored records, as Delete and Empty the trash choose them: a cause, or an excluded species not answered Yes);
		// each a look-up of the few reviewed clips through the File_Name index
		$l['confirmed'] = $l['unsure'] = $l['ignored'] = 0;
		if ($ld_mode === 'data') {
			// the smaller side drives (2026-11-18 run 22: one pass over every Yes / Review later answer of the station per
			// location and answer, 0.5 s each at a million detections with many answers): a location with fewer
			// detections than there are answers (MAX(rowid), their count without reading them) walks its own detections
			// by the (Location, ...) index and looks up each one's answer by the File_Name key; the others share one pass
			// over the answers for all locations. File_Name is the answers' key, so a detection meets one answer at most:
			// the same counts as the IN form ($w names Location alone: the answers have no such column)
			$by_ans = array('yes' => 'confirmed', 'unsure' => 'unsure');
			if ($l['n'] < $n_answers) {
				$res = $db->query("SELECT r.Verdict, COUNT(*) FROM main.detections d CROSS JOIN detection_reviews r ON r.File_Name = d.File_Name WHERE $w AND r.Verdict IN ('yes', 'unsure') GROUP BY r.Verdict");
				while ($res && ($r = $res->fetchArray(SQLITE3_NUM))) $l[$by_ans[$r[0]]] = intval($r[1]);
			} else {
				if ($answers_per_loc === null) {
					$answers_per_loc = array();
					$res = $db->query("SELECT d.Location, r.Verdict, COUNT(*) FROM detection_reviews r CROSS JOIN main.detections d ON d.File_Name = r.File_Name WHERE r.Verdict IN ('yes', 'unsure') GROUP BY d.Location, r.Verdict");
					while ($res && ($r = $res->fetchArray(SQLITE3_NUM))) $answers_per_loc[(string)$r[0]][$r[1]] = intval($r[2]);
				}
				foreach ($by_ans as $v => $k) $l[$k] = $answers_per_loc[$id][$v] ?? 0;
			}
			$l['ignored'] = intval($db->querySingle("SELECT COUNT(*) FROM main.detections WHERE $w AND " . ignored_sql($db)));
		}
		$rows[] = $l;
	}
	// the removed detections per location and species: Restore (all or one species) until Purge Removed (US-13)
	$removed_sp = array();
	$res = $db->query('SELECT Location, Sci_Name, COUNT(*) AS n FROM deleted_detections GROUP BY Location, Sci_Name ORDER BY n DESC');
	while ($res && ($r = $res->fetchArray(SQLITE3_ASSOC))) { $r['com'] = common_name($r['Sci_Name']); $removed_sp[intval($r['Location'])][] = $r; }
	foreach ($rows as $k => $l) $rows[$k]['removed'] = array_sum(array_column($removed_sp[intval($l['id'])] ?? array(), 'n'));
	// the removed detections of a location deleted since (or of none): one line "Outside every location" with the same
	// Restore (into the current location, play.php loc=none) and Purge Removed (run 5 RV2, PUR-01: 225 of them were shown
	// nowhere and the clips stayed in the Removed folder for good); the ids of those locations beside its name
	$orphans = array('n' => 0, 'ids' => array(), 'sp' => array());
	$known = array_flip(array_map(function ($l) { return intval($l['id']); }, $rows));
	foreach ($removed_sp as $lid => $list) {
		if (isset($known[$lid])) continue;
		$orphans['ids'][] = $lid;
		foreach ($list as $r) {
			$orphans['n'] += intval($r['n']);
			if (!isset($orphans['sp'][$r['Sci_Name']])) $orphans['sp'][$r['Sci_Name']] = array('Sci_Name' => $r['Sci_Name'], 'com' => $r['com'], 'n' => 0);
			$orphans['sp'][$r['Sci_Name']]['n'] += intval($r['n']);
		}
	}
	usort($orphans['sp'], function ($a, $b) { return $b['n'] <=> $a['n']; });
	if ($past_changed) {
		if (!is_dir(dirname($past_file))) @mkdir(dirname($past_file), 0775, true);
		$tmp = @tempnam(dirname($past_file), 'loc-');
		if ($tmp !== false && @file_put_contents($tmp, json_encode($past)) !== false) @rename($tmp, $past_file); elseif ($tmp) @unlink($tmp);
	}
	// the species detected, for Remove by period (one species or all): each species found by an index jump to the next
	// one (SCL-13: a GROUP BY walked the whole index, 1.1 s at ten times the data; this is a few milliseconds), its name
	// presentation only (common_name(), owner 2026-11-05), sorted by it in PHP
	$period_sp = array();
	if ($ld_mode === 'data') {
		$res = $db->query('WITH RECURSIVE s(sci) AS (SELECT MIN(Sci_Name) FROM main.detections'
			. ' UNION ALL SELECT (SELECT MIN(Sci_Name) FROM main.detections WHERE Sci_Name > s.sci) FROM s WHERE s.sci IS NOT NULL)'
			. ' SELECT sci AS Sci_Name FROM s WHERE sci IS NOT NULL');
		while ($res && ($r = $res->fetchArray(SQLITE3_ASSOC))) $period_sp[] = array('Sci_Name' => $r['Sci_Name'], 'com' => common_name($r['Sci_Name']));
		// accents and case folded first, as the pages' own re-sort (2026-11-16 review 4: Águia went after Zabelê)
		usort($period_sp, function ($a, $b) { return strcmp(fold_text($a['com']), fold_text($b['com'])) ?: strcmp($a['com'], $b['com']); });
	}
	$db->close();
	// the format of each location's clips (owner 2026-10-24): BirdSuite (scientific name) or BirdNET (a common-name language)
	$fmts = $ld_mode !== 'data' ? array() : (json_decode((string)shell_exec(station_prefix() . 'timeout 60 python3 ' . escapeshellarg(BS_SCRIPTS . '/location_data.py') . ' formats 2>/dev/null'), true) ?: array());
	// (location_data.py formats: the clips not named by the scientific name; the others are the location's count minus them)
	$fmt_text = function ($f, $n) {
		if (!$f || $n === 0) return '';
		$lang = $f['lang'] !== '' ? t(common_name_languages()[$f['lang']] ?? $f['lang']) : t('str_unknown_language');
		if ($f['birdnet'] === 0) return t('str_scientific_birdsuite');
		if ($f['birdnet'] >= $n) return t('str_birdnet', array('lang' => $lang));
		return t('str_scientific_birdsuite_plus_birdnet', array('n' => fmt_num($f['birdnet']), 'lang' => $lang));
	};
	$cur = location_current();
	$stations = is_file(BS_CONFIG . '/stations.json') ? (json_decode((string)file_get_contents(BS_CONFIG . '/stations.json'), true) ?: array()) : array();
	$h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
	return compact('rows', 'removed_sp', 'orphans', 'period_sp', 'fmts', 'fmt_text', 'cur', 'stations', 'h');
}

// the endpoints: only when this file is the request (the pages include it for the functions above)
if (realpath($_SERVER['SCRIPT_FILENAME'] ?? '') !== __FILE__) return;

if (isset($_GET['job'])) { header('Content-Type: application/json'); echo json_encode(ld_job(), JSON_UNESCAPED_UNICODE); die(); }
if (isset($_GET['peek'])) { // a folder to import: what it holds, BirdSuite or BirdNET, and the language (location_data.py peek)
	ensure_authenticated();   // as every other endpoint of the page (Gitea #103: it ran the engine on any folder without the login)
	session_write_close();  // up to 60 s: the job's progress poll and the other tabs do not wait behind it
	header('Content-Type: application/json');
	$d = ld_backup($_GET['peek']);
	$m = $d ? json_decode((string)shell_exec(station_prefix() . 'timeout 60 python3 ' . escapeshellarg(BS_SCRIPTS . '/location_data.py')
		. ' peek ' . escapeshellarg($d) . ' 2>/dev/null'), true) : null;
	if (is_array($m) && ($m['lang'] ?? '') !== '') $m['lang_name'] = t(common_name_languages()[$m['lang']] ?? $m['lang']);
	echo json_encode($m ?: array('error' => t('str_not_a_backup_no_location_json_help')), JSON_UNESCAPED_UNICODE);
	die();
}
// the folder of a section of Backup/Import (owner 2026-11-08): POST ?dirs=1 with {key, path}; '' = the default
// (backup_dir_default). Export / Backup and Settings write there, so the station user must be able to write in it; Import only
// reads. Answers OK and the folder kept, or why it cannot be used.
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_GET['dirs'])) {
	ensure_authenticated(t('str_you_must_change_the_settings_help'));
	header('Content-Type: application/json');
	$p = json_decode((string)file_get_contents('php://input'), true) ?: array();
	$key = (string)($p['key'] ?? '');
	if (!in_array($key, array('BACKUP_EXPORT_DIR', 'BACKUP_IMPORT_DIR', 'BACKUP_SETTINGS_DIR', 'EBIRD_EXPORT_DIR'), true)) { echo json_encode(array('error' => 'Error')); die(); }
	// typed or pasted (owner 2026-11-08): a Windows network path becomes the station's mount of that share; a folder that
	// does not exist yet is made for Export and Settings when the station user can (its parent writable)
	$path = trim((string)($p['path'] ?? ''));
	$sp = $path === '' ? '' : station_path($path);
	if ($sp === false) { echo json_encode(array('error' => t('str_not_a_folder_of_the_station_help'))); die(); }
	$d = $sp === '' || $sp === backup_dir_default($key) ? '' : root_folder($sp);
	if ($d === false && $key !== 'BACKUP_IMPORT_DIR' && !preg_match('~^/(proc|sys|dev|run)(/|$)~', $sp)) {
		exec(station_user_cmd('mkdir -p -- ' . escapeshellarg($sp)) . ' 2>/dev/null');
		$d = root_folder($sp);
	}
	if ($d === false) { echo json_encode(array('error' => t('str_the_folder_cannot_be_opened', array('folder' => $sp)))); die(); }
	if (preg_match('/["`$\\\\\n]/', (string)$d)) { echo json_encode(array('error' => t('str_folder_not_allowed'))); die(); }
	if ($key !== 'BACKUP_IMPORT_DIR') {
		exec(station_prefix() . 'test -w ' . escapeshellarg($d === '' ? backup_dir($key) : $d), $o, $rc);
		if ($rc !== 0) { echo json_encode(array('error' => t('str_the_station_cannot_write_in_help'))); die(); }
	}
	if (!conf_set_many(array($key => (string)$d), $err)) { echo json_encode(array('error' => $err)); die(); }
	echo json_encode(array('ok' => true, 'path' => backup_dir($key)));
	die();
}
// the settings archives of a folder (Backup settings, Factory settings) for the restore lists: GET ?archives=<folder>
if (isset($_GET['archives'])) {
	ensure_authenticated_or_firstrun();
	header('Content-Type: application/json');
	$sp = station_path((string)$_GET['archives']);
	$d = $sp === false ? false : root_folder($sp);
	// a folder that does not exist yet (the default one on a new card) simply holds no archive
	if ($d === false && $sp !== false && !file_exists($sp)) { echo json_encode(array('path' => $sp, 'files' => array())); die(); }
	echo json_encode($d === false ? array('error' => t('str_not_a_folder_of_the_station_help')) : array('path' => $d, 'files' => settings_archives($d)));
	die();
}
// the disk management settings, edited under the life cycle of the sounds of Data › Data (owner 2026-10-24): POST ?disk=1 with {KEY: value}; each key checked against its range
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_GET['disk'])) {
	ensure_authenticated(t('str_you_must_change_the_settings_help'));
	$p = json_decode((string)file_get_contents('php://input'), true) ?: array();
	// 0 keeps everything in each of them (owner 2026-10-24); a threshold under 20% other than 0 is raised to 20
	$ranges = array('PURGE_THRESHOLD' => array(0, 99), 'PURGE_PROTECT_TOP_N' => array(0, 100), 'MAX_FILES_SPECIES_DAY' => array(0, 100000),
		'PURGE_RECENT_DAYS' => array(0, 365), 'MAX_FILES_SPECIES' => array(0, 100000), 'IGNORED_PURGE_DAYS' => array(0, 3650));
	$c = array();
	$set = function ($k, $v) use (&$c) { $c[$k] = $v; };
	foreach ($ranges as $k => $r) if (isset($p[$k])) {
		$v = max($r[0], min($r[1], intval($p[$k])));
		if ($k === 'PURGE_THRESHOLD' && $v > 0 && $v < 20) $v = 20;
		$set($k, $v);
	}
	if (isset($p['FULL_DISK']) && in_array($p['FULL_DISK'], array('purge', 'keep', 'external'), true)) $set('FULL_DISK', $p['FULL_DISK']);
	// US-128: the external folder (one the station user can enter and write to) and what happens when it cannot be used
	$msg = 'OK';
	if (isset($p['FULL_DISK_PATH'])) {
		$d = $p['FULL_DISK_PATH'] === '' ? '' : root_folder($p['FULL_DISK_PATH']);
		// no quote, backtick, dollar, backslash or line break, as the folders above (2026-11-14 review: one backslash short,
		// the pattern read "backslash or the letter n" and refused every folder with an n in its path, /mnt/... first of all)
		if ($d === false || preg_match('/["`$\\\\\n]/', (string)$d)) { echo t('str_folder_not_allowed'); die(); }
		$set('FULL_DISK_PATH', (string)$d);
	}
	if (isset($p['FULL_DISK_FALLBACK']) && in_array($p['FULL_DISK_FALLBACK'], array('keep', 'purge'), true)) $set('FULL_DISK_FALLBACK', $p['FULL_DISK_FALLBACK']);
	if (!conf_set_many($c, $err)) { echo $err; die(); }
	if (($p['FULL_DISK'] ?? '') === 'external') {
		// said at once when the folder cannot be used (not writable, full, on the station's own disk)
		$out = trim((string)shell_exec(station_prefix() . escapeshellarg(BS_PYTHON) . ' ' . escapeshellarg(BS_SCRIPTS . '/clip_dispose.py') . ' --check 2>&1; echo " rc=$?"'));
		if (!preg_match('/ rc=0$/', $out) || strpos($out, 'fallback purge') !== false) $msg = 'OK ' . preg_replace('/ rc=\d+$/', '', $out);
	}
	echo $msg;
	die();
}
// Remove by period (US-13): what it would take, per species, with the totals of detections and files (JSON)
function ld_period_ok($from, $to) {
	return preg_match('/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/', $from) && preg_match('/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/', $to) && $from <= $to;
}
if (isset($_GET['period'])) {
	ensure_authenticated();
	header('Content-Type: application/json');
	$from = str_replace('T', ' ', (string)($_GET['from'] ?? '')); $to = str_replace('T', ' ', (string)($_GET['to'] ?? ''));
	$sci = (string)($_GET['sci'] ?? '');
	if (!ld_period_ok($from, $to) || !preg_match('/^[A-Za-z .()\'-]{0,80}$/', $sci)) { echo json_encode(array('error' => t('str_choose_a_valid_period'))); die(); }
	// &loc=<id>: only that location (owner 2026-11-08, the advanced choice of Move to the trash)
	$ploc = intval($_GET['loc'] ?? 0);
	session_write_close();  // up to 60 s on a large database: the other requests of this browser do not wait behind it
	// a timeout (exit 124) or a failure of the engine is said as such (Gitea #104: both read "choose a valid period")
	exec(station_prefix() . 'timeout 60 python3 ' . escapeshellarg(BS_SCRIPTS . '/location_data.py') . ' period '
		. escapeshellarg($from) . ' ' . escapeshellarg($to) . ($sci !== '' ? ' ' . escapeshellarg($sci) : '') . ($ploc > 0 && location_by_id($ploc) ? ' --loc ' . $ploc : '') . ' 2>/dev/null', $lines, $rc);
	$out = implode("\n", $lines);
	if (json_decode($out, true) !== null) echo $out;
	else echo json_encode(array('error' => t($rc === 124 ? 'str_the_preview_took_too_long_help' : 'str_the_preview_failed_help')));
	die();
}
// the preview of the guided flows of Data (owner 2026-11-08): GET ?select=1 with op (trash = detections still here, to
// move to the trash; restore / purge = detections in the trash), locs (ids, 'none' = outside every location, comma
// separated), what (all | ignored | period), from / to / sci. Answers {n, species: [{sci, com, n}]}.
function ld_select_sql($op, $locs, $q) {
	$table = $op === 'trash' ? 'main.detections' : 'deleted_detections';
	$parts = array();
	foreach ($locs as $l) {
		if ($op === 'trash') {
			$loc = location_by_id($l);
			if ($loc) $parts[] = '(' . location_sql($loc) . ')';
		} else {
			$w = removed_loc_sql($l);
			if ($w !== '') $parts[] = '(' . $w . ')';
		}
	}
	if (!$parts) return null;
	$where = '(' . implode(' OR ', $parts) . ')';
	$what = (string)($q['what'] ?? 'all');
	$tf = $what === 'all' ? '' : trash_filter_sql($what === 'ignored' ? array('what' => 'ignored') : $q);
	if ($tf !== '') $where .= " AND $tf";
	return array($table, $where);
}
function ld_select_locs($v) {
	return array_values(array_filter(explode(',', (string)$v), function ($x) { return $x === 'none' || ctype_digit($x); }));
}
if (isset($_GET['select'])) {
	ensure_authenticated();
	header('Content-Type: application/json');
	$op = in_array($_GET['op'] ?? '', array('trash', 'restore', 'purge'), true) ? $_GET['op'] : 'trash';
	$sel = ld_select_sql($op, ld_select_locs($_GET['locs'] ?? ''), $_GET);
	if (!$sel) { echo json_encode(array('error' => t('str_choose_a_location'))); die(); }
	list($table, $where) = $sel;
	$sci = (string)($_GET['sci'] ?? '');
	if (($_GET['what'] ?? '') === 'period' && $sci !== '') $where .= ' AND Sci_Name = :s';
	$db = new SQLite3(BS_DB, SQLITE3_OPEN_READONLY);
	$db->busyTimeout(5000);
	$st = $db->prepare("SELECT Sci_Name, COUNT(*) AS n FROM $table WHERE $where GROUP BY Sci_Name ORDER BY n DESC");
	if ($st && strpos($where, ':s') !== false) $st->bindValue(':s', $sci);
	$res = $st ? $st->execute() : false;
	$sp = array(); $n = 0;
	while ($res && ($r = $res->fetchArray(SQLITE3_ASSOC))) { $n += $r['n']; $sp[] = array('sci' => $r['Sci_Name'], 'com' => common_name($r['Sci_Name']), 'n' => intval($r['n'])); }
	$db->close();
	echo json_encode(array('n' => $n, 'species' => $sp), JSON_UNESCAPED_UNICODE);
	die();
}
if (isset($_GET['disk_count'])) {
	ensure_authenticated();
	header('Content-Type: text/plain; charset=utf-8');
	echo (string)shell_exec(station_prefix() . escapeshellarg(BS_SCRIPTS . '/disk_species_count.sh') . ' 2>&1');
	die();
}
// pause / continue / cancel the running job (owner 2026-10-20) — cancel undoes what it did; signalled as the station user
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_GET['ctl'])) {
	ensure_authenticated(t('str_you_must_control_the_job_help'));
	if (!in_array($_GET['ctl'], array('pause', 'continue', 'cancel'), true)) { echo 'Error'; die(); }
	echo trim((string)shell_exec(station_prefix() . 'python3 ' . escapeshellarg(BS_SCRIPTS . '/location_data.py')
		. ' ctl ' . escapeshellarg($_GET['ctl']) . ' 2>&1 | tail -1'));
	die();
}
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_GET['run'])) {
	ensure_authenticated(t('str_you_must_change_the_location_data_help'));
	$p = json_decode((string)file_get_contents('php://input'), true) ?: array();
	$j = ld_job();
	if (in_array($j['status'] ?? '', array('running', 'paused', 'cancelling'), true)) { echo t('str_another_job_is_running_or_help'); die(); }
	$act = $p['action'] ?? '';
	$id = intval($p['loc'] ?? 0);
	if (!in_array($act, array('restore', 'period', 'trash'), true) && !(in_array($act, array('legacy', 'backup'), true) && $id === 0) && !location_by_id($id)) { echo t('str_unknown_location'); die(); }
	$args = array();
	if ($act === 'remove') $args = array('remove', $id);
	elseif ($act === 'period') {
		// Remove by period (US-13): every location, all species or one
		$from = str_replace('T', ' ', (string)($p['from'] ?? '')); $to = str_replace('T', ' ', (string)($p['to'] ?? ''));
		$sci = (string)($p['sci'] ?? '');
		if (!ld_period_ok($from, $to) || !preg_match('/^[A-Za-z .()\'-]{0,80}$/', $sci)) { echo t('str_choose_a_valid_period'); die(); }
		$args = array('remove-period', $from, $to);
		if ($sci !== '') $args[] = $sci;
		if ($id > 0 && location_by_id($id)) { $args[] = '--loc'; $args[] = $id; }
	}
	// the ignored records of a location to the trash (owner 2026-11-08)
	elseif ($act === 'remove-ignored') $args = array('remove-ignored', $id);
	// Delete › to the trash, the guided flow (owner 2026-11-08): several locations, every detection, the ignored records
	// or a period and / or one species
	elseif ($act === 'trash') {
		$locs = array_values(array_filter(array_map('intval', (array)($p['locs'] ?? array())), function ($x) { return $x > 0 && location_by_id($x); }));
		$what = in_array($p['what'] ?? '', array('all', 'ignored', 'period'), true) ? $p['what'] : '';
		if (!$locs || $what === '') { echo t('str_choose_a_location'); die(); }
		$from = str_replace('T', ' ', (string)($p['from'] ?? '')); $to = str_replace('T', ' ', (string)($p['to'] ?? ''));
		$sci = (string)($p['sci'] ?? '');
		$okp = function ($v) { return $v === '' || preg_match('/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/', $v); };
		if (!$okp($from) || !$okp($to) || ($from !== '' && $to !== '' && $from > $to) || !preg_match('/^[A-Za-z .()\'-]{0,80}$/', $sci)) { echo t('str_choose_a_valid_period'); die(); }
		$args = array('trash', $what, implode(',', $locs));
		if ($what === 'period') { foreach (array('--from' => $from, '--to' => $to, '--sci' => $sci) as $k => $v) if ($v !== '') { $args[] = $k; $args[] = $v; } }
	}
	elseif ($act === 'reassign') {
		$to = intval($p['to'] ?? 0);
		if (!location_by_id($to) || $to === $id) { echo t('str_choose_another_location'); die(); }
		$args = array('reassign', $id, $to);
		// only the confirmed ones or those to review (owner 2026-11-08)
		if (in_array($p['what'] ?? '', array('confirmed', 'unsure'), true)) $args[] = $p['what'];
	} elseif ($act === 'backup' || $act === 'station') {
		$d = ld_folder($p['folder'] ?? '');
		if ($d === false) { echo t('str_choose_a_folder'); die(); }
		exec(station_prefix() . 'test -w ' . escapeshellarg($d), $o, $rc);
		if ($rc !== 0) { echo t('str_the_station_cannot_write_in_help'); die(); }
		$args = array($act === 'station' ? 'station' : 'backup', $id, $d);
		// incremental (owner 2026-10-29): only what no earlier backup of this station and location in the folder holds
		if ($act === 'backup' && !empty($p['incremental'])) $args[] = '--incremental';
		// Export / Backup (owner 2026-10-24): always by the scientific name (BirdSuite), never a folder of mixed formats
	} elseif ($act === 'legacy') {
		// Export to BirdNET (old): common names in the language chosen (owner 2026-10-24); 0 = every location
		$d = ld_folder($p['folder'] ?? '');
		if ($d === false) { echo t('str_choose_a_folder'); die(); }
		exec(station_prefix() . 'test -w ' . escapeshellarg($d), $o, $rc);
		if ($rc !== 0) { echo t('str_the_station_cannot_write_in_help'); die(); }
		$lang = (string)($p['lang'] ?? '');
		if (!isset(common_name_languages()[$lang]) || !is_file(BS_MODEL . "/l18n/labels_$lang.json")) { echo t('str_choose_a_language'); die(); }
		$args = array('legacy', $id, $lang, $d);
	} elseif ($act === 'restore') {
		$d = ld_backup($p['folder'] ?? '');
		if ($d === false || !(preg_match('/\.tar\.zst$/', $d) || station_user_is_file("$d/location.json") || station_user_is_file("$d/birds.db") || station_user_is_file("$d/scripts/birds.db") || array_filter(glob("$d/*/scripts/birds.db") ?: array(), 'station_user_is_file'))) {  // an installation folder of the BirdNET-Pi kind
			echo t('str_not_a_backup_no_location_json_help'); die();
		}
		$args = array('restore', $d);
		if (($p['to'] ?? '') === 'new') $args[] = '--new';
		elseif (intval($p['to'] ?? 0) > 0) { $args[] = '--to'; $args[] = intval($p['to']); }
	} else { echo 'Error'; die(); }
	// the job takes its lock and goes to the background itself (2026-10-20): OK, or why it cannot start (another job holds
	// the lock: two quick clicks both passed the check above); Move to another station = backup + remove in that one job
	$cmd = station_prefix() . 'python3 ' . escapeshellarg(BS_SCRIPTS . '/location_data.py') . ' start';
	foreach ($args as $a) $cmd .= ' ' . escapeshellarg((string)$a);
	$out = trim((string)shell_exec($cmd . ' 2>&1 | tail -1'));
	echo $out === '' ? t('str_the_job_did_not_start') : $out;
	die();
}
