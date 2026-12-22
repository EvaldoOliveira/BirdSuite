//##############################################################################
// homepage/static/spectro-dialog.js - SPECTROGRAM DIALOG
//
// PURPOSE:
//   Spectrogram dialog (species page, owner 2026-10-08): opens the detection's spectrogram with the card
//   player, already playing. Needs static/custom-audio-player.js. Usage: openSpectrogram('/By_Date/<file>',
//   'label')
//
// DEPENDENCIES:
//   - homepage/static/custom-audio-player.js
//
// USAGE:
//   <script src="static/spectro-dialog.js">, loaded by scripts/overview.php, scripts/species_page.php,
//   scripts/todays_detections.php; named in homepage/static/overview.js
//##############################################################################

function openSpectrogram(src, label) {
	// a dialog still open is closed with its own handlers (2026-11-14 review: only its box was removed, its Esc handler
	// and its player stayed)
	var old = document.getElementById('specDialog');
	if (old) { if (old._close) old._close(); else old.remove(); }
	document.querySelectorAll('audio').forEach(function (a) { a.pause(); });
	var d = document.createElement('div');
	d.id = 'specDialog';
	// a modal dialog for the keyboard and a screen reader, as the review player: named by its label, the focus inside it
	// while open and back on what opened it after (2026-11-16 review 3: the focus stayed on the page behind)
	d.setAttribute('role', 'dialog');
	d.setAttribute('aria-modal', 'true');
	d.setAttribute('aria-label', label || t('str_spectrogram'));
	var opener = document.activeElement;
	d.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;z-index:1000';
	d.innerHTML = '<div style="background:#1b1b1b;border-radius:10px;padding:10px;width:min(900px,calc(100% - 24px));position:relative">'
		+ '<div class="spec-label" style="color:#fff;margin:0 30px 6px 4px;font-weight:600"></div>'
		+ '<button type="button" title="' + t('str_close') + '" aria-label="' + t('str_close') + '" style="position:absolute;top:6px;right:8px;width:auto;background:none;border:none;color:#fff;font-size:22px;cursor:pointer">&times;</button>'
		+ '<div class="custom-audio-player"></div></div>';
	d.querySelector('.spec-label').textContent = label;
	var p = d.querySelector('.custom-audio-player');
	p.dataset.audioSrc = src;
	p.dataset.imageSrc = src + '.png';
	document.body.appendChild(d);
	function close() {
		d.querySelectorAll('audio').forEach(function (a) { a.pause(); });
		if (p._capDispose) p._capDispose();
		d.remove(); document.removeEventListener('keydown', esc);
		if (opener && opener !== document.body && opener.isConnected && opener.focus) opener.focus();
	}
	d._close = close;
	function esc(e) {
		// a question or notice over this dialog (#spModal, species-modal.js) has the keyboard
		var sm = document.getElementById('spModal');
		if (sm && sm.style.display !== 'none' && sm.getClientRects().length) return;
		if (e.key === 'Escape') { close(); return; }
		// Tab and Shift+Tab stay inside
		if (e.key !== 'Tab') return;
		var f = Array.prototype.filter.call(d.querySelectorAll('button, input, a[href], [tabindex="0"]'), function (x) { return !x.disabled && x.getClientRects().length; });
		if (!f.length) return;
		var i = f.indexOf(document.activeElement);
		if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
		else if (!e.shiftKey && (i < 0 || i === f.length - 1)) { e.preventDefault(); f[0].focus(); }
	}
	d.querySelector('button').onclick = close;
	d.onclick = function (e) { if (e.target === d) close(); };
	document.addEventListener('keydown', esc);
	initCustomAudioPlayers(d);
	d.querySelector('button').focus();
	// start right here, inside the click: browsers only allow sound that starts from the user's own gesture
	var a = p.querySelector('audio');
	if (a) { a.src = window.bsClipSrc ? bsClipSrc(src) : src; a.play().catch(function () {}); }
}
