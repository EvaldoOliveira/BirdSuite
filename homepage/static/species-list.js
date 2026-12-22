//##############################################################################
// homepage/static/species-list.js - THE TWO BOXES OF A SPECIES LIST PAGE
//
// PURPOSE:
//   The boxes of Allowed species, Never accept, Always accept and Night-only species (US-10): Available
//   Species on the left, the list on the right, each a listbox of one page of its species with the station's
//   pager under it (2026-11-18 run 22: the 9,789 <option>s of the model were 1.56 MB of HTML, LCP 6.6 s,
//   3.7 s of blocked main thread and a group click of 1.7 s on a phone; a listbox that big costs seconds of
//   layout by itself). The species come once as data (#splist_data, scripts/species_list.php); the group
//   buttons, the region picklist and each search box filter that data, both boxes are in the order of the
//   names shown (the name picklist, static/name-mode.js), the selection is kept across pages and Ctrl+A
//   picks every species the filters show. ADD / REMOVE post the selection as one field (species_lines).
//
// DEPENDENCIES:
//   - static/name-mode.js (the name picklist select.namemode, loaded before this file)
//   - static/species-modal.js (bsNotice), scripts/lib/ui.php ui_js (window.t)
//   - the page prints #splist_data: {a: available, l: list, G: groups, R: regions}, a species
//     [line, common, English ('' = the common), group index, region index, scientific shown (if not the line)]
//
// USAGE:
//   <script src="static/species-list.js"> at the end of scripts/species_list.php
//##############################################################################

