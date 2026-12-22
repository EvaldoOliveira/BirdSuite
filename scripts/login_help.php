<?php
################################################################################
# scripts/login_help.php - THE LOGIN WAS CANCELLED OR REFUSED
#
# PURPOSE:
#   What the browser shows when its login dialog is cancelled or the password is refused (owner 2026-12-22: the
#   dialog itself takes no text, and the page behind it was empty). The web server sends every 401 of its login here
#   (scripts/update_caddyfile.sh, handle_errors 401). The answer stays 401 with the web server's login request, so the browser
#   can ask again. From a private network (the LAN, the station WiFi, the VPN) it names the user name and links the
#   forgotten-password page (scripts/password_reset.php, which opens there without the login); from elsewhere it only
#   says a login is needed. No file of the station's pages is loaded: they all need the login.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - homepage/static/sentence-lines.js
#
# USAGE:
#   Referenced by scripts/update_caddyfile.sh
################################################################################
require_once __DIR__ . '/common.php';
http_response_code(401);  // the login request (WWW-Authenticate) is the web server's own, kept on this answer
header('Cache-Control: no-store');
header('Referrer-Policy: no-referrer');
$h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
$lan = is_private_client();
$user = trim((string)(get_config()['CADDY_USER'] ?? ''), "\"' ") ?: 'birdsuite';
?><!DOCTYPE html>
<html lang="<?php echo $h(str_replace('_', '-', ui_lang())); ?>"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title><?php echo $h(t('str_log_in')); ?> - BirdSuite</title>
<style>
	body { font-family: system-ui, sans-serif; max-width: 34em; margin: 24px auto; padding: 0 16px; color: #1b1b1b; background: #fff; }
	h1 { font-size: 20px; } p { line-height: 1.45; } a { color: #2b5e22; } .small { font-size: 13px; color: #555; }
	.btn { display: inline-block; margin: 6px 8px 0 0; padding: 6px 16px; border: 1px solid #2b5e22; border-radius: 12px; background: #2b5e22; color: #fff; text-decoration: none; font-size: 14px; }
	.btn.alt { background: #fff; color: #2b5e22; }
</style>
<script><?php echo str_replace('</', '<\\/', (string)@file_get_contents(__ROOT__ . '/homepage/static/sentence-lines.js')); ?></script>
</head><body>
<h1><?php echo $h(t('str_log_in')); ?></h1>
<?php if ($lan) { ?>
<p><?php echo $h(t('str_the_station_asks_for_its_login_help', array('user' => $user))); ?></p>
<p><a class="btn" href="/"><?php echo $h(t('str_log_in')); ?></a><a class="btn alt" href="/scripts/password_reset.php"><?php echo $h(t('str_forgot_the_password')); ?></a></p>
<p class="small"><?php echo $h(t('str_other_ways_back_help')); ?></p>
<?php } else { ?>
<p><?php echo $h(t('str_the_station_asks_for_its_login_remote_help')); ?></p>
<p><a class="btn" href="/"><?php echo $h(t('str_log_in')); ?></a></p>
<?php } ?>
</body></html>
