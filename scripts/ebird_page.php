<?php
################################################################################
# scripts/ebird_page.php - EBIRD
#
# PURPOSE:
#   EBird (US-27): the species of a day, a week or a month, one column per day, with a filter (all detections,
#   only the confirmed ones, or from a minimum confidence), the eBird file of what is shown (eBird Record
#   Format, one checklist per day and location; scripts/ebird_report.py), the same days and filter as one file
#   for iNaturalist's CSV import (one observation per species, day and location), a button that e-mails the
#   eBird report, and the periodic e-mail (daily or weekly) with its own filter. The table on screen asks
#   nothing of the network (no weather, no geocoding): only the files and the e-mail do. Opened as
#   views.php?view=eBird.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - homepage/static/name-mode.js
#   - scripts/ebird_report.py
#
# USAGE:
#   views.php?view=eBird
#   Referenced by homepage/views.php
################################################################################

require_once __DIR__ . '/common.php';
$h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
$config = get_config();

function eb_run($args) {
	$cmd = station_prefix() . escapeshellarg(BS_PYTHON) . ' '
		. escapeshellarg(__DIR__ . '/ebird_report.py') . ' ' . implode(' ', array_map('escapeshellarg', $args)) . ' 2>/dev/null';
	// its exit code is kept (eb_failed): the answer of a report that ended in an error was sent as a good, empty file.
	// The output goes through a file, byte for byte: it may be a zip, and exec()'s lines lose bytes (a first version
	// with exec() corrupted the week's and the month's zip)
	$tmp = tempnam(BS_STATE, 'eb');
	exec($cmd . ' > ' . escapeshellarg($tmp), $unused, $rc);
	$GLOBALS['eb_rc'] = $rc;
	$out = (string)@file_get_contents($tmp);
	@unlink($tmp);
	return $out;
}
// a download whose report could not be made answers 500 with the reason, before any header of the file is sent
function eb_failed() {
	if (($GLOBALS['eb_rc'] ?? 0) === 0) return;
	http_response_code(500);
	header_remove('Content-Disposition');
	header('Content-Type: text/plain; charset=utf-8');
	die(t('str_the_report_could_not_be_made'));
}
// a zip made by ebird_report.py (the data file with its sounds, a sound pack) streamed: written to a temporary file by
// the station user's process, then sent whole with its length; nothing usable = 500
function eb_zip($args, $fname) {
	$tmp = tempnam(sys_get_temp_dir(), 'ebzip');
	register_shutdown_function(function () use ($tmp) { @unlink($tmp); });  // also when the download is stopped half-way (2026-11-16 review)
	exec(station_prefix() . escapeshellarg(BS_PYTHON) . ' ' . escapeshellarg(__DIR__ . '/ebird_report.py') . ' '
		. implode(' ', array_map('escapeshellarg', $args)) . ' > ' . escapeshellarg($tmp) . ' 2>/dev/null', $o, $rc);
	if ($rc !== 0 || !filesize($tmp)) { @unlink($tmp); http_response_code(500); die('zip'); }
	header('Content-Type: application/zip');
	header('Content-Disposition: attachment; filename="' . $fname . '"');
	header('Content-Length: ' . filesize($tmp));
	readfile($tmp);
	@unlink($tmp);
	die();
}
// With sounds (owner 2026-11-10: one flag on the page): the upload file and the sounds confirmed by ear of each species
// (n, asked, 1 to 20) in one zip, named as the file with .zip. A zip only when there is more than one file: with no sound
// left on the disk nothing is sent here and the request goes on as without the flag (the file as it is)
$eb_bundle = function ($kind, $from, $to, $place, $loc_name, $fname, $fallback) use (&$req_mode, &$req_min, &$req_skip) {
	if (empty($_GET['snd'])) return;
	$args = array('bundle', $kind, $from, $to, $req_mode($_GET['mode'] ?? ''), (string)$req_min($_GET['min'] ?? ''), $req_skip($_GET['skip'] ?? ''),
		(string)max(1, min(20, intval($_GET['n'] ?? 1))), $place, $loc_name);
	$tmp = tempnam(sys_get_temp_dir(), 'ebzip');
	register_shutdown_function(function () use ($tmp) { @unlink($tmp); });  // also when the download is stopped half-way (2026-11-16 review)
	exec(station_prefix() . escapeshellarg(BS_PYTHON) . ' ' . escapeshellarg(__DIR__ . '/ebird_report.py') . ' '
		. implode(' ', array_map('escapeshellarg', $args)) . ' > ' . escapeshellarg($tmp) . ' 2>/dev/null', $o, $rc);
	if ($rc !== 0 || (string)@file_get_contents($tmp, false, null, 0, 4) !== "PK\x03\x04") { @unlink($tmp); return; }
	header('Content-Type: application/zip');
	header('Content-Disposition: attachment; filename="' . (preg_match('/^[\w.\- ]+\.csv$/u', $fname) ? substr($fname, 0, -4) . '.zip' : $fallback . '.zip') . '"');
	header('Content-Length: ' . filesize($tmp));
	readfile($tmp);
	@unlink($tmp);
	die();
};
$valid_date = function ($d) { return is_string($d) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $d) && strtotime($d) !== false; };
// the filter of a request: mode (all / confirmed / minconf) and the minimum confidence
$req_mode = function ($v) { return in_array($v, array('all', 'confirmed', 'minconf'), true) ? $v : 'minconf'; };
$req_min = function ($v) { return is_numeric($v) ? round(max(0, min(0.99, floatval($v))), 2) : 0.8; };
// the species unticked in the table (owner 2026-10-27): scientific names joined by |, left out of the file and the e-mail
$req_skip = function ($v) {
	$out = array();
	foreach (explode('|', (string)$v) as $sci) { $sci = trim($sci); if (preg_match('/^[\p{L}][\p{L} .()×\-]{1,80}$/u', $sci)) $out[] = $sci; }
	return implode('|', array_slice(array_unique($out), 0, 2000));
};

// the location name of the eBird file (owner 2026-11-05): one field for every checklist, kept as EBIRD_LOCATION_NAME
// (the last name used; empty = the name of each detection's location); one line, at most 100 characters
$req_name = function ($v) {
	// the characters a file or a shell must not see become a space, and runs of spaces one (run 18: the saved name kept the
	// double spaces the file joined)
	return mb_substr(trim(preg_replace('/\s{2,}/u', ' ', preg_replace('/[\x00-\x1f\x7f"$\\`|]+/u', ' ', (string)$v))), 0, 100);
};
// the names used before, newest first (EBIRD_LOCATION_NAMES, joined by |, at most 10): the page's picklist
$recent_names = function () use ($config) {
	return array_values(array_filter(array_map('trim', explode('|', trim((string)($config['EBIRD_LOCATION_NAMES'] ?? ''), "\"' ")))));
};
// a file or an e-mail made with a name keeps it as the last one and first in the picklist (owner 2026-11-05)
$keep_name = function ($name) use ($config, $recent_names) {
	$recent = $recent_names();
	if ($name !== '') $recent = array_slice(array_values(array_unique(array_merge(array($name), $recent))), 0, 10);
	$set = array();
	if ($name !== trim((string)($config['EBIRD_LOCATION_NAME'] ?? ''), "\"' ")) $set['EBIRD_LOCATION_NAME'] = $name;
	if ($recent !== $recent_names()) $set['EBIRD_LOCATION_NAMES'] = implode('|', $recent);
	if ($set) conf_set_many($set, $err);
};

