<?php
################################################################################
# scripts/species_image.php - THE PICTURE OF A SPECIES, SERVED FROM THE STATION
#
# PURPOSE:
#   The picture of a species, served from the station (US-22 / US-29): ?sci=<scientific name>. The first
#   request downloads the Wikimedia thumbnail the picture cache (Wikipedia class, scripts/wikipedia.db) names
#   into state/cache/species/, every later one serves that copy, so the pictures show without internet once
#   seen. When the cache names another picture (its details are refreshed every 15-25 days) the copy is
#   downloaded again; the old one stays while that fails. No picture kept and none reachable: 404 (the pages
#   show the BirdSuite logo). The cache names upload.wikimedia.org or, for the thumbnails, thumb.wikimedia.org
#   (owner 2026-11-06, Gitea #72: only upload was accepted, so no copy was ever made). A remembered miss names
#   no address (''): 404 (Gitea #73). ?draw=1&sci=: the drawing of the species from state/drawings (lib/images.php
#   drawing_file), 404 when the station has none.
#
# DEPENDENCIES:
#   - scripts/common.php
#
# USAGE:
#   Referenced by scripts/lib/images.php
################################################################################

require_once __DIR__ . '/common.php';
// the session is not held (2026-11-14 review: a page asks many pictures at once and each waited for the one before it,
// up to 8 s while one is fetched from Wikimedia, and the page's own requests behind them)
if (session_status() === PHP_SESSION_ACTIVE) session_write_close();
// the session's own headers forbid keeping the answer (Pragma: no-cache, Expires in 1981): with them the browser asked
// for every picture again at every opening of a page, 0.75 to 1.2 MB each time on Now, whatever Cache-Control said
// (2026-11-18 deep test: static files came from the browser's cache, the pictures never did)
header_remove('Pragma');
header_remove('Expires');
$sci = (string)($_GET['sci'] ?? '');
if (!preg_match("/^[A-Za-z][A-Za-z .()'-]{1,80}$/D", $sci)) { http_response_code(404); die(); }
// the drawing of the species, from the station's own folder (owner 2026-11-18, the Now page's Drawings checkbox)
if (isset($_GET['draw'])) {
	$f = drawing_file($sci);
	if ($f === '') { http_response_code(404); die(); }
	header('Content-Type: image/webp');
	header('Content-Length: ' . filesize($f));
	header('Cache-Control: public, max-age=31536000, immutable');
	readfile($f);
	die();
}
$dir = BS_CACHE . '/species';
$file = $dir . '/' . name_safe($sci);
$wiki = new Wikipedia();
// lookup=1 (the Now page, when a drawing failed to load): the photo is looked up now, where the picture cache has
// never been asked for this species
// Only for a species that has a drawing, or for the station's own calls (scripts/species_warm.py): any other name
// would make an open station ask Wikipedia for whatever a visitor types (2026-11-18 deep test)
if (isset($_GET['lookup']) && (drawing_file($sci) !== '' || in_array($_SERVER['REMOTE_ADDR'] ?? '', array('127.0.0.1', '::1'), true))) { try { $wiki->get_image($sci); } catch (Throwable $e) {} }
$src = $wiki->source_url($sci);
// the copy and, beside it, the address it came from and its type
$meta = @file($file . '.src', FILE_IGNORE_NEW_LINES) ?: array();
$have = is_file($file) && count($meta) >= 2;
if ($src !== '' && (!$have || $meta[0] !== $src) && preg_match('~^https://(upload|thumb)\.wikimedia\.org/~', $src)) {
	$ctx = stream_context_create(array('http' => array('header' => "User-Agent: BirdSuite (+https://github.com/EvaldoOliveira/BirdSuite)", 'timeout' => 8)));
	$data = @file_get_contents($src, false, $ctx);
	$info = $data !== false && strlen($data) < 8 * 1048576 ? @getimagesizefromstring($data) : false;
	if ($info && in_array($info['mime'], array('image/jpeg', 'image/png', 'image/webp', 'image/gif'), true)) {
		if (!is_dir($dir)) @mkdir($dir, 0775, true);
		$tmp = $file . '.tmp' . getmypid();
		if (@file_put_contents($tmp, $data) !== false && @rename($tmp, $file)) {
			@file_put_contents($file . '.src', $src . "\n" . $info['mime'] . "\n");
			$meta = array($src, $info['mime']);
			$have = true;
		} else {
			@unlink($tmp);
		}
	}
}
if (!$have) {
	// not on the station and not downloadable now: the browser may still have it
	if ($src !== '') { header('Location: ' . $src, true, 302); die(); }
	http_response_code(404);
	die();
}
header('Content-Type: ' . $meta[1]);
header('Content-Length: ' . filesize($file));
header('Cache-Control: public, max-age=604800');
readfile($file);