(function () {
	var D = JSON.parse(document.getElementById('splist_data').textContent);
	function rec(a) {
		return {v: a[0], c: a[1], e: a[2] || a[1], g: D.G[a[3]], r: D.R[a[4]] || '', s: a.length > 5 ? a[5] : a[0], k: null};
	}
	var boxes = [
		{id: 'species', form: 'add', q: 'species_searchterm', count: 'avail_count', pager: 'avail_pager', all: D.a.map(rec)},
		{id: 'value2', form: 'del', q: 'list_searchterm', count: 'list_count', pager: 'list_pager', all: D.l.map(rec)}
	];
	var groupNow = '', regionNow = '', coll = new Intl.Collator(), SIZES = [10, 25, 50, 100];
	// accents ignored, as every species filter (US-19)
	function plainUp(v) { return (v || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase(); }
	function esc(v) { return String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); }
	function mode() { var s = document.querySelector('select.namemode'); return s ? s.value : 'com'; }
	function shown(o, m) { return m === 'sci' ? o.s : (m === 'en' ? o.e : o.c); }
	// the search finds every name of the species, whichever one is shown (computed once, at the first search)
	function key(o) { return o.k !== null ? o.k : (o.k = plainUp(o.v + ' ' + o.c + ' ' + o.e)); }

	boxes.forEach(function (bx) {
		bx.sel = document.getElementById(bx.id);
		bx.pg = document.getElementById(bx.pager);
		bx.picked = new Set();
		bx.view = [];
		bx.off = 0;
		bx.size = 100;
		try { var s = parseInt(localStorage.getItem('splist_page_' + bx.id), 10); if (SIZES.indexOf(s) >= 0) bx.size = s; } catch (e) {}
		bx.sorted = {};
		// the selection follows the options of the page shown; the ones picked on other pages stay picked
		bx.sel.addEventListener('change', function () {
			Array.prototype.forEach.call(bx.sel.options, function (o) {
				if (o.disabled) return;
				if (o.selected) bx.picked.add(o.value); else bx.picked.delete(o.value);
			});
			counts(bx);
		});
		// Ctrl+A picks every species the filters show, on every page (as it did in the listbox of all species)
		bx.sel.addEventListener('keydown', function (e) {
			if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === 'a' || e.key === 'A')) {
				e.preventDefault();
				bx.view.forEach(function (o) { bx.picked.add(o.v); });
				draw(bx);
			}
		});
		bx.pg.addEventListener('change', function (e) {
			if (!e.target.classList.contains('nowcount')) return;
			bx.size = parseInt(e.target.value, 10); bx.off = 0;
			try { localStorage.setItem('splist_page_' + bx.id, String(bx.size)); } catch (x) {}
			draw(bx);
		});
		bx.pg.addEventListener('click', function (e) {
			var b = e.target.closest('button[data-to]');
			if (b) { bx.off = parseInt(b.dataset.to, 10); draw(bx); bx.sel.scrollTop = 0; }
		});
		document.getElementById(bx.q).addEventListener('input', function () { bx.off = 0; filter(bx); });
		// the selected species travel as one field (newline-separated, POST): hundreds of them used to exceed the address
		// length of the old GET form and only part of a big selection was added or removed (owner 2026-10-09)
		document.getElementById(bx.form).addEventListener('submit', function (event) {
			var picked = Array.from(bx.picked);
			if (!picked.length) {
				bsNotice(window.t('str_please_click_the_species_first'));
				var v = document.querySelector('.views'); if (v) v.style.opacity = 1;
				event.preventDefault();
				return;
			}
			// a change of what is detected asks first, in the app's modal (US-10; run 24 LST-07: ADD and REMOVE changed
			// the list at once); Always accept and Never accept answer No by default
			var f = this;
			if (f.dataset.ok !== '1' && typeof askModal === 'function') {
				event.preventDefault();
				var row = document.querySelector('.splist-row'), list = row ? row.dataset.list : '', add = bx.form === 'add';
				var tx = ((typeof SPECIES_TOGGLE_TEXT !== 'undefined' && SPECIES_TOGGLE_TEXT[list]) || {})[add ? 'add' : 'del'];
				var n = window.fmtNum ? window.fmtNum(picked.length) : picked.length;
				var by = event.submitter || null;
				askModal(window.t(add ? 'str_add_n_species_to_list' : 'str_remove_n_species_from_list', {n: n, list: row ? row.dataset.label : ''}),
					tx ? tx[1] : window.t('str_the_analysis_uses_the_changed_list_help'), window.t('str_yes'),
					list === 'whitelist' || list === 'exclude').then(function (ok) {
					var v = document.querySelector('.views');
					if (!ok) { if (v) v.style.opacity = 1; return; }
					f.dataset.ok = '1';
					if (f.requestSubmit) f.requestSubmit(by && by.form === f ? by : undefined); else f.submit();
				});
				return;
			}
			this.querySelector('input[name=species_lines]').value = picked.join('\n');
			bx.sel.disabled = true;   // not sent as species[] any more
		});
	});

	// both boxes in the order of the names shown; a name in parentheses (not found in the language shown) sorts as if
	// it had none; one collator, the keys computed once per name mode (run 5: localeCompare over 9,800 was a long task)
	function sorted(bx, m) {
		if (!bx.sorted[m]) {
			var keyed = bx.all.map(function (o) { return [shown(o, m).replace(/^\(|\)$/g, ''), o]; });
			keyed.sort(function (a, b) { return coll.compare(a[0], b[0]); });
			bx.sorted[m] = keyed.map(function (k) { return k[1]; });
		}
		return bx.sorted[m];
	}
	// the group and region filters act on both boxes, each box has its own search; a species filtered out is no longer
	// picked (as a hidden option was unselected)
	function filter(bx) {
		var q = plainUp(document.getElementById(bx.q).value);
		bx.view = sorted(bx, mode()).filter(function (o) {
			return (!groupNow || o.g === groupNow) && (!q || key(o).indexOf(q) > -1)
				&& (!regionNow || o.r === 'Global' || o.r.split('+').indexOf(regionNow) > -1);
		});
		if (bx.picked.size) {
			var keep = new Set();
			bx.view.forEach(function (o) { if (bx.picked.has(o.v)) keep.add(o.v); });
			bx.picked = keep;
		}
		draw(bx);
	}
	function counts(bx) {
		var total = bx.all.length, n = bx.view.length;
		document.getElementById(bx.count).textContent = '(' + (n === total ? total : window.t('str_shown_of_total', {shown: n, total: total})) + ')'
			+ (bx.picked.size ? ' ' + window.t('str_n_selected', {n: bx.picked.size}) : '');
	}
	// one page of the box (the options built as one string: cheap at 100) and the station's pager under it (as
	// static/ui-standard.js draws it for tables, Previous / Next as on the species list)
	function draw(bx) {
		var m = mode(), size = bx.size, n = bx.view.length;
		if (bx.off >= n) bx.off = Math.max(0, Math.floor((n - 1) / size) * size);
		var page = bx.view.slice(bx.off, bx.off + size), h = '';
		for (var i = 0; i < page.length; i++) {
			var o = page[i];
			h += '<option value="' + esc(o.v) + '"' + (bx.picked.has(o.v) ? ' selected' : '') + '>' + esc(shown(o, m)) + '</option>';
		}
		if (!bx.all.length && bx.id === 'value2') h = '<option disabled value="base">' + esc(window.t('str_please_select')) + '</option>';
		bx.sel.innerHTML = h;
		counts(bx);
		var opts = SIZES.map(function (c) { return '<option' + (c === size ? ' selected' : '') + '>' + c + '</option>'; }).join('');
		var pick = '<select class="nowcount" title="' + esc(window.t('str_how_many_the_list_shows')) + '">' + opts + '</select>';
		bx.pg.hidden = n <= SIZES[0];
		bx.pg.innerHTML = '<span class="nowpcount">' + window.t('str_select_species_per_page', {select: pick}) + '</span><span class="nowpnav">'
			+ (bx.off > 0 ? '<button type="button" class="openbtn" data-to="' + Math.max(0, bx.off - size) + '">&#9664; ' + esc(window.t('str_previous_n', {n: size})) + '</button>' : '')
			+ '<span class="nowprange">' + (page.length ? (bx.off + 1) + '-' + (bx.off + page.length) : '') + '</span>'
			+ (bx.off + size < n ? '<button type="button" class="openbtn" data-to="' + (bx.off + size) + '">' + esc(window.t('str_next_n', {n: size})) + ' &#9654;</button>' : '')
			+ '</span><span></span>';
	}
	function applyFilters() { boxes.forEach(filter); }

	window.regionFilter = function (r) {
		regionNow = r;
		try { localStorage.setItem('splist_region', r); } catch (e) {}
		boxes.forEach(function (bx) { bx.off = 0; });
		applyFilters();
	};
	window.groupFilter = function (g) {
		groupNow = g;
		document.querySelectorAll('.splist-groups button').forEach(function (b) { b.classList.toggle('active', b.dataset.g === g); });
		try { localStorage.setItem('splist_group', g); } catch (e) {}
		boxes.forEach(function (bx) { bx.off = 0; });
		applyFilters();
	};
	// a new name mode re-sorts both boxes (after name-mode.js has stored it); the page shown stays where it was
	document.querySelectorAll('select.namemode').forEach(function (s) { s.addEventListener('change', function () { setTimeout(applyFilters, 0); }); });

	// group and region kept in this browser (US-10)
	var g = '';
	try {
		var rf = document.getElementById('region_filter');
		rf.value = localStorage.getItem('splist_region') || '';
		regionNow = rf.value;
		g = localStorage.getItem('splist_group') || '';
	} catch (e) {}
	window.groupFilter(document.querySelector('.splist-groups button[data-g="' + g + '"]') ? g : '');
	// the search keys before the first search, in small slices while the page is idle (no long task)
	var later = window.requestIdleCallback || function (f) { setTimeout(f, 50); }, todo = boxes[0].all.concat(boxes[1].all), at = 0;
	later(function slice() {
		var t0 = performance.now();
		while (at < todo.length && performance.now() - t0 < 8) key(todo[at++]);
		if (at < todo.length) later(slice);
	});
})();