// a saved location name wrong or no longer wanted leaves the picklist (owner 2026-11-05); the last one used too
if (isset($_GET['delname'])) {
	ensure_authenticated(t('str_you_must_change_the_settings_help'));
	if ($_SERVER['REQUEST_METHOD'] !== 'POST') { http_response_code(405); die(); }
	$name = $req_name($_POST['name'] ?? '');
	$set = array('EBIRD_LOCATION_NAMES' => implode('|', array_values(array_filter($recent_names(), function ($n) use ($name) { return $n !== $name; }))));
	if ($name === trim((string)($config['EBIRD_LOCATION_NAME'] ?? ''), "\"' ")) $set['EBIRD_LOCATION_NAME'] = '';
	header('Content-Type: text/plain');
	echo conf_set_many($set, $err) ? 'OK' : t('str_not_saved_lc');
	die();
}

// the eBird file of the days shown (scripts/ebird_page.php?csv=1&from=&to=&mode=&min=, outside the page frame)
if (isset($_GET['csv'])) {
	ensure_authenticated(t('str_you_must_download_the_ebird_help'));  // it carries the coordinates
	session_write_close();  // a month's zip takes seconds: the other pages do not wait for it (2026-11-16 review: 11 s on the pilot)
	$from = $_GET['from'] ?? ''; $to = $_GET['to'] ?? $from;
	if (!$valid_date($from) || !$valid_date($to)) { http_response_code(400); die('bad dates'); }
	$loc_name = $req_name($_GET['place'] ?? '');
	if (isset($_GET['place'])) $keep_name($loc_name);  // only a request from the page's box changes the saved name
	$args = array($from, $to, $req_mode($_GET['mode'] ?? ''), (string)$req_min($_GET['min'] ?? ''), $req_skip($_GET['skip'] ?? ''), $loc_name);
	$fname = trim(eb_run(array('name', $from, $to)));
	eb_failed();
	$eb_bundle('ebird', $from, $to, 'rounded', $loc_name, $fname, 'ebird-' . $from);
	// a week or a month: one eBird file per day, in a zip (owner 2026-11-05); one day with a checklist is that file as it
	// is (owner 2026-11-10: a zip only for more than one file)
	if ($from !== $to) {
		$out = eb_run(array_merge(array('zip'), $args));
		eb_failed();
		$zip = substr($out, 0, 4) === "PK\x03\x04";
		header('Content-Type: ' . ($zip ? 'application/zip' : 'text/csv; charset=utf-8'));
		header('Content-Disposition: attachment; filename="' . (preg_match('/^[\w.\- ]+\.csv$/u', $fname) ? substr($fname, 0, -4) : 'ebird-' . $from) . ($zip ? '.zip' : '.csv') . '"');
		echo $out;
		die();
	}
	header('Content-Type: text/csv; charset=utf-8');
	header('Content-Disposition: attachment; filename="' . (preg_match('/^[\w.\- ]+\.csv$/u', $fname) ? $fname : 'ebird-' . $from . '.csv') . '"');
	$out = eb_run(array_merge(array('csv'), $args));
	eb_failed();
	echo $out;
	die();
}
// the iNaturalist file of the days shown (owner 2026-11-09; scripts/ebird_page.php?inat=1&from=&to=&mode=&min=&skip=
// &place=&geo=): one observation per species, day and location of the table, any period in one file, for the import at
// inaturalist.org/observations/import. geo = how iNaturalist shows the place: open (the exact point), private, else
// obscured (a request that does not say it never publishes the station's exact place)
if (isset($_GET['inat'])) {
	ensure_authenticated(t('str_you_must_download_the_inaturalist_help'));  // it carries the coordinates
	session_write_close();  // as the eBird file
	$from = $_GET['from'] ?? ''; $to = $_GET['to'] ?? $from;
	if (!$valid_date($from) || !$valid_date($to)) { http_response_code(400); die('bad dates'); }
	$loc_name = $req_name($_GET['place'] ?? '');
	if (isset($_GET['place'])) $keep_name($loc_name);  // only a request from the page's box changes the saved name
	$geo = array('open' => 'open', 'private' => 'private')[(string)($_GET['geo'] ?? '')] ?? 'obscured';
	$fname = trim(eb_run(array('name', $from, $to, 'inat')));
	eb_failed();
	$eb_bundle('inat', $from, $to, $geo, $loc_name, $fname, 'inaturalist-' . $from);
	header('Content-Type: text/csv; charset=iso-8859-1');  // the encoding iNaturalist reads the file in
	header('Content-Disposition: attachment; filename="' . (preg_match('/^[\w.\- ]+\.csv$/u', $fname) ? $fname : 'inaturalist-' . $from . '.csv') . '"');
	$out = eb_run(array('inat', $from, $to, $req_mode($_GET['mode'] ?? ''), (string)$req_min($_GET['min'] ?? ''), $req_skip($_GET['skip'] ?? ''), $loc_name, $geo));
	eb_failed();
	echo $out;
	die();
}
// the Darwin Core and the Observation.org file of the days shown (owner 2026-11-10; scripts/ebird_page.php?dwc=1 or
// ?obs=1 &from=&to=&mode=&min=&skip=&place=&geo=): the lines of the iNaturalist file as a Darwin Core occurrence table
// (GBIF and the national portals) or as a plain table, any period in one file. geo = exact (the station's point), else
// the coordinates rounded to 0.1 degree (a request that does not say it never publishes the station's exact place)
if (isset($_GET['dwc']) || isset($_GET['obs'])) {
	$kind = isset($_GET['dwc']) ? 'dwc' : 'obs';
	ensure_authenticated(t('str_you_must_download_this_file_help'));  // it carries the coordinates
	session_write_close();  // as the eBird file
	$from = $_GET['from'] ?? ''; $to = $_GET['to'] ?? $from;
	if (!$valid_date($from) || !$valid_date($to)) { http_response_code(400); die('bad dates'); }
	$loc_name = $req_name($_GET['place'] ?? '');
	if (isset($_GET['place'])) $keep_name($loc_name);  // only a request from the page's box changes the saved name
	$geo = ($_GET['geo'] ?? '') === 'exact' ? 'exact' : 'rounded';
	$fname = trim(eb_run(array('name', $from, $to, $kind)));
	eb_failed();
	$eb_bundle($kind, $from, $to, $geo, $loc_name, $fname, $kind . '-' . $from);
	header('Content-Type: text/csv; charset=utf-8');
	header('Content-Disposition: attachment; filename="' . (preg_match('/^[\w.\- ]+\.csv$/u', $fname) ? $fname : $kind . '-' . $from . '.csv') . '"');
	$out = eb_run(array($kind, $from, $to, $req_mode($_GET['mode'] ?? ''), (string)$req_min($_GET['min'] ?? ''), $req_skip($_GET['skip'] ?? ''), $loc_name, $geo));
	eb_failed();
	echo $out;
	die();
}
// the xeno-canto and WikiAves packs (owner 2026-11-10; scripts/ebird_page.php?sounds=1&for=xc|wikiaves): sent there by
// hand, one sound at a time: the clips as MP3 (the one format both take), only as recorded (no shifted copy), 1 a
// species unless asked, a data sheet (what the upload form asks, as far as the station knows it; no coordinates for
// WikiAves, which places a record by its municipality) and a README with the steps and the site's rules. geo as in the
// Darwin Core file. The eBird sounds come with the eBird file now (With sounds, owner 2026-11-10)
if (isset($_GET['sounds'])) {
	$for = in_array($_GET['for'] ?? '', array('xc', 'wikiaves'), true) ? $_GET['for'] : '';
	ensure_authenticated(t('str_you_must_download_this_file_help'));
	session_write_close();  // as the eBird file
	$from = $_GET['from'] ?? ''; $to = $_GET['to'] ?? $from;
	if ($for === '' || !$valid_date($from) || !$valid_date($to)) { http_response_code(400); die('bad request'); }
	$geo = ($_GET['geo'] ?? '') === 'exact' ? 'exact' : 'rounded';
	$loc_name = $req_name($_GET['place'] ?? '');
	if (isset($_GET['place'])) $keep_name($loc_name);  // only a request from the page's box changes the saved name
	// the zip is made by ebird_report.py sound_pack (one code with the periodic export)
	$per = max(1, min(20, intval($_GET['n'] ?? 1)));  // asked when the button is pressed
	$fname = preg_replace('/\.csv$/', '', trim(eb_run(array('name', $from, $to, $for))));
	eb_failed();
	eb_zip(array('pack', $for, $from, $to, $req_mode($_GET['mode'] ?? ''), (string)$req_min($_GET['min'] ?? ''), $req_skip($_GET['skip'] ?? ''),
		(string)$per, $geo, $loc_name), (preg_match('/^[\w.\- ]+$/u', $fname) ? $fname : $for . '-' . $from) . '_sounds.zip');
}
// the periodic e-mail and export: on/off each, daily or weekly, day, time, its filter, the report's name, the export's files
$eb_kinds = array('ebird', 'inat', 'dwc', 'obs', 'xc', 'wikiaves');
if (isset($_GET['save'])) {
	ensure_authenticated(t('str_you_must_change_the_settings_help'));
	if ($_SERVER['REQUEST_METHOD'] !== 'POST') { http_response_code(405); die(); }
	$name = trim(str_replace(array('"', "\r", "\n", '$', '\\', '`'), '', (string)($_GET['name'] ?? '')));
	header('Content-Type: text/plain');
	echo conf_set_many(array('EBIRD_REPORT_ENABLED' => !empty($_GET['on']) ? '1' : '0', 'EBIRD_REPORT_FREQ' => ($_GET['freq'] ?? '') === 'daily' ? 'daily' : 'weekly',
		'EBIRD_REPORT_DAY' => max(1, min(7, intval($_GET['day'] ?? 1))),
		'EBIRD_REPORT_TIME' => (string)($_GET['time'] ?? ''), 'EBIRD_REPORT_SPECIES' => $req_mode($_GET['mode'] ?? ''),
		'EBIRD_REPORT_MIN_CONF' => (string)$req_min($_GET['min'] ?? ''), 'EBIRD_REPORT_NAME' => $name,
		// the periodic export (owner 2026-11-10): its switch, the files chosen (known kinds only, in their order), the upload job
		'EBIRD_EXPORT_ENABLED' => !empty($_GET['exp']) ? '1' : '0', 'EBIRD_EXPORT_UPLOAD' => !empty($_GET['up']) && in_array('inat', explode(',', (string)($_GET['kinds'] ?? '')), true) ? '1' : '0',
		'EBIRD_EXPORT_SOUNDS' => !empty($_GET['snd']) ? '1' : '0',
		// sounds of each species in the periodic zips and packs (owner 2026-11-11): 1 to 20, empty = 5 eBird / 1 the others
		'EBIRD_EXPORT_SOUNDS_N' => preg_match('/^([1-9]|1[0-9]|20)$/', trim((string)($_GET['sn'] ?? ''))) ? trim((string)$_GET['sn']) : '',
		'EBIRD_EXPORT_KINDS' => implode(',', array_values(array_intersect($eb_kinds, explode(',', (string)($_GET['kinds'] ?? '')))))), $err) ? 'OK' : t('str_not_saved_lc') . ': ' . $err;
	die();
}
// "Set as default" (owner 2026-10-27, as on the Latest page): the filter and the minimum confidence the page opens with
if (isset($_GET['pagedefault'])) {
	ensure_authenticated(t('str_you_must_change_the_settings_help'));
	if ($_SERVER['REQUEST_METHOD'] !== 'POST') { http_response_code(405); die(); }
	header('Content-Type: text/plain');
	echo conf_set_many(array('EBIRD_PAGE_MODE' => $req_mode($_GET['mode'] ?? ''), 'EBIRD_PAGE_MIN_CONF' => (string)$req_min($_GET['min'] ?? '')), $err) ? 'OK' : t('str_not_saved_lc');
	die();
}

