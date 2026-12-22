//##############################################################################
// homepage/static/ui-standard.js - CONSISTENT BUTTONS
//
// PURPOSE:
//   Consistent buttons (owner 2026-10-21): in a table, the buttons of one column (the first button of each
//   cell, the second, ...) take the width of the widest, so a column of "Make current" / "Restore" / "Purge"
//   lines up. Runs on every page (printed by common.php ui_js) and again when a table is filled later.
//   Questions (2026-11-01): every confirmation, notice and text question goes through askModal
//   (static/species-modal.js, loaded on every page: bsNotice, bsPrompt), never the browser's dialogs.
//   bsAsk(text, danger, okLabel) -> Promise<bool>; danger = No is the default answer. bsAskSubmit(btn, text,
//   danger): for onclick="return bsAskSubmit(this, ...)" on a submit button: asks, then clicks the button
//   again with the answer given. A phone for the pages' own layout choices (US-23: a page up to 500 px): the
//   one breakpoint the scripts use
//
// DEPENDENCIES:
//   - scripts/settings_set.php
//   - homepage/static/species-modal.js
//
// USAGE:
//   <script src="static/ui-standard.js">, loaded by scripts/lib/ui.php, scripts/network.php,
//   scripts/species_tools.php, scripts/spectrogram.php; named in homepage/static/detection-actions.js,
//   homepage/static/overview.js, homepage/static/review-player.js, tests/cross_page_test.py
//##############################################################################

