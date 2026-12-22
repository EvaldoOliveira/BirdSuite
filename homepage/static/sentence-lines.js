//##############################################################################
// homepage/static/sentence-lines.js - ONE SENTENCE PER LINE, ON EVERY PAGE
//
// PURPOSE:
//   One sentence per line, on every page (owner's standard 2026-10-20, applied everywhere 2026-10-21): a full
//   stop (or ? !) that ends a sentence breaks the line. Done once here for every text the pages show, whatever
//   wrote it (templates, t(), tables filled later): text gets a <br>, tooltips (title) and alert / confirm
//   messages a line break. A sentence ends at . ? ! after a word, a number (or a closing bracket or quote), followed by
//   a space and a capital letter; abbreviations (Min. Conf., Sens. Sigma, e.g., z. B., p. ex.) are one letter
//   or listed in ABBR, so they stay on one line. CJK: after 。！？ when more text follows.
//
// DEPENDENCIES:
//   - (none beyond the system)
//
// USAGE:
//   <script src="static/sentence-lines.js">, loaded by scripts/lib/ui.php, scripts/model_page.php
//##############################################################################

(function () {
	// a number (date, decimal, percentage, "100 %") after a space or "(" ends a sentence too; a step number at the
	// start of a label ("1. Folder") does not (2026-11-16 review 4)
	var END = /((?<!\p{L})\p{L}{2,}[.!?]|(?<=[\s(])\d[\d.,\/:-]*(?:\s?%)?[.!?]|[)"'»”][.!?]|[.!?][)"'»”])[\s\u00a0]+(?=[\p{Lu}¿¡(«“])|([。！？])(?=[^\s」』）)])/gu;
	var SKIP = {SCRIPT: 1, STYLE: 1, TEXTAREA: 1, INPUT: 1, SELECT: 1, OPTION: 1, PRE: 1, CODE: 1, NOSCRIPT: 1, svg: 1, SVG: 1};
	// the abbreviations of the interface (column names and "e.g." in every language): no line break after them
	var ABBR = {};
	('min max mín maks loc lok sigm sens rec sp conf konf thresh empf czuł чувств увер pewn nagr grab grav enr reg op '
		+ 'eg ex ej es np bijv напр usw bzw vgl ggf tzn itp vs ca etc approx').split(' ').forEach(function (w) { ABBR[w] = 1; });

	// a text without any sentence end at all is most of a page (names, numbers, dates): a plain character test first,
	// before the Unicode expression (2026-12-11 run 23: the expression over every text node as the parser added it was
	// a third of the Species list's parse time on a phone)
	var ANY = /[.!?。！？]/;
	function split(text, sep) {
		if (!ANY.test(text)) return null;
		END.lastIndex = 0;
		if (!END.test(text)) return null;
		END.lastIndex = 0;
		var out = text.replace(END, function (m, a, cjk, off, all) {
			if (cjk) return cjk + sep;
			var word = a.replace(/[.!?]$/, '').toLowerCase();
			if (ABBR[word] && a.charAt(a.length - 1) === '.') return m;
			return a + sep;
		});
		return out === text ? null : out;
	}
	window.bsSentenceLines = function (s) { return typeof s === 'string' ? (split(s, '\n') || s) : s; };

	function skipped(el) {
		for (; el && el.nodeType === 1; el = el.parentNode) {
			if (SKIP[el.nodeName] || el.isContentEditable || (el.classList && el.classList.contains('nolines'))) return true;
		}
		return false;
	}
	function textNode(n) {
		// a text node already taken out of the page (replaced again before this queued pass, 2026-10-29: the askModal text)
		if (!n.parentNode || !n.nodeValue || n.nodeValue.length < 8 || !ANY.test(n.nodeValue) || skipped(n.parentNode)) return;
		var s = split(n.nodeValue, '\u0000');
		if (!s) return;
		var parts = s.split('\u0000'), frag = document.createDocumentFragment();
		parts.forEach(function (p, i) {
			if (i) frag.appendChild(document.createElement('br'));
			frag.appendChild(document.createTextNode(p));
		});
		n.parentNode.replaceChild(frag, n);
	}
	// only the titles with a sentence end in them, chosen by the browser (2026-12-11 run 23: the 16,000 cell titles of By
	// Week read one by one while the page loaded)
	var TITLED = '[title*="."], [title*="?"], [title*="!"], [title*="\u3002"], [title*="\uff01"], [title*="\uff1f"]';
	function titles(root) {
		var list = root.querySelectorAll ? root.querySelectorAll(TITLED) : [];
		if (root.getAttribute && root.hasAttribute('title')) list = [root].concat(Array.prototype.slice.call(list));
		Array.prototype.forEach.call(list, function (el) {
			var s = split(el.getAttribute('title'), '\n');
			if (s) el.setAttribute('title', s);
		});
	}
	// the elements already walked: a row a sort or a pager only moves comes back as an added node with nothing new in it
	// (2026-12-11 run 23: every moved row walked again inside the click, a sort took 480 ms on a phone); what changes
	// inside it later is seen by the observer itself
	var walked = window.WeakSet ? new WeakSet() : null;
	function walk(root, again) {
		if (root.nodeType === 3) { textNode(root); return; }
		if (root.nodeType !== 1 || skipped(root)) return;
		if (walked && !again) { if (walked.has(root)) return; walked.add(root); }
		var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null), nodes = [], n;
		while ((n = w.nextNode())) nodes.push(n);
		nodes.forEach(textNode);
		titles(root);
	}

	var oAlert = window.alert, oConfirm = window.confirm;
	window.alert = function (m) { return oAlert.call(window, window.bsSentenceLines(m)); };
	window.confirm = function (m) { return oConfirm.call(window, window.bsSentenceLines(m)); };

	// what changed in the page: titles, texts, added nodes; an added node is walked once, through the topmost one added in
	// the same batch (its walk takes the others); only what is in the body (not the head's title, scripts or styles)
	function inBody(n) { return !!document.body && document.body.contains(n); }
	// the records come in the order the nodes were added, a parent before what the parser puts in it: a node whose parent
	// was taken in this batch is inside that walk, a look at the parent alone (2026-12-12, owner: the Species list on a
	// phone, every node the parser added looked at all its ancestors and at the body, 15,000 nodes, 250 ms of the opening)
	function changed(muts) {
		var list = [], taken = new Set();
		for (var i = 0; i < muts.length; i++) {
			var m = muts[i];
			if (m.type === 'attributes') { if (inBody(m.target)) { var s = split(m.target.getAttribute('title') || '', '\n'); if (s) m.target.setAttribute('title', s); } continue; }
			if (m.type === 'characterData') { if (inBody(m.target)) textNode(m.target); continue; }
			var a = m.addedNodes;
			for (var j = 0; j < a.length; j++) list.push(a[j]);
		}
		for (var k = 0; k < list.length; k++) {
			var n = list[k];
			if (taken.has(n)) continue;
			taken.add(n);
			if (n.parentNode && taken.has(n.parentNode)) continue;
			if (inBody(n)) walk(n);
		}
	}
	var OPTS = {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['title']};
	if (document.body) {
		// loaded inside the body (a page's own script tag): what is there now, then what is added later (tables loaded by the
		// pages, messages, windows)
		walk(document.body);
		new MutationObserver(changed).observe(document.body, OPTS);
	} else {
		// loaded in the head (ui_js, every page): the text is taken as the parser adds it, before the page is first drawn
		// (2026-11-18 run 22: done at DOMContentLoaded, the line breaks came after the first paint and moved what was below,
		// CLS up to 0.06 on Settings); the observer goes on for what is added later. At DOMContentLoaded one more pass over
		// the body (nothing to do when every text came in whole; the parser may add to a text it had already given)
		new MutationObserver(changed).observe(document.documentElement, OPTS);
		document.addEventListener('DOMContentLoaded', function () { walk(document.body, true); });
	}
})();
