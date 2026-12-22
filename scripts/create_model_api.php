<?php
################################################################################
# scripts/create_model_api.php - CREATE MODEL: THE ENDPOINT (US-165)
#
# PURPOSE:
#   What Station › Create model asks and changes, apart from the page: the classes and the training state (JSON), the
#   settings, Create / Cancel, the parameters per class, the triage (suggested groups, assign, remove), the models
#   (delete, restore, download) and the clips and their sonograms. Every change needs the admin login and a request
#   from the station's own pages; the engine is scripts/create_model.py, run as the station user.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/create_model.py
#
# USAGE:
#   GET  scripts/create_model_api.php?scan | ?status | ?models | ?groups | ?noise | ?clip=<id> | ?noiseclip=<path> |
#        ?png=<id> | ?download=<name>
#   POST scripts/create_model_api.php (JSON: {"do": "settings" | "train" | "cancel" | "params" | "group" | "assign" |
#        "remove" | "delete" | "restore", ...})
################################################################################

require_once __DIR__ . '/common.php';

ensure_authenticated();
$config = get_config();
// the engine names its errors by text key (str_...): shown in the station's language, at any depth (a training's state)
$tr_errors = function ($r) {
	if (is_array($r)) array_walk_recursive($r, function (&$v, $k) { if ($k === 'error' && is_string($v) && preg_match('/^str_[a-z0-9_]+$/', $v)) $v = t($v); });
	return $r;
};
$engine = function ($args, $stdin = null) use ($tr_errors) {
	$cmd = as_station('timeout 120 nice -n 10 ' . escapeshellarg(BS_PYTHON) . ' ' . escapeshellarg(__DIR__ . '/create_model.py') . ' ' . $args) . ' 2>/dev/null';
	if ($stdin === null) return $tr_errors(json_decode((string)shell_exec($cmd), true));
	$p = proc_open($cmd, array(0 => array('pipe', 'r'), 1 => array('pipe', 'w')), $pipes);
	if (!is_resource($p)) return array('error' => t('str_could_not_reach_the_station'));
	fwrite($pipes[0], json_encode($stdin));
	fclose($pipes[0]);
	$out = stream_get_contents($pipes[1]);
	fclose($pipes[1]);
	proc_close($p);
	return $tr_errors(json_decode((string)$out, true));
};
$json = function ($v) { header('Content-Type: application/json'); echo json_encode($v); exit; };
$params_file = BS_CONFIG . '/custom_model.json';
$read_params = function () use ($params_file) { return json_decode((string)@file_get_contents($params_file), true) ?: array(); };
$write_params = function ($cur) use ($params_file) {
	ksort($cur);
	$tmp = $params_file . '.tmp';
	return @file_put_contents($tmp, json_encode($cur, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES)) !== false && @rename($tmp, $params_file);
};
// the training folder must be a folder of its own inside the station user's home: not the home itself, not a dot folder,
// not the program or the recordings (the same rule as scripts/utils/custom_model.py root(); a setting that breaks it
// is refused on save and, if written by hand, replaced by ~/Custom when read)
$root_ok = function ($r) {
	$home = rtrim(get_home(), '/');
	$under = function ($p, $d) { return $p === $d || strpos($p, rtrim($d, '/') . '/') === 0; };
	if (!preg_match('#^/[^\x00-\x1F"`$\\\\]{0,250}$#', $r) || preg_match('#(^|/)\.#', $r)) return false;
	$real = realpath($r);
	foreach (array_filter(array($r, $real)) as $p) {
		if (!$under($p, $home) || $p === $home || $under($p, BS_PROG) || $under($p, BS_RECS)) return false;
	}
	return true;
};
$root = function () use ($read_params, $root_ok) {
	$r = trim((string)($read_params()['@settings']['root'] ?? ''));
	return $r !== '' && $root_ok($r) ? $r : get_home() . '/Custom';
};
$groups_file = BS_STATE . '/custom_model_groups.json';

// a clip of the triage by its id: s:<path under Extracted> (a station clip) or f:<path under the custom root>
$clip_path = function ($id) use ($config, $root) {
	if (!preg_match('#^([sf]):([^\x00]+)$#', (string)$id, $m) || preg_match('#(^|/)\.\.(/|$)#', $m[2])) return false;
	$base = $m[1] === 's' ? (string)$config['EXTRACTED'] : $root();
	$p = $base . '/' . $m[2];
	$real = realpath($p);
	return $real !== false && strpos($real, realpath($base) . '/') === 0 && is_file($real) ? $real : false;
};

