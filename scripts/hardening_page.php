<?php
################################################################################
# scripts/hardening_page.php - SYSTEM › HARDENING: THE OPTIONAL HARDENING OF THE STATION
#
# PURPOSE:
#   The page of System › Hardening (owner 2026-12-13): what the hardening does and what it is for, then its three parts
#   (the station's firewall, the automatic security updates, the ssh and system hardening), each with its state and
#   Install or Remove. The installation hardens nothing; every part can be removed again, which gives the system back
#   as it was (a distributed station must be able to undo it). The work is root's: birdsuite-root harden, through
#   scripts/hardening.php; the page polls it while a change runs and shows the last change's output.
#
# DEPENDENCIES:
#   - scripts/common.php, scripts/hardening.php (the state and the changes)
#   - static/species-modal.js (bsAsk, bsNotice)
#
# USAGE:
#   views.php?view=Hardening
#   Referenced by homepage/views.php, scripts/view_registry.php
################################################################################

require_once __DIR__ . '/common.php';
// asked directly (not through views.php, which checks the page's role): the same role as the page
if (get_included_files()[0] === __FILE__) ensure_role(view_entry('Hardening')['open']);
$h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
$parts = array(
	'firewall' => array('str_station_firewall', 'str_station_firewall_help'),
	'updates' => array('str_automatic_security_updates', 'str_automatic_security_updates_help'),
	'ssh' => array('str_ssh_and_system_hardening', 'str_ssh_and_system_hardening_help'),
);
?>
<style>
.harden { max-width: 1000px; margin: 0; text-align: left; padding: 0 12px; box-sizing: border-box; }
.harden .box { padding: 10px 14px; margin: 10px 0; }
.harden .box > div + div { margin-top: 6px; }
.harden td.what { max-width: 34em; }
.harden td.what small { display: block; opacity: .85; margin-top: 3px; }
.harden .st.on { color: #1b5e20; font-weight: 600; } .harden .st.off { opacity: .8; } .harden .st.own { color: #8a4b00; }
.harden .del { border-color: #c62828 !important; color: #c62828 !important; }
.harden .del:hover { background: #c62828 !important; color: #fff !important; }
.harden button:disabled { opacity: .4; cursor: default; }
.harden pre { white-space: pre-wrap; word-break: break-word; font-size: 12px; max-height: 20em; overflow: auto; margin: 6px 0 0; }
.harden h3 { margin: 18px 0 6px; }
@media (max-width: 600px) { .harden table.stdtable { display: block; overflow-x: auto; max-width: 100%; } }
</style>
<div class="harden">
	<div class="box">
		<div><?php echo $h(t('str_these_protections_make_the_station_harder_help')); ?></div>
		<div><?php echo $h(t('str_installing_birdsuite_turns_none_of_help')); ?></div>
		<div><?php echo $h(t('str_what_the_machine_already_has_is_help')); ?></div>
		<div><?php echo $h(t('str_a_change_takes_a_minute_or_two_help')); ?></div>
		<div><?php echo t('str_the_same_from_a_terminal_help', array('cmd' => '<code>bash ~/BirdSuite/scripts/harden.sh</code>')); ?></div>
	</div>
	<div id="hd_err" class="box" style="display:none;color:#c62828"></div>
	<table class="stdtable">
		<tr><th><?php echo $h(t('str_part')); ?></th><th data-nosort><?php echo $h(t('str_status')); ?></th><th data-nosort></th></tr>
		<?php foreach ($parts as $k => $p) { ?>
		<tr><td class="what"><b><?php echo $h(t($p[0])); ?></b><small><?php echo $h(t($p[1])); ?></small></td>
			<td><span class="st" id="hd_st_<?php echo $k; ?>"><?php echo $h(t('str_working')); ?></span></td>
			<td><button type="button" class="stdbtn" id="hd_btn_<?php echo $k; ?>" data-part="<?php echo $k; ?>" data-name="<?php echo $h(t($p[0])); ?>" onclick="hdRun(this)" disabled>&nbsp;</button></td></tr>
		<?php } ?>
	</table>
	<h3><?php echo $h(t('str_last_change')); ?></h3>
	<div class="box"><span id="hd_run"></span><pre id="hd_log"></pre></div>
</div>
<script>
var hdText = <?php echo json_encode(array(
	'installed' => t('str_installed'), 'not' => t('str_not_installed'), 'own' => t('str_the_machine_has_a_firewall_of_help'),
	'install' => t('str_install'), 'remove' => t('str_remove'), 'running' => t('str_a_hardening_change_is_running_help'),
	'askOn' => t('str_install_name_help'), 'askOff' => t('str_remove_name_help'), 'none' => t('str_no_change_yet'),
), JSON_HEX_TAG | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_HEX_AMP); ?>;
var hdTimer = null;
function hdFill(r) {
	var err = document.getElementById('hd_err');
	if (!r.ok) { err.textContent = r.msg || ''; err.style.display = ''; return; }
	err.style.display = 'none';
	['firewall', 'updates', 'ssh'].forEach(function (k) {
		var on = r.state[k] === 1, st = document.getElementById('hd_st_' + k), b = document.getElementById('hd_btn_' + k);
		var own = k === 'firewall' && !on && r.state.other_firewall === 1;
		st.textContent = on ? hdText.installed : (own ? hdText.own : hdText.not);
		st.className = 'st ' + (on ? 'on' : (own ? 'own' : 'off'));
		b.textContent = on ? hdText.remove : hdText.install;
		b.classList.toggle('del', on);
		b.dataset.on = on ? '1' : '0';
		b.disabled = r.state.running === 1 || own;
	});
	document.getElementById('hd_run').textContent = r.state.running === 1 ? hdText.running : '';
	document.getElementById('hd_log').textContent = r.log || hdText.none;
	clearTimeout(hdTimer);
	if (r.state.running === 1) hdTimer = setTimeout(hdLoad, 3000);
}
function hdLoad() {
	var x = new XMLHttpRequest();
	x.onload = function () { var r; try { r = JSON.parse(this.responseText); } catch (e) { r = {ok: false, msg: this.responseText}; } hdFill(r); };
	x.open('GET', 'scripts/hardening.php?status=1', true); x.send();
}
function hdRun(b) {
	var on = b.dataset.on !== '1';
	bsAsk((on ? hdText.askOn : hdText.askOff).split('{name}').join(b.dataset.name), !on).then(function (ok) {
		if (!ok) return;
		var x = new XMLHttpRequest();
		x.onload = function () {
			var r; try { r = JSON.parse(this.responseText); } catch (e) { r = {ok: false, msg: this.responseText}; }
			if (!r.ok) bsNotice(r.msg || '');
			setTimeout(hdLoad, 800);
		};
		x.open('POST', 'scripts/hardening.php', true);
		x.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
		x.send('part=' + encodeURIComponent(b.dataset.part) + '&state=' + (on ? 'on' : 'off'));
		document.querySelectorAll('.harden button[data-part]').forEach(function (e) { e.disabled = true; });
		document.getElementById('hd_run').textContent = hdText.running;
	});
}
hdLoad();
</script>
