//##############################################################################
// homepage/static/species-sort.js - SPECIES TABLES, ONE BEHAVIOUR EVERYWHERE
//
// PURPOSE:
//   Species tables, one behaviour everywhere (owner 2026-10-10: By Hour, By Week, Species Pages, Curation):
//   <span class="hmsort" data-table="TABLE_ID" data-store="KEY" [data-default="prob"]><button
//   data-sort="n|prob|tax|az">…</button>…</span> Count = data-n (most first), Probability = data-prob
//   (location model probability, least expected first; -1 = not in the location model's profile, on top),
//   Default (Curation, data-sort="cur") = rows with data-grp by group first, then the row's (else the table's)
//   data-order (attribute names, "-" = descending; default excl,conf,maxc), Taxonomy = data-tax
//   (eBird/Clements field-guide order, common.php taxon_order()), A–Z = the names shown (follows the Common /
//   Scientific / English picklist). A click on the button already on reverses its order (owner 2026-10-20:
//   every button, as A–Z / Z–A did): key ":r" = reversed; the button shows the direction with the arrows of
//   every column sort (stdtable): ▲ ascending, ▼ descending (Count starts ▼, the rest ▲); remembered per page
//   in this browser, unless the group has data-remember="0" (it then opens on its default) <input
//   class="spfilter" data-table="TABLE_ID">  filters the rows by data-q (names, accents ignored) data-table
//   may name several tables, space-separated (Curation's three tables): each is sorted / filtered on its own;
//   window.speciesSortRefresh() re-applies the current order (after rows moved between tables) Rows carry
//   data-n, data-tax and data-q; rows with class "chart" (totals) stay at the bottom.
//
// DEPENDENCIES:
//   - (none beyond the system)
//
// USAGE:
//   <script src="static/species-sort.js">, loaded by scripts/curation.php, scripts/detections_dashboard.php,
//   scripts/models.php, scripts/seasonality.php, scripts/species_tools.php; named in
//   homepage/static/curation.js, homepage/static/species-tools.js
//##############################################################################