// ---- reads -----------------------------------------------------------------------------------------------------
if (isset($_GET['scan'])) {
	$r = $engine('scan') ?: array('error' => t('str_could_not_reach_the_station'));
	// the field-guide order of each species, for the Taxonomy sort of the classes table (lib/species.php taxon_order)
	foreach ($r['classes'] ?? array() as $i => $c) if (($c['species'] ?? '') !== '') $r['classes'][$i]['tax'] = taxon_order($c['species']);
	$json($r);
}
if (isset($_GET['status'])) $json($engine('status') ?: array());
if (isset($_GET['models'])) $json($engine('models') ?: array());
if (isset($_GET['groups'])) {
	$g = json_decode((string)@file_get_contents($groups_file), true);
	$run = is_file($groups_file . '.pid') && is_dir('/proc/' . intval(@file_get_contents($groups_file . '.pid')));
	// finished without a result (the engine failed before its answer): said, so the page stops waiting
	if (!$run && !is_array($g)) $g = array('error' => t('str_the_clips_could_not_be_grouped'));
	$json(array('running' => $run, 'result' => $run ? null : $tr_errors($g)));
}
if (isset($_GET['noise'])) {
	$lines = array();
	foreach (array_slice(@file(BS_STATE . '/custom_noise.jsonl', FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) ?: array(), -2000) as $l) {
		$x = json_decode($l, true);
		if (is_array($x)) $lines[] = $x;
	}
	$sum = array();
	$today = date('Y-m-d');
	$week = date('Y-m-d', strtotime('-6 days'));
	foreach ($lines as $x) {
		$c = (string)($x['class'] ?? '');
		$sum[$c] = $sum[$c] ?? array('today' => 0, 'week' => 0, 'total' => 0);
		$sum[$c]['total']++;
		$d = substr((string)($x['time'] ?? ''), 0, 10);
		if ($d >= $week) $sum[$c]['week']++;
		if ($d === $today) $sum[$c]['today']++;
	}
	$json(array('classes' => $sum, 'last' => array_reverse(array_slice($lines, -20))));
}
if (isset($_GET['clip']) || isset($_GET['noiseclip'])) {
	if (isset($_GET['noiseclip'])) {
		$rel = (string)$_GET['noiseclip'];
		// only a file of the noise log's own folder (Extracted/Noise/<date>/<file>), never a path that leaves it
		$nbase = realpath($config['EXTRACTED'] . '/Noise');
		$p = preg_match('#^Noise/[0-9-]+/[^/]+$#', $rel) && strpos($rel, '..') === false ? realpath($config['EXTRACTED'] . '/' . $rel) : false;
		if ($p !== false && ($nbase === false || strpos($p, $nbase . '/') !== 0 || !is_file($p))) $p = false;
	} else $p = $clip_path($_GET['clip']);
	if ($p === false) { http_response_code(404); exit; }
	$types = array('flac' => 'audio/flac', 'wav' => 'audio/wav', 'mp3' => 'audio/mpeg', 'ogg' => 'audio/ogg', 'opus' => 'audio/ogg', 'm4a' => 'audio/mp4', 'aac' => 'audio/aac');
	header('Content-Type: ' . ($types[strtolower(pathinfo($p, PATHINFO_EXTENSION))] ?? 'application/octet-stream'));
	header('Content-Length: ' . filesize($p));
	header('Cache-Control: private, max-age=3600');
	readfile($p);
	exit;
}
if (isset($_GET['png'])) {
	$p = $clip_path($_GET['png']);
	if ($p === false) { http_response_code(404); exit; }
	// the station clip's own picture; a file of a folder gets one drawn once, kept in the cache
	$own = $p . '.png';
	if (!is_file($own)) {
		$own = BS_CACHE . '/custom_png/' . sha1($p . filemtime($p)) . '.png';
		if (!is_file($own)) {
			@mkdir(dirname($own), 0775, true);
			exec(as_station('timeout 30 sox ' . escapeshellarg($p) . ' -n remix 1 rate 24k spectrogram -r -x 300 -y 120 -o ' . escapeshellarg($own)) . ' 2>/dev/null');
		}
	}
	if (!is_file($own)) { http_response_code(404); exit; }
	header('Content-Type: image/png');
	header('Cache-Control: private, max-age=3600');
	readfile($own);
	exit;
}
if (isset($_GET['download'])) {
	$n = (string)$_GET['download'];
	if (!preg_match('/^Custom_[A-Za-z0-9_-]{1,40}$/', $n) || !is_dir(BS_MODEL . "/$n")) { http_response_code(404); exit; }
	// the ONNX with its classes and report, one zip
	$zip = tempnam(sys_get_temp_dir(), 'cm');
	$z = new ZipArchive();
	$z->open($zip, ZipArchive::OVERWRITE);
	foreach (array("$n.onnx", 'classes.json', 'report.json') as $f) if (is_file(BS_MODEL . "/$n/$f")) $z->addFile(BS_MODEL . "/$n/$f", "$n/$f");
	$z->close();
	header('Content-Type: application/zip');
	header('Content-Disposition: attachment; filename="' . $n . '.zip"');
	header('Content-Length: ' . filesize($zip));
	readfile($zip);
	@unlink($zip);
	exit;
}