$wd = array(1 => t('str_monday'), 2 => t('str_tuesday'), 3 => t('str_wednesday'), 4 => t('str_thursday'), 5 => t('str_friday'), 6 => t('str_saturday'), 7 => t('str_sunday'));
// the page's filter, in the address (&period= &date= &mode= &min=); it starts from the page's defaults
$period = in_array($_GET['period'] ?? '', array('day', 'week', 'month'), true) ? $_GET['period'] : 'day';  // by day unless asked (owner 2026-11-05)
$s_mode = $req_mode(trim((string)($config['EBIRD_REPORT_SPECIES'] ?? ''), "\"' ") ?: 'confirmed');  // the periodic part's default is Confirmed (owner 2026-11-11)
$s_min = $req_min(trim((string)($config['EBIRD_REPORT_MIN_CONF'] ?? ''), "\"' "));
$p_mode = $req_mode(trim((string)($config['EBIRD_PAGE_MODE'] ?? ''), "\"' "));
$p_min = $req_min(trim((string)($config['EBIRD_PAGE_MIN_CONF'] ?? ''), "\"' "));
$mode = isset($_GET['mode']) ? $req_mode($_GET['mode']) : $p_mode;
$min = isset($_GET['min']) ? $req_min($_GET['min']) : $p_min;
$any = $_GET['date'] ?? date('Y-m-d');
if (!$valid_date($any)) $any = date('Y-m-d');
$t0 = strtotime($any);
if ($period === 'day') {
	$first = $last = date('Y-m-d', $t0);
	$title = $wd[intval(date('N', $t0))] . ', ' . date('Y-m-d', $t0);
	$prev = date('Y-m-d', strtotime($first . ' -1 day')); $next = date('Y-m-d', strtotime($first . ' +1 day'));
} elseif ($period === 'month') {
	$first = date('Y-m-01', $t0); $last = date('Y-m-t', $t0);
	$title = t(month_key($t0)) . ' ' . date('Y', $t0);
	$prev = date('Y-m-d', strtotime($first . ' -1 month')); $next = date('Y-m-d', strtotime($first . ' +1 month'));
} else {
	$first = date('Y-m-d', strtotime(date('Y-m-d', $t0) . ' -' . (intval(date('N', $t0)) - 1) . ' days'));
	$last = date('Y-m-d', strtotime($first . ' +6 days'));
	$title = t('str_week_n', array('n' => date('W', strtotime($first)))) . ' · ' . date('Y-m-d', strtotime($first)) . ' – ' . date('Y-m-d', strtotime($last));
	$prev = date('Y-m-d', strtotime($first . ' -7 days')); $next = date('Y-m-d', strtotime($first . ' +7 days'));
}
$data = json_decode(eb_run(array('days', $first, $last, $mode, (string)$min)), true);
$days = $data['days'] ?? array();
$rows = $data['rows'] ?? array();
$places = $data['places'] ?? array();
$q = '&amp;mode=' . $mode . '&amp;min=' . $min;
$nav = function ($date) use ($period, $q) { return 'views.php?view=eBird&amp;period=' . $period . '&amp;date=' . $date . $q; };
$many = count($days) > 1;
// the review of the table's species (owner 2026-11-10): the name and the Review button open the review of that species
// over the period shown (review mode of the species page, its unanswered detections, the most confident first: the
// likeliest Yes), and the player goes on down the table to the next species without a sound confirmed by ear; only the
// species with one leave the station (files, packs, e-mail)
$rv_src = '&amp;review=1&amp;rvf=' . $first . '&amp;rvt=' . $last . '&amp;rvb=1' . (locations_with_data() >= 2 ? '&amp;loc=all' : '');
$on = trim((string)($config['EBIRD_REPORT_ENABLED'] ?? '0'), "\"' ") === '1';
$rname = trim((string)($config['EBIRD_REPORT_NAME'] ?? ''), "\"' ") ?: '{start}_{end}_BirdSuite_eBird_{id}_{location}';
$rtime = preg_match('/^\d{2}:\d{2}$/', trim((string)($config['EBIRD_REPORT_TIME'] ?? ''), "\"' ")) ? trim($config['EBIRD_REPORT_TIME'], "\"' ") : '08:00';
$modes = array('all' => t('str_all'), 'confirmed' => t('str_confirmed'), 'minconf' => t('str_minimum_confidence'));
$pct = function ($v) { return rtrim(rtrim(sprintf('%.2f', $v), '0'), '.'); };
$rday = max(1, min(7, intval($config['EBIRD_REPORT_DAY'] ?? 1)));
$rfreq = trim((string)($config['EBIRD_REPORT_FREQ'] ?? 'weekly'), "\"' ") === 'daily' ? 'daily' : 'weekly';
// the minimum confidence as a picklist, 0.10 to 0.95 (the value in use stays in it)
$conf_opts = function ($cur) use ($pct) {
	$vals = array(); for ($v = 10; $v <= 95; $v += 5) $vals[] = $v / 100;
	if (!in_array(round($cur, 2), array_map(function ($x) { return round($x, 2); }, $vals))) { $vals[] = $cur; sort($vals); }
	$o = ''; foreach ($vals as $v) $o .= '<option value="' . $pct($v) . '"' . (abs($v - $cur) < 1e-6 ? ' selected' : '') . '>' . fmt_setting($pct($v)) . '</option>';  // the value keeps the point, the label the page's format
	return $o;
};
?>
<style>
/* the layout of By Hour / By Week (owner 2026-10-27: the same left edge, period control and panels) */
.ebp { max-width: 1200px; margin: 0 auto; padding: 0 12px; text-align: left; }
.ebp .ebrow { display: flex; align-items: center; gap: 8px 18px; flex-wrap: wrap; margin: 6px 0 10px; font-size: 13px; }
.ebp .ebrow.ebplacegrid { display: grid; grid-template-columns: max-content minmax(0, max-content); justify-content: start; gap: 8px 10px; }
.ebp .ebplacectl { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 8px; min-width: 0; }
.ebp .ebplacectl input[type=text] { max-width: 100%; box-sizing: border-box; }
@media screen and (max-width: 600px) { .ebp .ebrow.ebplacegrid { grid-template-columns: minmax(0, 1fr); } }
.ebp .dashperiod { width: auto; font-size: 13px; padding: 3px 6px; }
.ebp .panel { background: rgba(255,255,255,.65); border-radius: 12px; padding: 10px 14px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.08); overflow-x: auto; }
.ebp .panel h3 { margin: 0 0 6px; font-size: 1.05em; }
.ebp table.stdtable td.c, .ebp table.stdtable th.c { text-align: center; }
.ebp .note { font-size: 12px; color: #555; }
.ebp .ebcount { margin: 10px 0 2px; font-size: 13px; }
.ebp .ebcount > div { padding-left: 1.5em; }
.ebp .eblbl { font-weight: bold; }
.ebp #ebexpbox .bkfolder { margin: 12px 0 6px; }
.ebp .ebkinds { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; margin: 6px 0 10px; font-size: 13px; }
.ebp .ebkinds label { min-height: 24px; display: inline-flex; align-items: center; gap: 4px; }
.ebp details.ebmore > summary { cursor: pointer; font-size: 12px; font-weight: 600; width: fit-content; min-height: 24px; line-height: 24px; }
.ebp .ebtable { overflow-x: auto; }
.ebp #ebsched.off, .ebp #ebexpbox.off, .ebp #ebuprow.off { border-left: 4px solid #8a8a8a; padding-left: 8px; font-style: italic; }  /* off: a grey bar and italics, full contrast (run 22: opacity .6 measured 2.4:1 Ocean, 2.9:1 Dark, WCAG 1.4.3 asks 4.5:1) */
</style>
<div class="ebp">
	<?php // two sections (owner 2026-10-27): the report on screen, then the weekly schedule ?>
	<div class="panel"><h3><?php echo t('str_download_report'); ?></h3>
	<div class="ebrow">
		<span class="periodpick"><a class="stdbtn pnav" href="<?php echo $nav($prev); ?>" title="<?php echo t('str_the_period_before'); ?>">&#9664;</a>
			<select id="ebperiod" class="dashperiod" onchange="ebView(true)" aria-label="<?php echo t('str_period'); ?>">
				<option value="day"<?php echo $period === 'day' ? ' selected' : ''; ?>><?php echo t('str_by_day'); ?></option>
				<option value="week"<?php echo $period === 'week' ? ' selected' : ''; ?>><?php echo t('str_by_week_lc'); ?></option>
				<option value="month"<?php echo $period === 'month' ? ' selected' : ''; ?>><?php echo t('str_by_month'); ?></option></select>
			<a class="stdbtn pnav" href="<?php echo $nav($next); ?>" title="<?php echo t('str_the_period_after'); ?>">&#9654;</a></span>
		<b><?php echo $h($title); ?></b>
	</div>
	<div class="ebrow">
		<select id="ebmode" class="dashperiod" onchange="ebView()" title="<?php echo t('str_species_in_the_table_the_ebird_help'); ?>">
			<?php foreach ($modes as $k => $v) echo '<option value="' . $k . '"' . ($k === $mode ? ' selected' : '') . '>' . $h($v) . '</option>'; ?></select>
		<label><?php echo t('str_minimum_confidence_colon'); ?> <select id="ebmin" class="dashperiod" onchange="ebView()"<?php echo $mode === 'minconf' ? '' : ' disabled'; ?>><?php echo $conf_opts($min); ?></select></label>
		<?php if ($mode !== $p_mode || abs($min - $p_min) > 1e-6) { ?><button type="button" class="setdefault" onclick="ebPageDefault(this)" title="<?php echo t('str_open_the_ebird_page_with_this_help'); ?>"><?php echo t('str_set_as_default'); ?></button><?php } ?>
	</div>
	<div class="ebtable">
	<?php // the standard table (owner 2026-11-10: global on every table): a click on a column title sorts, again reverses, the
	// choice kept per browser (static/std-table.js); the review's queue follows the order shown ?>
	<table class="stdtable" id="ebtab">
		<tr><th class="c"><input type="checkbox" id="eball" checked onchange="document.querySelectorAll('.ebsel:not(:disabled)').forEach(function (c) { c.checked = this.checked; }, this)" title="<?php echo t('str_in_the_ebird_file_and_the_e_help'); ?>"></th><th class="nm"><select class="namemode" title="<?php echo t('str_names_shown'); ?>"><option value="com"><?php echo t('str_common_name'); ?></option><option value="sci"><?php echo t('str_scientific_name'); ?></option><option value="en"><?php echo t('str_english_model'); ?></option></select></th><th class="c"><?php echo t('str_review'); ?></th><th class="c" title="<?php echo $h(t('str_confirmed_sounds_help')); ?>"><?php echo t('str_confirmed_sounds'); ?></th>
		<?php foreach ($days as $d) {
			echo '<th class="c">' . ($period === 'month' ? date('d', strtotime($d)) : $h($wd[intval(date('N', strtotime($d)))]) . '<br>' . date('Y-m-d', strtotime($d))) . '</th>';
		} ?><?php if ($many) { ?><th class="c"><?php echo t('str_total'); ?></th><?php } ?><th class="c"><?php echo t('str_lowest_confidence'); ?></th></tr>
		<?php if (!$rows) { ?><tr class="nosortrow"><td colspan="<?php echo count($days) + 6; ?>"><?php echo t('str_no_species_in_this_period_with_help'); ?></td></tr><?php }
		foreach ($rows as $r) {
			$ok = intval($r['ok'] ?? 0);
			$rv = 'views.php?view=Species&amp;sci=' . rawurlencode($r['sci']) . $rv_src;
			// a species without a sound confirmed by ear in the period stays out of every file: its box off and locked
			echo '<tr data-ok="' . $ok . '"><td class="c"><input type="checkbox" class="ebsel"' . ($ok ? ' checked' : ' disabled title="' . $h(t('str_not_confirmed_stays_out_help')) . '"') . ' data-sci="' . $h($r['sci']) . '" aria-label="' . $h($r['com']) . '"></td>'
				. '<td class="nm"><a href="' . $rv . '" onclick="return ebReview(this)" title="' . $h(t('str_review_this_species_help')) . '" data-com="' . $h($r['com']) . '" data-sci="' . $h($r['sci']) . '" data-en="' . $h($r['en']) . '">' . $h($r['com']) . '</a></td>'
				// the Review button coloured by the species' state in the period, as the detections' Review button: green with a
				// sound confirmed by ear, the plain Review colour without
				. '<td class="c" data-sort="' . $ok . '"><button type="button" class="validatebtn v-' . ($ok ? 'yes' : 'none') . '" data-href="' . $rv . '" onclick="return ebReview(this)" title="' . $h(t($ok ? 'str_species_confirmed_in_period_help' : 'str_review_this_species_help')) . '">' . ($ok ? '&#10003; ' . t('str_yes_state') : t('str_review')) . '</button></td>'
				. '<td class="c" data-sort="' . $ok . '">' . ($ok ? fmt_num($ok) : '') . '</td>';
			$tot = 0;
			foreach ($days as $d) { $n = intval($r['days'][$d] ?? 0); $tot += $n; echo '<td class="c" data-sort="' . $n . '">' . ($n ? fmt_num($n) : '') . '</td>'; }
			echo ($many ? '<td class="c" data-sort="' . $tot . '"><b>' . fmt_num($tot) . '</b></td>' : '') . '<td class="c">' . round(100 * floatval($r['low'] ?? 0)) . '%</td></tr>';
		} ?>
	</table>
	</div>
	<?php // what will be downloaded, under the table (owner 2026-11-10): only the species and sounds confirmed by ear in the
	// period; All and Minimum confidence only show the rest for reference
	$n_ok = array_sum(array_map(function ($r) { return intval($r['ok'] ?? 0); }, $rows));
	$n_sp = count(array_filter($rows, function ($r) { return intval($r['ok'] ?? 0) > 0; })); ?>
	<div class="ebcount" title="<?php echo $h(t('str_confirmed_sounds_help')); ?>"><b><?php echo t('str_to_be_downloaded_only_confirmed_colon'); ?></b>
		<div><?php echo t('str_species_n', array('n' => fmt_num($n_sp))); ?></div>
		<div><?php echo t('str_sounds_n', array('n' => fmt_num($n_ok))); ?></div></div>
	<p class="note"><?php echo t('str_all_and_minimum_for_reference_help'); ?></p>
	<?php // one location name for every checklist of the eBird file and its e-mail, and for every observation of the
	// iNaturalist file (owner 2026-11-09), shown and editable before they are made, the last one used kept (owner
	// 2026-11-05); empty = the name of each location (the placeholder shows it)
	// as the lists' Save as: the last name in the box (else the location's own name), above it a picklist of the names
	// used before and the locations of the period, or a new name typed in the box
	$own_names = array_map(function ($p) { return $p['name']; }, $places);
	$saved_place = trim((string)($config['EBIRD_LOCATION_NAME'] ?? ''), "\"' ") ?: ($own_names[0] ?? '');
	$pick_names = array_values(array_unique(array_merge($recent_names(), $own_names)));
	// the line layout of the list pages (owner 2026-11-05): label | controls; the picklist, the box and Delete a saved
	// name on one line (owner 2026-11-10), wrapping on a phone
	if ($places) { ?><div class="ebrow ebplacegrid"><label for="<?php echo $pick_names ? "ebplacepick" : "ebplace"; ?>"><?php echo t('str_location_in_the_ebird_file'); ?></label>
		<span class="ebplacectl"><?php if ($pick_names) { ?><select id="ebplacepick" class="dashperiod" autocomplete="off" aria-label="<?php echo t('str_location_in_the_ebird_file'); ?>"><option value=""><?php echo t('str_new_name_in_the_box'); ?></option><?php
			foreach ($pick_names as $n) echo '<option' . ($n === $saved_place ? ' selected' : '') . '>' . $h($n) . '</option>'; ?></select><?php } ?>
		<input type="text" id="ebplace" maxlength="100" size="36" autocomplete="off" value="<?php echo $h($saved_place); ?>" aria-label="<?php echo t('str_location_in_the_ebird_file'); ?>" title="<?php echo t('str_location_name_of_the_ebird_help'); ?>">
		<?php if ($recent_names()) { ?><button type="button" class="stdbtn" onclick="ebDeleteName()"><?php echo t('str_delete_a_saved_name_dots'); ?></button><?php } ?></span></div>
	<?php } ?>
	<?php // the downloads (owner 2026-11-10): the six files to upload on one row (the Sounds row and Send by e-mail removed:
	// the sounds come with each file under With sounds); every note folded under About these files, one sentence a line
	$other = '&amp;from=' . $first . '&amp;to=' . $last . $q; ?>
	<?php // one flag (owner 2026-11-10): only the data (the species), or each file in a zip with the sounds confirmed by ear in
	// the format best for its platform; xeno-canto and WikiAves always carry their sounds. Kept per browser ?>
	<p class="ebrow"><label><input type="checkbox" id="ebsnd" onchange="try { localStorage.setItem('ebird_sounds', this.checked ? '1' : '0'); } catch (e) {}"> <?php echo t('str_with_sounds'); ?></label>
		<small class="note"><?php echo t('str_with_sounds_help'); ?><br><?php echo t('str_with_sounds_zip_help'); ?></small></p>
	<p class="ebrow"><span class="eblbl"><?php echo t('str_download_file_colon'); ?></span>
		<a class="stdbtn" href="scripts/ebird_page.php?csv=1&amp;from=<?php echo $first; ?>&amp;to=<?php echo $last . $q; ?>" onclick="return ebBird(this)" title="<?php echo $h(t('str_to_import_the_ebird_file_help')); ?>">&#11015; <?php echo $many ? t('str_ebird_files_one_per_day_zip') : t('str_ebird_file'); ?></a>
		<a class="stdbtn" href="scripts/ebird_page.php?inat=1&amp;from=<?php echo $first; ?>&amp;to=<?php echo $last . $q; ?>" onclick="return ebInat(this)" title="<?php echo $h(t('str_to_import_the_inaturalist_file_help')); ?>">&#11015; <?php echo t('str_inaturalist_file'); ?></a>
		<a class="stdbtn" href="scripts/ebird_page.php?dwc=1<?php echo $other; ?>" onclick="return ebOther(this)" title="<?php echo $h(t('str_darwin_core_file_help')); ?>">&#11015; <?php echo t('str_darwin_core_file'); ?></a>
		<a class="stdbtn" href="scripts/ebird_page.php?obs=1<?php echo $other; ?>" onclick="return ebOther(this)" title="<?php echo $h(t('str_observation_org_file_help')); ?>">&#11015; <?php echo t('str_observation_org_file'); ?></a>
		<a class="stdbtn" href="scripts/ebird_page.php?sounds=1&amp;for=xc<?php echo $other; ?>" onclick="return ebPack(this, true)" title="<?php echo $h(t('str_xeno_canto_zip_help')); ?>">&#11015; <?php echo t('str_xeno_canto_zip'); ?></a>
		<a class="stdbtn" href="scripts/ebird_page.php?sounds=1&amp;for=wikiaves<?php echo $other; ?>" onclick="return ebPack(this, false)" title="<?php echo $h(t('str_wikiaves_zip_help')); ?>">&#11015; <?php echo t('str_wikiaves_zip'); ?></a></p>
	<details class="ebmore"><summary><?php echo t('str_about_the_files_of_the_other_platforms'); ?></summary>
		<p class="note"><b><?php echo $many ? t('str_ebird_files') : t('str_ebird_file'); ?></b><br>
			<?php echo t('str_to_import_the_ebird_file_help'); ?><?php if ($many) { ?><br><?php echo t('str_one_ebird_file_per_day_help'); ?><?php } ?><br>
			<?php echo t('str_to_import_the_ebird_file_sounds_help'); ?></p>
		<p class="note"><b><?php echo t('str_inaturalist_file'); ?></b><br>
			<?php echo t('str_to_import_the_inaturalist_file_help'); ?><br>
			<?php echo t('str_every_line_of_the_inaturalist_help'); ?><br>
			<?php echo t('str_importing_the_same_inaturalist_help'); ?><br>
			<?php echo t('str_a_name_inaturalist_does_not_help'); ?><br>
			<?php echo t('str_an_observation_without_a_sound_help'); ?></p>
		<p class="note"><b><?php echo t('str_darwin_core_file'); ?></b><br>
			<?php echo t('str_darwin_core_file_help'); ?><br>
			<?php echo t('str_darwin_core_machine_help'); ?><br>
			<?php echo t('str_darwin_core_publish_help'); ?></p>
		<p class="note"><b><?php echo t('str_observation_org_file'); ?></b><br>
			<?php echo t('str_observation_org_file_help'); ?><br>
			<?php echo t('str_observation_org_check_help'); ?></p>
		<p class="note"><b><?php echo t('str_xeno_canto_zip'); ?></b><br>
			<?php echo t('str_xeno_canto_zip_help'); ?><br>
			<?php echo t('str_xc_readme_fields'); ?><br>
			<?php echo t('str_xc_readme_rules'); ?></p>
		<p class="note"><b><?php echo t('str_wikiaves_zip'); ?></b><br>
			<?php echo t('str_wikiaves_zip_help'); ?><br>
			<?php echo t('str_wa_readme_own'); ?><br>
			<?php echo t('str_wa_readme_noise'); ?><br>
			<?php echo t('str_wa_readme_rules'); ?></p>
		<p class="note"><?php echo t('str_the_place_in_these_files_help'); ?><br>
			<?php echo t('str_nothing_is_sent_by_the_station_help'); ?></p>
	</details>
	</div>

	<?php // the periodic e-mail and export (owner 2026-11-10): each its own switch, one schedule and filter; the export writes
	// the files chosen into a folder of the station (the folder field of Data › Backup/Import, its tree on Choose), one
	// subfolder a period, and can then run the owner's own upload job
	$exp_on = trim((string)($config['EBIRD_EXPORT_ENABLED'] ?? '0'), "\"' ") === '1';
	$up_on = trim((string)($config['EBIRD_EXPORT_UPLOAD'] ?? '0'), "\"' ") === '1';
	$snd_on = trim((string)($config['EBIRD_EXPORT_SOUNDS'] ?? '0'), "\"' ") === '1';
	$snd_n = trim((string)($config['EBIRD_EXPORT_SOUNDS_N'] ?? ''), "\"' ");
	$kinds_on = array_intersect($eb_kinds, explode(',', trim((string)($config['EBIRD_EXPORT_KINDS'] ?? ''), "\"' ")));
	$kind_names = array('ebird' => t('str_ebird_files'), 'inat' => t('str_inaturalist_file'), 'dwc' => t('str_darwin_core_file'),
		'obs' => t('str_observation_org_file'), 'xc' => t('str_xeno_canto_zip'), 'wikiaves' => t('str_wikiaves_zip'));
	$job = BS_CONFIG_SCRIPTS . '/inaturalist-api-upload.sh';
	$st = json_decode((string)@file_get_contents(BS_STATE . '/ebird_report.json'), true) ?: array(); ?>
	<div class="panel"><h3><?php echo t('str_periodic_e_mail_and_export'); ?></h3>
		<div class="ebrow"><label><?php echo t('str_e_mail'); ?> <input type="checkbox" id="ebon" <?php echo $on ? 'checked' : ''; ?> onchange="ebActive()"></label>
			<label><?php echo t('str_export_to_a_folder'); ?> <input type="checkbox" id="ebexp" <?php echo $exp_on ? 'checked' : ''; ?> onchange="ebActive()"></label></div>
		<?php // greyed while the schedule is off (owner 2026-10-27) ?>
		<div id="ebsched"<?php echo $on ? '' : ' class="off"'; ?>>
			<div class="ebrow">
				<select id="ebsmode" class="dashperiod" aria-label="<?php echo htmlspecialchars(t('str_species'), ENT_QUOTES); ?>" onchange="document.getElementById('ebsmin').disabled = this.value !== 'minconf'">
					<?php foreach ($modes as $k => $v) echo '<option value="' . $k . '"' . ($k === $s_mode ? ' selected' : '') . '>' . $h($v) . '</option>'; ?></select>
				<label><?php echo t('str_minimum_confidence_colon'); ?> <select id="ebsmin" class="dashperiod"<?php echo $s_mode === 'minconf' ? '' : ' disabled'; ?>><?php echo $conf_opts($s_min); ?></select></label>
			</div>
			<div class="ebrow">
				<label><?php echo t('str_frequency'); ?> <select id="ebfreq" class="dashperiod" onchange="ebActive()">
					<option value="daily"<?php echo $rfreq === 'daily' ? ' selected' : ''; ?>><?php echo t('str_daily_previous_day'); ?></option>
					<option value="weekly"<?php echo $rfreq === 'weekly' ? ' selected' : ''; ?>><?php echo t('str_weekly_last_seven_days'); ?></option></select></label>
				<label id="ebdaylbl"><?php echo t('str_day'); ?> <select id="ebday" class="dashperiod"><?php foreach ($wd as $k => $v) echo '<option value="' . $k . '"' . ($k === $rday ? ' selected' : '') . '>' . $h($v) . '</option>'; ?></select></label>
				<label><?php echo t('str_time_colon'); ?> <input type="time" id="ebtime" value="<?php echo $h($rtime); ?>"></label>
			</div>
			<div class="ebrow"><label for="ebname"><?php echo t('str_e_mail_subject_and_file_name_colon'); ?></label>
				<input type="text" id="ebname" maxlength="100" size="44" value="<?php echo $h($rname); ?>" style="max-width:100%;box-sizing:border-box"></div>
			<small><?php echo t('str_fields_and_yyyy_mm_dd_any_date_help'); ?></small>
			<?php // the files of the e-mail and of the export, one choice for both (owner 2026-11-10), the formats one under the other ?>
			<div class="ebkinds" role="group" aria-labelledby="ebkindslbl"><span id="ebkindslbl" class="eblbl"><?php echo t('str_file_formats_e_mail_and_export_colon'); ?></span>
				<?php foreach ($kind_names as $k => $v) echo '<label><input type="checkbox" class="ebkind" onchange="ebActive()" value="' . $k . '"' . (in_array($k, $kinds_on, true) ? ' checked' : '') . '> ' . $h($v) . '</label>'; ?></div>
			<div class="ebrow"><label><input type="checkbox" id="ebexpsnd" <?php echo $snd_on ? 'checked' : ''; ?>> <?php echo t('str_with_sounds'); ?></label>
				<label><?php echo t('str_sounds_of_each_species_colon'); ?> <input type="number" id="ebexpn" min="1" max="20" step="1" style="width:4.5em" placeholder="5 / 1" value="<?php echo $h($snd_n); ?>" title="<?php echo htmlspecialchars(t('str_sounds_of_each_species_help'), ENT_QUOTES); ?>"></label>
				<small class="note"><?php echo t('str_with_sounds_help'); ?><br><?php echo t('str_with_sounds_zip_help'); ?><br><?php echo t('str_e_mail_attaches_up_to_help'); ?></small></div>
		</div>
		<div id="ebexpbox"<?php echo $exp_on ? '' : ' class="off"'; ?>>
			<?php bk_folder_row('EBIRD_EXPORT_DIR', 'ebexpdir', backup_dir('EBIRD_EXPORT_DIR'), '', t('str_export_folder_colon')); ?>
			<div class="ebrow" id="ebuprow"><label><input type="checkbox" id="ebup" <?php echo $up_on ? 'checked' : ''; ?>> <?php echo t('str_run_the_upload_job'); ?></label>
				<?php // a long path wraps anywhere inside the line (a phone), never past the screen ?>
				<small style="overflow-wrap:anywhere;min-width:0"><?php echo $h(t(is_file($job) ? 'str_upload_job_found_help' : 'str_upload_job_missing_help', array('file' => $job))); ?></small></div>
			<p class="note"><?php echo t('str_the_export_writes_help'); ?><br>
				<?php echo t('str_the_export_only_confirmed_help'); ?><br>
				<?php echo t('str_the_upload_job_gets_help'); ?></p>
			<?php // the last export, from the periodic run's state ?>
			<div class="ebrow"><small><?php
				if (!empty($st['export_error'])) echo '<span style="color:#c62828">' . $h(t('str_last_export_failed', array('error' => $st['export_error']))) . '</span>';
				elseif (!empty($st['exported']) && empty($st['export_files'])) echo $h(t('str_last_export_nothing', array('time' => str_replace('T', ' ', substr($st['exported'], 0, 16)))));
				elseif (!empty($st['exported'])) echo $h(t('str_last_export', array('time' => str_replace('T', ' ', substr($st['exported'], 0, 16)), 'n' => intval($st['export_files'] ?? 0), 'folder' => $st['export_folder'] ?? '')))
					. (!empty($st['export_upload']) ? ' · ' . $h(t('str_upload_job_result', array('result' => $st['export_upload']))) : '');
				else echo $h(t('str_no_export_yet')); ?></small></div>
		</div>
		<div class="ebrow"><button type="button" class="stdbtn" onclick="ebSave()"><?php echo t('str_save'); ?></button> <span id="ebmsg" style="font-weight:600"></span></div>
	</div>
</div>
<script>
// a new period opens on today (today, this week, this month; owner 2026-10-27); the filters keep the period shown
function ebView(today) {
	location.href = 'views.php?view=eBird&period=' + document.getElementById('ebperiod').value + (today ? '' : '&date=<?php echo $first; ?>') + '&mode=' + document.getElementById('ebmode').value
		+ '&min=' + encodeURIComponent(document.getElementById('ebmin').value);
}
function ebPageDefault(btn) {
	var x = new XMLHttpRequest();
	x.onload = function () { if (this.status === 200 && this.responseText.trim() === 'OK') btn.remove(); else bsNotice(this.status === 401 ? t('str_log_in_first') : t('str_not_saved_lc')); };
	x.open('POST', 'scripts/ebird_page.php?pagedefault=1&mode=<?php echo $mode; ?>&min=<?php echo $min; ?>');
	x.send();
}
function ebActive() {
	// the schedule serves the e-mail and the export: greyed only when both are off; the export's own block with its switch
	var exp = document.getElementById('ebexp').checked, on = document.getElementById('ebon').checked || exp, box = document.getElementById('ebsched');
	var eb = document.getElementById('ebexpbox');
	eb.classList.toggle('off', !exp);
	// the upload job is the iNaturalist API upload (owner 2026-11-10): offered only while the iNaturalist file is exported
	var inat = document.querySelector('.ebkind[value=inat]').checked, up = document.getElementById('ebup');
	up.disabled = !exp || !inat;
	if (!inat) up.checked = false;
	document.getElementById('ebuprow').classList.toggle('off', !inat);
	box.classList.toggle('off', !on);
	box.querySelectorAll('select, input').forEach(function (e) { e.disabled = !on || (e.id === 'ebsmin' && document.getElementById('ebsmode').value !== 'minconf'); });
	// the day only for a weekly e-mail
	document.getElementById('ebdaylbl').style.display = document.getElementById('ebfreq').value === 'weekly' ? '' : 'none';
}
document.addEventListener('DOMContentLoaded', ebActive);
function ebSave() {
	var m = document.getElementById('ebmsg'), x = new XMLHttpRequest();
	m.textContent = t('str_saving_lc_ellipsis');
	x.onload = function () { m.textContent = this.status === 200 && this.responseText.trim() === 'OK' ? t('str_saved_lc') : (this.status === 401 ? t('str_log_in_first') : t('str_not_saved_lc')); };
	var kinds = Array.prototype.filter.call(document.querySelectorAll('.ebkind'), function (c) { return c.checked; }).map(function (c) { return c.value; }).join(',');
	x.open('POST', 'scripts/ebird_page.php?save=1&exp=' + (document.getElementById('ebexp').checked ? 1 : 0) + '&up=' + (document.getElementById('ebup').checked ? 1 : 0) + '&snd=' + (document.getElementById('ebexpsnd').checked ? 1 : 0) + '&sn=' + encodeURIComponent(document.getElementById('ebexpn').value)
		+ '&kinds=' + kinds + '&on=' + (document.getElementById('ebon').checked ? 1 : 0) + '&freq=' + document.getElementById('ebfreq').value + '&day=' + document.getElementById('ebday').value + '&time=' + encodeURIComponent(document.getElementById('ebtime').value)
		+ '&mode=' + document.getElementById('ebsmode').value + '&min=' + encodeURIComponent(document.getElementById('ebsmin').value)
		+ '&name=' + encodeURIComponent(document.getElementById('ebname').value));
	x.send();
}
// With sounds (owner 2026-11-10): how many confirmed sounds of each species go in the zip with the file, asked each time,
// 1 to 20 (def proposed); '' without the flag (the data alone), null when cancelled or refused
function ebN(def) {
	if (!document.getElementById('ebsnd').checked) return Promise.resolve('');
	return bsPrompt(t('str_how_many_sounds_confirmed_by_help'), def).then(function (n) {
		if (n === null) return null;
		n = parseInt(n, 10);
		if (!(n >= 1 && n <= 20)) { bsNotice(t('str_a_number_from_1_to_20')); return null; }
		return '&snd=1&n=' + n;
	});
}
document.addEventListener('DOMContentLoaded', function () {
	try { document.getElementById('ebsnd').checked = localStorage.getItem('ebird_sounds') === '1'; } catch (e) {}
});
// the eBird file (one a day, a week or a month in a zip): without the unticked species, with the name in the box
function ebBird(a) {
	ebN('5').then(function (snd) {
		if (snd === null) return;
		location.href = a.href.split('&skip=')[0] + '&skip=' + encodeURIComponent(ebSkip()) + '&place=' + encodeURIComponent(ebPlace()) + snd;
	});
	return false;
}
// the iNaturalist file (owner 2026-11-09): asked first how iNaturalist shows the place of the observations (obscured
// first: the station is often someone's home), then downloaded without the unticked species, with the name in the box
function ebInat(a) {
	var geo = ['obscured', 'open', 'private'], opts = [t('str_inat_obscured_help'), t('str_inat_open_help'), t('str_inat_private_help')];
	bsPick(t('str_how_does_inaturalist_show_the_place_q'), opts, t('str_download')).then(function (v) {
		if (v === null) return;
		ebN('1').then(function (snd) {
			if (snd === null) return;
			location.href = a.href.split('&skip=')[0] + '&skip=' + encodeURIComponent(ebSkip()) + '&place=' + encodeURIComponent(ebPlace())
				+ '&geo=' + (geo[opts.indexOf(v)] || 'obscured') + snd;
		});
	});
	return false;
}
// the files and packs of the other platforms (owner 2026-11-10). The place is asked each time (the coordinates rounded
// to 0.1 degree first: the station is often someone's home); 'exact' only when chosen
function ebGeo() {
	var opts = [t('str_place_rounded_help'), t('str_place_exact_help')];
	return bsPick(t('str_how_exact_is_the_place_in_this_file_q'), opts, t('str_download')).then(function (v) {
		return v === null ? null : (opts.indexOf(v) === 1 ? 'exact' : 'rounded');
	});
}
// the Darwin Core and the Observation.org file: without the unticked species, with the name in the box
function ebOther(a) {
	ebGeo().then(function (geo) {
		if (geo === null) return;
		ebN('1').then(function (snd) {
			if (snd === null) return;
			location.href = a.href.split('&skip=')[0] + '&skip=' + encodeURIComponent(ebSkip()) + '&place=' + encodeURIComponent(ebPlace()) + '&geo=' + geo + snd;
		});
	});
	return false;
}
// the xeno-canto and the WikiAves pack: how many confirmed sounds of each species (1 proposed: they go up by hand, one
// at a time), then the place when the pack's data sheet has coordinates (xeno-canto; WikiAves has none)
function ebPack(a, withPlace) {
	bsPrompt(t('str_how_many_sounds_confirmed_by_help'), '1').then(function (n) {
		if (n === null) return;
		n = parseInt(n, 10);
		if (!(n >= 1 && n <= 20)) { bsNotice(t('str_a_number_from_1_to_20')); return; }
		(withPlace ? ebGeo() : Promise.resolve('rounded')).then(function (geo) {
			if (geo === null) return;
			location.href = a.href.split('&skip=')[0].split('&n=')[0] + '&n=' + n + '&skip=' + encodeURIComponent(ebSkip())
				+ '&place=' + encodeURIComponent(ebPlace()) + '&geo=' + geo;
		});
	});
	return false;
}
// the review of a species of the table (owner 2026-11-10): the table's species in the order shown become the review's
// queue (review-player.js reviewQueueNeighbour): one already confirmed in the period is skipped, one not yet confirmed
// moves on after its first Yes; closing the player, or the end of the queue, comes back to this page
function ebReview(el) {
	var list = Array.prototype.map.call(document.querySelectorAll('.ebtable tr[data-ok]'), function (tr) {
		var a = tr.querySelector('a[data-sci]'), ok = parseInt(tr.dataset.ok, 10) > 0;
		return {sci: a.dataset.sci, com: a.dataset.com, conf: ok, todo: ok ? 0 : 1};
	});
	var a = el.closest('tr').querySelector('a[data-sci]');
	// the species clicked is reviewed even when it is confirmed already (its other sounds)
	list.forEach(function (x) { if (x.sci === a.dataset.sci) x.todo = 1; });
	try {
		sessionStorage.setItem('rp_queue', JSON.stringify(list));
		sessionStorage.setItem('rp_return', JSON.stringify({url: location.href, state: null}));
	} catch (e) {}
	location.href = el.dataset.href || el.getAttribute('href');
	return false;
}
// back from the end of the review: the notice that Curation would show, here (and taken, so Curation does not show it later)
(function () {
	var done = null;
	try { done = sessionStorage.getItem('cur_done'); sessionStorage.removeItem('cur_done'); sessionStorage.removeItem('cur_return'); } catch (e) {}
	if (done) document.addEventListener('DOMContentLoaded', function () { if (window.bsNotice) bsNotice(t('str_every_species_of_the_table_confirmed_help')); });
})();
// the species unticked in the table, joined by |
function ebSkip() {
	return Array.prototype.filter.call(document.querySelectorAll('.ebsel'), function (c) { return !c.checked; }).map(function (c) { return c.dataset.sci; }).join('|');
}
// the location name typed for the eBird file ('' = each location's own name); the station keeps the last one used
// the name of the eBird file is the one in the box (owner 2026-11-05): the picklist opens on the last name used and the
// box holds it too, to be kept or completed; a name picked fills the box ("New name (in the box)" empties it), a name
// typed selects its option when there is one. A name used goes first in the picklist and selected, as the station keeps
// it, without reloading the page
// a saved name wrong or no longer wanted: picked, asked again, out of the picklist
// JSON_HEX_TAG: a saved name may hold "</script>" (the name rule keeps < and >; 2026-11-16 review)
var EB_NAMES = <?php echo json_encode($recent_names(), JSON_UNESCAPED_UNICODE | JSON_HEX_TAG); ?>;
function ebDeleteName() {
	bsPick(t('str_delete_which_saved_name'), EB_NAMES, t('str_delete')).then(function (n) {
		if (!n) return;
		bsAsk(t('str_delete_the_saved_name_q', {name: n}), true, t('str_delete')).then(function (ok) {
			if (!ok) return;
			var x = new XMLHttpRequest(), fd = new FormData();
			fd.append('name', n);
			x.onload = function () { if (this.status === 200 && this.responseText.trim() === 'OK') location.reload(); else bsNotice(this.status === 401 ? t('str_log_in_first') : t('str_not_saved_lc')); };
			x.open('POST', 'scripts/ebird_page.php?delname=1');
			x.send(fd);
		});
	});
}
function ebPlace() {
	var i = document.getElementById('ebplace'), pick = document.getElementById('ebplacepick'), v = i ? i.value.trim() : '';
	if (pick && v) {
		Array.prototype.slice.call(pick.options).forEach(function (o) { if (o.value === v) o.remove(); });
		var o = document.createElement('option'); o.textContent = v;
		pick.insertBefore(o, pick.options[1] || null);
		pick.value = v;
	}
	return v;
}
document.addEventListener('DOMContentLoaded', function () {
	var pick = document.getElementById('ebplacepick'), inp = document.getElementById('ebplace');
	if (!pick || !inp) return;
	// the last name used, also after the browser restored an older choice of the form
	var sel = Array.prototype.filter.call(pick.options, function (o) { return o.defaultSelected; })[0];
	pick.value = sel ? sel.value : '';
	inp.value = inp.defaultValue;
	pick.onchange = function () { inp.value = pick.value; inp.focus(); };
	inp.oninput = function () {
		var v = inp.value.trim();
		pick.value = Array.prototype.some.call(pick.options, function (o) { return o.value && o.value === v; }) ? v : '';
	};
});
</script>
<script src="static/name-mode.js?v=<?php echo @filemtime(__DIR__ . "/../homepage/static/name-mode.js"); ?>"></script>
<script src="static/folder-picker.js?v=<?php echo @filemtime(__DIR__ . "/../homepage/static/folder-picker.js"); ?>"></script>
<?php // the folder field's buttons in this page's button look (their own look is scoped to Data › Backup/Import) ?>
<script>document.querySelectorAll('#ebexpbox .bkfolder button').forEach(function (b) { b.classList.add('stdbtn'); }); folderField('ebexpdir');</script>