(function () {
	function plain(s) { return (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
	function rowsOf(t) { return Array.prototype.slice.call(t.querySelectorAll('tr[data-n]')); }
	function tablesOf(el) { return el.dataset.table.split(/\s+/).map(function (id) { return document.getElementById(id); }).filter(Boolean); }
	function sortTable(group, k, later) {
		if (k === 'za') k = 'az:r'; // the former Z-A key
		var base = k.split(':')[0], rev = /:r$/.test(k);
		// a click (later): the buttons show the new order at once and the rows follow right after that paint, so the click
		// answers in one light frame (2026-12-12, owner: the Species sort on a phone answered in 344 ms); the pager of the
		// table shows its new first page in the same step as the new order
		// the page's own order on opening needs no row still to come (ui-standard.js data-bs-rows); any other, every row
		var first = !group.dataset.current && k === (group.dataset.default || 'n');
		var rows = function () {
			tablesOf(group).forEach(function (t) {
				if (!first && window.bsRowsFlush) window.bsRowsFlush(t);
				sortOne(t, base, rev);
				if (t.bsPagerApply) t.bsPagerApply();
			});
		};
		if (later && window.requestAnimationFrame) {
			group._bsSortTo = k;
			requestAnimationFrame(function () { setTimeout(function () { if (group._bsSortTo === k) rows(); }, 0); });
		} else rows();
		group.querySelectorAll('button[data-sort]').forEach(function (b) {
			if (b.dataset.label === undefined) b.dataset.label = b.textContent;
			var on = b.dataset.sort === base;
			b.classList.toggle('on', on);
			// natural direction: Count descending, everything else ascending; reversed flips it
			var desc = (b.dataset.sort === 'n') !== rev;
			b.textContent = b.dataset.label + (on ? (desc ? ' \u25BC' : ' \u25B2') : '');
		});
		group.dataset.current = k;
		if (group.dataset.remember !== '0') { try { localStorage.setItem('spsort:' + group.dataset.store, k); } catch (e) {} }
	}
	// one collator for every comparison (the same order as localeCompare, without building one per call)
	var COLL = window.Intl && Intl.Collator ? new Intl.Collator() : null;
	function cmp(x, y) { return COLL ? COLL.compare(x, y) : x.localeCompare(y); }
	function sortOne(t, k, rev) {
		// each row's name and numbers read once per sort (2026-10-23 test run: a sort click took 250-450 ms to the next
		// paint; 2026-12-11 run 23: the data-* values read again at every comparison, 480 ms on a phone)
		var names = new Map(), nums = new Map();
		var name = function (r) {
			var v = names.get(r);
			if (v === undefined) { var a = r.querySelector('a[data-com]'); v = plain(a ? a.textContent : ''); names.set(r, v); }
			return v;
		};
		var num = function (r, key) {
			var c = nums.get(r);
			if (!c) { c = {}; nums.set(r, c); }
			if (!(key in c)) c[key] = parseFloat(r.dataset[key]);
			return c[key];
		};
		var rows = rowsOf(t), order0 = (t.dataset.order || 'excl,conf,maxc').split(','), order = order0;
		rows.sort(function (a, b) {
			if (k === 'tax') return (num(a, 'tax') - num(b, 'tax')) || cmp(name(a), name(b));
			if (k === 'az') return cmp(name(a), name(b));
			if (k === 'za') return cmp(name(b), name(a));
			order = order0;
			if (k === 'cur') {
				// rows in groups (Curation): the group first, then the group's own order (row data-order)
				if (a.dataset.grp !== undefined && b.dataset.grp !== undefined) {
					var gc = num(a, 'grp') - num(b, 'grp');
					if (gc) return gc;
					if (a.dataset.order) order = a.dataset.order.split(',');
				}
				for (var i = 0; i < order.length; i++) {
					var key = order[i].replace(/^-/, ''), s = order[i].charAt(0) === '-' ? -1 : 1;
					var c = (num(a, key) || 0) - (num(b, key) || 0);
					if (c) return s * c;
				}
				return cmp(name(a), name(b));
			}
			if (k === 'prob') return (num(a, 'prob') - num(b, 'prob')) || cmp(name(a), name(b));
			return (num(b, 'n') - num(a, 'n')) || cmp(name(a), name(b));
		});
		if (!rows.length) return;
		if (rev) rows.reverse();
		var parent = rows[0].parentNode, chart = parent.querySelector('tr.chart');
		// only the rows out of place move (std-table.js bsReorder: every moved row is built again by the browser; release run
		// 4, PERF-43: on opening, the page's own order differs only in the ties)
		if (window.bsReorder && rows.every(function (r) { return r.parentNode === parent; })) {
			window.bsReorder(parent, rows, chart);
		} else {
			var frag = document.createDocumentFragment();
			rows.forEach(function (r) { frag.appendChild(r); });
			parent.insertBefore(frag, chart);  // the rows back in one move
		}
		// a column sort of the standard table no longer applies
		// and its aria-sort, else a screen reader still hears the old column as sorted (2026-11-16 review 3)
		t.querySelectorAll('th.asc, th.desc, th[aria-sort]').forEach(function (th) { th.classList.remove('asc', 'desc'); if (th.hasAttribute('aria-sort')) th.setAttribute('aria-sort', 'none'); });
	}
	function filterTable(input) {
		var q = plain(input.value).trim();
		if (q && window.bsRowsFlush) tablesOf(input).forEach(window.bsRowsFlush); // a filter looks at every row
		tablesOf(input).forEach(function (t) {
			rowsOf(t).forEach(function (r) { r.style.display = !q || plain(r.dataset.q).indexOf(q) >= 0 ? '' : 'none'; });
		});
	}
	window.speciesSortRefresh = function () {
		document.querySelectorAll('.hmsort[data-table]').forEach(function (g) { if (g.dataset.current) sortTable(g, g.dataset.current); });
	};
	function init() {
		document.querySelectorAll('.hmsort[data-table]').forEach(function (g) {
			g.querySelectorAll('button[data-sort]').forEach(function (b) {
				b.addEventListener('click', function () {
					var k = b.dataset.sort, cur = g.dataset.current || '';
					// the button already on reverses its order
					if (cur.split(':')[0] === k) k = /:r$/.test(cur) ? k : k + ':r';
					sortTable(g, k, true);
				});
			});
			// data-default on the group: the page's own first order (Curation: prob), else Count
			var k = g.dataset.default || 'n';
			if (g.dataset.remember !== '0') { try { k = localStorage.getItem('spsort:' + g.dataset.store) || k; } catch (e) {} }
			sortTable(g, k);
		});
		document.querySelectorAll('input.spfilter[data-table]').forEach(function (i) { i.addEventListener('input', function () { filterTable(i); }); });
		document.querySelectorAll('select.namemode').forEach(function (s) {
			s.addEventListener('change', function () {
				setTimeout(function () {
					document.querySelectorAll('.hmsort[data-table]').forEach(function (g) { if (/^az/.test(g.dataset.current || '')) sortTable(g, g.dataset.current); });
				}, 0);
			});
		});
	}
	// ready: a tap kept while the page was read (ui-standard.js, window.bsSortEarly) is played now
	function start() {
		init();
		window.bsSortReady = true;
		var early = window.bsSortEarly;
		window.bsSortEarly = null;
		if (early && document.contains(early)) early.click();
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
