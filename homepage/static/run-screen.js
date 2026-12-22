//##############################################################################
// homepage/static/run-screen.js - A STATION COMMAND ON A SCREEN OF ITS OWN, ITS OUTPUT WHILE IT RUNS
//
// PURPOSE:
//   A station command on a screen of its own, as the update (owner 2026-10-26, the danger zone; 2026-11-08 also the
//   restore of a settings archive, in Backup/Import and in the first-run wizard): bsRunScreen(title, params) starts
//   scripts/danger_run.php?start with params ({cmd: 'clear_all_data.sh' | 'factory_settings.sh' | 'restore_settings',
//   file: <archive>}), shows the output while it runs, no way out until it ends, then Close goes to `after` (default:
//   the page reloaded). The command restarts services (the web server among them), so the log is asked again until
//   the station answers.
//
// DEPENDENCIES:
//   - scripts/danger_run.php
//
// USAGE:
//   <script src="static/run-screen.js">, loaded by scripts/station_backup.php, scripts/setup_wizard.php
//##############################################################################

(function () {
	var tr = function (s, v) { return window.t ? window.t(s, v) : s; };
	var st = {from: 0, done: false, after: null};
	var el = function (id) { return document.getElementById(id); };
	var leave = function (e) { if (!st.done) { e.preventDefault(); e.returnValue = ''; return ''; } };
	var build = function () {
		if (el('dzov')) return;
		var d = document.createElement('div');
		d.id = 'dzov';
		d.style.cssText = 'display:none;position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.65);align-items:center;justify-content:center';
		d.innerHTML = '<div role="dialog" aria-modal="true" aria-labelledby="dztitle" style="background:var(--panel,#fff);color:var(--text,#000);border-radius:12px;padding:16px;width:min(760px,calc(100% - 24px));max-height:calc(100% - 24px);display:flex;flex-direction:column;gap:8px">'
			+ '<b style="font-size:16px" id="dztitle"></b><div id="dzstate"></div>'
			+ '<pre id="dzlog" style="flex:1;min-height:160px;max-height:60vh;overflow:auto;background:#111;color:#ddd;border-radius:8px;padding:8px;font-size:12px;white-space:pre-wrap;margin:0"></pre>'
			+ '<div style="text-align:right"><button type="button" class="stdbtn" id="dzclose" style="display:none"></button></div></div>';
		document.body.appendChild(d);
		el('dzclose').textContent = tr('str_close');
		el('dzclose').onclick = function () { if (st.after) location.href = st.after; else location.reload(); };
	};
	var finish = function (text, bad) {
		st.done = true;
		el('dzstate').textContent = text;
		el('dzstate').style.color = bad ? '#c62828' : '';
		el('dzclose').style.display = '';
		el('dzclose').focus();
	};
	var poll = function () {
		var x = new XMLHttpRequest();
		x.timeout = 10000;
		x.onload = function () {
			var r; try { r = JSON.parse(this.responseText); } catch (e) { return setTimeout(poll, 2000); }
			if (r.text) { var pre = el('dzlog'); pre.textContent += r.text; pre.scrollTop = pre.scrollHeight; }
			st.from = r.size;
			if (!r.done) return setTimeout(poll, 1000);
			finish(r.code === 0 ? tr('str_done_dot') : tr('str_finished_with_an_error_code_see_help', {code: r.code}), r.code !== 0);
		};
		x.onerror = x.ontimeout = function () { el('dzstate').textContent = tr('str_the_station_is_restarting_its_help'); setTimeout(poll, 2000); };
		x.open('GET', 'scripts/danger_run.php?log=1&from=' + st.from, true); x.send();
	};
	window.bsRunScreen = function (title, params, after) {
		build();
		st.from = 0; st.done = false; st.after = after || null;
		el('dztitle').textContent = title;
		el('dzlog').textContent = '';
		el('dzstate').textContent = tr('str_running_do_not_close_this_page');
		el('dzstate').style.color = '';
		el('dzclose').style.display = 'none';
		el('dzov').style.display = 'flex';
		window.addEventListener('beforeunload', leave);
		try { window.top.addEventListener('beforeunload', leave); } catch (e) {}
		var x = new XMLHttpRequest();
		x.onload = function () {
			var r; try { r = JSON.parse(this.responseText); } catch (e) { r = {ok: false}; }
			if (r.ok) return poll();
			finish(r.error || (r.busy ? tr('str_another_service_command_is_help') : (this.status === 401 ? tr('str_log_in_first') : tr('str_this_command_is_not_allowed'))), true);
		};
		x.onerror = function () { setTimeout(poll, 2000); };
		x.open('POST', 'scripts/danger_run.php?start=1', true);
		x.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
		x.send(Object.keys(params).map(function (k) { return k + '=' + encodeURIComponent(params[k]); }).join('&'));
	};
})();
