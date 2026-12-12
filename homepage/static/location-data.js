//##############################################################################
// homepage/static/location-data.js - DATA AND BACKUP/IMPORT: THE JOB WINDOW, THE ACTIONS AND THE FOLDER TREES
//
// PURPOSE:
//   The script of Data › Data and Data › Backup/Import (scripts/data_page.php, backup_import_page.php): the
//   job box with pause / continue / cancel; the guided flows of Data under the locations table (owner
//   2026-11-08: Move, Delete - to the trash or for good from it - and Restore, each choosing the locations,
//   what and showing a preview); Export / Backup, Import, the life-cycle settings; the calls go to
//   scripts/location_data.php and play.php. Moved out of the page (owner 2026-11-06).
//
// DEPENDENCIES:
//   - static/species-modal.js (askModal, bsAsk, bsNotice), static/wipe-deleted.js (restoreRemoved, wipeDeleted), static/folder-picker.js (folderPicker)
//
// USAGE:
//   <script src="static/location-data.js">, then ldPoll()
//##############################################################################

var ldAct = '', ldLoc = 0, ldName = '', ldN = 0, ldFolder = '', rsFolder = '', bxFolder = '', ldTimer = null;
var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); };
function ldGetJ(url, done) { var x = new XMLHttpRequest(); x.onload = function () { var j = null; try { j = JSON.parse(this.responseText); } catch (e) {} done(j); }; x.onerror = function () { done(null, true); }; x.open('GET', url, true); x.send(); }
function ldRun(body, msgEl) {
	var x = new XMLHttpRequest();
	x.onload = function () {
		var t = this.status === 401 ? window.t('str_log_in_first') : this.responseText.trim();
		document.getElementById(msgEl).textContent = t === 'OK' ? '' : t;
		// the job writes its state only after its first scan (a backup of every location: seconds), so the box says
		// Starting and keeps asking until the new job shows (owner 2026-11-21: the box stayed hidden after Start)
		if (t === 'OK') { if (document.getElementById('ldpanel')) ldClose(); ldStarting = Date.now(); ldBefore = ldSeen; window.scrollTo(0, 0); ldPoll(); }
		// refused because a job runs: the page goes to that job's box at the top (owner 2026-11-21: no way to see it ran)
		else if (t === window.t('str_another_job_is_running_or_help')) { window.scrollTo(0, 0); ldPoll(); }
	};
	// no answer: said, and the job line read again in case it started (2026-11-16 review 3: nothing showed)
	x.onerror = function () { document.getElementById(msgEl).textContent = window.t('str_not_saved_the_station_did_not_help'); setTimeout(ldPoll, 1000); };
	x.open('POST', 'scripts/location_data.php?run=1', true); x.setRequestHeader('Content-Type', 'application/json'); x.send(JSON.stringify(body));
}
// the open modal of the page (Move, or a guided flow): Esc closes it, Tab stays inside, the focus goes back to its button
var ldOpener = null, ldFolderField = null, ldModal = null;
function ldOpen(id, btn) {
	ldModal = document.getElementById(id);
	ldOpener = btn;
	ldModal.style.display = '';
	document.addEventListener('keydown', ldKey);
}
function ldClose() {
	if (ldModal) ldModal.style.display = 'none';
	document.removeEventListener('keydown', ldKey);
	if (ldOpener && ldOpener.isConnected) ldOpener.focus();
	ldModal = null;
}
function ldKey(e) {
	var m = ldModal;
	if (!m) return;
	if (e.key === 'Escape') { e.preventDefault(); ldClose(); return; }
	if (e.key !== 'Tab') return;
	var f = [].filter.call(m.querySelectorAll('button,select,input,[tabindex]'), function (x) { return !x.disabled && x.offsetParent !== null && x.tabIndex >= 0; });
	if (!f.length) return;
	if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
	else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
}
// Move, guided (owner 2026-11-08): from which location, to another location or to another station
var ldWhat = 'all';
function ldMove(btn) {
	document.getElementById('ldmsg').textContent = '';
	ldOpen('ldpanel', btn);
	ldMoveUpdate();
	document.getElementById('ldsrc').focus();
}
function ldMoveUpdate() {
	var src = document.getElementById('ldsrc'), o = src.selectedOptions[0];
	var kind = (document.querySelector('input[name=ldkind]:checked') || {}).value || 'reassign';
	ldAct = kind; ldLoc = o ? parseInt(o.value, 10) : 0; ldName = o ? o.dataset.name : ''; ldN = o ? parseInt(o.dataset.n, 10) : 0;
	document.getElementById('ldtitle').textContent = t('str_ld_move');
	document.getElementById('ldto').style.display = kind === 'reassign' ? '' : 'none';
	document.getElementById('ldst').style.display = kind === 'station' ? '' : 'none';
	document.getElementById('ldfold').style.display = kind === 'reassign' ? 'none' : '';
	// what: everything, the confirmed ones or those to review (to another station only everything), with the counts
	var lc = LD_LOCS.filter(function (x) { return x.id === String(ldLoc); })[0] || {};
	var wbox = document.getElementById('ldwhat');
	wbox.style.display = kind === 'reassign' ? '' : 'none';
	if (kind !== 'reassign') document.querySelector('input[name=ldwhat][value=all]').checked = true;
	['all', 'confirmed', 'unsure'].forEach(function (w) {
		var n = w === 'all' ? (lc.n || 0) : (lc[w] || 0);
		document.getElementById('ldwn_' + w).textContent = '(' + window.fmtNum(n) + ')';
		var r = document.querySelector('input[name=ldwhat][value=' + w + ']');
		r.disabled = !n;
		if (r.checked && !n) document.querySelector('input[name=ldwhat][value=all]').checked = true;
	});
	ldWhat = (document.querySelector('input[name=ldwhat]:checked') || {}).value || 'all';
	if (ldWhat !== 'all') ldN = lc[ldWhat] || 0;
	// the destination is never the source
	[].forEach.call(document.querySelectorAll('#ldtosel option'), function (x) { x.disabled = x.value === String(ldLoc); });
	var ts = document.getElementById('ldtosel');
	if (ts.selectedOptions[0] && ts.selectedOptions[0].disabled) { var ok = [].filter.call(ts.options, function (x) { return !x.disabled; })[0]; if (ok) ts.value = ok.value; }
	if (kind === 'station' && !ldFolderField) ldFolderField = folderField('lddir', function (p) { ldFolder = p; });
}
// Delete, Restore and Empty the trash, guided (owner 2026-11-08): 1 the locations, 2 what (every detection, the ignored
// records, a period and / or one species), 3 the preview, then it acts. Delete moves to the trash in one job
// (location_data.php run trash); Restore and Empty the trash (for good) go location by location (play.php restore /
// wipe with the same choice).
var trState = null;
function ldFlow(btn, op) {
	trState = {op: op, step: 1, locs: [], what: 'all', how: 'trash', from: '', to: '', sci: '', preview: null};
	var m = document.getElementById('trpanel');
	if (!m) {
		m = document.createElement('div');
		m.id = 'trpanel'; m.setAttribute('role', 'dialog'); m.setAttribute('aria-modal', 'true'); m.setAttribute('aria-labelledby', 'trtitle');
		m.innerHTML = '<div class="spm-box"><div class="spm-head"><h3 id="trtitle"></h3></div><div class="ldbody"><div class="trstep" id="trstep"></div><div id="trbody"></div>'
			+ '<div class="row ldbtns"><b id="trmsg"></b> <button type="button" class="ldbtn" id="trback" onclick="trGo(-1)"></button> <button type="button" class="ldbtn" onclick="ldClose()">' + esc(t('str_cancel')) + '</button> <button type="button" class="ldbtn main" id="trnext" onclick="trGo(1)"></button></div></div></div>';
		document.querySelector('.ld').appendChild(m);
	}
	ldOpen('trpanel', btn);
	trDraw();
}
function trSteps() { return 3; }
function trRead() {
	var b = document.getElementById('trbody');
	if (trState.step === 1) trState.locs = [].map.call(b.querySelectorAll('input[name=trloc]:checked'), function (x) { return x.value; });
	if (trState.step === 2) {
		trState.what = (b.querySelector('input[name=trwhat]:checked') || {}).value || 'all';
		trState.from = (b.querySelector('#trfrom') || {}).value || '';
		trState.to = (b.querySelector('#trto') || {}).value || '';
		trState.sci = (b.querySelector('#trsci') || {}).value || '';
	}
}
function trGo(d) {
	var msg = document.getElementById('trmsg');
	msg.textContent = '';
	trRead();
	if (d > 0) {
		if (trState.step === 1 && !trState.locs.length) { msg.textContent = t('str_choose_a_location'); return; }
		if (trState.step === 2 && trState.what === 'period' && !trState.from && !trState.to && !trState.sci) { msg.textContent = t('str_ld_choose_a_period_or_a_species'); return; }
		if (trState.step === 2 && trState.what === 'period' && trState.from && trState.to && trState.from > trState.to) { msg.textContent = t('str_choose_a_valid_period'); return; }
		if (trState.step === trSteps()) { trRun(); return; }
	}
	trState.step = Math.max(1, Math.min(trSteps(), trState.step + d));
	trDraw();
}
// the operation as the server names it: trash (detections here) or restore / purge (detections in the trash)
function trOp() { return trState.op === 'restore' ? 'restore' : (trState.op === 'empty' ? 'purge' : 'trash'); }
function trDraw() {
	var st = trState, b = document.getElementById('trbody'), last = st.step === trSteps();
	document.getElementById('trtitle').textContent = st.op === 'delete' ? t('str_ld_delete') : (st.op === 'empty' ? t('str_ld_empty_trash') : t('str_ld_restore'));
	document.getElementById('trstep').textContent = t('str_wiz_step_n_of', {n: st.step, total: trSteps()});
	document.getElementById('trback').textContent = t('str_back');
	document.getElementById('trback').style.visibility = st.step === 1 ? 'hidden' : 'visible';
	var next = document.getElementById('trnext');
	next.textContent = last ? (st.op === 'restore' ? t('str_ld_restore') : (st.op === 'empty' ? t('str_ld_delete_for_good') : t('str_ld_move_to_the_trash'))) : t('str_next');
	next.className = 'ldbtn main' + (last && st.op !== 'restore' ? ' del' : '');
	next.disabled = false;
	var h = '';
	if (st.step === 1) {
		// Delete: the locations with detections; Restore and Empty read the trash (outside every location too); a location
		// with nothing to act on cannot be chosen
		var trashOp = st.op !== 'delete';
		h = '<b>' + esc(t('str_ld_which_locations')) + '</b><div class="trlocs">' + LD_LOCS.map(function (l) {
			var n = trashOp ? l.removed : l.n;
			if (!trashOp && l.id === 'none') return '';
			return '<label' + (n ? '' : ' style="opacity:.55"') + '><input type="checkbox" name="trloc" value="' + esc(l.id) + '"' + (st.locs.indexOf(l.id) >= 0 && n ? ' checked' : '') + (n ? '' : ' disabled') + '> ' + esc(l.name)
				+ ' <span class="small">(' + window.fmtNum(n) + (trashOp ? ' ' + esc(t('str_ld_in_the_trash_lower')) : '') + ')</span></label>';
		}).join('') + '</div>';
	} else if (st.step === 2) {
		var opt = function (v, label, note) {
			return '<label class="tropt"><input type="radio" name="trwhat" value="' + v + '"' + (st.what === v ? ' checked' : '') + ' onchange="trPeriod()"> ' + esc(label) + '</label>'
				+ (note ? '<div class="trnote">' + esc(note) + '</div>' : '');
		};
		h = '<b>' + esc(t('str_ld_what')) + '</b>' + opt('all', t('str_ld_every_detection'), '')
			+ opt('ignored', t('str_ld_the_ignored_records'), t('str_ld_ignored_records_note'))
			+ opt('period', t('str_ld_by_period_or_species'), t('str_ld_by_period_or_species_note'))
			+ '<div id="trperiod" class="trnote" style="display:' + (st.what === 'period' ? 'block' : 'none') + '">'
			+ '<label>' + esc(t('str_period_from')) + ' <input type="datetime-local" id="trfrom" step="60" value="' + esc(st.from) + '"></label> '
			+ '<label>' + esc(t('str_period_to')) + ' <input type="datetime-local" id="trto" step="60" value="' + esc(st.to) + '"></label><br>'
			+ '<label>' + esc(t('str_species')) + ' <select id="trsci"><option value="">' + esc(t('str_all_species')) + '</option>'
			+ LD_SPECIES.map(function (x) { return '<option value="' + esc(x[0]) + '"' + (st.sci === x[0] ? ' selected' : '') + '>' + esc(x[1] + ' (' + x[0] + ')') + '</option>'; }).join('')
			+ '</select></label></div>';
	} else {
		h = '<div id="trprev">' + esc(t('str_loading_please_wait')) + '</div>';
		next.disabled = true;
		trPreview();
	}
	b.innerHTML = h;
	var f = b.querySelector('input,select');
	if (f) f.focus();
}
function trPeriod() {
	var v = (document.querySelector('input[name=trwhat]:checked') || {}).value;
	document.getElementById('trperiod').style.display = v === 'period' ? 'block' : 'none';
}
function trQuery() {
	var st = trState;
	return 'locs=' + encodeURIComponent(st.locs.join(',')) + '&what=' + st.what
		+ (st.what === 'period' ? '&from=' + encodeURIComponent(st.from) + '&to=' + encodeURIComponent(st.to) + '&sci=' + encodeURIComponent(st.sci) : '');
}
function trPreview() {
	ldGetJ('scripts/location_data.php?select=1&op=' + trOp() + '&' + trQuery(), function (j, lost) {
		var p = document.getElementById('trprev'), next = document.getElementById('trnext');
		if (!p) return;
		if (!j || j.error) { p.textContent = (j && j.error) || (lost ? t('str_not_loaded') : t('str_log_in_first')); return; }
		trState.preview = j;
		var head = trOp() === 'trash' ? t('str_ld_preview_to_the_trash', {n: window.fmtNum(j.n)})
			: (trOp() === 'purge' ? t('str_ld_preview_for_good', {n: window.fmtNum(j.n)}) : t('str_ld_preview_restore', {n: window.fmtNum(j.n)}));
		p.innerHTML = '<b>' + esc(head) + '</b>' + (j.n ? '<table class="stdtable" data-nosort><tr><th>' + esc(t('str_species')) + '</th><th>' + esc(t('str_detections')) + '</th></tr>'
			+ j.species.slice(0, 25).map(function (s) { return '<tr><td>' + esc(s.com) + ' <small><i>' + esc(s.sci) + '</i></small></td><td class="num">' + window.fmtNum(s.n) + '</td></tr>'; }).join('')
			+ (j.species.length > 25 ? '<tr><td colspan="2"><i>' + esc(t('str_and_more_species', {n: j.species.length - 25})) + '</i></td></tr>' : '') + '</table>' : '')
			+ (trOp() === 'purge' && j.n ? '<div class="trwarn">' + esc(t('str_this_cannot_be_undone')) + '</div>' : '');
		next.disabled = !j.n;
	});
}
// the action: one job to the trash; for good and Restore location by location, then the page again
function trRun() {
	var st = trState, msg = document.getElementById('trmsg'), next = document.getElementById('trnext');
	next.disabled = true;
	if (trOp() === 'trash') {
		var body = {action: 'trash', locs: st.locs.filter(function (x) { return x !== 'none'; }).map(Number), what: st.what, from: st.from, to: st.to, sci: st.sci};
		var x = new XMLHttpRequest();
		x.onload = function () {
			var r = this.status === 401 ? t('str_log_in_first') : this.responseText.trim();
			if (r === 'OK') { ldClose(); window.scrollTo(0, 0); setTimeout(ldPoll, 1000); } else { msg.textContent = r; next.disabled = false; }
		};
		x.onerror = function () { msg.textContent = t('str_not_saved_the_station_did_not_help'); next.disabled = false; setTimeout(ldPoll, 1000); };
		x.open('POST', 'scripts/location_data.php?run=1', true); x.setRequestHeader('Content-Type', 'application/json'); x.send(JSON.stringify(body));
		return;
	}
	var locs = st.locs.slice(), done = 0;
	var q = (st.what === 'ignored' ? '&ignored=1' : '') + (st.what === 'period' ? '&from=' + encodeURIComponent(st.from) + '&to=' + encodeURIComponent(st.to) + '&sci=' + encodeURIComponent(st.sci) : '&sci=');
	var one = function () {
		if (!locs.length) { msg.textContent = t(trOp() === 'purge' ? 'str_purged' : 'str_restored', {n: window.fmtNum(done)}); setTimeout(function () { location.reload(); }, 900); return; }
		var loc = locs.shift(), y = new XMLHttpRequest();
		y.onload = function () {
			var m = this.responseText.match(/^OK (\d+)/);
			if (!m) { msg.textContent = this.status === 401 ? t('str_log_in_first') : this.responseText; next.disabled = false; return; }
			done += parseInt(m[1], 10); one();
		};
		// no answer: what was done so far and the stop (2026-11-16 review 3: "please wait" stayed for good); asking again
		// is safe, a location already done has nothing left
		y.onerror = function () { msg.textContent = (done ? t(trOp() === 'purge' ? 'str_purged' : 'str_restored', {n: window.fmtNum(done)}) + ' ' : '') + t('str_not_saved_the_station_did_not_help'); next.disabled = false; };
		y.open('POST', 'play.php?' + (trOp() === 'purge' ? 'wipe=1&confirm=1' : 'restore=1') + '&loc=' + encodeURIComponent(loc) + q, true); y.send();
	};
	msg.textContent = t('str_loading_please_wait');
	one();
}
function ldGo() {
	var body = {action: ldAct, loc: ldLoc}, q;
	if (ldAct === 'reassign') {
		body.to = parseInt(document.getElementById('ldtosel').value, 10);
		if (ldWhat !== 'all') body.what = ldWhat;
		var toName = document.getElementById('ldtosel').selectedOptions[0].textContent;
		q = t('str_file_the_detections_of_under_help', {count: window.fmtNum(ldN), name: ldName, to: toName});
	} else {
		if (!ldFolder) { document.getElementById('ldmsg').textContent = t('str_choose_a_folder'); return; }
		body.folder = ldFolder;
		var st = document.getElementById('ldstsel');
		if (!st.value) { document.getElementById('ldmsg').textContent = t('str_register_the_other_station_help'); return; }
		try { localStorage.setItem('ld_station', st.value); } catch (e) {}
		q = t('str_copy_the_detections_of_to_then_help', {count: window.fmtNum(ldN), name: ldName, folder: ldFolder, station: st.selectedOptions[0].textContent});
	}
	bsAsk(q, true).then(function (ok) { if (ok) ldRun(body, 'ldmsg'); });
}
// Export / Backup: the location (0 = all) in the format chosen
function bxGo() {
	if (!bxFolder) { document.getElementById('bxmsg').textContent = t('str_choose_a_folder'); return; }
	var loc = document.getElementById('bxloc'), fmt = document.getElementById('bxfmt'), lang = document.getElementById('bxlang');
	var o = loc.selectedOptions[0];
	var inc = fmt.value !== 'birdnet' && document.getElementById('bxinc').checked;
	bsAsk(inc ? t('str_copy_what_is_new_since_the_last_help', {name: o.textContent, folder: bxFolder})
			: t('str_copy_the_detections_of_to_a_new_help', {count: window.fmtNum(parseInt(o.dataset.n, 10)), name: o.textContent,
			format: fmt.value === 'birdnet' ? fmt.selectedOptions[0].textContent + ', ' + lang.selectedOptions[0].textContent : fmt.selectedOptions[0].textContent, folder: bxFolder})).then(function (ok) {
		if (!ok) return;
		var body = fmt.value === 'birdnet' ? {action: 'legacy', loc: parseInt(loc.value, 10), lang: lang.value, folder: bxFolder}
			: {action: 'backup', loc: parseInt(loc.value, 10), folder: bxFolder, incremental: inc};
		ldRun(body, 'bxmsg');
	});
}
function rsGo() {
	var to = document.getElementById('rsto').value;
	bsAsk(t('str_import_the_folder_into_this_station', {folder: rsFolder}), true).then(function (ok) { if (ok) ldRun({action: 'restore', folder: rsFolder, to: to}, 'rsmsg'); });
}
function ldStation() { try { return localStorage.getItem('ld_station') || ''; } catch (e) { return ''; } }
function ldCtl(what) {
	var x = new XMLHttpRequest();
	x.onload = function () { var t = this.status === 401 ? window.t('str_log_in_first') : this.responseText.trim(); if (t !== 'OK') bsNotice(t); setTimeout(ldPoll, 600); };
	x.onerror = function () { bsNotice(window.t('str_not_saved_the_station_did_not_help')); setTimeout(ldPoll, 600); };
	x.open('POST', 'scripts/location_data.php?ctl=' + what, true); x.send();
}
function ldJobClose(finished) {
	try { localStorage.setItem('ld_job_seen', finished); } catch (e) {}
	document.getElementById('ldjob').style.display = 'none';
}
// a job this page saw running: when it ends, the page is read again so the tables show its result (owner 2026-11-08:
// "nao saiu nada da tabela"); the job's report stays at the top after the reload
var ldWasLive = false;
// a job just started (ldStarting, its time) and the job state the page saw before it (ldBefore): until the state
// changes, the box shows Starting, for two minutes at most
var ldStarting = 0, ldSeen = '', ldBefore = '';
function ldPoll() {
	clearTimeout(ldTimer);
	ldGetJ('scripts/location_data.php?job=1', function (j, lost) {
		var box = document.getElementById('ldjob');
		var sig = j && j.status ? (j.started || '') + '|' + (j.finished || '') : '';
		if (ldStarting && (lost || !j || sig === ldBefore) && Date.now() - ldStarting < 120000) {
			box.style.display = '';
			document.getElementById('ldctl').style.display = 'none';
			document.getElementById('ldbar').style.width = '0';
			document.getElementById('ldjobtxt').textContent = t('str_starting');
			ldTimer = setTimeout(ldPoll, 1000);
			return;
		}
		// the new job showed: one that already ended (a quick one, or one refused before it began) still reloads the tables
		if (ldStarting && sig !== ldBefore) ldWasLive = true;
		ldStarting = 0;
		if (j && !lost) ldSeen = sig;
		// no answer while a job runs (the network dropped, the web server restarted): asked again, the progress stays
		// (2026-11-16 review: one lost answer stopped the progress for good, the page never read the result)
		// an unreadable answer too (a 502 page of the web server restarting)
		if ((lost || !j) && ldWasLive) { ldTimer = setTimeout(ldPoll, 3000); return; }
		if (!j || !j.status) { box.style.display = 'none'; return; }
		// a finished job's report shows until it is closed, and for an hour at most (owner 2026-10-24: an old report stayed)
		if (['done', 'cancelled', 'error'].indexOf(j.status) >= 0) {
			var seen = ''; try { seen = localStorage.getItem('ld_job_seen') || ''; } catch (e) {}
			var age = j.finished ? (Date.now() - new Date(String(j.finished).replace(' ', 'T')).getTime()) / 60000 : 0;
			if (seen === (j.finished || '') || age > 60) { box.style.display = 'none'; return; }
		}
		box.style.display = '';
		var names = {remove: t('str_deleting'), period: t('str_deleting'), backup: t('str_backing_up'), restore: t('str_importing'), migrate: t('str_importing'), reassign: t('str_moving'), legacy: t('str_exporting')};
		var live = j.status === 'running' || j.status === 'paused', reassign = j.action === 'reassign';
		document.getElementById('ldctl').style.display = live && !reassign ? '' : 'none';
		document.getElementById('ldpause').style.display = j.status === 'running' ? '' : 'none';
		document.getElementById('ldcont').style.display = j.status === 'paused' ? '' : 'none';
		if (live || j.status === 'cancelling') {
			document.getElementById('ldjobtxt').textContent = (j.status === 'cancelling' ? t('str_cancelling_undoing') + ' ' : j.status === 'paused' ? t('str_paused', {time: j.paused_at || ''}) + ' ' : '')
				+ (names[j.action] || j.action) + ' ' + (j.location || '') + ': ' + (j.total ? t('str_done_of_total', {done: window.fmtNum((j.done || 0)), total: window.fmtNum(j.total)}) : window.fmtNum((j.done || 0)));
			document.getElementById('ldbar').style.width = (j.total ? 100 * j.done / j.total : 0) + '%';
			ldWasLive = true;
			ldTimer = setTimeout(ldPoll, 2000);
		} else {
			if (ldWasLive) { ldWasLive = false; setTimeout(function () { location.reload(); }, 800); }
			document.getElementById('ldbar').style.width = j.status === 'done' ? '100%' : '0';
			document.getElementById('ldjobtxt').innerHTML = (j.status === 'done' || j.status === 'cancelled' ? (j.status === 'done' ? '&#10003; ' : '') + esc(j.result).replace(/\n/g, '<br>') : '<span style="color:#c62828">' + t('str_stopped', {action: esc(names[j.action] || j.action), error: esc(j.error)}) + '</span>')
				+ ' <span class="small">(' + esc(j.finished) + ')</span>'
				+ (j.status === 'done' && j.action === 'remove' && j.target && ldStation() ? '<br>' + t('str_now_restore_it_on_the_other_help') + ' <a target="_top" href="' + location.protocol + '//' + esc(ldStation()) + '/?view=Backup%2FImport">' + t('str_open_backup_restore_there') + '</a>' : '')
				+ ' <button type="button" class="ldbtn" onclick="location.reload()">' + t('str_refresh_the_table') + '</button>'
				+ ' <button type="button" class="ldbtn" onclick="ldJobClose(' + esc(JSON.stringify(j.finished || '')) + ')">' + t('str_close') + '</button>';
		}
	});
}
// Export starts in the folder of the sounds, Import in the home folder (owner 2026-10-24)

