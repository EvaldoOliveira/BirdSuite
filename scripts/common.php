<?php
################################################################################
# scripts/common.php - THE SHARED LIBRARY OF THE PAGES (LOADER)
#
# PURPOSE:
#   Loaded by every page. Sets the constants and the session, then loads the helpers by subject from
#   scripts/lib/ (ui, files, settings, db, periods, station, clips, species, auth, locations, detections,
#   images, themes). The pages keep one include: require_once "scripts/common.php".
#
# DEPENDENCIES:
#   - scripts/core.php (BS_* constants of core.env)
#   - scripts/view_registry.php (the pages, menu places and levels)
#   - scripts/lib/*.php
#
# USAGE:
#   require_once __DIR__ . '/common.php'; (or "scripts/common.php" from the web root)
################################################################################

// the folder layout, service names, ports and root helper paths: the BS_* constants of core.env (scripts/core.php,
// owner 2026-11-02; core.sh and utils/core.py read the same file)
require_once __DIR__ . '/core.php';
// the pages of the station, their menu places and levels (US-50)
require_once __DIR__ . '/view_registry.php';
if (!defined('__ROOT__')) define('__ROOT__', BS_PROG);
// the default radius of a location (owner 2026-10-25: 1 km, was 5: with the device's GPS the position is metres off)
define('LOCATION_RADIUS_KM', 1);

// the session cookie is not readable by scripts and not sent by other sites' requests (2026-10-23 test run); the same
// options go with every session_start() of the pages
define('BS_SESSION_OPTIONS', array('cookie_httponly' => true, 'cookie_samesite' => 'Lax'));
if (session_status() !== PHP_SESSION_ACTIVE)
	session_start(BS_SESSION_OPTIONS);

################################################################################
# The helpers by subject
################################################################################
require_once __DIR__ . '/lib/ui.php';
require_once __DIR__ . '/lib/files.php';
require_once __DIR__ . '/lib/settings.php';
require_once __DIR__ . '/lib/db.php';
require_once __DIR__ . '/lib/periods.php';
require_once __DIR__ . '/lib/station.php';
require_once __DIR__ . '/lib/clips.php';
require_once __DIR__ . '/lib/species.php';
require_once __DIR__ . '/lib/modules.php';
require_once __DIR__ . '/lib/custom_model.php';
require_once __DIR__ . '/lib/auth.php';
require_once __DIR__ . '/lib/locations.php';
require_once __DIR__ . '/lib/detections.php';
require_once __DIR__ . '/lib/images.php';
require_once __DIR__ . '/lib/themes.php';

// the station's time zone for every request, also the endpoints and CSV links asked directly (2026-11-14 review: PHP-FPM
// runs in UTC, so from 21:00 local those took "today" as tomorrow and cached the running day as a finished one)
set_timezone();

// the factory password (public in the program) opens nothing but the way out of it (owner 2026-12-10, US-53, run 23
// NEW34-GATE-EP): while the station has no password of its own, a request logged in with it (or with none, which the
// web server already refuses) reaches only the page
// that sets one (views.php sends every view there) and the calls that page makes; every other script answers 403. A
// first run still pending keeps the wizard's calls open (a new station, nothing to see yet). The station's own calls
// (localhost) and the command line are not concerned.
if (PHP_SAPI !== 'cli' && web_password_unset() && (factory_login() || login_user() === null) && !file_exists(BS_FIRSTRUN)
	&& !in_array($_SERVER['REMOTE_ADDR'] ?? '', array('127.0.0.1', '::1'), true)
	&& !in_array(basename((string)($_SERVER['SCRIPT_NAME'] ?? '')), array('views.php', 'index.php', 'i18n.php', 'users.php', 'login.php',
		'ui_lang.php', 'ui_level.php', 'password_reset.php'), true)) {
	http_response_code(403);
	header('Content-Type: text/html; charset=utf-8');
	echo htmlspecialchars(t('str_factory_password_only_sets_help') . ' ' . menu_path('Access'));
	exit;
}
