<?php
################################################################################
# scripts/field.php - THE FIELD PAGE
#
# PURPOSE:
#   The Field page (US-57, owner 2026-11-04): the station's state for a phone in the field, in large text,
#   reachable over the station WiFi without internet: recording, the last detection, the disk, the power, the
#   clock and how the phone is connected; Start / Stop recording, Raw recording, Shut down safely, the phone companion
#   (Bluetooth, over https: scripts/https_temp.php switches it on for a few minutes, #169). Reads the
#   field service's state (/run/birdsuite/field_state.json) and the database; refreshes itself every 30 s. The
#   buttons go through the station's own commands (views.php ?submit=, which asks for the login). Included
#   from views.php.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/https_temp.php
#   - homepage/companion/index.html
#
# USAGE:
#   views.php?view=Field
#   Referenced by homepage/views.php
################################################################################

require_once __DIR__ . '/common.php';
$h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
$st = json_decode((string)@file_get_contents('/run/birdsuite/field_state.json'), true) ?: array();
exec('systemctl is-active --quiet ' . escapeshellarg(BS_SVC_RECORDING . '.service'), $o, $rc);
$recording = $rc === 0;
$last = null;
// the name looked up for the one row shown (names are presentation only, owner 2026-11-05)
try {
	$x = get_db()->querySingle("SELECT Sci_Name, Date || ' ' || Time AS t FROM detections ORDER BY Date DESC, Time DESC LIMIT 1", true);
	if ($x) $last = common_name($x['Sci_Name']) . '|' . $x['t'];
} catch (Throwable $e) {}
$free = @disk_free_space(BS_RECS); $total = @disk_total_space(BS_RECS);
$used = $total ? round(100 * (1 - $free / $total)) : null;
$thr = trim((string)shell_exec('sudo -n ' . BS_ROOT_HELPER . ' throttled 2>/dev/null'));
$power = t('str_no_under_voltage_or_throttling');
if (preg_match('/0x([0-9a-f]+)/i', $thr, $m)) {
	$bits = hexdec($m[1]);
	if ($bits & 1) $power = t('str_under_voltage_now');
	elseif (($bits >> 16) & 1) $power = t('str_under_voltage_since_boot');
}
$temp = @file_get_contents('/sys/class/thermal/thermal_zone0/temp');
$conn = array();
foreach ((array)($st['active'] ?? array()) as $a) if (($a['name'] ?? '') !== '') $conn[] = $a['name'];
$ap = !empty($st['ap_on']);
// the commands go to views.php by POST (2026-11-06 deep review S1)
$rec_on = 'sudo -n ' . BS_SVC_HELPER . ' enable-now ' . BS_SVC_RECORDING . '.service';
$rec_off = 'sudo -n ' . BS_SVC_HELPER . ' disable-now ' . BS_SVC_RECORDING . '.service';
$halt = 'sudo -n ' . BS_ROOT_HELPER . ' shutdown';
$row = function ($label, $value, $bad = false) use ($h) {
	return '<div class="frow"><span class="fl">' . $h($label) . '</span><span class="fv' . ($bad ? ' badchip' : '') . '">' . $value . '</span></div>';
};
?>
<style>
	.field { max-width: 36em; margin: 0 auto; padding: 0 12px; font-size: 18px; }
	.field .frow { display: flex; justify-content: space-between; gap: 12px; padding: 10px 0; border-bottom: 1px solid rgba(0,0,0,.12); }
	.field .fl { opacity: .75; } .field .fv { font-weight: 700; text-align: right; }
	/* a bad value in the shared red chip (style.css .badchip, release run 5: red text was 2.5:1 on Ocean, 3.1:1 in Dark) */
	.field .fbtns { display: flex; flex-wrap: wrap; gap: 10px; margin: 16px 0; }
	/* every Field button one size: the shared button rule of style.css (13 px, !important) made the <button>s small and left
	   the links big (2026-11-18 run 22); the Field page is read on a phone in the sun, so here they stay 17 px */
	.views .field .fbtns a, .views .field .fbtns button { font-size: 17px !important; padding: 10px 16px !important; border-radius: 14px !important; min-height: 44px !important; }
	.field .fbtns a, .field .fbtns button { font-size: 17px; padding: 10px 16px; border-radius: 14px; border: 1px solid var(--accent, #2b5e22); background: var(--accent, #2b5e22); color: #fff; text-decoration: none; cursor: pointer; }
	.field .fbtns .sec { background: transparent; color: inherit; }
	.field .fbtns form { display: inline; margin: 0; }
</style>
<div class="field">
<?php
echo $row(t('str_recording'), $recording ? t('str_yes') : t('str_no'), !$recording);
echo $row(t('str_last_detection'), $last ? $h(str_replace('|', ' · ', $last)) : '-');
echo $row(t('str_disk'), $used === null ? '-' : $h(t('str_pct_used_gb_free', array('pct' => $used, 'gb' => round($free / 1073741824)))), $used !== null && $used >= disk_full_pct());
echo $row(t('str_power'), $h($power), strpos($power, t('str_under_voltage_now')) === 0);
if ($temp !== false) echo $row(t('str_cpu_temperature'), $h(round(intval($temp) / 1000) . ' °C'), intval($temp) >= 80000);
echo $row(t('str_clock'), $h(date('Y-m-d H:i')) . ' ' . (time_confirmed() ? '&#10003;' : '<span class="badchip">' . $h(t('str_not_confirmed')) . '</span>'));
echo $row(t('str_internet'), !empty($st['online']) ? t('str_yes') : t('str_no'));
echo $row(t('str_connected_through'), $h(($ap ? t('str_station_wifi_n_phones', array('n' => intval($st['ap_clients'] ?? 0))) : '') . ($ap && $conn ? ', ' : '') . implode(', ', $conn)) ?: '-');
?>
	<div class="fbtns">
		<?php if ($recording) { ?><form method="POST" action="views.php"><button type="submit" class="sec" name="submit" value="<?php echo $h($rec_off); ?>"><?php echo $h(t('str_stop_recording')); ?></button></form>
		<?php } else { ?><form method="POST" action="views.php"><button type="submit" name="submit" value="<?php echo $h($rec_on); ?>"><?php echo $h(t('str_start_recording')); ?></button></form><?php } ?>
		<a class="sec" href="views.php?view=Raw%20Recording"><?php echo $h(t('str_raw_recording_menu')); ?></a>
		<a class="sec" href="views.php?view=Disk%20Space"><?php echo $h(t('str_disk_space')); ?></a>
		<button type="button" class="sec" id="bscompanion"><?php echo $h(t('str_phone_companion')); ?></button>
		<form method="POST" action="views.php"><button type="button" class="sec" onclick="var f = this.form; bsAsk(t('str_shut_down_the_station_help'), true).then(function (ok) { if (ok) f.submit(); })"><?php echo $h(t('str_shut_down_safely')); ?></button><input type="hidden" name="submit" value="<?php echo $h($halt); ?>"></form>
	</div>
	<p class="small" id="bscompanionmsg" role="status"></p>
	<?php // the login line only when there is a login (2026-11-18 run 22: an open station has none) ?>
	<p class="small"><?php echo $h(t('str_field_page_help')); ?><?php if (!web_login_off()) echo '<br>' . $h(t('str_the_buttons_ask_for_the_login')); ?></p>
</div>
<script>
// the phone companion (2026-11-17, #169): Bluetooth in a web page works only over https, and the station runs on http
// (US-126), so on http the station switches https on for a few minutes (scripts/https_temp.php, as the GPS of the
// location map and Share) and the companion opens on https; the field service switches it off when the time is over
var httpsReady = function (base, done, failed) {
	// https listens only while it is needed (owner 2026-12-11): the web server restarts in the background, so its answer
	// is asked every second, up to 30 s (a request cut by the restart only counts as not yet)
	var tries = 0;
	var ask = function () {
		var q = new XMLHttpRequest();
		var again = function () { if (++tries < 30) setTimeout(ask, 1000); else failed(); };
		q.onload = function () { var a = {}; try { a = JSON.parse(this.responseText); } catch (e) {} if (a.ok) done(); else again(); };
		q.onerror = again;
		q.open('POST', base + 'https_temp.php?state=1', true); q.send();
	};
	setTimeout(ask, 1500);
};
document.getElementById('bscompanion').onclick = function () {
	if (location.protocol === 'https:') { location.href = '/companion/'; return; }
	var msg = document.getElementById('bscompanionmsg');
	var text = [t('str_phone_companion_help'), t('str_phone_companion_https_help'), t('str_the_first_click_advanced_help'),
		t('str_phone_companion_browser_help'), t('str_phone_companion_window_help')].join('\n');
	window.bsFieldBusy = true;
	askModal(t('str_phone_companion'), text, t('str_continue'), false, t('str_cancel')).then(function (ok) {
		if (!ok) { window.bsFieldBusy = false; return; }
		msg.textContent = t('str_switching_https_on');
		var x = new XMLHttpRequest();
		x.onload = function () {
			var r = {}; try { r = JSON.parse(this.responseText); } catch (e) {}
			if (this.status === 401) r.error = t('str_log_in_first');
			if (!r.ok) { msg.textContent = r.error || t('str_cannot_switch_https_on'); window.bsFieldBusy = false; return; }
			httpsReady('scripts/', function () { location.href = 'https://' + location.host + '/companion/'; },
				function () { msg.textContent = t('str_cannot_switch_https_on'); window.bsFieldBusy = false; });
		};
		x.onerror = function () { msg.textContent = t('str_cannot_switch_https_on'); window.bsFieldBusy = false; };
		x.open('POST', 'scripts/https_temp.php?on=1', true);
		x.send();
	});
};
// the companion opened over http sends the phone here (?companion=1): its question opens by itself
if (/[?&]companion=1(&|$)/.test(location.search) && location.protocol !== 'https:') document.getElementById('bscompanion').click();
// refreshed every 30 s, not while the companion question or the switch to https is under way
setInterval(function () { if (!window.bsFieldBusy) location.reload(); }, 30000);
</script>
