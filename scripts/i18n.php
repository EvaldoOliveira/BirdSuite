<?php
################################################################################
# scripts/i18n.php - THE TEXT CATALOGUE OF THE PAGES' JAVASCRIPT, AS A SCRIPT OF ITS OWN
#
# PURPOSE:
#   window.BS_I18N (every text key of the interface language over the English ones, the same as t() uses) as a
#   script the browser keeps: ui_js() (scripts/lib/ui.php) loads it in the head of every page as
#   /scripts/i18n.php?v=<ui_catalog_version()>, before any script that calls window.t. The version changes with the
#   language and with any catalogue file, so the address of a current version is kept for a year without asking; an
#   older version still answers (the texts of now), asked again each time.
#   (2026-11-18 run 22: the catalogue was written into every page, 239 KB / 75 KB gzip, about 87 % of each page sent,
#   again on each navigation)
#
# DEPENDENCIES:
#   - scripts/common.php
#
# USAGE:
#   <script src="/scripts/i18n.php?v=...">, printed by ui_js() in scripts/lib/ui.php
################################################################################

// common.php starts the session: without this it would send no-store / no-cache headers, which the answer below sets itself
session_cache_limiter('');
require_once __DIR__ . '/common.php';
session_write_close();  // nothing of the session is needed: the next request of the page does not wait for this one
// and no session cookie in an answer kept for a year (a first visit would get one here, next to the page's own)
header_remove('Set-Cookie');

$v = ui_catalog_version();
header('Content-Type: application/javascript; charset=utf-8');
header('ETag: "' . $v . '"');
// no "public": behind the web login a shared cache must not keep it; the browser's own cache does
header('Cache-Control: ' . ((string)($_GET['v'] ?? '') === $v ? 'max-age=31536000, immutable' : 'no-cache'));
// the browser asking again (an older address, or a reload): 304 while the version is the same; compared as text, since the
// web server's compression may add -gzip / -zstd to the ETag the browser sends back
if (strpos((string)($_SERVER['HTTP_IF_NONE_MATCH'] ?? ''), $v) !== false) { http_response_code(304); exit; }
echo 'window.BS_I18N = ' . json_encode((object)ui_catalog(), JSON_UNESCAPED_UNICODE | JSON_HEX_TAG) . ";\n";