// the life cycle settings of Data (saved at once): the table, the external folder and the disk summary
	function diskSave(btn) {
		var body = {};
		document.querySelectorAll('#disktab input[type=number]').forEach(function (i) { body[i.name] = i.value; });
		var fd = document.querySelector('#disktab input[name=FULL_DISK]:checked'); if (fd) body.FULL_DISK = fd.value;
		if (fd && fd.value === 'external') {
			if (!diskExtTree || !diskExtTree.selected()) { document.getElementById('diskmsg').textContent = t('str_choose_the_destination_folder'); return; }
			body.FULL_DISK_PATH = diskExtTree.selected();
			var fb = document.querySelector('#disktab input[name=FULL_DISK_FALLBACK]:checked'); if (fb) body.FULL_DISK_FALLBACK = fb.value;
		}
		var m = document.getElementById('diskmsg'); m.textContent = t('str_saving');
		var x = new XMLHttpRequest();
		x.onload = function () {
			var r = this.responseText.trim();
			if (r === 'OK') location.reload();
			// saved, but the external folder cannot be used now: said, the page stays
			else if (r.indexOf('OK ') === 0) m.textContent = t('str_saved_dot') + ' ' + t('str_the_external_backup_is_not_help') + ' ' + r.slice(3);
			else m.textContent = this.status === 401 ? t('str_log_in_first') : (r || t('str_not_saved'));
		};
		x.onerror = function () { m.textContent = t('str_not_saved_the_station_did_not_help'); };
		x.open('POST', 'scripts/location_data.php?disk=1', true); x.setRequestHeader('Content-Type', 'application/json'); x.send(JSON.stringify(body));
	}
	// External backup: the destination folder tree and the fallback, shown only with that choice (US-128)
	var diskExtTree = null;
	function diskExt() {
		var on = (document.querySelector('#disktab input[name=FULL_DISK]:checked') || {}).value === 'external';
		document.querySelectorAll('#disktab tr.diskext').forEach(function (r) { r.style.display = on ? '' : 'none'; });
		if (on && !diskExtTree) { var el = document.getElementById('diskextdirs'); diskExtTree = folderPicker(el, el.dataset.path || '', function () {}); }
	}
	window.addEventListener('load', diskExt);
	function diskCount(btn) {
		var pre = document.getElementById('diskcount'); pre.style.display = ''; pre.textContent = t('str_loading_please_wait');
		var x = new XMLHttpRequest();
		x.onload = function () { pre.textContent = this.status === 401 ? t('str_log_in_first') : this.responseText; };
		x.onerror = function () { pre.textContent = t('str_not_loaded'); };
		x.open('GET', 'scripts/location_data.php?disk_count=1', true); x.send();
	}