// ---- changes ---------------------------------------------------------------------------------------------------
if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') { http_response_code(400); exit; }
$in = json_decode((string)file_get_contents('php://input'), true) ?: array();
$do = (string)($in['do'] ?? '');
$name_ok = function ($n) { return preg_match('/^Custom_[A-Za-z0-9_-]{1,40}$/', (string)$n); };

if ($do === 'settings') {
	// the page's own settings, in config/custom_model.json "@settings" (a folder path without control characters or quotes)
	$r = trim((string)($in['root'] ?? ''));
	if ($r !== '' && !$root_ok($r)) $json(array('error' => t('str_the_training_folder_must_be_help', array('home' => rtrim(get_home(), '/')))));
	$c = max(0.05, min(0.99, round(floatval($in['conf'] ?? 0.7), 2)));
	$cur = $read_params();
	$cur['@settings'] = array('root' => $r, 'conf' => $c);
	if (!$write_params($cur)) $json(array('error' => t('str_could_not_save')));
	$json(array('ok' => true));
}
if ($do === 'train') {
	$n = (string)($in['name'] ?? '');
	if (!preg_match('/^[A-Za-z0-9_-]{1,40}$/', $n)) $json(array('error' => t('str_the_name_takes_letters_digits_help')));
	$st = $engine('status');
	if (!empty($st['running'])) $json(array('error' => t('str_a_training_is_already_running')));
	// in the background at the lowest priority, while the station records and analyses
	exec(as_station('setsid nohup nice -n 19 ' . escapeshellarg(BS_PYTHON) . ' ' . escapeshellarg(__DIR__ . '/create_model.py') . ' train ' . escapeshellarg($n)) . ' > /dev/null 2>&1 < /dev/null &');
	$json(array('ok' => true));
}
if ($do === 'cancel') $json($engine('cancel'));
if ($do === 'params') {
	// per class: Min. confidence, and for a noise class Drops detections and Alert (config/custom_model.json)
	$cur = $read_params();
	foreach ((array)($in['classes'] ?? array()) as $cls => $p) {
		$cls = (string)$cls;
		if (!preg_match('/^[^\x00-\x1F\/@]{1,120}$/', $cls) || !is_array($p)) continue;
		$v = array('min_conf' => max(0.05, min(0.99, round(floatval($p['min_conf'] ?? 0.7), 2))));
		if (array_key_exists('drops', $p)) $v['drops'] = (bool)$p['drops'];
		if (array_key_exists('alert', $p)) $v['alert'] = (bool)$p['alert'];
		$cur[$cls] = $v;
	}
	if (!$write_params($cur)) $json(array('error' => t('str_could_not_save')));
	$json(array('ok' => true));
}
if ($do === 'group') {
	// the suggested groups of a species: in the background (the first run reads every clip), the page asks ?groups
	$sp = (string)($in['species'] ?? '');
	$k = intval($in['k'] ?? 0);
	if (!preg_match('/^[A-Z][a-z]+ [a-z][a-z-]+$/', $sp)) $json(array('error' => t('str_not_a_species')));
	@unlink($groups_file);
	exec(as_station('setsid nohup sh -c ' . escapeshellarg('echo $$ > ' . escapeshellarg($groups_file . '.pid') . '; nice -n 19 ' . escapeshellarg(BS_PYTHON) . ' '
		. escapeshellarg(__DIR__ . '/create_model.py') . ' groups ' . escapeshellarg($sp) . ($k > 1 ? ' ' . $k : '') . ' > ' . escapeshellarg($groups_file . '.tmp')
		. '; mv ' . escapeshellarg($groups_file . '.tmp') . ' ' . escapeshellarg($groups_file) . '; rm -f ' . escapeshellarg($groups_file . '.pid'))) . ' > /dev/null 2>&1 < /dev/null &');
	$json(array('ok' => true));
}
if ($do === 'assign') $json($engine('assign', array('species' => (string)($in['species'] ?? ''), 'type' => (string)($in['type'] ?? ''), 'clips' => array_values((array)($in['clips'] ?? array())))) ?: array('error' => t('str_could_not_reach_the_station')));
if ($do === 'remove') $json($engine('remove', array('clips' => array_values((array)($in['clips'] ?? array())))) ?: array('error' => t('str_could_not_reach_the_station')));
if ($do === 'delete' && $name_ok($in['name'] ?? '')) $json($engine('delete ' . escapeshellarg((string)$in['name'])) ?: array('error' => t('str_could_not_reach_the_station')));
if ($do === 'restore' && $name_ok($in['name'] ?? '')) $json($engine('restore ' . escapeshellarg((string)$in['name']) . ' ' . intval($in['version'] ?? 0)) ?: array('error' => t('str_could_not_reach_the_station')));
http_response_code(400);
$json(array('error' => t('str_not_a_valid_request')));