window.bsPhone = function () { return window.innerWidth <= 500; };
// a batch of page changes that only moved elements already in the page (a sort, a pager): every node added is one the
// same batch took away. The observers below skip it: nothing new to name, mark or size (2026-12-12, owner: the Species
// sort on a phone, each moved row started every observer again, 200 ms more after each click)
window.bsOnlyMoves = function (muts) {
	var gone = new Set(), added = 0;
	for (var i = 0; i < muts.length; i++) {
		if (muts[i].type !== 'childList') return false;
		muts[i].removedNodes.forEach(function (n) { gone.add(n); });
	}
	for (var j = 0; j < muts.length; j++) {
		var a = muts[j].addedNodes;
		for (var k = 0; k < a.length; k++) { if (!gone.has(a[k])) return false; added++; }
	}
	return added > 0;
};
window.bsAsk = function (text, danger, okLabel) {
	return askModal(text, '', okLabel || t('str_yes'), !!danger);
};
window.bsAskSubmit = function (btn, text, danger, okLabel) {
	if (btn.dataset.asked === '1') { delete btn.dataset.asked; return true; }
	window.bsAsk(text, danger, okLabel).then(function (ok) { if (ok) { btn.dataset.asked = '1'; btn.click(); } });
	return false;
};
// the live spectrogram picture (spectrogram.png, redrawn every few seconds) asked again with a conditional request:
// 304 and nothing downloaded while it did not change (Caddy answers by its ETag), the new picture otherwise; a failed
// answer keeps the picture shown. Sonogram (picture mode) and Latest › Now Recording (Gitea #82: with ?nocache= every
// request downloaded the whole 270 KB)
window.bsLivePng = function (img, url) {
	if (!img || !window.fetch || !window.URL || !URL.createObjectURL) { if (img) img.src = (url || 'spectrogram.png') + '?nocache=' + Date.now(); return; }
	// one at a time per picture, 30 s at most (2026-11-16 review 3: on a slow link a 270 KB picture took longer than the
	// refresh, the requests piled up and a picture replaced before it loaded left its copy in memory for good)
	if (img._bsLive) return;
	img._bsLive = true;
	var ac = window.AbortController ? new AbortController() : null, tm = setTimeout(function () { if (ac) ac.abort(); }, 30000);
	fetch(url || 'spectrogram.png', {cache: 'no-cache', credentials: 'same-origin', signal: ac ? ac.signal : undefined}).then(function (r) {
		if (!r.ok) throw new Error(r.status); return r.blob();
	}).then(function (b) {
		var u = URL.createObjectURL(b), old = img.dataset.bsUrl || '';
		img.onload = img.onerror = function () { if (old) URL.revokeObjectURL(old); old = ''; };
		img.dataset.bsUrl = u; img.src = u;
	}).catch(function () {}).then(function () { clearTimeout(tm); img._bsLive = false; });
};
// the Sort icon (common.php sort_toggle): opens / folds the sort buttons of its bar
window.bsSortToggle = function (el) {
	var bar = el.closest('.sortbar');
	if (bar) bar.classList.toggle('sopen');
};
// the Filter icon (owner 2026-10-22): a filter line opens closed (open only with data-fdefault="1", Validation); the last state is kept per page in this
// browser (the icon's own onclick toggles the line, this remembers it and, since US-132, parks / restores its filters)
(function () {
	function key(i) {
		var v = (location.search.match(/[?&]view=([^&]*)/) || [])[1] || location.pathname;
		return 'filteropen:' + decodeURIComponent(v) + ':' + i;
	}
	// open or folded: the state kept in this browser, else the bar's default
	function openState(bar, i) {
		var st = null;
		try { st = localStorage.getItem(key(i)); } catch (e) {}
		// closed by default; a bar with data-fdefault="1" opens open (only Validation, owner 2026-10-22)
		// the station's default: data-fphone / data-fdesktop by the screen (owner 2026-10-25, Reports), else data-fdefault
		var def = bar.dataset.fdesktop !== undefined ? (!window.bsPhone() ? bar.dataset.fdesktop : bar.dataset.fphone) === '1' : bar.dataset.fdefault === '1';
		return st === null ? def : st !== '0';
	}
	// a tap on a species-table sort button while the page is still read (run 25, US29-04: on a slow phone the buttons show
	// up to 0.8 s before static/species-sort.js wires them, and the tap did nothing): kept, and species-sort.js plays it
	// once it is ready (window.bsSortReady)
	document.addEventListener('click', function (e) {
		var b = !window.bsSortReady && e.target.closest && e.target.closest('.hmsort[data-table] button[data-sort]');
		if (b) { window.bsSortEarly = b; e.preventDefault(); e.stopPropagation(); }
	}, true);
	// called right after each icon while the page is read (lib/ui.php filter_toggle): the line takes its state before the
	// page is first drawn; DOMContentLoaded below sets the same state and wires the icon
	window.bsFilterEarly = function (ic) {
		try {
			var bar = ic && ic.closest('.curlegend, .sortbar, .bar, .top');
			if (!bar || !window.bsPhone) return;
			var i = Array.prototype.indexOf.call(document.querySelectorAll('.dashfilter'), ic);
			if (i >= 0) bar.classList.toggle('fopen', openState(bar, i));
		} catch (e) {}
	};
	function init() {
		document.querySelectorAll('.dashfilter').forEach(function (ic, i) {
			var bar = ic.closest('.curlegend, .sortbar, .bar, .top');
			if (!bar || ic.dataset.fmem) return;
			ic.dataset.fmem = '1';
			bar.classList.toggle('fopen', openState(bar, i));
			ic.addEventListener('click', function () {
				setTimeout(function () {
					try { localStorage.setItem(key(i), bar.classList.contains('fopen') ? '1' : '0'); } catch (e) {}
					// US-132: folding parks the line's filters and switches them off, unfolding brings them back
					if (bar.classList.contains('fopen')) unpark(bar, ic, i); else park(bar, ic, i);
				}, 0);
			});
			// the line's own filters change: the icon says whether something filters the list
			bar.addEventListener('input', function () { mark(bar, ic); });
			bar.addEventListener('change', function () { mark(bar, ic); });
			// a line that opens closed: the saved filters wait for the icon (after the page has put its own back)
			// a filter the address carries (a part with fromUrl, e.g. Model Comparison's period) is a choice just made: the line
			// opens to show it instead of parking it (US-132 fix 2026-11-01: a period picked with the line folded fell back)
			setTimeout(function () {
				if (!bar.classList.contains('fopen')) {
					if (parts(bar).some(function (p) { return p.fromUrl && p.active && p.active(); })) {
						bar.classList.add('fopen');
						try { localStorage.setItem(key(i), '1'); } catch (e) {}
					} else park(bar, ic, i, true);
				}
				mark(bar, ic);
			}, 60);
		});
	}
	// US-132 (owner 2026-11-01): one rule for every Filter icon, as Latest since 2026-10-20. The filters of a line are its
	// text searches (input.spfilter, #q, [data-park]) plus what a page registers in window.bsFilterParts (state / clear /
	// restore / active, e.g. Validation's group chips, Model Comparison's date range in the address). Folding keeps their
	// values (per page, in this browser) and switches them off, so the list shows everything; unfolding puts the same
	// ones back. Each change is announced with the control's own input / change event, so the page refilters as if typed.
	function pkey(i) { return key(i).replace('filteropen:', 'filterpark:'); }
	function inputs(bar) { return Array.prototype.slice.call(bar.querySelectorAll('input.spfilter, input#q, [data-park]')); }
	function parts(bar) { return (window.bsFilterParts || []).filter(function (p) { return !p.bar || bar.matches(p.bar); }); }
	function fire(el) { el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); }
	function neutral(el) { return el.dataset.parkNeutral !== undefined ? el.dataset.parkNeutral : (el.type === 'checkbox' ? 'false' : ''); }
	function valueOf(el) { return el.type === 'checkbox' ? String(el.checked) : el.value; }
	function setValue(el, v) { if (el.type === 'checkbox') el.checked = v === 'true'; else el.value = v; fire(el); }
	function active(bar) {
		return inputs(bar).some(function (el) { return valueOf(el) !== neutral(el); }) || parts(bar).some(function (p) { return p.active && p.active(); });
	}
	function mark(bar, ic) { ic.classList.toggle('nfon', active(bar)); }
	function park(bar, ic, i, atLoad) {
		var saved = {inputs: inputs(bar).map(valueOf), parts: parts(bar).map(function (p) { return p.state ? p.state() : null; })};
		if (!active(bar)) { if (!atLoad) try { localStorage.removeItem(pkey(i)); } catch (e) {} mark(bar, ic); return; }
		try { localStorage.setItem(pkey(i), JSON.stringify(saved)); } catch (e) {}
		inputs(bar).forEach(function (el) { if (valueOf(el) !== neutral(el)) setValue(el, neutral(el)); });
		parts(bar).forEach(function (p) { if (p.clear && (!p.active || p.active())) p.clear(); });
		mark(bar, ic);
	}
	function unpark(bar, ic, i) {
		var saved = null;
		try { saved = JSON.parse(localStorage.getItem(pkey(i)) || 'null'); localStorage.removeItem(pkey(i)); } catch (e) {}
		if (saved) {
			inputs(bar).forEach(function (el, k) { if (saved.inputs && saved.inputs[k] !== undefined && saved.inputs[k] !== valueOf(el)) setValue(el, saved.inputs[k]); });
			parts(bar).forEach(function (p, k) { if (p.restore && saved.parts && saved.parts[k] !== null && saved.parts[k] !== undefined) p.restore(saved.parts[k]); });
		}
		mark(bar, ic);
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
(function () {
	var busy = false;
	function equalize() {
		busy = false;
		var all = [];
		// the buttons asked for directly, not every cell of every table (2026-12-11 run 23: a heat table of 16,000 cells
		// took 0.3 s to walk on a phone); grouped as before: the column, then the button's place among the cell's shown ones
		document.querySelectorAll('table').forEach(function (tb) {
			var bs = tb.querySelectorAll('td > button, th > button');
			if (bs.length < 2) return;
			var groups = {}, seen = new Map();
			Array.prototype.forEach.call(bs, function (el) {
				if (el.offsetParent === null) return;
				var td = el.parentNode, k = seen.get(td) || 0, key = td.cellIndex + ':' + k;
				seen.set(td, k + 1);
				(groups[key] = groups[key] || []).push(el);
			});
			Object.keys(groups).forEach(function (key) { if (groups[key].length > 1) all.push(groups[key]); });
		});
		// every width cleared, then all read in one layout, then all written (2026-12-11 run 23: clearing and reading
		// group by group laid the page out once per group, seconds on a phone)
		all.forEach(function (list) { list.forEach(function (b) { b.style.minWidth = ''; }); });
		var widths = all.map(function (list) { return Math.max.apply(null, list.map(function (b) { return b.getBoundingClientRect().width; })); });
		all.forEach(function (list, i) { var w = Math.ceil(widths[i]) + 'px'; list.forEach(function (b) { b.style.minWidth = w; }); });
	}
	function later() { if (!busy) { busy = true; setTimeout(equalize, 150); } }
	function start() {
		equalize();
		new MutationObserver(function (muts) {
			if (window.bsOnlyMoves(muts)) return; // rows a sort moved: no button changed
			for (var i = 0; i < muts.length; i++) {
				var m = muts[i];
				if (m.target.nodeName === 'BUTTON' && m.attributeName === 'style') continue; // our own widths
				later();
				return;
			}
		}).observe(document.body, {childList: true, subtree: true});
		window.addEventListener('resize', later);
	}
	if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
// Keyboard and names on every page (2026-10-23 test run, WCAG 2.2 AA), one place for all the pages and the old upstream
// forms: a click handler on something that is not a control (an icon picture, a chip, a span) makes it a button for
// the keyboard too (Tab stop, Enter and Space), unless it holds buttons or links of its own (a table row: those are its
// keyboard way, the click on the rest of the row is a shortcut); a picture without alt text takes its title; a
// <label for="x"> whose field only has name="x" gets its field; a field in a table cell without any label is named by
// its row and its column header. Runs when the page is ready and again when the page adds content.
(function () {
	var NATIVE = /^(A|BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY|OPTION|LABEL|AUDIO|VIDEO|IFRAME|BODY|HTML|FORM)$/;
	var FIELDS = 'input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]), select, textarea';
	var seq = 0;
	function txt(el) {
		if (!el) return '';
		var c = el.cloneNode(true);
		c.querySelectorAll('select, script, style, button, input').forEach(function (x) { x.remove(); });
		return c.textContent.replace(/\s+/g, ' ').trim().replace(/:$/, '');
	}
	// labelFor: the ids named by a label[for] of the page, read once per scan (2026-12-11 run 23: field.labels walks the
	// whole page for each field, two seconds on the Species list on a phone); a label around the field counts too
	function hasName(f, labelFor) {
		return f.getAttribute('aria-label') || f.getAttribute('aria-labelledby') || f.title || (f.tagName !== 'SELECT' && f.placeholder)
			|| (f.id && labelFor[f.id]) || f.closest('label');
	}
	// the header cell above a table cell (colspans counted)
	function headerOf(td) {
		var tr = td.parentNode, table = tr.closest('table');
		if (!table) return '';
		var head = (table.tHead && table.tHead.rows[0]) || table.rows[0];
		if (!head || head === tr) return '';
		var pos = 0, p = 0;
		for (var i = 0; i < td.cellIndex; i++) pos += tr.cells[i].colSpan || 1;
		for (var j = 0; j < head.cells.length; j++) {
			var h = head.cells[j];
			if (pos < p + (h.colSpan || 1)) return h.tagName === 'TH' ? (txt(h) || h.title || '') : '';
			p += h.colSpan || 1;
		}
		return '';
	}
	function scan() {
		document.querySelectorAll('[onclick], [data-kbd]').forEach(function (el) {
			if (NATIVE.test(el.tagName) || el.hasAttribute('tabindex') || el.dataset.kbdOk) return;
			if (el.firstElementChild && el.querySelector('a[href], button, ' + FIELDS)) return; // an icon holds nothing to look in
			el.dataset.kbdOk = '1';
			el.setAttribute('tabindex', '0');
			if (!el.hasAttribute('role')) el.setAttribute('role', 'button');
			if (el.tagName !== 'IMG' && !el.getAttribute('aria-label') && !el.textContent.trim() && el.title) el.setAttribute('aria-label', el.title);
		});
		document.querySelectorAll('img:not([alt])').forEach(function (img) {
			img.setAttribute('alt', img.title || img.getAttribute('aria-label') || '');
		});
		document.querySelectorAll('label[for]').forEach(function (l) {
			var id = l.htmlFor;
			if (!id || document.getElementById(id) || !window.CSS || !CSS.escape) return;
			var f = (l.closest('form') || l.parentNode).querySelector('[name="' + CSS.escape(id) + '"]');
			if (f && !f.id && f.matches(FIELDS)) f.id = id;
		});
		var labelFor = {};
		document.querySelectorAll('label[for]').forEach(function (l) { labelFor[l.htmlFor] = true; });
		document.querySelectorAll(FIELDS).forEach(function (f) {
			if (hasName(f, labelFor)) return;
			// a label written just before the field without for="" (old forms)
			var prev = f.previousElementSibling;
			if (prev && prev.tagName === 'LABEL' && !prev.htmlFor && !prev.querySelector(FIELDS)) {
				if (!f.id) f.id = 'bsf' + (++seq);
				prev.htmlFor = f.id;
				labelFor[f.id] = true;
				return;
			}
			// the hidden file field of an upload widget (plupload) answers its own button
			if (f.type === 'file') { f.setAttribute('aria-label', window.t ? window.t('str_choose_a_file') : 'Choose a file'); return; }
			var td = f.closest('td');
			if (!td) return;
			var tr = td.parentNode, first = tr.cells[0];
			var row = first && first !== td && !first.querySelector(FIELDS) ? txt(first).slice(0, 60) : '';
			var name = [row, headerOf(td)].filter(Boolean).join(' · ');
			if (name) f.setAttribute('aria-label', name);
		});
	}
	// Enter and Space press a wired element, as on a button (capture: before the page's own key shortcuts, which see
	// the key as handled)
	document.addEventListener('keydown', function (e) {
		var el = e.target;
		if (!el || !el.dataset || el.dataset.kbdOk !== '1' || (e.key !== 'Enter' && e.key !== ' ') || e.repeat) return;
		e.preventDefault();
		el.click();
	}, true);
	var timer = null;
	function later() { if (!timer) timer = setTimeout(function () { timer = null; scan(); }, 200); }
	function start() {
		scan();
		new MutationObserver(function (muts) {
			if (window.bsOnlyMoves(muts)) return; // rows a sort moved were named when they came
			for (var i = 0; i < muts.length; i++) if (muts[i].addedNodes.length) { later(); return; }
		}).observe(document.body, {childList: true, subtree: true});
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
// rows that come after the page (a long list's rows after its first page, sent as text: <script type="text/html"
// data-bs-rows="<table id>">, rows already hidden as the pager leaves them; scripts/species_tools.php): added to the table
// in small steps after the first paint, so opening never holds the phone (2026-12-12, owner: the Species list, 0.8-1 s);
// all of them at once before anything touches the list: the first real click, key or change on the page, and
// window.bsRowsFlush(table) for a script that needs every row (a restored sort). When the last step is in, the list's
// filter runs again over every row (its count and a kept filter)
(function () {
	var pending = [];
	function addOne(s) {
		var tb = document.getElementById(s.dataset.bsRows), body = tb && (tb.tBodies[0] || tb);
		if (body) body.insertAdjacentHTML('beforeend', s.textContent);
		s.remove();
	}
	function done(ids) {
		ids.forEach(function (id) {
			document.querySelectorAll('input.spfilter[data-table="' + id + '"]').forEach(function (q) { q.dispatchEvent(new Event('input')); });
		});
	}
	window.bsRowsFlush = function (tb) {
		var ids = [];
		pending = pending.filter(function (s) {
			if (tb && s.dataset.bsRows !== tb.id) return true;
			if (ids.indexOf(s.dataset.bsRows) < 0) ids.push(s.dataset.bsRows);
			addOne(s);
			return false;
		});
		if (ids.length) done(ids);
	};
	function step() {
		if (!pending.length) return;
		var s = pending.shift(), id = s.dataset.bsRows;
		addOne(s);
		if (!pending.some(function (o) { return o.dataset.bsRows === id; })) done([id]);
		if (pending.length) setTimeout(step, 0);
	}
	function start() {
		pending = Array.prototype.slice.call(document.querySelectorAll('script[type="text/html"][data-bs-rows]'));
		if (!pending.length) return;
		['click', 'keydown', 'input', 'change', 'submit'].forEach(function (ev) {
			document.addEventListener(ev, function (e) { if (e.isTrusted && pending.length) window.bsRowsFlush(); }, true);
		});
		// a kept filter needs every row from the start
		var now = pending.filter(function (s) { return Array.prototype.some.call(document.querySelectorAll('input.spfilter[data-table="' + s.dataset.bsRows + '"]'), function (q) { return q.value.trim() !== ''; }); });
		if (now.length) { window.bsRowsFlush(); return; }
		if (window.requestAnimationFrame) requestAnimationFrame(function () { setTimeout(step, 0); }); else setTimeout(step, 0);
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
// the standard pager on lists drawn whole (Species list, the species page's detections, Raw Recording's sessions
// 2026-11-17 review 4; Defaults and Status › Checks show every line, owner 2026-10-24): a table
// with data-pager="<label with {select}>" gets the same pager as common.php list_pager (count picklist, Newer / Older,
// range) under it, in this browser; rows hidden by the page's own filter (style display none) are not counted, a sort
// keeps the page, group rows (data-pager-group="<class>") show when one of their rows shows
(function () {
	function pkey(tb, i) {
		var v = (location.search.match(/[?&]view=([^&]*)/) || [])[1] || location.pathname;
		return 'pager:' + decodeURIComponent(v) + ':' + (tb.id || i);
	}
	function setup(tb, i) {
		if (tb.dataset.pagerOn) return;
		tb.dataset.pagerOn = '1';
		var grp = tb.dataset.pagerGroup || '', k = pkey(tb, i), size = 25, off = 0;
		try { var s = parseInt(localStorage.getItem(k), 10); if ([10, 25, 50, 100].indexOf(s) >= 0) size = s; } catch (e) {}
		var host = tb.closest('.reviewlist') || tb, pg = document.createElement('div');
		pg.className = 'nowpager';
		host.parentNode.insertBefore(pg, host.nextSibling);
		function rows() {
			return Array.prototype.filter.call(tb.rows, function (tr) { return !tr.querySelector('th'); });
		}
		function apply() {
			var all = rows(), data = all.filter(function (tr) { return !(grp && tr.classList.contains(grp)) && tr.style.display !== 'none'; });
			if (off >= data.length) off = Math.max(0, Math.floor((data.length - 1) / size) * size);
			var shown = data.slice(off, off + size);
			all.forEach(function (tr) { tr.classList.toggle('bs-pghide', !(grp && tr.classList.contains(grp)) && shown.indexOf(tr) < 0); });
			if (grp) {
				var head = null, any = false;
				all.forEach(function (tr) {
					if (tr.classList.contains(grp)) { if (head) head.classList.toggle('bs-pghide', !any); head = tr; any = false; }
					else if (tr.style.display !== 'none' && !tr.classList.contains('bs-pghide')) any = true;
				});
				if (head) head.classList.toggle('bs-pghide', !any);
			}
			var opts = [10, 25, 50, 100].map(function (c) { return '<option' + (c === size ? ' selected' : '') + '>' + c + '</option>'; }).join('');
			var sel = '<select class="nowcount" title="' + t('str_how_many_the_list_shows') + '">' + opts + '</select>';
			pg.style.display = data.length > 10 ? '' : 'none';
			// time words only on a list in time order; a table with data-pager-words="neutral" (the species list, sorted by count
			// or name) pages with Previous / Next (2026-11-18 run 22: "25 mais antigas" on a list by count)
			var neutral = tb.dataset.pagerWords === 'neutral', back = neutral ? 'str_previous_n' : 'str_newer', fwd = neutral ? 'str_next_n' : 'str_older';
			// written only when it changed (2026-11-19 sweep: the pager rewrote itself at every style change inside the
			// table, the equal-width step for the row buttons is one, and that rewrite started the equal-width step again:
			// a redraw every 150 ms for ever, the picklist losing the focus and the clicks falling between two copies)
			var html = '<span class="nowpcount">' + tb.dataset.pager.replace('{select}', sel) + '</span><span class="nowpnav">'
				+ (off > 0 ? '<button type="button" class="openbtn" data-to="' + Math.max(0, off - size) + '">&#9664; ' + t(back, {n: size}) + '</button>' : '')
				+ '<span class="nowprange">' + (shown.length ? (off + 1) + '-' + (off + shown.length) : '') + '</span>'
				+ (off + size < data.length ? '<button type="button" class="openbtn" data-to="' + (off + size) + '">' + t(fwd, {n: size}) + ' &#9654;</button>' : '')
				+ '</span><span></span>';
			if (pg.dataset.html !== html) { pg.dataset.html = html; pg.innerHTML = html; }
		}
		pg.addEventListener('change', function (e) {
			if (!e.target.classList.contains('nowcount')) return;
			size = parseInt(e.target.value, 10); off = 0;
			try { localStorage.setItem(k, String(size)); } catch (x) {}
			apply();
		});
		pg.addEventListener('click', function (e) {
			var b = e.target.closest('button[data-to]');
			if (b) { off = parseInt(b.dataset.to, 10); apply(); }
		});
		var waiting = false;
		new MutationObserver(function () {
			if (waiting) return;
			waiting = true;
			setTimeout(function () { waiting = false; apply(); }, 0);
		}).observe(tb, {subtree: true, childList: true, attributes: true, attributeFilter: ['style']});
		// a sort calls it at once (species-sort.js), so the new first page is in the same frame as the new order
		tb.bsPagerApply = apply;
		apply();
	}
	function start() { document.querySelectorAll('table[data-pager]').forEach(setup); }
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

// A field that differs from its factory value is yellow, on every page (owner 2026-10-24: the standard of the whole app):
// an input, select or textarea whose name is a setting of factory_defaults.conf (the name in capitals, or data-default-key),
// compared with window.BS_DEFAULTS (common.php ui_js) as it is typed; a radio marks its label, a checkbox 1/0
(function () {
	var D = window.BS_DEFAULTS || {};
	function clean(v) { return String(v == null ? '' : v).trim().replace(/^["']|["']$/g, ''); }
	function same(a, b) {
		a = clean(a); b = clean(b);
		return (a !== '' && b !== '' && !isNaN(a) && !isNaN(b)) ? parseFloat(a) === parseFloat(b) : a.toLowerCase() === b.toLowerCase();
	}
	function on(v) { return ['1', 'true', 'on', 'yes'].indexOf(clean(v).toLowerCase()) >= 0; }
	function mark(el) {
		var k = (el.dataset.defaultKey || el.name || '').toUpperCase();
		if (!(k in D)) return;
		if (el.type === 'radio') {
			document.querySelectorAll('input[type=radio][name="' + el.name + '"]').forEach(function (r) {
				var lab = r.closest('label') || r;
				lab.classList.toggle('nondefault', r.checked && !same(r.value, D[k]));
			});
		} else if (el.type === 'checkbox') el.classList.toggle('nondefault', el.checked !== on(D[k]));
		else el.classList.toggle('nondefault', !same(el.value, D[k]));
		// a folded More options (US-52) shows on its title that a field inside differs, so a change is never hidden
		var mo = el.closest('details.moreopts');
		if (mo && mo.firstElementChild) mo.firstElementChild.classList.toggle('nondefault', !!mo.querySelector('.nondefault:not(summary)'));
	}
	function scan(root) {
		(root || document).querySelectorAll('input[name], select[name], textarea[name]').forEach(function (el) {
			if (['hidden', 'submit', 'button', 'password', 'file'].indexOf(el.type) >= 0 || el.dataset.bsDef) return;
			el.dataset.bsDef = '1';
			mark(el);
			el.addEventListener('input', function () { mark(el); });
			el.addEventListener('change', function () { mark(el); });
		});
	}
	function start() {
		scan();
		// fields drawn later (a panel opened, a list loaded) too
		var waiting = false;
		new MutationObserver(function (muts) {
			if (waiting || window.bsOnlyMoves(muts)) return; // rows a sort moved hold no new field
			waiting = true;
			setTimeout(function () { waiting = false; scan(); }, 200);
		}).observe(document.body, {childList: true, subtree: true});
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

// a field with data-setting="KEY" is saved as soon as it changes (owner 2026-10-25: the options moved out of Settings ›
// Advanced): a checkbox writes 1 / 0, any other field its value, through scripts/settings_set.php; the answer shows
// right after the field ("saved" or the reason)
(function () {
	function note(el, text, bad) {
		var s = el.parentNode.querySelector('.bssaved[data-for="' + el.dataset.setting + '"]');
		if (!s) { s = document.createElement('span'); s.className = 'bssaved'; s.dataset.for = el.dataset.setting; s.style.cssText = 'margin-left:6px;font-size:.85em'; el.insertAdjacentElement('afterend', s); }
		s.textContent = text; s.style.color = bad ? '#c62828' : '#2e7d32';
	}
	window.bsSet = function (el) {
		var body = {}, k = el.dataset.setting;
		body[k] = el.type === 'checkbox' ? (el.checked ? '1' : '0') : el.value.trim();
		fetch('/scripts/settings_set.php', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), credentials: 'same-origin', keepalive: true})
			.then(function (r) { return r.status === 401 ? window.t('str_log_in_first') : r.text(); })
			.then(function (r) { r = String(r).trim(); var ok = r === 'OK' || r === 'NOCHANGE'; note(el, r === 'OK' ? window.t('str_saved_lc') : r === 'NOCHANGE' ? window.t('str_nothing_to_save') : r, !ok); })
			.catch(function () { note(el, window.t('str_not_saved_the_station_did_not_help'), true); });
	};
	document.addEventListener('change', function (e) { var el = e.target; if (el && el.dataset && el.dataset.setting) window.bsSet(el); });
	// a section with its own Apply button (owner 2026-11-05, Station › Model › Recording): its fields carry
	// data-setting-apply="KEY" and go together in one POST when the button is pressed, so the services restart once
	window.bsApplySettings = function (btn) {
		var box = btn.closest('table.settingstable') || document, body = {}, n = 0;
		box.querySelectorAll('[data-setting-apply]').forEach(function (el) { body[el.dataset.settingApply] = el.type === 'checkbox' ? (el.checked ? '1' : '0') : el.value.trim(); n++; });
		if (!n) return;
		var s = btn.nextElementSibling;
		if (!s || !s.classList.contains('bssaved')) { s = document.createElement('span'); s.className = 'bssaved'; s.style.cssText = 'margin-left:6px;font-size:.85em'; btn.insertAdjacentElement('afterend', s); }
		s.textContent = window.t('str_saving'); s.style.color = '';
		fetch('/scripts/settings_set.php', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), credentials: 'same-origin', keepalive: true})
			.then(function (r) { return r.status === 401 ? window.t('str_log_in_first') : r.text(); })
			.then(function (r) { r = String(r).trim(); var ok = r === 'OK' || r === 'NOCHANGE'; s.textContent = r === 'OK' ? window.t('str_saved_lc') : r === 'NOCHANGE' ? window.t('str_nothing_to_save') : r; s.style.color = ok ? '#2e7d32' : '#c62828'; })
			.catch(function () { s.textContent = window.t('str_not_saved_the_station_did_not_help'); s.style.color = '#c62828'; });
	};
})();
// A link from one page with detections to another (the species page, a report) shows what the source page showed
// (owner 2026-11-02): it carries the source page's location (window.BS_LOC from lib/ui.php; '' = nothing to add)
// when it names none
(function () {
	function withLoc(a) {
		if (!window.BS_LOC || !a || !a.href || /[?&]loc=/.test(a.href) || !/[?&]view=/.test(a.href)) return;
		try { var u = new URL(a.href, location.href); if (u.origin !== location.origin) return; u.searchParams.set('loc', window.BS_LOC); a.href = u.toString(); } catch (e) {}
	}
	['click', 'auxclick', 'contextmenu'].forEach(function (ev) {
		document.addEventListener(ev, function (e) { withLoc(e.target.closest && e.target.closest('a[href]')); }, true);
	});
})();
// A page shown again from the browser's back-forward cache after an answer was given elsewhere (the review player
// stores the time in localStorage 'bs_answered') is reloaded, so its lists and groups never show the state before the
// answer (owner 2026-11-02: Validation still showed an ignored species under Low Prob. after Back)
(function () {
	var loaded = Date.now();
	window.addEventListener('pageshow', function (e) {
		if (!e.persisted) return;
		var t = 0;
		try { t = parseInt(localStorage.getItem('bs_answered') || '0', 10); } catch (x) {}
		if (t > loaded) location.reload();
	});
})();
// A frame (Console Login, Detection Log) shows the focus outline while the keyboard is inside it: the browser gives an
// iframe no :focus state the parent page can style, so the class bs-focus follows document.activeElement (release run 6)
(function () {
	function mark() {
		Array.prototype.forEach.call(document.querySelectorAll('iframe.bs-focus'), function (f) { if (f !== document.activeElement) f.classList.remove('bs-focus'); });
		var a = document.activeElement;
		if (a && a.tagName === 'IFRAME') a.classList.add('bs-focus');
	}
	window.addEventListener('blur', function () { setTimeout(mark, 0); });
	window.addEventListener('focus', mark);
	document.addEventListener('focusin', mark);
})();
