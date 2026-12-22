//##############################################################################
// homepage/static/create-model.js - STATION › CREATE MODEL (US-165)
//
// PURPOSE:
//   The script of Station › Create model (scripts/create_model_page.php): the classes table with the parameters of
//   each class, Create / Cancel and the progress, the sound-type triage (suggested groups as sonograms with play,
//   assign a type, remove from training), the models table (report, versions, download, restore, delete) and the
//   noise log. Every call goes to scripts/create_model_api.php.
//
// DEPENDENCIES:
//   - static/species-modal.js (askModal, bsNotice), static/std-table.js (stdTables), static/name-mode.js
//     (applyNameMode), static/species-sort.js (the classes table's Sort and Filter), static/folder-picker.js (folderField)
//
// USAGE:
//   <script src="static/create-model.js"> at the end of scripts/create_model_page.php
//##############################################################################

(function () {
	var API = 'scripts/create_model_api.php';
	var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
	var num = function (v, d) { return window.fmtNum ? window.fmtNum(v, d) : Number(v).toFixed(d || 0); };
	var pct = function (v) { return v == null ? '-' : num(v * 100, 0) + '%'; };
	// a clip or class still without a sound type: the engine's internal value (scripts/utils/custom_model.py UNTYPED),
	// shown in the station's language
	var UNTYPED = 'nao-classificado';
	var typ = function (s) { return s === UNTYPED ? window.t('str_untyped') : s; };
	// the names of a species for the name picklist (name-mode.js): from the classes table's data
	var names = {};
	function spLink(sci) {
		var n = names[sci] || {};
		return '<a class="tgt24" href="views.php?view=Species&amp;sci=' + encodeURIComponent(sci) + '" data-com="' + esc(n.com || sci) + '" data-sci="' + esc(sci)
			+ '" data-en="' + esc(n.en || n.com || sci) + '">' + esc(n.com || sci) + '</a>';
	}
	// a class id of the model report: "<Genus species>_<type>", "<Noise>_<type>" or "_other"
	function splitCls(cls) {
		var m = /^([A-Z][a-z]+ [a-z][a-z-]+)_(.+)$/.exec(cls);
		return m ? {sci: m[1], type: m[2]} : null;
	}
	var timer = null, groupsTimer = null, scanData = null;

	function get(q, done) {
		fetch(API + '?' + q, {credentials: 'same-origin'}).then(function (r) { return r.json(); }).then(done).catch(function () { done(null); });
	}
	function post(body, done) {
		fetch(API, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})
			.then(function (r) { return r.text(); })
			.then(function (t) { var j = null; try { j = JSON.parse(t); } catch (e) { j = {error: t}; } done(j || {}); })
			.catch(function () { done({error: window.t('str_could_not_reach_the_station')}); });
	}
	function el(id) { return document.getElementById(id); }

	// ---- the classes ----------------------------------------------------------------------------------------------
	var STATUS = {ok: 'str_ok', few: 'str_few_examples', too_few: 'str_too_few_left_out'};
	function load() {
		get('scan', function (d) {
			scanData = d;
			if (!d || d.error) { el('cmclasses').textContent = (d && d.error) || window.t('str_could_not_reach_the_station'); return; }
			var rows = d.classes || [];
			if (!rows.length) {
				el('cmclasses').textContent = window.t('str_no_training_sounds_yet_help', {root: d.root + '/BirdSongs'});
			} else {
				// the class is its species and its sound type (one species column with the shared name picklist, no Class column)
				var h = '<table class="stdtable" id="cmclasstable"><tr><th>' + (el('cmclasses').dataset.namesel || esc(window.t('str_species'))) + '</th><th>'
					+ esc(window.t('str_sound_type')) + '</th><th class="num">' + esc(window.t('str_station_clips')) + '</th><th class="num">' + esc(window.t('str_folder_files')) + '</th><th class="num">'
					+ esc(window.t('str_days')) + '</th><th class="num">' + esc(window.t('str_windows')) + '</th><th>' + esc(window.t('str_status')) + '</th><th data-nosort>'
					+ esc(window.t('str_min_confidence')) + '</th><th data-nosort>' + esc(window.t('str_drops_detections')) + '</th><th data-nosort>' + esc(window.t('str_alert')) + '</th></tr>';
				rows.forEach(function (r) { if (r.kind === 'bird') names[r.species] = {com: r.com || r.species, en: r.en || r.com || r.species}; });
				rows.forEach(function (r) {
					var p = r.params || {};
					var who = r.kind === 'noise' ? window.t('str_noise') : (r.com || r.species);
					var warn = r.new_species && !r.has_names ? ' <span class="cmwarn" title="' + esc(window.t('str_new_species_without_names_help')) + '">⚠</span>' : '';
					var name = r.kind === 'bird' ? spLink(r.species) : esc(who);
					// Sort (Count, Taxonomy, A-Z) and Filter of the species tables (species-sort.js): data-n, data-tax, data-q
					var q = (r.kind === 'bird' ? [r.species, r.com, r.en] : [who]).concat([typ(r.type)]).join(' ');
					h += '<tr data-cls="' + esc(r.cls) + '" data-kind="' + esc(r.kind) + '" data-n="' + ((r.station || 0) + (r.folder || 0)) + '" data-tax="' + (r.tax || 999999)
						+ '" data-q="' + esc(q) + '" title="' + esc(r.cls) + '"><td>' + name + warn + '</td><td>' + esc(typ(r.type)) + '</td><td class="num">' + num(r.station) + '</td><td class="num">'
						+ num(r.folder) + '</td><td class="num">' + num(r.days) + '</td><td class="num">' + (r.windows ? num(r.windows) : '-') + '</td><td class="' + (r.status === 'too_few' ? 'pbad' : '') + '" title="' + esc(r.status === 'too_few' ? window.t('str_too_few_examples_left_out_help') : r.status === 'few' ? window.t('str_under_20_clips_it_trains_with_help') : '') + '">'
						+ esc(window.t(STATUS[r.status] || 'str_ok')) + '</td><td><input class="cmmin" type="number" min="0.05" max="0.99" step="0.01" style="width:5em" value="'
						+ esc(p.min_conf) + '"></td><td>' + (r.kind === 'noise' ? '<input class="cmdrops" type="checkbox"' + (p.drops ? ' checked' : '') + '>' : '')
						+ '</td><td>' + (r.kind === 'noise' ? '<input class="cmalert" type="checkbox"' + (p.alert ? ' checked' : '') + '>' : '') + '</td></tr>';
				});
				el('cmclasses').innerHTML = '<div class="cmscroll">' + h + '</table></div>';
				if (window.stdTables) window.stdTables(el('cmclasses'));
				if (window.applyNameMode) window.applyNameMode();
				if (window.speciesSortRefresh) window.speciesSortRefresh();
			}
			el('cmbad').textContent = (d.unrecognised || []).length ? window.t('str_folders_not_recognised_help', {list: d.unrecognised.map(function (b) { return b.folder; }).join(', ')}) : '';
			// the species of the triage: every species with training clips
			// (options with data-com / data-en: the name picklist names them as it names the table, name-mode.js)
			var sel = el('cmspecies'), keep = sel.value;
			sel.innerHTML = Object.keys(names).sort(function (a, b) { return names[a].com.localeCompare(names[b].com); })
				.map(function (s) { return '<option value="' + esc(s) + '" data-com="' + esc(names[s].com) + '" data-en="' + esc(names[s].en) + '">' + esc(names[s].com) + '</option>'; }).join('');
			if (keep && names[keep]) sel.value = keep;
			if (window.applyNameMode) window.applyNameMode();
			showState(d.state || {}, d.running);
		});
		models();
		noise();
	}

	window.cmSaveSettings = function () {
		post({do: 'settings', root: el('cmroot').value, conf: el('cmconf').value}, function (j) {
			if (j.error) bsNotice(j.error); else load();
		});
	};

	window.cmSaveParams = function () {
		var classes = {};
		document.querySelectorAll('#cmclasstable tr[data-cls]').forEach(function (tr) {
			var p = {min_conf: tr.querySelector('.cmmin').value};
			if (tr.dataset.kind === 'noise') { p.drops = tr.querySelector('.cmdrops').checked; p.alert = tr.querySelector('.cmalert').checked; }
			classes[tr.dataset.cls] = p;
		});
		post({do: 'params', classes: classes}, function (j) {
			el('cmparamsmsg').textContent = j.error ? j.error : window.t('str_saved_the_analysis_uses_it_from_help');
		});
	};

	// ---- create and its progress -----------------------------------------------------------------------------------
	function showState(s, running) {
		var msg = '';
		if (running || ['scan', 'embeddings', 'training', 'writing'].indexOf(s.phase) >= 0 && running !== false) {
			if (s.phase === 'embeddings') msg = window.t('str_reading_the_sounds_done_of_total', {done: num(s.done || 0), total: num(s.total || 0)});
			else if (s.phase === 'training') msg = window.t('str_training');
			else if (s.phase === 'writing') msg = window.t('str_writing_the_model');
			else msg = window.t('str_reading_the_classes');
			msg = (s.name || '') + ': ' + msg;
		} else if (s.phase === 'done') msg = window.t('str_name_created_held_out_accuracy', {name: s.name || '', acc: pct(s.accuracy)});
		else if (s.phase === 'error') msg = window.t('str_name_failed_error', {name: s.name || '', error: s.error || ''});
		else if (s.phase === 'cancelled') msg = window.t('str_name_cancelled', {name: s.name || ''});
		var busy = !!running;
		el('cmprogress').textContent = msg;
		el('cmcancel').hidden = !busy;
		el('cmcreate').disabled = busy;
		clearTimeout(timer);
		if (busy) timer = setTimeout(function () { get('status', function (st) { if (st) { showState(st, st.running); if (!st.running) load(); } }); }, 3000);
	}

	window.cmCreate = function () {
		var n = el('cmname').value.trim().replace(/^Custom_/, '');
		if (!/^[A-Za-z0-9_-]{1,40}$/.test(n)) { bsNotice(window.t('str_the_name_takes_letters_digits_help')); return; }
		var go = function () { post({do: 'train', name: n}, function (j) { if (j.error) bsNotice(j.error); else { showState({phase: 'scan', name: 'Custom_' + n}, true); } }); };
		var exists = (window.cmModelNames || []).indexOf('Custom_' + n) >= 0;
		if (exists) askModal(window.t('str_create_name_again', {name: 'Custom_' + n}), window.t('str_the_current_one_is_kept_as_help'), window.t('str_yes'), true).then(function (ok) { if (ok) go(); });
		else go();
	};
	window.cmCancel = function () { post({do: 'cancel'}, function () {}); };

	// ---- triage ----------------------------------------------------------------------------------------------------
	window.cmGroups = function () {
		var sp = el('cmspecies').value;
		if (!sp) return;
		el('cmtriage').textContent = window.t('str_reading_the_clips_of_the_species_help');
		el('cmtriageact').hidden = true;
		post({do: 'group', species: sp, k: el('cmk').value}, function (j) {
			if (j.error) { el('cmtriage').textContent = j.error; return; }
			pollGroups();
		});
	};
	function pollGroups() {
		clearTimeout(groupsTimer);
		get('groups', function (j) {
			if (!j || j.running || !j.result) { groupsTimer = setTimeout(pollGroups, 2000); return; }
			showGroups(j.result);
		});
	}
	function card(f) {
		var id = encodeURIComponent(f.id);
		return '<label class="cmclip"><input type="checkbox" class="cmpick" value="' + esc(f.id) + '"><img loading="lazy" src="' + API + '?png=' + id + '" alt="">'
			+ '<span class="cmmeta">' + esc(typ(f.type)) + (f.suggest ? ' <b title="' + esc(window.t('str_type_suggested_by_the_model_help')) + '">→ ' + esc(f.suggest) + '? ' + pct(f.suggest_score) + '</b>' : '') + ' · ' + esc(f.day) + (f.source === 'station' ? ' · ' + esc(window.t('str_station')) : '') + '</span>'
			+ '<audio controls preload="none" src="' + API + '?clip=' + id + '"></audio></label>';
	}
	function showGroups(r) {
		if (r.error) { el('cmtriage').textContent = r.error; return; }
		var byId = {};
		(r.files || []).forEach(function (f) { byId[f.id] = f; });
		var types = {};
		(r.files || []).forEach(function (f) { types[f.type] = 1; });
		el('cmtypes').innerHTML = Object.keys(types).filter(function (t) { return t !== UNTYPED; }).map(function (t) { return '<option value="' + esc(t) + '">'; }).join('');
		var h = '<p class="cmnote">' + esc(window.t('str_clips_by_current_type')) + ': ' + Object.keys(types).sort().map(function (t) {
			return esc(typ(t)) + ' ' + num((r.files || []).filter(function (f) { return f.type === t; }).length);
		}).join(' · ') + '</p>';
		if (!(r.groups || []).length) h += '<p class="cmnote">' + esc(window.t('str_too_few_clips_to_group')) + '</p>';
		(r.groups || []).forEach(function (g, i) {
			// the type the model suggests most for the group's untyped clips: a click puts it in the type box
			var votes = {};
			g.clips.forEach(function (id) { var s = byId[id] && byId[id].suggest; if (s) votes[s] = (votes[s] || 0) + 1; });
			var top = Object.keys(votes).sort(function (a, b) { return votes[b] - votes[a]; })[0];
			h += '<div class="cmgroup"><div class="cmgrouphead"><label><input type="checkbox" class="cmgrp"> ' + esc(window.t('str_group_n_count_clips', {n: i + 1, count: num(g.clips.length)}))
				+ '</label>' + (top ? ' <button type="button" class="testbtn cmsugg" data-type="' + esc(top) + '" title="' + esc(window.t('str_type_suggested_by_the_model_help')) + '">'
				+ esc(window.t('str_suggested_type', {type: top, n: num(votes[top])})) + '</button>' : '') + '</div><div class="cmclips">' + g.clips.map(function (id) { return byId[id] ? card(byId[id]) : ''; }).join('') + '</div></div>';
		});
		var grouped = {};
		(r.groups || []).forEach(function (g) { g.clips.forEach(function (id) { grouped[id] = 1; }); });
		var rest = (r.files || []).filter(function (f) { return !grouped[f.id]; });
		if (rest.length) h += '<div class="cmgroup"><div class="cmgrouphead"><label><input type="checkbox" class="cmgrp"> ' + esc(window.t('str_not_grouped_count', {count: num(rest.length)})) + '</label></div><div class="cmclips">' + rest.map(card).join('') + '</div></div>';
		el('cmtriage').innerHTML = h;
		el('cmtriage').querySelectorAll('.cmsugg').forEach(function (b) {
			b.addEventListener('click', function () {
				var g = b.closest('.cmgroup');
				g.querySelectorAll('.cmpick').forEach(function (p) { p.checked = true; });
				g.querySelector('.cmgrp').checked = true;
				el('cmtype').value = b.dataset.type;
			});
		});
		el('cmtriage').querySelectorAll('.cmgrp').forEach(function (c) {
			c.addEventListener('change', function () { c.closest('.cmgroup').querySelectorAll('.cmpick').forEach(function (p) { p.checked = c.checked; }); });
		});
		el('cmtriageact').hidden = false;
	}
	function picked() { return Array.prototype.map.call(document.querySelectorAll('#cmtriage .cmpick:checked'), function (c) { return c.value; }); }
	window.cmAssign = function () {
		var clips = picked(), type = el('cmtype').value.trim();
		if (!clips.length || !type) { bsNotice(window.t('str_select_clips_and_write_the_type')); return; }
		post({do: 'assign', species: el('cmspecies').value, type: type, clips: clips}, function (j) {
			if (j.error) { bsNotice(j.error); return; }
			el('cmtriagemsg').textContent = window.t('str_n_clips_assigned_to_cls', {n: num(j.assigned), cls: j['class']});
			load();
			window.cmGroups();
		});
	};
	window.cmRemove = function () {
		var clips = picked();
		if (!clips.length) { bsNotice(window.t('str_select_clips_and_write_the_type')); return; }
		askModal(window.t('str_remove_n_clips_from_training', {n: num(clips.length)}), window.t('str_a_station_clip_stays_in_the_help'), window.t('str_yes'), true).then(function (ok) {
			if (!ok) return;
			post({do: 'remove', clips: clips}, function (j) {
				if (j.error) { bsNotice(j.error); return; }
				el('cmtriagemsg').textContent = window.t('str_n_clips_removed_from_training', {n: num(j.removed)});
				load();
				window.cmGroups();
			});
		});
	};

	// ---- models ----------------------------------------------------------------------------------------------------
	function report(m) {
		return '<details><summary>' + esc(window.t('str_report')) + '</summary><div id="cmrep-' + esc(m.name) + '" class="cmnote" data-name="' + esc(m.name) + '"></div></details>';
	}
	function models() {
		get('models', function (list) {
			list = list || [];
			window.cmModelNames = list.map(function (m) { return m.name; });
			if (!list.length) { el('cmmodels').textContent = window.t('str_no_model_created_yet'); return; }
			var h = '<table class="stdtable" id="cmmodeltable"><tr><th>' + esc(window.t('str_name')) + '</th><th>' + esc(window.t('str_date')) + '</th><th class="num">' + esc(window.t('str_classes'))
				+ '</th><th class="num">' + esc(window.t('str_held_out_accuracy')) + '</th><th data-nosort>' + esc(window.t('str_versions')) + '</th><th data-nosort></th></tr>';
			list.forEach(function (m) {
				var vers = (m.versions || []).map(function (v) {
					return '<div>' + esc(window.t('str_version_n', {n: v.version})) + ': ' + esc(v.date) + ', ' + pct(v.accuracy)
						+ ' <button type="button" class="stdbtn cmrestore" data-name="' + esc(m.name) + '" data-v="' + v.version + '">' + esc(window.t('str_restore')) + '</button></div>';
				}).join('') || '-';
				h += '<tr><td>' + esc(m.name) + (m.in_use ? ' <b>(' + esc(window.t('str_in_use_lc')) + ')</b>' : '') + report(m) + '</td><td>' + esc(m.date) + '</td><td class="num">' + num(m.classes)
					+ '</td><td class="num" data-sort="' + (m.accuracy == null ? '' : m.accuracy) + '">' + pct(m.accuracy) + '</td><td>' + vers + '</td><td class="nw"><a class="stdbtn" href="' + API + '?download=' + encodeURIComponent(m.name) + '">'
					+ esc(window.t('str_download')) + '</a> ' + (m.in_use ? '' : '<button type="button" class="stdbtn cmdelete" data-name="' + esc(m.name) + '">' + esc(window.t('str_delete')) + '</button>') + '</td></tr>';
			});
			el('cmmodels').innerHTML = '<div class="cmscroll">' + h + '</table></div>';
			if (window.stdTables) window.stdTables(el('cmmodels'));
			el('cmmodels').querySelectorAll('.cmdelete').forEach(function (b) {
				b.onclick = function () {
					askModal(window.t('str_delete_name_and_its_versions', {name: b.dataset.name}), '', window.t('str_delete'), true).then(function (ok) {
						if (ok) post({do: 'delete', name: b.dataset.name}, function (j) { if (j.error) bsNotice(j.error); models(); });
					});
				};
			});
			el('cmmodels').querySelectorAll('.cmrestore').forEach(function (b) {
				b.onclick = function () {
					askModal(window.t('str_make_version_n_of_name_the_help', {n: b.dataset.v, name: b.dataset.name}), '', window.t('str_restore'), true).then(function (ok) {
						if (ok) post({do: 'restore', name: b.dataset.name, version: b.dataset.v}, function (j) { if (j.error) bsNotice(j.error); models(); });
					});
				};
			});
			el('cmmodels').querySelectorAll('details').forEach(function (d) {
				d.addEventListener('toggle', function () {
					var box = d.querySelector('[data-name]');
					if (!d.open || box.dataset.done) return;
					box.dataset.done = 1;
					var m = list.filter(function (x) { return x.name === box.dataset.name; })[0] || {};
					var r = m.report || {};
					// one species column (the name picklist names it, links to the species page) and its sound type
					var cell = function (cls) {
						var s = splitCls(cls);
						if (s) return '<td>' + spLink(s.sci) + '</td><td>' + esc(typ(s.type)) + '</td>';
						var nz = /^[^_]+_(.+)$/.exec(cls);
						return cls === '_other' ? '<td>' + esc(window.t('str_other_sounds_of_the_station')) + '</td><td>-</td>' : '<td>' + esc(window.t('str_noise')) + '</td><td>' + esc(nz ? nz[1] : cls) + '</td>';
					};
					var label = function (cls) { var s = splitCls(cls); return s ? ((names[s.sci] || {}).com || s.sci) + ' · ' + typ(s.type) : (cls === '_other' ? window.t('str_other_sounds_of_the_station') : cls); };
					var h2 = '<table class="stdtable" id="cmreport-' + esc(m.name) + '"><tr><th>' + (el('cmclasses').dataset.namesel || esc(window.t('str_species'))) + '</th><th>' + esc(window.t('str_sound_type')) + '</th><th class="num">'
						+ esc(window.t('str_test_clips')) + '</th><th class="num">' + esc(window.t('str_held_out_accuracy')) + '</th></tr>';
					(r.per_class || []).forEach(function (c) { h2 += '<tr title="' + esc(c.cls) + '">' + cell(c.cls) + '<td class="num">' + num(c.test_files) + '</td><td class="num" data-sort="' + (c.accuracy == null ? '' : c.accuracy) + '">' + pct(c.accuracy) + '</td></tr>'; });
					h2 += '</table>';
					if ((r.confusions || []).length) h2 += '<p>' + esc(window.t('str_worst_confusions')) + ': ' + r.confusions.map(function (c) {
						var pr = String(c.pair).split(' -> ');
						return esc(pr.length === 2 ? label(pr[0]) + ' → ' + label(pr[1]) : c.pair) + ' (' + num(c.n) + ')';
					}).join('; ') + '</p>';
					box.innerHTML = h2;
					if (window.stdTables) window.stdTables(box);
					if (window.applyNameMode) window.applyNameMode();
				});
			});
		});
	}

	// ---- noise log -------------------------------------------------------------------------------------------------
	function noise() {
		get('noise', function (j) {
			var cls = (j && j.classes) || {};
			if (!Object.keys(cls).length) { el('cmnoise').textContent = window.t('str_no_noise_window_dropped_yet'); return; }
			var h = '<table class="stdtable" id="cmnoisetable"><tr><th>' + esc(window.t('str_class')) + '</th><th class="num">' + esc(window.t('str_today')) + '</th><th class="num">' + esc(window.t('str_last_7_days')) + '</th><th class="num">' + esc(window.t('str_total')) + '</th></tr>';
			Object.keys(cls).sort().forEach(function (c) { h += '<tr><td>' + esc(c) + '</td><td class="num">' + num(cls[c].today) + '</td><td class="num">' + num(cls[c].week) + '</td><td class="num">' + num(cls[c].total) + '</td></tr>'; });
			h += '</table><br><table class="stdtable" id="cmnoiselog"><tr><th>' + esc(window.t('str_time')) + '</th><th>' + esc(window.t('str_class')) + '</th><th class="num">' + esc(window.t('str_score')) + '</th><th data-nosort></th></tr>';
			(j.last || []).forEach(function (l) {
				h += '<tr><td>' + esc(l.time) + '</td><td>' + esc(l['class']) + '</td><td class="num">' + num(l.score, 2) + '</td><td>'
					+ (l.clip ? '<audio controls preload="none" src="' + API + '?noiseclip=' + encodeURIComponent(l.clip) + '"></audio>' : '') + '</td></tr>';
			});
			el('cmnoise').innerHTML = '<div class="cmscroll">' + h + '</table></div>';
			if (window.stdTables) window.stdTables(el('cmnoise'));
		});
	}

	if (window.folderField) window.folderField('cmroot');
	load();
})();
