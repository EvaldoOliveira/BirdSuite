//##############################################################################
// homepage/static/review-player.js - REVIEW PLAYER
//
// PURPOSE:
//   Review player (owner 2026-10-09): the detection's spectrogram, playing, with the review answers on the
//   right. An answer is saved and the next detection of the same list starts at once, so a list is reviewed in
//   a few clicks. Items are any elements with data-ri (data-file = "<date>/<folder>/<file>", data-clip =
//   "/By_Date/...", data-label = title line) inside the closest [data-review-list] (or the page). Their
//   data-verdict holds the answer (yes, no, unsure or empty); every button.validatebtn of the detection shows it and is updated. Needs static/custom-audio-player.js. Keys: Y N U C, →
//   next, ← previous, Esc close. Change species asks which bird it was (the station's model re-analyses the
//   clip: scripts/clip_alternatives.py) or the cause (human, noise, ignore), optionally for every unreviewed
//   detection of that species in the same hour. Closing the player in a review started from Validation goes
//   back to Validation, at the species reviewed (owner 2026-10-20). Speed: the clip repeats until paused (Loop
//   3 s: only the detected 3 s), 1.5x playback, the next clip preloaded, swipe right = Yes / left = Change
//   species. Refined 2026-10-09: reviewed detections skipped when advancing, progress bar with one mark per
//   detection, Undo of the last answer or removal for 5 s, the detected 3 s highlighted on the spectrogram, a
//   shortcuts line, the answers as a bottom bar on a phone, and the spectrogram without its title in the
//   palette / floor / range / contrast chosen here (redrawn by scripts/review_worker.py, which also keeps the
//   model loaded for "Which bird was it?"). US-122: window.t comes from ui_js() in the page head; a page
//   opened on its own without it shows the English text
//
// DEPENDENCIES:
//   - scripts/share.php
//   - scripts/https_temp.php
//   - homepage/static/custom-audio-player.js
//   - scripts/clip_alternatives.py
//   - scripts/review_worker.py
//   - scripts/birdnet_changeidentification.sh
//   - scripts/spectrogram_png.py
//
// USAGE:
//   <script src="static/review-player.js">, loaded by scripts/detection.php, scripts/lib/detections.php,
//   scripts/models.php, scripts/overview.php, scripts/see.php, scripts/share.php, scripts/species_page.php;
//   named in homepage/static/curation.js, homepage/static/detection-actions.js, homepage/static/overview.js,
//   homepage/static/see.js, homepage/static/species-page.js
//##############################################################################

if (typeof window.t !== 'function') window.t = function (s, v) { if (v) for (var k in v) s = s.split('{' + k + '}').join(v[k]); return s; };
// the answers in the owner's order (2026-11-07): Clear review, Change species, Yes, Review later
var REVIEW_OPTS = [
	['clear', '↺', '#607d8b', t('str_clear_the_review'), '', 'C'],  // no explanation under it (owner 2026-10-22)
	['no', '⇄', '#1565c0', t('str_change_species'), '', 'N'],  // was "Not this bird" (owner 2026-10-22); arrows = swap the species, the cross stays on the causes (owner 2026-11-01), in blue
	['unsure', '?', '#9e9e9e', t('str_review_later'), '', 'R'],  // R (owner 2026-10-23, was U)  // the answer "unsure" shown as Review later (owner 2026-10-22)
	['yes', '✓', '#2e7d32', t('str_yes_this_bird'), '', 'Y'],  // order clear, change species, review later, yes (owner 2026-11-07)
	// the answers without explanations under them (owner 2026-10-22)
];
var REVIEW_LABELS = {yes: '✓ ' + t('str_yes_state'), no: '⇄ ' + t('str_change_species'), unsure: '? ' + t('str_review_later'), clear: t('str_review')};
// the Review button names the answer chosen (owner 2026-10-22): the cause in red, Yes / Changed in green, Unknown bird in grey
function reviewLabel(v, reason) {
	if (v === 'yes' && reason === 'changed') return '✓ ' + t('str_changed');
	if (v === 'no' && reason) { var c = REVIEW_CAUSES.filter(function (x) { return x[0] === reason; })[0]; if (c) return '✗ ' + c[1]; }
	return REVIEW_LABELS[v];
}
// the causes of the Change species panel are the same as the quick buttons (owner 2026-10-22: one set of names)
// one cause only (owner 2026-11-08: Human and Noise are gone, an answer No is Ignore)
var REVIEW_CAUSES = [['ignore', t('str_no_ignore')]];
// one-click causes under the answers: Human and Noise in one row (owner 2026-11-01), Ignore under the player; another
// species through Change species

function reviewPlayerStyle() {
	// the player's colours are fixed: no theme variable, no theme stylesheet rule changes them (owner 2026-11-07)
	if (document.getElementById('rpStyle')) return;
	var st = document.createElement('style');
	st.id = 'rpStyle';
	st.textContent = '#rpDialog{position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;z-index:1000;color:#000}#rpDialog *{color:inherit}#rpDialog input,#rpDialog select{background-color:#fff;color:#000}'
		+ '#rpDialog .rp-box{background:#1b1b1b;border-radius:10px;padding:10px;width:min(calc(100% - 20px),calc((100vh - 190px) * 1.672 + 302px));max-height:calc(100% - 20px);overflow:auto;display:flex;gap:12px;position:relative}'
		+ '#rpDialog .rp-left{flex:1 1 auto;min-width:0}#rpDialog .rp-title{display:grid;grid-template-columns:1fr auto 1fr;align-items:start;gap:12px;margin:0 30px 6px 4px;color:#fff}'
		+ '#rpDialog .rp-when{font-size:16px;color:#ddd}#rpDialog .rp-tc{text-align:center}#rpDialog .rp-com{font-size:19px;font-weight:600}'
		+ '#rpDialog .rp-tr{text-align:right}#rpDialog .rp-sci{font-style:italic;font-size:14px;color:#ddd}'
		+ ''
		+ ''
		+ '#rpDialog .rp-folder{color:#fff;background:#2a2a2a;border:1px solid #555;border-radius:6px;padding:4px 9px;font-size:12px;text-decoration:none;white-space:nowrap}'
		+ '#rpDialog .rp-folder:hover{border-color:#d97a00}'
		// phone only (owner 2026-10-18): Spectrogram / Audio buttons fold their settings, a Previous · Delete · Next row
		+ '#rpDialog .rp-mbar,#rpDialog .rp-mclose,#rpDialog .rp-grab,#rpDialog .rp-tl2 .rp-tskip{display:none}'
		// every screen as the phone (owner 2026-11-04): the palette and the speed / loop folded behind their icons beside the
		// file at the left (rarely needed), the lock, hearing and share icons at the right; the palette opens on its own line
		+ '#rpDialog .rp-tg{display:inline-block}#rpDialog:not(.show-spec) .rp-spec{display:none}#rpDialog:not(.show-audio) .rp-speed{display:none}'
		+ '#rpDialog .rp-tl2 .rp-spec{order:5;flex:1 1 100%}#rpDialog .rp-tl2 .rp-tools{order:4}'
		// the speed and loop, opened, on their own line under it: the icons stay at the right edge
		+ '#rpDialog .rp-toolsrow{flex-wrap:wrap}#rpDialog .rp-speed{flex:1 1 100%;flex-wrap:wrap}'
		// the parameters wrap to a second line when they do not fit, every value whole (the time zone ran over Audio loss)
		+ '#rpDialog .rp-params{flex-wrap:wrap}#rpDialog .rp-params span{flex:0 0 auto}'
		+ '#rpDialog .rp-tl2>.rp-folder,#rpDialog .rp-tl2>.rp-tg{font-size:24px;line-height:1;padding:2px 3px;background:none;border:0;border-bottom:2px solid transparent;border-radius:0}'
		+ '#rpDialog .rp-tl2>.rp-tg.on{border-bottom-color:#d97a00}'
		// the lock and Share on the right edge of the tools row (owner 2026-11-03)
		+ '#rpDialog .rp-toolsrow .rp-tl2{flex:1 1 auto}#rpDialog .rp-tl2 .rp-tools{margin-left:auto}'
		+ '#rpDialog .rp-tg{width:auto;background:#2a2a2a;color:#fff;border:1px solid #555;border-radius:6px;padding:4px 9px;font-size:12px;cursor:pointer;white-space:nowrap}'
		+ '#rpDialog .rp-tg.on{border-color:#d97a00}'
		+ '#rpDialog.rp-leaving .rp-box{opacity:.35;pointer-events:none}#rpDialog.rp-leaving .rp-opts{opacity:.35;pointer-events:none}'
		+ '#rpDialog .rp-leavemsg{position:fixed;left:50%;top:40%;transform:translate(-50%,-50%);background:#1b1b1b;color:#fff;border:1px solid #d97a00;border-radius:10px;padding:14px 18px;font-size:16px;z-index:1002;max-width:85%;text-align:center;box-shadow:0 4px 18px rgba(0,0,0,.5)}'
		+ '#rpDialog .rp-leavebtns{display:flex;justify-content:center;gap:10px;margin-top:12px}'
		+ '#rpDialog .rp-leavebtns button{width:auto;min-width:90px;padding:8px 16px;border-radius:16px;border:1px solid #fff;background:#2a2a2a;color:#fff;font-weight:600;font-size:15px;cursor:pointer}'
		+ '#rpDialog .rp-vol{display:flex;align-items:center;gap:6px;margin:0 4px 2px;flex:0 0 auto}#rpDialog .rp-tl2 .rp-vol{order:3;margin:0}'
		+ '#rpDialog .rp-vol button{width:auto;background:#2a2a2a;color:#fff;border:1px solid #555;border-radius:6px;padding:6px 9px;cursor:pointer;font-size:14px}'
		+ '#rpDialog .rp-vol button:hover{border-color:#d97a00}#rpDialog .rp-vol button.on{background:#c62828;border-color:#c62828}'
		+ '#rpDialog .rp-vollevel{color:#bbb;font-size:12px;min-width:3em}'
		+ '#rpDialog .rp-sinfo,#rpDialog .rp-stime,#rpDialog .rp-params .rp-dcell{display:none}'
		+ '#rpDialog .rp-bigconf{display:flex;align-items:baseline;gap:8px;margin:2px 0 6px}#rpDialog .rp-bigconf small{color:#555;font-size:14px}#rpDialog .rp-bigconf b{font-size:34px;line-height:1}'
		+ '#rpDialog .rp-sppage{margin-left:auto;align-self:center;display:inline-flex;padding:4px;border-radius:6px}#rpDialog .rp-sppage:hover{background:#eee}#rpDialog .rp-sppage{gap:6px;align-items:center;color:#333;text-decoration:none;font-size:14px;border:1px solid #ccc}#rpDialog .rp-sppage img{width:22px;height:22px}#rpDialog .rp-spcell{display:none}#rpDialog .rp-params i{font-style:normal}#rpDialog .rp-lph{display:none}'
		+ '#rpDialog .rp-params{display:flex;flex-wrap:nowrap;gap:5px;margin:0 4px 6px;color:#fff;min-width:0}'
		+ '#rpDialog .rp-params span{display:flex;flex-direction:column;background:#2a2a2a;border-radius:6px;padding:4px 7px;flex:1 1 auto;min-width:0}'
		+ '#rpDialog .rp-params small{color:#aaa;font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#rpDialog .rp-params b{font-size:14px;white-space:nowrap}'
		+ '#rpDialog .rp-params b small.rp-min{display:inline;font-size:11px;color:#bbb;font-weight:normal}#rpDialog .rp-params span{flex:0 0 auto}#rpDialog .rp-params .rp-pr1{margin-left:auto}#rpDialog .rp-params .rp-grp{margin-left:9px}#rpDialog .rp-params .rp-pr{align-items:flex-end}'
		+ '#rpDialog .rp-close{position:absolute;top:6px;right:8px;width:auto;min-width:32px;min-height:32px;background:none;border:none;color:#fff;font-size:22px;cursor:pointer}'
		+ '#rpDialog .rp-side{flex:0 0 270px;background:#fff;color:#000;border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:7px;text-align:left;font-size:13px;margin-top:26px}'
		+ '#rpDialog .rp-now{font-size:12px;color:#444}'
		+ '#rpDialog .rp-opt{display:flex;align-items:center;gap:10px;width:100%;text-align:left;padding:6px 8px;border-radius:8px;border:1px solid #ccc;background:#fff;color:#000;cursor:pointer;font-size:13px;line-height:1.3}'
		+ '#rpDialog .rp-opt:hover,#rpDialog .rp-opt:focus{border-color:#d97a00;background:#fff7ec;outline:none}'
		+ '#rpDialog .rp-opt.current{border:2px solid #2b5e22}'
		+ '#rpDialog .rp-ico{flex:0 0 30px;height:30px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;font-size:17px;font-weight:bold}'
		+ '#rpDialog .rp-opt b{display:block}#rpDialog .rp-opt .rp-txt{font-size:11.5px;color:#444}#rpDialog .rp-key{margin-left:auto;font-size:11px;color:#888;border:1px solid #ccc;border-radius:4px;padding:0 5px}'
		+ '#rpDialog .rp-nav{display:flex;justify-content:space-between;gap:6px;margin-top:4px}'
		+ '#rpDialog .rp-nav button{flex:1;width:auto;padding:5px 8px;border-radius:14px;border:1px solid #2b5e22;background:#fff;color:#2b5e22;font-weight:600;cursor:pointer}'
		+ '#rpDialog .rp-nav button:disabled{opacity:.35;cursor:default}'
		+ '#rpDialog .rp-msg{font-size:12px;color:#2b5e22;min-height:1.2em}#rpDialog .rp-msg:empty{display:none}'
		// the hearing aid on (owner 2026-11-04): a second scale over the right edge of the picture, where each row is heard
		+ '#rpDialog .rp-player{position:relative}#rpDialog .rp-hearscale{position:absolute;pointer-events:none;z-index:3;width:64px}'
		+ '#rpDialog .rp-hearscale span{position:absolute;right:2px;font-size:10px;white-space:nowrap;color:#fff;background:rgba(217,122,0,.9);padding:0 4px;border-radius:3px;line-height:14px}'
		+ '#rpDialog .rp-tools{display:inline-flex;align-items:center;gap:10px}#rpDialog .rp-tools img{width:24px;height:24px;cursor:pointer}'
		+ '#rpDialog .rp-tools img:hover{transform:scale(1.15)}#rpDialog .rp-tools img{filter:brightness(0) invert(1)}'
		+ '#rpDialog .rp-tg .rp-eq{display:block;width:24px;height:24px}'  // audio settings: three level sliders (owner 2026-11-07)
		+ '#rpDialog .rp-tools .rp-tmute{display:none;background:none;border:0;padding:0 2px;font-size:22px;line-height:1;cursor:pointer;min-width:28px;min-height:28px}'
		+ '#rpDialog .rp-spnav .rp-skip,#rpDialog .rp-mspnav .rp-skip{flex:1 1 auto;justify-content:center;text-align:center;line-height:1.1;white-space:nowrap}#rpDialog .rp-spnav button,#rpDialog .rp-mspnav button{white-space:nowrap}#rpDialog .rp-spnav .rp-skipbox,#rpDialog .rp-mspnav .rp-skipbox{width:18px;height:18px;margin:3px}#rpDialog .rp-skip{min-height:24px}#rpDialog .rp-mspnav .rp-skip{color:#ddd;font-size:11px}'
		+ '#rpDialog .rp-delete{margin-top:8px;width:100%;padding:7px;border-radius:8px;border:1px solid #c62828;background:#fff;color:#c62828;font-weight:600;cursor:pointer}'
		+ '#rpDialog .rp-delete:hover{background:#c62828;color:#fff}'
		+ '#rpDialog.notmode .rp-side>.rp-delete{order:1}'  // Change species: still the last button of the panel
		+ '#rpDialog .rp-not{display:none;flex-direction:column;gap:6px}#rpDialog.notmode .rp-not{display:flex}#rpDialog.notmode .rp-main{display:none}'
		+ '#rpDialog .rp-not h4{margin:2px 0;font-size:14px}#rpDialog .rp-sub{font-size:11.5px;color:#555;margin-top:4px}'
		+ '#rpDialog .rp-alt{display:flex;justify-content:space-between;align-items:center;gap:6px;width:100%;text-align:left;padding:5px 8px;border-radius:7px;border:1px solid #ccc;background:#fff;color:#000;cursor:pointer;font-size:12.5px}'
		+ '#rpDialog .rp-alt:hover{border-color:#d97a00;background:#fff7ec}#rpDialog .rp-alt i{color:#555}#rpDialog .rp-alt small{color:#666;white-space:nowrap}'
		+ '#rpDialog .rp-alt.far{opacity:.6}#rpDialog .rp-alts .rp-wait{font-size:12px;color:#666}'
		+ '#rpDialog .rp-search{width:100%;padding:5px 7px;font-size:12.5px;border:1px solid #bbb;border-radius:6px;box-sizing:border-box}'
		+ '#rpDialog .rp-causes{display:flex;flex-wrap:wrap;gap:5px}#rpDialog .rp-cause{width:auto;padding:4px 8px;border-radius:12px;border:1px solid #c62828;background:#fff;color:#c62828;font-size:12px;cursor:pointer}'
		+ '#rpDialog .rp-cause:hover{background:#c62828;color:#fff}#rpDialog .rp-quick{display:flex;flex-wrap:wrap;gap:4px;align-items:center;margin-top:6px}#rpDialog .rp-quick .rp-cause{padding:3px 7px;font-size:11px}#rpDialog .rp-quick small{color:#c62828;font-weight:600}#rpDialog .rp-qother{width:auto;padding:3px 7px;border-radius:12px;border:1px solid #c62828;background:#fff;color:#c62828;font-size:11px;cursor:pointer}#rpDialog .rp-qother:hover{background:#c62828;color:#fff}#rpDialog .rp-batch{font-size:12px;display:flex;gap:6px;align-items:flex-start}'
		+ '#rpDialog .rp-back{width:auto;align-self:flex-start;padding:4px 12px;border-radius:12px;border:1px solid #2b5e22;background:#fff;color:#2b5e22;cursor:pointer;font-weight:600}'
		+ '#rpDialog .rp-toolsrow{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:6px 4px 0}'
		+ '#rpDialog .rp-speed{display:flex;gap:6px}#rpDialog .rp-speed button{width:auto;white-space:nowrap;background:#2a2a2a;color:#fff;border:1px solid #555;border-radius:6px;padding:4px 9px;cursor:pointer;font-size:12px}'
		+ '#rpDialog .rp-speed button.on{background:#2b5e22;border-color:#2b5e22}'
		+ '#rpDialog .rp-rates{display:inline-flex;margin-left:4px}#rpDialog .rp-rates button{border-radius:0;margin-left:-1px}'
		+ '#rpDialog .rp-rates button:first-child{border-radius:6px 0 0 6px}#rpDialog .rp-rates button:last-child{border-radius:0 6px 6px 0}'
		+ '#rpDialog .rp-player img.rp-crop{margin-top:-2.48%}'
		// the play bar below the spectrogram, never over it (owner 2026-10-31: it hid an important part of the picture);
		// always shown, so the picture does not move when it appears
		+ '#rpDialog .rp-player .cap-controls{position:static!important;display:flex!important;height:32px!important;box-sizing:border-box;background:#1e1e1e!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important}'
		+ '#rpDialog .rp-player .cap-indicator{bottom:32px!important}'
		+ '#rpDialog .rp-spec{display:flex;align-items:center;gap:6px;color:#bbb;font-size:12px;flex-wrap:wrap}'
		+ '#rpDialog .rp-spec select,#rpDialog .rp-spec input{background:#2a2a2a;color:#fff;border:1px solid #555;border-radius:6px;padding:3px 5px;font-size:12px;min-height:26px;box-sizing:border-box}'
		+ '#rpDialog .rp-spec label{font-weight:normal;font-size:12px;color:#bbb;display:flex;align-items:center;gap:4px;margin:0}#rpDialog .rp-spec input[data-k]{width:4.4em}#rpDialog .rp-spec input[data-r],#rpDialog .rp-spec .rp-sv{display:none}#rpDialog .rp-spec button{width:auto;background:#2a2a2a;color:#fff;border:1px solid #555;border-radius:6px;padding:3px 8px;cursor:pointer;font-size:12px}'
		+ '#rpDialog .rp-tl2{display:flex;align-items:center;gap:10px;flex-wrap:wrap}'
		+ '#rpDialog .rp-keys{color:#999;font-size:11.5px;margin:6px 4px 0}#rpDialog .rp-keys kbd{background:#2a2a2a;border:1px solid #555;border-radius:4px;padding:0 4px;color:#ddd;font-family:inherit}'
		+ '#rpDialog .rp-prog small{color:#444;font-size:12px}#rpDialog .rp-bar{display:flex;gap:1px;height:9px;margin-top:3px;background:#fff;border:1px solid #9e9e9e;border-radius:2px;box-sizing:content-box}#rpDialog .rp-bar.dense{gap:0}'
		// the bar white with a grey frame, a detection not reviewed yet shows it (owner 2026-11-08: with 500 detections the
		// 1 px gaps took the whole width and the dialog's black showed through)
		+ '#rpDialog .rp-bar i{flex:1 1 0;min-width:0;background:transparent;border-radius:1px;cursor:pointer}'
		+ '#rpDialog .rp-bar i.yes{background:#2e7d32}#rpDialog .rp-bar i.no{background:#c62828}#rpDialog .rp-bar i.unsure{background:#9e9e9e}'
		+ '#rpDialog .rp-bar i.cur{box-shadow:0 0 0 2px #d97a00;position:relative;z-index:1}'
		+ '#rpDialog .rp-skip{font-size:12px;display:flex;gap:6px;align-items:center;color:#333}'
		// 24 px touch targets (WCAG 2.5.8, 2026-10-23 run 3): the skip box with its spacing, the spectrogram reset button
		+ '#rpDialog .rp-skipbox{width:18px;height:18px;margin:3px}#rpDialog .rp-spec button.rp-specreset{min-height:26px;min-width:28px}'
		+ '#rpDialog .rp-undo{width:auto;margin-left:6px;padding:1px 9px;border-radius:10px;border:1px solid #2b5e22;background:#2b5e22;color:#fff;cursor:pointer;font-size:12px}'
		+ '@media (max-width:800px){#rpDialog .rp-params{flex-wrap:wrap}#rpDialog .rp-box{flex-direction:column;width:100%;max-height:100%;border-radius:0;padding:8px 8px 96px}'
		+ '#rpDialog .rp-side{flex:0 0 auto;margin-top:0}#rpDialog .rp-keys{display:none}#rpDialog .rp-toolsrow{flex-wrap:wrap}'
		// phone: no File (the folder opens the viewer's file manager, a desktop thing, owner 2026-11-06); the palette's numbers
		// as sliders on a row of their own under the palette list (owner: two rows), each with its name and value above it
		+ '#rpDialog .rp-folder{display:none}#rpDialog .rp-spec select{flex:1 1 auto;min-width:0;order:0}#rpDialog .rp-spec .rp-specreset{order:1}#rpDialog .rp-spec .rp-sf{order:2;flex:1 1 30%;min-width:0;display:grid;grid-template-columns:1fr auto;gap:0 4px}#rpDialog .rp-spec input[data-k]{display:none}#rpDialog .rp-spec .rp-st{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
		+ '#rpDialog .rp-spec input[data-r]{display:block;grid-column:1/-1;grid-row:2;width:100%;min-height:28px;margin:0;padding:0;border:0;background:none;accent-color:#d97a00}#rpDialog .rp-spec .rp-sv{display:block;grid-area:1/2;text-align:right;color:#fff;font-weight:600}'
		// phone: only Conf., Manual Conf., Prob. and Min. Prob. (owner 2026-10-18)
		+ '#rpDialog .rp-params .rp-pr{display:none}#rpDialog .rp-params span{flex:1 1 0}'
		+ '#rpDialog:not(.show-audio) .rp-vol{display:none}'
		+ '#rpDialog .rp-box{padding-bottom:150px}#rpDialog .rp-side .rp-nav:not(.rp-spnav),#rpDialog .rp-side>.rp-delete{display:none}'
		+ '#rpDialog .rp-opts{flex-wrap:wrap}#rpDialog .rp-mbar{display:flex;flex:0 0 100%;gap:6px}#rpDialog .rp-mspnav{display:none;order:2}#rpDialog .rp-mspnav.on{display:flex}'
		// the species buttons only in the fixed bar; the progress on top of it
		+ '#rpDialog .rp-side .rp-spnav{display:none}#rpDialog .rp-opts>.rp-prog{flex:0 0 100%;order:-1;margin:0 0 2px;display:flex;align-items:center;gap:8px}#rpDialog .rp-opts>.rp-prog small{color:#ddd;white-space:nowrap;font-weight:600}#rpDialog .rp-opts>.rp-prog .rp-bar{flex:1 1 auto;margin-top:0}'
		// Previous / Next species right under the progress, above the answers (owner 2026-10-25); Previous / Ignore / Next last
		+ '#rpDialog .rp-opts .rp-mbar.rp-mspnav{order:0;margin-bottom:2px}'
		+ '#rpDialog .rp-mbar button{flex:1 1 0;width:auto;padding:7px 4px;border-radius:14px;border:1px solid #888;background:#2a2a2a;color:#fff;font-size:13px;font-weight:600;cursor:pointer}'
		+ '#rpDialog .rp-mbar button:disabled{opacity:.35}#rpDialog .rp-mbar .rp-mdel{border-color:#c62828;color:#ff8a80}'
		// phone: the answers become a bar of big buttons fixed at the bottom of the screen
		+ '#rpDialog .rp-opts{position:fixed;left:0;right:0;bottom:0;display:flex;gap:6px;padding:8px;background:#1b1b1b;z-index:1001}'
		+ '#rpDialog .rp-opts .rp-opt{flex:1 1 0;flex-direction:column;justify-content:center;gap:4px;padding:8px 2px;text-align:center;font-size:12px}'
		+ '#rpDialog .rp-opts .rp-txt,#rpDialog .rp-opts .rp-key,#rpDialog .rp-side>.rp-bigconf{display:none}#rpDialog .rp-opts .rp-mbar{order:1}#rpDialog .rp-params .rp-lw{display:none}#rpDialog .rp-params .rp-lph{display:inline}#rpDialog .rp-params .rp-spcell{display:flex;flex:0 0 auto;flex-direction:column;align-items:center;justify-content:center;gap:2px;background:#2a2a2a;border-radius:6px;padding:4px 8px;color:#fff;text-decoration:none}#rpDialog .rp-spcell img{filter:invert(1);width:18px;height:18px}#rpDialog .rp-spcell small{font-size:10.5px;color:#ddd}#rpDialog .rp-opts .rp-ico{flex:0 0 38px;width:38px;height:38px;font-size:21px}'
		// the four main answers smaller (owner 2026-10-25: they took a third of the screen): a small icon over a short label
		+ '#rpDialog .rp-opts > .rp-opt{gap:2px;padding:4px 2px;font-size:11px;line-height:1.15}#rpDialog .rp-opts > .rp-opt .rp-ico{flex:0 0 24px;width:24px;height:24px;font-size:14px}'
		// Previous / No / Ignore / Next / Skip larger (owner 2026-11-03), Close under them, the pull handle on top: pull the
		// player down to close it
		+ '#rpDialog .rp-opts .rp-mbar:not(.rp-mspnav) button{padding:13px 4px;font-size:15.5px;border-radius:16px}'
		// No / Ignore on a row of its own above Previous / Next, as on a desktop (owner 2026-11-07)
		+ '#rpDialog .rp-opts .rp-mbar:not(.rp-mspnav){flex-wrap:wrap}#rpDialog .rp-opts .rp-mbar .rp-mdel{order:-1;flex:0 0 100%}'
		// phone only: Yes before Review later (owner 2026-11-07)
		+ '#rpDialog .rp-opts .rp-opt[data-v=unsure]{order:1}#rpDialog .rp-opts .rp-mbar:not(.rp-mspnav){order:2}'
		// the bottom buttons on white like the answers, and the folder / palette / audio icons the size of lock and share
		// (owner 2026-11-03)
		+ '#rpDialog .rp-opts .rp-mbar button,#rpDialog .rp-opts .rp-mclose{background:#fff!important;color:#000!important;border-color:#ccc!important}'
		+ '#rpDialog .rp-opts .rp-mbar .rp-mdel{color:#c62828!important;border-color:#c62828!important}'
		+ '#rpDialog .rp-opts .rp-mclose{display:block;order:3;flex:0 0 100%;width:100%;margin:2px 0 0;padding:9px 4px;border-radius:16px;border:1px solid #888;background:#2a2a2a;color:#fff;font-size:14px;font-weight:600;cursor:pointer}'
		// one height for every button of the bar, the species row, No / Ignore, Previous / Next and Close (owner 2026-11-07)
		+ '#rpDialog .rp-opts .rp-mbar button,#rpDialog .rp-opts .rp-mclose{box-sizing:border-box;height:38px;padding:0 4px;font-size:14px;line-height:1.1;border-radius:16px;white-space:nowrap}'
		+ '#rpDialog .rp-grab{display:flex;justify-content:center;padding:2px 0 8px;margin:-4px 40px 0;touch-action:none;cursor:grab}#rpDialog .rp-grab i{width:56px;height:5px;border-radius:3px;background:#777}'
		+ '#rpDialog .rp-box{transition:transform .18s ease}#rpDialog .rp-box.rp-pulling{transition:none}'
		+ '#rpDialog.notmode .rp-opts{display:none}'
		// phone: the side panel is empty outside Change species (its parts live in the fixed bar): no white strip (owner 2026-11-01)
		+ '#rpDialog:not(.notmode) .rp-side{background:none;padding:0;margin:0;border:0;box-shadow:none;min-height:0}'
		// phone: one piece the height of the screen, never a scroll (owner 2026-11-01): the spectrogram takes what is left and
		// shrinks, whole (contain), when the folded settings open; Change species keeps its own scroll
		+ '#rpDialog:not(.notmode) .rp-box{box-sizing:border-box;height:100vh;height:100dvh;max-height:100vh;max-height:100dvh;overflow:hidden}'
		+ '#rpDialog:not(.notmode) .rp-left{display:flex;flex-direction:column;flex:1 1 auto;min-height:0}'
		+ '#rpDialog:not(.notmode) .rp-player,#rpDialog:not(.notmode) .rp-player .custom-audio-player,#rpDialog:not(.notmode) .rp-player .custom-audio-player>div{display:flex;flex-direction:column;flex:0 1 auto;min-height:0}'
		+ '#rpDialog:not(.notmode) .rp-player img{flex:0 1 auto;min-height:0;height:auto;max-height:100%;object-fit:contain}}'
		// desktop the same (owner 2026-11-01): one dark piece without a scroll, the side panel on the dark of the player, the
		// spectrogram shrinking whole to fit the window
		// desktop: the answers, Previous / Next and No / Ignore at the bottom of the panel (owner 2026-11-06)
		+ '#rpDialog.notmode .rp-side>.rp-nav:not(.rp-spnav){display:none}'
		+ '@media (max-width:800px){#rpDialog .rp-side>.rp-dskip{display:none}}'
		// the phone's long labels wrap instead of the ellipsis (test run 7: "Prob. at the locati…" at 360-375 px)
		+ '@media (max-width:800px){#rpDialog .rp-params small{white-space:normal;overflow:visible;text-overflow:clip}}'
		+ '@media (min-width:801px){#rpDialog .rp-side>.rp-dskip{justify-content:center;margin:6px 0 2px}#rpDialog .rp-spnav .rp-skip{display:none}#rpDialog .rp-side>.rp-spnav.noq{display:none}'
		// the names (common, scientific, English) right above the date and Skip reviewed, Conf. and Species card stay on top
		// (owner 2026-11-17)
		+ '#rpDialog:not(.notmode) .rp-side>.rp-sinfo{margin-top:auto}}'
		+ '@media (min-width:801px){#rpDialog .rp-tl2{position:relative}#rpDialog .rp-tl2 .rp-vol{position:absolute;top:0;left:50%;transform:translateX(-50%)}}'
		// phone: the volume on a centred row of its own under the icons (they keep their place when Audio opens it)
		+ '@media (max-width:800px){#rpDialog .rp-tl2 .rp-vol{order:6;flex:1 1 100%;justify-content:center}'
		+ '#rpDialog .rp-tl2{position:relative}#rpDialog .rp-toolsrow .rp-tl2 .rp-tskip{display:flex;position:absolute;top:0;left:50%;transform:translateX(-50%);height:32px;margin:0;color:#ddd;white-space:nowrap}'
		+ '#rpDialog .rp-mspnav .rp-skip{display:none}#rpDialog .rp-mspnav.noq{display:none}#rpDialog .rp-tools .rp-tmute{display:inline-block}}'
		+ '@media (min-width:801px){#rpDialog .rp-side{background:#1b1b1b;color:#fff;border:1px solid #333}#rpDialog .rp-side .rp-prog small,#rpDialog .rp-side .rp-skip,#rpDialog .rp-side .rp-bigconf small,#rpDialog .rp-side .rp-bigconf b{color:#fff}'
		+ '#rpDialog .rp-side .rp-sppage{background:#2a2a2a;color:#fff;border-color:#555}#rpDialog .rp-side .rp-sppage img{filter:invert(1)}'
		+ '#rpDialog .rp-title .rp-when,#rpDialog .rp-title .rp-sci{visibility:hidden}#rpDialog .rp-sinfo{display:block;margin:0 0 8px;line-height:1.3}#rpDialog .rp-stime{display:block;text-align:center;font-size:20px;font-weight:600;color:#fff;margin:6px 0 0}#rpDialog .rp-params .rp-dcell{display:flex}#rpDialog .rp-scom{font-size:18px;font-weight:600;color:#fff}#rpDialog .rp-ssci{font-style:italic;font-size:14px;color:#ddd}#rpDialog .rp-sen{font-size:14px;color:#bbb}'
		+ '#rpDialog:not(.notmode) .rp-box{overflow:hidden}'
		+ '#rpDialog:not(.notmode) .rp-left{display:flex;flex-direction:column;min-height:0}'
		+ '#rpDialog:not(.notmode) .rp-player,#rpDialog:not(.notmode) .rp-player .custom-audio-player,#rpDialog:not(.notmode) .rp-player .custom-audio-player>div{display:flex;flex-direction:column;flex:0 1 auto;min-height:0}'
		+ '#rpDialog:not(.notmode) .rp-player img{flex:0 1 auto;min-height:0;height:auto;max-height:100%;object-fit:contain}}';
	document.head.appendChild(st);
}

// Curation queue (owner 2026-10-18): the Curation page keeps its species list in the order shown (sessionStorage
// rp_queue, see curation.php). In review mode (views.php?view=Species&sci=...&review=1) the player goes on to the next
// species of that list when the last detection of this one has its answer — after delay ms with a "Stay" button in
// msgEl, at once when delay is 0. Returns false when there is no next species.
var rpQueueTimer = null, rpLeaveRestore = null;
// The answers still on their way to the station (rpRequest POST): a page change waits for them, up to 20 s, else the
// browser cancels them and they are lost without a word (2026-11-16 review 3: in review mode the next species opened
// 60 ms to 1.5 s after the last answer, so on a slow link or a busy station the last answers never arrived, and a
// refusal of one was never seen). A save that fails meanwhile (rpFailedAt) keeps the page, its message in sight.
var rpInFlight = 0, rpFailedAt = 0;
function rpNavigate(url) {
	var t0 = Date.now();
	clearTimeout(rpQueueTimer);
	(function go() {
		if (rpFailedAt >= t0) return;
		if (rpInFlight > 0 && Date.now() - t0 < 20000) { rpQueueTimer = setTimeout(go, 150); return; }
		rpLeaveRestore = null;
		location.href = url;
	})();
}
// dir -1 = the previous species (a species with nothing left to review is then skipped backwards, &dir=-1)
// species with nothing left to review (todo 0) are skipped here, not by opening their page (owner 2026-10-30: several
// species pages flashed by before the next sound)
function reviewQueueNeighbour(sci, dir) {
	var list = [];
	try { list = JSON.parse(sessionStorage.getItem('rp_queue') || '[]'); } catch (e) {}
	dir = dir || 1;
	for (var j = 0; j < list.length; j++) if (list[j].sci === sci) {
		for (var k = j + dir; k >= 0 && k < list.length; k += dir) if (list[k].todo !== 0) return list[k];
		return null;
	}
	return null;
}
// a species reviewed to the end (or with no audio left) leaves the queue's work: going back skips it too
function reviewQueueDone(sci, todo) {
	var list = [];
	try { list = JSON.parse(sessionStorage.getItem('rp_queue') || '[]'); } catch (e) {}
	list.forEach(function (x) { if (x.sci === sci) x.todo = todo || 0; });
	try { sessionStorage.setItem('rp_queue', JSON.stringify(list)); } catch (e) {}
}
// the change of species answers AT ONCE (owner 2026-10-18: a button with no visible effect looks frozen): the player is
// greyed out with "<why> — opening next species: X…"; after delay ms (or the next paint when 0) the page changes.
// With a delay the box offers Stay (and Undo when undoFn is given), which bring the player back.
function rpLeaveCancel() {
	clearTimeout(rpQueueTimer);
	if (rpLeaveRestore) rpLeaveRestore();
	rpLeaveRestore = null;
}
function reviewQueueNext(sci, delay, why, dir, undoFn) {
	dir = dir || 1;
	var next = reviewQueueNeighbour(sci, dir);
	if (!next) return false;
	var sp = next.com || next.sci;
	rpLeave((why ? why + ', ' : '') + (dir < 0 ? t('str_opening_previous_species', {name: sp}) : t('str_opening_next_species', {name: sp})),
		delay, undoFn, 'views.php?view=Species&sci=' + encodeURIComponent(next.sci) + '&review=1' + (dir < 0 ? '&dir=-1' : '') + rpSourceParams());
	return true;
}
// the source's frozen filters in the review mode address (period rvf / rvt / rvs, the moment drawn rvu, the location loc,
// rvb = the most confident first for every species, the eBird page's review, owner 2026-11-10;
// common.php validation_source): every species of the review lists the rows of the same table (owner 2026-11-02)
// the location the species page opens on: the one this page shows (?loc of review mode, else window.BS_LOC)
function rpLocParam() {
	var m = location.search.match(/[?&]loc=([^&]*)/);
	var v = m ? m[1] : (window.BS_LOC || '');
	return v ? '&loc=' + v : '';
}
function rpSourceParams() {
	return (location.search.match(/[?&](loc|rv[ftsub])=[^&]*/g) || []).map(function (p) { return '&' + p.slice(1); }).join('');
}
// review mode: the source counted more rows of this species than the page lists at a time (species_page.php, 500): the
// page opens again for the rest once the last one shown has its answer (the answered ones leave the list)
function reviewModeMore(item) {
	var h = document.getElementById('latest');
	if (!(reviewModeOn(item) && h && h.dataset.rvMore === '1')) return false;
	rpLeave(t('str_opening_the_next_detections_of_this_species'), 0, null, location.href.replace(/[?&]dir=-1/, ''));
	return true;
}
// the end of the list (owner 2026-10-22: the player stayed open on the last answer): the player greys out with the message,
// Stay / Undo for delay ms, then the page goes to url (review mode: back to the Validation table) or, with no url, the
// player closes on the table it was opened from
function rpLeave(text, delay, undoFn, url) {
	var dlg = document.getElementById('rpDialog');
	rpLeaveCancel();
	if (dlg) {
		var saved = Array.prototype.slice.call(dlg.querySelectorAll('button, select, input')).map(function (b) { return [b, b.disabled]; });
		dlg.classList.add('rp-leaving');
		dlg.querySelectorAll('audio').forEach(function (a) { a.pause(); });
		saved.forEach(function (x) { x[0].disabled = true; });
		var w = document.createElement('div');
		w.className = 'rp-leavemsg';
		var tx = document.createElement('div');
		tx.textContent = text;
		w.appendChild(tx);
		if (delay) {
			var bar = document.createElement('div');
			bar.className = 'rp-leavebtns';
			var mk = function (label, fn) { var b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.onclick = fn; bar.appendChild(b); };
			mk(t('str_stay'), function () { rpLeaveCancel(); });
			if (undoFn) mk(t('str_undo'), function () { rpLeaveCancel(); undoFn(); });
			w.appendChild(bar);
		}
		dlg.appendChild(w);
		rpLeaveRestore = function () {
			dlg.classList.remove('rp-leaving');
			w.remove();
			saved.forEach(function (x) { x[0].disabled = x[1]; });
		};
	}
	// 60 ms: the browser paints the box before the navigation starts
	rpQueueTimer = setTimeout(function () {
		if (url) { rpNavigate(url); return; }
		// the player's buttons were disabled while the message showed: enable them again before closing through × (a
		// disabled button ignores click(), the player stayed greyed out, owner 2026-10-22)
		if (rpLeaveRestore) rpLeaveRestore();
		rpLeaveRestore = null;
		var c = dlg && dlg.querySelector('.rp-close');
		if (c) c.click(); else if (dlg) dlg.remove();
	}, delay || 60);
}
// a list of its own on a review mode page ([data-review-own], e.g. a confidence band of the species page) is reviewed to its
// end and closes there: it never moves on to another species of the queue (owner 2026-12-15)
function reviewModeOn(item) {
	return /[?&]review=1/.test(location.search) && item && item.dataset.sci && !item.closest('[data-review-own]');
}
// review mode: is this species still unconfirmed in the Curation list (the first Yes then moves on to the next species,
// owner 2026-10-18: confirm the unseen species first; a confirmed species is reviewed to the end)
function reviewModeUnconfirmed(item) {
	if (!reviewModeOn(item)) return false;
	var list = [];
	try { list = JSON.parse(sessionStorage.getItem('rp_queue') || '[]'); } catch (e) {}
	var e = list.filter(function (x) { return x.sci === item.dataset.sci; })[0];
	return !!(e && !e.conf && reviewQueueNeighbour(item.dataset.sci, 1));
}
function reviewModeConfirmed(item, undoFn) {
	var list = [];
	try { list = JSON.parse(sessionStorage.getItem('rp_queue') || '[]'); } catch (e) {}
	list.forEach(function (x) { if (x.sci === item.dataset.sci) { x.conf = true; x.wasUnconf = true; } });
	try { sessionStorage.setItem('rp_queue', JSON.stringify(list)); } catch (err) {}
	return reviewQueueNext(item.dataset.sci, 1500, '\u2713 ' + t('str_species_confirmed'), 1, undoFn);
}
function reviewModeEnd(item, undoFn) {
	if (reviewModeMore(item)) return;
	if (reviewModeOn(item)) reviewQueueDone(item.dataset.sci);
	// Undo brings the species back into the queue's work
	var undo = undoFn && function () { reviewQueueDone(item.dataset.sci, 1); undoFn(); };
	if (reviewModeOn(item) && reviewQueueNext(item.dataset.sci, 1500, t('str_species_done'), 1, undo)) return;
	// closing goes through leave(): in review mode back to the Validation table, at the species just finished
	// the end of the list closes at once, no Stay / Undo (owner 2026-10-22)
	if (reviewModeOn(item)) {
		// Validation then says so in a notice (curation.php curationNothingLeft)
		try { sessionStorage.setItem('cur_done', '1'); } catch (e) {}
		rpLeave(t('str_that_was_the_last_species_of_help'), 0, null, null);
	}
	else rpLeave(t('str_that_was_closing_help'), 0, null, null);
}
// The return point of a review (owner 2026-11-01: every review comes back where it was called): a parameter of the call,
// opts.returnTo (a URL; default the page the review starts on), or data-review-return on an ancestor of the element. It is
// kept in sessionStorage 'rp_return' {url, state} while the review moves on (the next species in review mode), and leave()
// goes back to it when the player closes on another page. A review that continues on a new page (review mode) keeps the
// return point of the call that started it. opts.returnState (e.g. the species to scroll to) travels with it.
function rpReturnGet() { try { return JSON.parse(sessionStorage.getItem('rp_return') || 'null'); } catch (e) { return null; } }
function rpReturnSet(url, state) { try { sessionStorage.setItem('rp_return', JSON.stringify({url: url, state: state === undefined ? null : state})); } catch (e) {} }
function rpSamePage(url) {
	var a = document.createElement('a'); a.href = url;
	var clean = function (s) { return s.replace(/[?&](review|dir)=[^&]*/g, '').replace(/^&/, '?'); };
	return a.pathname === location.pathname && clean(a.search) === clean(location.search);
}
// closing: back to the return point when it is another page; true when the page is left
function rpReturnGo() {
	var r = rpReturnGet();
	try { sessionStorage.removeItem('rp_return'); } catch (e) {}
	if (r && r.url && !rpSamePage(r.url)) { rpNavigate(r.url); return true; }
	return false;
}
// THE entry point of every Review link or button in the interface (owner 2026-10-09: one code, no local variants):
// reviewDetection(this) from any element. Inside a review item ([data-ri]) it reviews that item's list; elsewhere the
// element's data-file (or the older call reviewDetection(file, this)) makes a one-detection item on the spot.
function reviewDetection(a, b, c) {
	var elem = (a && a.nodeType) ? a : b;
	var file = (a && a.nodeType) ? (elem.dataset.file || '') : a;
	var opts = (a && a.nodeType) ? (b && !b.nodeType ? b : null) : c;
	if (!elem.closest('[data-ri]')) {
		if (!file) return;
		var box = elem.closest('td, .gcard, .clip, tr') || elem.parentNode;
		var parts = file.split('/');
		box.dataset.ri = '1';
		box.dataset.file = file;
		box.dataset.clip = '/By_Date/' + file;
		box.dataset.label = (parts[1] ? parts[1].replace(/_/g, ' ') + ', ' : '') + (parts[0] || '');
	}
	openReviewPlayer(elem, opts);
}

// a short message at the bottom of the page (no dialog)
function rpToast(msg) {
	var b = document.createElement('div');
	b.textContent = msg;
	b.setAttribute('role', 'status');  // a screen reader hears it too (2026-11-16 review 3)
	b.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#333;color:#fff;padding:8px 14px;border-radius:8px;z-index:2000;max-width:90vw';
	document.body.appendChild(b);
	setTimeout(function () { b.remove(); }, 4000);
}
// a text put into innerHTML (species names from the model or the labels file, 2026-11-06 review)
// Floor / Range / Contrast of the palette: a number box on a desktop, a slider with its value on a phone (owner 2026-11-06:
// typing numbers on a phone is clumsy and the sliders matter more there); both carry the same value
function rpSpecField(k, text, min, max, step) {
	var a = ' min="' + min + '" max="' + max + '" step="' + step + '"';
	return '<label class="rp-sf"><span class="rp-st">' + text + '</span> <input type="number" data-k="' + k + '"' + a + '><input type="range" data-r="' + k + '"' + a + ' aria-label="' + rpEsc(text) + '"><b class="rp-sv"></b></label>';
}
function rpEsc(s) {
	return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
// One request helper of the player (2026-11-06, #68: a lost answer of the station left a wrong verdict on the page):
// o.ok(text) when the station answers 200 with the expected reply (o.expect(text), default any), else o.fail(kind, xhr)
// with kind 'auth' (401), 'reply' (another status or reply) or 'net' (no answer: error or o.timeout ms, default 20 s)
function rpRequest(method, url, o) {
	var x = new XMLHttpRequest(), done = false, post = method === 'POST';
	if (post) rpInFlight++;
	var end = function () { done = true; if (post) rpInFlight--; };
	var fail = function (kind) { if (done) return; end(); if (o.fail) o.fail(kind, x); };
	x.onload = function () {
		if (done) return;
		if (x.status === 200 && (!o.expect || o.expect(x.responseText))) { end(); if (o.ok) o.ok(x.responseText); }
		else fail(x.status === 401 ? 'auth' : 'reply');
	};
	x.onerror = function () { fail('net'); };
	x.ontimeout = function () { fail('net'); };
	x.open(method, url, true);
	x.timeout = o.timeout || 20000;
	x.send();
	return x;
}
// The list of a review is exactly what its source passed (owner 2026-11-02: "the review player must list exactly what the
// source table, filtered or not, passed"), the same rule for every source: the items ([data-ri]) of the list the clicked
// item belongs to ([data-review-list]), in the order shown, without those the page's filter hides (style display none
// on the item or on a parent inside the list: species search, chips; the pager's hidden pages stay, they are part of the
// list); an item outside any list (a Now card, a lone button) is a list of one. A list on another page (Validation ›
// Review) is rebuilt there from the source's frozen filters (rpSourceParams, common.php validation_source).
function rpSourceItems(start) {
	var scope = start.closest('[data-review-list]');
	if (!scope) return [start];
	return Array.prototype.slice.call(scope.querySelectorAll('[data-ri]')).filter(function (it) {
		if (it === start) return true;
		for (var n = it; n && n !== scope; n = n.parentElement) if (n.style.display === 'none' || n.hidden) return false;
		return true;
	});
}
function openReviewPlayer(el, opts) {
	var start = el.closest('[data-ri]');
	if (!start) return;
	// the return point: the call's, else data-review-return, else this page; a review mode page (reached from Validation
	// or the previous species) keeps the one already set by the call that started the review
	opts = opts || {};
	var retEl = el.closest('[data-review-return]');
	var ret = opts.returnTo || (retEl && retEl.dataset.reviewReturn) || '';
	// a list of its own on a review mode page closes on this page: the queue's return point stays for the page's review
	var ownList = /[?&]review=1/.test(location.search) && start.closest('[data-review-own]');
	if (ret) rpReturnSet(ret, opts.returnState);
	else if (!ownList && !(/[?&]review=1/.test(location.search) && rpReturnGet())) rpReturnSet(location.href, opts.returnState);
	var all = rpSourceItems(start);
	// detections without their audio on disk (data-gone, common.php) never enter the review (owner 2026-10-22): a click on
	// one starts at the next detection that has its audio
	var items = all.filter(function (it) { return it.dataset.gone !== '1'; });
	var idx = items.indexOf(start), answered = false;
	if (idx < 0) {
		var after = all.slice(all.indexOf(start) + 1).filter(function (it) { return it.dataset.gone !== '1'; })[0];
		idx = after ? items.indexOf(after) : items.length - 1;
	}
	if (!items.length) {
		// review mode: nothing with audio left in this species = on to the next one
		if (reviewModeOn(start)) reviewQueueDone(start.dataset.sci);
		if (reviewModeOn(start) && reviewQueueNext(start.dataset.sci, 0, null, 1)) return;
		rpToast(t('str_the_audio_of_this_detection_is_help'));
		return;
	}
	reviewPlayerStyle();
	// a player still open is taken down whole (2026-11-04 hardening): removing only its box left its keyboard and Back
	// handlers alive, so a key could answer the old, unseen detection
	if (window.rpDispose) window.rpDispose();
	var old = document.getElementById('rpDialog');
	if (old) old.remove();
	document.querySelectorAll('audio').forEach(function (a) { a.pause(); });
	// keyboard (2026-10-23 test run, WCAG 2.2): the player is a modal dialog; focus moves into it, Tab stays inside while
	// it is open and closing it gives the focus back to what opened it
	// focus goes back there on close (WCAG 2.4.3)
	var opener = document.activeElement && document.activeElement !== document.body ? document.activeElement : el;
	var d = document.createElement('div');
	d.id = 'rpDialog';
	d.setAttribute('role', 'dialog');
	d.setAttribute('aria-modal', 'true');
	d.setAttribute('aria-label', t('str_listen_and_review'));
	d.innerHTML = '<div class="rp-box"><div class="rp-grab" aria-hidden="true"><i></i></div><button type="button" class="rp-close" title="' + t('str_close_esc') + '" aria-label="' + t('str_close') + '">&times;</button>'
		+ '<div class="rp-left"><div class="rp-title"><div class="rp-when"></div>'
		+ '<div class="rp-tc"><div class="rp-com"></div></div>'
		+ '<div class="rp-tr"><div class="rp-sci"></div></div></div>'
		+ '<div class="rp-params"></div>'
		+ '<div class="rp-player"></div>'
		+ '<div class="rp-toolsrow"><div class="rp-tl2"><a class="rp-folder" target="_blank" title="" aria-label="' + t('str_file') + '">&#128194;</a>'
		+ '<button type="button" class="rp-tg" data-tg="spec" title="' + t('str_palette') + '" aria-label="' + t('str_palette') + '">&#127912;</button><button type="button" class="rp-tg" data-tg="audio" title="' + t('str_audio') + '" aria-label="' + t('str_audio') + '"><svg class="rp-eq" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M5 3v18M12 3v18M19 3v18"/><rect x="2.5" y="6" width="5" height="4" rx="1" fill="currentColor"/><rect x="9.5" y="14" width="5" height="4" rx="1" fill="currentColor"/><rect x="16.5" y="9" width="5" height="4" rx="1" fill="currentColor"/></svg></button>'
		// the volume in the middle of the row (owner 2026-11-06: it had a row of its own under it)
		+ '<div class="rp-vol"><button type="button" data-vol="down" title="' + t('str_volume_down') + '">&#128265;&minus;</button><button type="button" data-vol="up" title="' + t('str_volume_up') + '">&#128266;+</button>'
		+ '<button type="button" data-vol="mute" title="' + t('str_mute') + '">&#128263;</button><span class="rp-vollevel"></span></div>'
		// the purge lock and Share beside Audio (owner 2026-11-01); the hearing aid is the header's switch (owner 2026-11-04)
		// phone: Mute left of the lock (owner 2026-11-07); Audio (the level-slider icon) keeps the volume steps
		+ '<span class="rp-tools"><button type="button" class="rp-tmute" data-vol="mute" title="' + t('str_mute') + '" aria-label="' + t('str_mute') + '">&#128266;</button><img data-t="lock" src="images/unlock.svg" title="" alt="" role="button" tabindex="0" data-kbd="1"><img data-t="share" src="images/share.svg" title="' + t('str_share_whatsapp_telegram_e_mail') + '" alt="' + t('str_share') + '" role="button" tabindex="0" data-kbd="1"></span>'
		// phone: Skip reviewed centred on the lock's row (owner 2026-11-07); the species rows keep it on a desktop
		+ '<label class="rp-skip rp-tskip" title="' + t('str_next_previous_and_the_answers_help') + '"><input type="checkbox" class="rp-skipbox"> ' + t('str_skip_reviewed') + '</label>'
		+ '<span class="rp-spec" title="' + t('str_spectrogram_picture_remembered_help') + '"><select data-k="palette" aria-label="' + t('str_spectrogram_palette') + '">'
		+ [['turbo', t('str_turbo_blue_green_red')], ['inferno', t('str_inferno_black_red_yellow')],
			['roseus', t('str_roseus_black_violet_yellow')], ['soxheat', t('str_sox_heat_black_purple_orange_white')],
			['birdnet', t('str_classic_purple_red_orange')], ['viridis', t('str_viridis_dark_yellow')],
			['ocean', t('str_ocean_black_cyan')], ['grayscale', t('str_grayscale_black_white')]]
			.map(function (p) { return '<option value="' + p[0] + '">' + p[1] + '</option>'; }).join('')
		+ '</select>' + rpSpecField('floor', t('str_floor'), -120, -40, 5) + rpSpecField('range', t('str_range'), 30, 120, 5) + rpSpecField('contrast', t('str_contrast'), 0.5, 2, 0.1)
		+ '<button type="button" class="rp-specreset" title="' + t('str_back_to_the_stations_help') + '">&#8634;</button></span></div>'
		+ '<div class="rp-speed"><button type="button" data-sp="loop" title="' + t('str_repeat_only_the_detected_3_seconds') + '">&#10227; ' + t('str_loop_3_s') + '</button>'
		+ '<span class="rp-rates" title="' + t('str_playback_speed') + '">' + [0.5, 0.8, 1, 1.5, 2].map(function (r) { return '<button type="button" data-rate="' + r + '">' + (window.fmtNum ? window.fmtNum(r, r % 1 ? 1 : 0) : String(r)) + '&times;</button>'; }).join('') + '</span></div></div>'
		+ '<div class="rp-keys">' + t('str_keys') + ' <kbd>Y</kbd> ' + t('str_yes_lc') + ' | <kbd>N</kbd> ' + t('str_change_species_lc') + ' | <kbd>R</kbd> ' + t('str_review_later_lc') + ' | <kbd>C</kbd> ' + t('str_clear') + ' | <kbd>X</kbd> ' + t('str_ignore') + ' | '
		+ '<kbd>Z</kbd> ' + t('str_undo_lc') + ' | <kbd>\u2190</kbd> <kbd>\u2192</kbd> ' + t('str_previous_next') + ' | <kbd>Space</kbd> ' + t('str_play_pause_lc') + ' | <kbd>L</kbd> ' + t('str_loop') + ' | <kbd>Esc</kbd> ' + t('str_close_lc') + '</div></div>'
		// side panel (owner 2026-10-18): progress and the species row on top — visible on a phone without scrolling —, the
		// answers, then the clip tools (change species, protect, frequency shift) at the bottom
		+ '<div class="rp-side">'
		// Skip reviewed between Previous species and Next species (owner 2026-11-01); the row stays without them outside a
		// Curation review
		// the detection's confidence, large (owner 2026-10-22), beside it the species page (owner 2026-10-26); above the
		// answers, which sit at the bottom of the panel on a desktop (owner 2026-11-06)
		+ '<div class="rp-bigconf"><small>' + t('str_conf') + '</small><b></b>'
		+ '<a class="rp-sppage" href="#" target="_blank" rel="noopener" title="' + t('str_open_the_species_page') + '"><img src="images/species.svg" alt=""><span>' + t('str_species_card') + '</span></a></div>'
		// desktop (owner 2026-11-13): common name and scientific name under Conf. / Species card, one per line; the top
		// line over the cells keeps only the common name, centred (owner 2026-11-17: twice on purpose; a phone keeps the
		// whole top line); the date is a cell left of Conf., the time sits over Skip reviewed; under the scientific name the
		// model's English name (owner 2026-11-13)
		+ '<div class="rp-sinfo"><div class="rp-scom"></div><div class="rp-ssci"></div><div class="rp-sen"></div></div>'
		// desktop (owner 2026-11-06): the progress right above the answers, Skip reviewed right under them (on a phone the
		// progress moves into the answer bar and the species row is the bar's)
		// desktop: Skip reviewed above the detection list (owner 2026-11-07), no longer under the answers
		+ '<div class="rp-stime"></div>'
		+ '<label class="rp-skip rp-dskip" title="' + t('str_next_previous_and_the_answers_help') + '"><input type="checkbox" class="rp-skipbox"> ' + t('str_skip_reviewed') + '</label>'
		+ '<div class="rp-prog"><small class="rp-now"></small><div class="rp-bar"></div></div>'
		// Previous / Next species right above the answers (owner 2026-11-07)
		+ '<div class="rp-nav rp-spnav"><button type="button" data-spnav="-1" title="' + t('str_previous_species') + '">&#9664; ' + t('str_prev_sp') + '</button><label class="rp-skip" title="' + t('str_next_previous_and_the_answers_help') + '"><input type="checkbox" class="rp-skipbox"> ' + t('str_skip_reviewed') + '</label><button type="button" data-spnav="1" title="' + t('str_next_species') + '">' + t('str_next_sp') + ' &#9654;</button></div>'
		+ '<div class="rp-main"><div class="rp-opts">'
		+ '<div class="rp-mbar"><button type="button" data-nav="-1">&#9664; ' + t('str_previous') + '</button><button type="button" class="rp-mdel" title="' + t('str_not_a_bird_worth_keeping_the_help') + '">&#128683; ' + t('str_no_ignore') + '</button><button type="button" data-nav="1">' + t('str_next_skip') + ' &#9654;</button></div>'
		// Previous / Next species in the phone's fixed bar too (owner 2026-10-25: out of sight under it before)
		+ '<div class="rp-mbar rp-mspnav"><button type="button" data-spnav="-1" title="' + t('str_previous_species') + '">&#9664; ' + t('str_prev_sp') + '</button><label class="rp-skip" title="' + t('str_next_previous_and_the_answers_help') + '"><input type="checkbox" class="rp-skipbox"> ' + t('str_skip_reviewed') + '</label><button type="button" data-spnav="1" title="' + t('str_next_species') + '">' + t('str_next_sp') + ' &#9654;</button></div>'
		// phone: Close at the bottom of the fixed bar, in reach of the thumb (owner 2026-11-03, option 3)
		+ '<button type="button" class="rp-mclose">&#10005; ' + t('str_close') + '</button>'
		+ REVIEW_OPTS.map(function (o) {
				return '<button type="button" class="rp-opt" data-v="' + o[0] + '"><span class="rp-ico" style="background:' + o[2] + '">' + o[1] + '</span>'
					+ '<span><b>' + o[3] + '</b>' + (o[4] ? '<span class="rp-txt">' + o[4] + '</span>' : '') + '</span><span class="rp-key">' + o[5] + '</span></button>';
			}).join('')
		// Human and Noise left the answers (owner 2026-11-03): they stay as causes in Change species
		+ '</div>'
		// a screen reader hears the saved / not saved messages (2026-11-06 review)
		+ '<div class="rp-msg" aria-live="polite"></div>'
		+ '</div>'
		// desktop: No / Ignore under the answers, Previous / Next under it (owner 2026-11-07)
		+ '<button type="button" class="rp-delete" title="' + t('str_not_a_bird_worth_keeping_the_help') + '">&#128683; ' + t('str_no_ignore') + '</button>'
		+ '<div class="rp-nav"><button type="button" data-nav="-1">&#9664; ' + t('str_previous') + '</button><button type="button" data-nav="1">' + t('str_next_skip') + ' &#9654;</button></div>'
		+ '<div class="rp-not"><h4>' + t('str_change_species_which_was_it') + '</h4>'
		// the causes first (owner 2026-10-22): shown at once, they no longer move down when the model's species arrive
		+ '<div class="rp-sub">' + t('str_reject_it_with_the_cause') + '</div>'
		+ '<label class="rp-batch"><input type="checkbox" class="rp-batchbox"> <span class="rp-batchtxt"></span></label>'
		+ '<div class="rp-causes">'
		+ REVIEW_CAUSES.map(function (c) { return '<button type="button" class="rp-cause" data-r="' + c[0] + '">' + c[1] + '</button>'; }).join('') + '</div>'
		+ '<div class="rp-sub">' + t('str_or_one_of_the_species_the_help') + '</div><div class="rp-alts"></div>'
		+ '<input type="search" class="rp-search" placeholder="' + t('str_or_search_any_species') + '" aria-label="' + t('str_or_search_any_species') + '"><div class="rp-found"></div>'
		+ '<button type="button" class="rp-back">&#9664; ' + t('str_back') + '</button></div>'
		+ '</div></div>';
	document.body.appendChild(d);

	// the answer is the item's own data-verdict (review_item_attrs); a lone Review button outside any list is the fallback
	function verdictOf(item) {
		if (item.dataset.verdict !== undefined) return item.dataset.verdict;
		var b = item.querySelector('button.validatebtn');
		var m = b ? b.className.match(/\bv-(\w+)/) : null;
		return m && m[1] !== 'none' ? m[1] : '';
	}
	function toolIcons(item) {
		var lk = d.querySelector('[data-t=lock]');
		var locked = item.dataset.locked === '1';
		lk.src = locked ? 'images/lock.svg' : 'images/unlock.svg';
		lk.title = lk.alt = locked ? t('str_protected_from_the_disk_purge_help') : t('str_protect_this_clip_from_the_disk_help');
	}
	function show(i, msg) {
		d.querySelector('.rp-batchbox').checked = false;  // "the whole hour" belongs to the detection it was ticked on
		idx = i;
		armAt = Date.now();
		var item = items[i];
		// title: date and time on the left, common name centred, scientific name on the right (owner 2026-10-18: no
		// English name — one line less on the phone)
		var lab = (item.dataset.label || '').split(', ');
		d.querySelector('.rp-when').textContent = item.dataset.when || lab[1] || '';
		d.querySelector('.rp-com').textContent = item.dataset.com || lab[0] || '';
		d.querySelector('.rp-sci').textContent = item.dataset.sci || '';
		var when = d.querySelector('.rp-when').textContent.split(' ');
		// the date of the detection with its time (owner 2026-11-17: "faltou a data do registro"); the Date cell stays
		d.querySelector('.rp-stime').textContent = when.filter(Boolean).join(' ');
		d.querySelector('.rp-scom').textContent = d.querySelector('.rp-com').textContent;
		d.querySelector('.rp-ssci').textContent = item.dataset.sci || '';
		d.querySelector('.rp-sen').textContent = item.dataset.en || '';
		// File (owner 2026-10-18): the clip's folder in the station File Manager (new tab), filtered on "<clip name>.*" —
		// the audio file and its spectrogram picture
		var dir = item.dataset.dir || ((window.BS_BY_DATE || '') + '/' + (item.dataset.file || '').split('/').slice(0, 2).join('/'));
		var base = (item.dataset.file || '').split('/').pop().replace(/\.[^.]+$/, '') + '.*';
		var fl = d.querySelector('.rp-folder');
		// over SFTP in the viewer's own file manager (owner 2026-10-23: no web file manager); dir is the full path
		// no SFTP address for this viewer (only an admin is told the login and port, 2026-11-16 review 4): no link
		fl.hidden = !window.BS_SFTP;
		fl.href = (window.BS_SFTP || '') + dir.split('/').map(encodeURIComponent).join('/');
		fl.removeAttribute('target');
		fl.title = t('str_opens_the_clips_folder_in_your_help');
		// analysis settings of this detection, under the spectrogram
		var params = {};
		try { params = JSON.parse(item.dataset.params || '{}'); } catch (e) {}
		d.querySelector('.rp-bigconf b').textContent = params['Conf.'] || '-';
		d.querySelectorAll('.rp-sppage').forEach(function (a) { a.href = 'views.php?view=Species&sci=' + encodeURIComponent(item.dataset.sci || '') + rpLocParam(); });
		// the top cells (owner 2026-10-26): Conf. and Prob. on the left, each with its minimum inside (the manual
		// confidence when the species has one), then Sigm. Sens., Rec. Length and Overlap on the right; a phone shows the
		// first two only
		var pe = function (v) { return String(v == null ? '-' : v).replace(/</g, '&lt;'); };
		// ph: the longer label a phone shows instead (owner 2026-10-26)
		// k: the parameter's name in the data (data-k), lk: the text key of its label
		var cell = function (k, lk, v, cls, ph) { return '<span data-k="' + k.replace(/[^A-Za-z]/g, '') + '"' + (cls ? ' class="' + cls + '"' : '') + '><small>' + (ph ? '<i class="rp-lw">' + t(lk) + '</i><i class="rp-lph">' + ph + '</i>' : t(lk)) + '</small><b>' + v + '</b></span>'; };
		var manual = params['Manual Conf.'] && params['Manual Conf.'] !== '-';
		var cmin = manual ? t('str_manual', {v: pe(params['Manual Conf.'])}) : (params['Min. Conf.'] && params['Min. Conf.'] !== '-' ? t('str_min', {v: pe(params['Min. Conf.'])}) : '');
		var pmin = params['Min. Prob.'] && params['Min. Prob.'] !== '-' ? t('str_min', {v: pe(params['Min. Prob.'])}) : '';
		var spurl = 'views.php?view=Species&sci=' + encodeURIComponent(item.dataset.sci || '') + rpLocParam();
		// on a phone the species card is the first cell, left of Conf. (owner 2026-10-26)
		d.querySelector('.rp-params').innerHTML = '<a class="rp-spcell" href="' + spurl + '" target="_blank" rel="noopener" title="' + t('str_open_the_species_page') + '"><img src="images/species.svg" alt=""><small>' + t('str_species_card') + '</small></a>'
			+ cell('Date', 'str_date', pe(when[0] || '-'), 'rp-dcell')
			+ cell('Conf.', 'str_conf', pe(params['Conf.']) + (cmin ? ' <small class="rp-min">(' + cmin + ')</small>' : ''), '', t('str_detection_conf'))
			+ cell('Prob.', 'str_prob', pe(params['Prob.']) + (pmin ? ' <small class="rp-min">(' + pmin + ')</small>' : ''), '', t('str_prob_at_the_location'))
			// the sound type a module's model gave (lib/modules.php), only when the detection has one
			+ (params['Sound type'] && params['Sound type'] !== '-' ? cell('Sound type', 'str_sound_type', pe(params['Sound type'])) : '')

			+ [['Microphone', 'str_microphone'], ['Port', 'str_port'], ['Gain', 'str_gain'], ['Audio loss', 'str_audio_loss'],
				 ['Sigm. Sens.', 'str_sigm_sens', 1], ['Rec. Length', 'str_rec_length'], ['Overlap', 'str_overlap'], ['Model', 'str_model_lc_short', 1]]
				// three groups (owner 2026-11-06): the microphone, the recording, the model; a gap before each new group
				.map(function (p, i) { return cell(p[0], p[1], pe(params[p[0]]), 'rp-pr' + (i === 0 ? ' rp-pr1' : '') + (p[2] ? ' rp-grp' : '')); }).join('');
		progress();
		d.querySelector('.rp-msg').textContent = msg || '';
		var v = verdictOf(item);
		toolIcons(item);
		d.querySelectorAll('.rp-opt:not(.rp-qopt)').forEach(function (b) { b.classList.toggle('current', b.dataset.v === v); });
		d.querySelectorAll('[data-nav="-1"]').forEach(function (b) { b.disabled = (step(i, -1) < 0); });
		d.querySelectorAll('[data-nav="1"]').forEach(function (b) { b.disabled = (step(i, 1) < 0); });
		d.querySelectorAll('.rp-player audio').forEach(function (a) { a.pause(); });
		var holder = d.querySelector('.rp-player');
		// the player of the detection shown before is taken down whole, sound and handlers (custom-audio-player.js
		// _capDispose, 2026-11-14 review: one stayed alive per detection of a review)
		holder.querySelectorAll('.custom-audio-player').forEach(function (o) { if (o._capDispose) o._capDispose(); });
		holder.innerHTML = '<div class="custom-audio-player"></div>';
		var p = holder.firstChild;
		var clipUrl = item.dataset.clip;
		p.dataset.audioSrc = clipUrl;
		// with own picture settings the stored picture shows at once and the redrawn one replaces it when ready (owner
		// 2026-11-15: the review helper may be starting, up to 3 s for the first picture of a review)
		p.dataset.imageSrc = specOverride() ? specStored(item) : specSrc(item);
		initCustomAudioPlayers(holder);
		var img = shownImg = p.querySelector('img');
		if (img) { img.classList.add('rp-crop'); img.alt = t('str_spectrogram'); if (specOverride()) specSwap(img, item); }
		// started inside the click that led here (browsers only allow sound from the user's own gesture)
		var a = p.querySelector('audio');
		// a clip removed by the nightly clean-up (N files per species; the line stays): say so instead of an empty player
		// (purged after the page was drawn): it leaves the list and the next detection starts
		if (a) a.addEventListener('error', function () {
			if (items[idx] !== item || !a.error || a.error.code !== 4) return;
			// code 4 is also what the browser gives when the station did not answer (2026-11-19 sweep: a short outage
			// emptied the whole list and, in review mode, walked the species queue): the clip is asked for by its header
			// first, and only "not there" (404, 410) drops the item; anything else keeps it and says so
			if (!item.dataset.goneChecked) {
				item.dataset.goneChecked = '1';
				var hx = new XMLHttpRequest(), src = a.currentSrc || a.src;
				hx.open('HEAD', src, true);
				hx.timeout = 8000;
				hx.onload = function () {
					if (items[idx] !== item) { delete item.dataset.goneChecked; return; }
					// there (200): the first load may have fallen into a moment without the station, so it is asked for once
					// more; a second failure is an empty or damaged file, and it leaves the list like one not there (404, 410)
					if (hx.status === 200 && !item.dataset.reloaded) {
						item.dataset.reloaded = '1';
						delete item.dataset.goneChecked;
						// a clip that then plays is a good one: the next failure on it, another day, gets its second try again
						a.addEventListener('canplay', function () { delete item.dataset.reloaded; }, {once: true});
						a.load(); a.play().catch(function () {});
						return;
					}
					if (hx.status === 404 || hx.status === 410 || hx.status === 200) { a.dispatchEvent(new Event('error')); return; }
					delete item.dataset.goneChecked;
					rpToast(t('str_the_station_is_not_answering_help'));
				};
				hx.onerror = hx.ontimeout = function () { delete item.dataset.goneChecked; if (items[idx] === item) rpToast(t('str_the_station_is_not_answering_help')); };
				hx.send();
				return;
			}
			delete item.dataset.goneChecked;
			item.dataset.gone = '1';
			items.splice(idx, 1);
			if (!items.length) { if (reviewModeOn(item)) { reviewModeEnd(item, null); return; } close(); rpUnhist(false); rpToast(t('str_the_audio_of_this_detection_is_help')); return; }
			// on to the detection that really comes next (Skip reviewed included, 2026-11-06 #67); none = stay on the last
			var nj = nextUp(idx - 1, idx);
			show(nj >= 0 ? nj : Math.min(idx, items.length - 1), t('str_the_audio_of_this_detection_is_help'));
		});
		if (a) { applyVolume(a); applySpeed(a); a.src = window.bsClipSrc ? bsClipSrc(clipUrl) : clipUrl; a.play().catch(function () {}); }
		d.classList.remove('notmode');
		preloadNext();
		item.scrollIntoView({block: 'nearest'});
	}
	// the second click of a double-click (or a double tap) lands on the buttons of the detection shown next: answers are
	// ignored for 350 ms after a detection or the Change species panel appears (2026-11-06, #66)
	var armAt = 0;
	function tooSoon() { return Date.now() - armAt < 350; }
	// batchUndo: what the Undo of this answer also takes back (the same cause given to the whole hour, reject())
	function answer(v, reason, batchUndo) {
		if (v === 'no' && reason === undefined) { openNot(); return; }
		d.classList.remove('notmode');
		var item = items[idx];
		var before = verdictOf(item), beforeReason = item.dataset.reason || '';
		send(item, v, reason);
		// a detection that came from Change species stays Changed after Clear (the station keeps its origin, Gitea #69)
		var keptChanged = v === 'clear' && item.dataset.changed === '1';
		setVerdict(item, keptChanged ? 'yes' : v, reviewLabel(keptChanged ? 'yes' : v, keptChanged ? 'changed' : reason), keptChanged ? 'changed' : reason);
		progress();
		// the next detection starts right away (inside this click)
		var said = t('str_saved_what', {what: reviewLabel(v, reason).replace(/^\W+ /, '')});
		var nx = nextUp(idx);
		// the first Yes of a species not confirmed yet moves on to the next species (no next detection of this one)
		var confirms = v === 'yes' && reviewModeUnconfirmed(item);
		if (confirms) d.querySelector('.rp-msg').textContent = said;
		else if (nx >= 0) show(nx, said + ', ' + t('str_next_detection'));
		else d.querySelector('.rp-msg').textContent = said + '. ' + t('str_that_was_the_last_detection_to_help');
		offerUndo(function () {
			// the answer before, with its cause (data-reason): an undone Ignore over a Dog stays Dog
			// the Undo of a Yes also takes the species off the Confirmed list when that Yes was its only one (unconfirm=1, play.php)
			send(item, before || 'clear', beforeReason || undefined, null, null, v === 'yes' && !before ? '&unconfirm=1' : '');
			setVerdict(item, before || 'clear', before ? reviewLabel(before, beforeReason) : undefined, beforeReason);
			if (batchUndo) batchUndo();
			show(items.indexOf(item), t('str_answer_undone'));
			if (v === 'yes') {
				try {
					var q = JSON.parse(sessionStorage.getItem('rp_queue') || '[]');
					q.forEach(function (x) { if (x.sci === item.dataset.sci && x.wasUnconf) { x.conf = false; delete x.wasUnconf; } });
					sessionStorage.setItem('rp_queue', JSON.stringify(q));
				} catch (e) {}
			}
		});
		if (confirms) { reviewModeConfirmed(item, doUndo); return; }
		if (nx < 0) reviewModeEnd(item, doUndo);
	}
	// the detection named in a message: common name and time
	function whatOf(item) {
		var lab = (item.dataset.label || '').split(', ');
		return [item.dataset.com || lab[0] || '', item.dataset.when || lab[1] || ''].filter(Boolean).join(', ');
	}
	// a message of the player; while it is closing (greyed out: the last answer of a list closes it 60 ms later) or once
	// closed, a short message at the bottom of the page says it too (2026-11-16 review: a refusal arriving then went into
	// the removed box, so the Review button fell back without a word)
	function say(text) {
		if (d.isConnected) d.querySelector('.rp-msg').textContent = text;
		if (!d.isConnected || d.classList.contains('rp-leaving')) rpToast(text);
		// a save that failed: a page change still waiting for the answers stops (rpNavigate) and a greyed player comes back
		rpFailedAt = Date.now();
		if (d.isConnected && d.classList.contains('rp-leaving')) rpLeaveCancel();
	}
	// what: the text naming what was not saved (default the detection)
	function notSaved(kind, x, item, what) {
		what = what || whatOf(item);
		if (kind === 'auth') return t('str_log_in_first_to_review_detections');
		if (kind === 'net') return t('str_not_saved_no_answer', {what: what});
		return t('str_not_saved_msg', {msg: what + ': ' + String(x.responseText || x.status).slice(0, 200)});
	}
	// the answer to the station. When it is not taken (refused, or no answer in 20 s) the detection gets back the verdict
	// it had (2026-11-06, #68: it became "not reviewed", and a lost request left the new one shown): prev, else the one
	// shown when send() is called (before the caller marks the new answer). A later answer of the same detection wins.
	// done: called once the station answered or failed (the batch Undo sends one at a time)
	function send(item, v, reason, done, prev, extra) {
		answered = true;
		prev = prev || {v: verdictOf(item), reason: item.dataset.reason || ''};
		var seq = item.rpSeq = (item.rpSeq || 0) + 1;
		try { localStorage.setItem('bs_answered', String(Date.now())); } catch (e) {}
		rpRequest('POST', 'play.php?review=' + encodeURIComponent(item.dataset.file) + '&verdict=' + v + (reason ? '&reason=' + encodeURIComponent(reason) : '') + (extra || ''), {
			expect: function (r) { return r.trim() === 'OK'; },
			ok: function () { if (done) done(); },
			fail: function (kind, x) {
				if (done) done();
				if (item.rpSeq !== seq) return;
				say(notSaved(kind, x, item));
				setVerdict(item, prev.v || 'clear', prev.v ? reviewLabel(prev.v, prev.reason) : undefined, prev.reason);
				progress();
				if (items[idx] === item) d.querySelectorAll('.rp-opt:not(.rp-qopt)').forEach(function (b) { b.classList.toggle('current', b.dataset.v === prev.v); });
			}
		});
	}
	// the next (dir 1) or previous (-1) detection; with "Skip reviewed" on, the next one without an answer (-1: none)
	function step(from, dir) {
		var skip = d.querySelector('.rp-skipbox').checked;  // the boxes are kept equal
		for (var j = from + dir; j >= 0 && j < items.length; j += dir) if (!skip || !verdictOf(items[j])) return j;
		return -1;
	}
	// the detection an answer moves on to: the next one; with Skip reviewed on and none left after it, the first one
	// without an answer before it (2026-11-06, #67: those skipped earlier were left out). The search before it stops at
	// upto, by default from, so the one shown is never returned (the audio-error path, whose item has left the list,
	// passes from - 1 and upto idx); one pass each way, no loop
	function nextUp(from, upto) {
		var j = step(from, 1);
		if (j >= 0 || !d.querySelector('.rp-skipbox').checked) return j;
		if (upto === undefined) upto = from;
		for (var k = 0; k < upto && k < items.length; k++) if (!verdictOf(items[k])) return k;
		return -1;
	}
	// "Detection 5 of 30 · 12 reviewed" and one mark per detection (green yes, red no, grey review later); a click jumps there
	function progress() {
		var done = items.filter(function (it) { return verdictOf(it); }).length;
		// on a phone the short "1/4" in one line with its bar (owner 2026-10-25); the whole sentence as its tooltip
		var nowTxt = t('str_detection_of_reviewed', {i: idx + 1, n: items.length, done: done}), nowEl = d.querySelector('.rp-now');
		nowEl.textContent = window.matchMedia('(max-width:800px)').matches ? (idx + 1) + '/' + items.length : nowTxt;
		nowEl.title = nowTxt;
		var bar = d.querySelector('.rp-bar');
		// no gaps once two pixels a mark no longer fit (a long review)
		bar.classList.toggle('dense', items.length * 3 > (bar.clientWidth || 300));
		bar.innerHTML = items.map(function (it, j) { return '<i class="' + verdictOf(it) + (j === idx ? ' cur' : '') + '" data-j="' + j + '"></i>'; }).join('');
	}
	// Undo of the last answer or removal, offered for 5 s (button or Z)
	var undoFn = null, undoTimer = null;
	function offerUndo(fn) {
		var msg = d.querySelector('.rp-msg');
		var b = document.createElement('button');
		b.type = 'button';
		b.className = 'rp-undo';
		b.textContent = t('str_undo');
		b.onclick = function () { doUndo(); };
		msg.appendChild(b);
		undoFn = fn;
		clearTimeout(undoTimer);
		undoTimer = setTimeout(function () { undoFn = null; if (b.parentNode) b.remove(); }, 5000);
	}
	function doUndo() {
		rpLeaveCancel();
		var fn = undoFn;
		undoFn = null;
		clearTimeout(undoTimer);
		d.querySelectorAll('.rp-undo').forEach(function (b) { b.remove(); });
		if (fn) fn();
	}
	//#############################################################################
	// Change species: which bird it was, or the cause
	//#############################################################################
	var labels = null;
	// every Review button of this detection on the page, not only the item's (owner 2026-10-22: the same detection also in
	// Precision's band lists or another table kept "Review" after its answer)
	function setVerdict(item, v, text, reason) {
		item.dataset.reason = v === 'clear' ? '' : (reason || '');
		var f = item.dataset.file, q = f ? (window.CSS && CSS.escape ? CSS.escape(f) : f.replace(/"/g, '\\"')) : '';
		var same = f ? document.querySelectorAll('button.validatebtn[data-file="' + q + '"]') : [];
		// the answer on the item and on every item of the same detection on the page (other lists); the buttons only show it
		item.dataset.verdict = v === 'clear' ? '' : v;
		if (f) document.querySelectorAll('[data-ri][data-file="' + q + '"]').forEach(function (it) { it.dataset.verdict = item.dataset.verdict; it.dataset.reason = item.dataset.reason; });
		Array.prototype.slice.call(item.querySelectorAll('button.validatebtn')).concat(Array.prototype.slice.call(same)).forEach(function (b) {
			b.textContent = text || REVIEW_LABELS[v];
			b.className = b.className.replace(/\bv-\w+/, 'v-' + (v === 'clear' ? 'none' : v));
		});
	}
	function nextAfter(msg) {
		var nx = nextUp(idx);
		if (nx >= 0) show(nx, msg + ', ' + t('str_next_detection'));
		else { d.classList.remove('notmode'); d.querySelector('.rp-msg').textContent = msg + '. ' + t('str_that_was_the_last_detection_of_help'); reviewModeEnd(items[idx], null); }
	}
	function altButton(a, i) {
		// the names escaped (2026-11-06 review: a label with < or & broke the list)
		return '<button type="button" class="rp-alt' + (a.expected === false ? ' far' : '') + '" data-label="' + rpEsc(a.label) + '" data-com="' + rpEsc(a.com) + '">'
			+ '<span>' + (i !== null ? '<b>' + (i + 1) + '</b> ' : '') + rpEsc(a.com) + ' <i>' + rpEsc(a.sci) + '</i></span><small>'
			+ (a.score !== undefined ? Math.round(a.score * 100) + '%' : '') + (a.prob !== undefined && a.prob !== null ? ' | ' + t('str_here_pct', {p: Math.round(a.prob * 100)}) : (a.expected === false ? ' | ' + t('str_not_expected_here') : '')) + '</small></button>';
	}
	function bindAlts(box) {
		box.querySelectorAll('.rp-alt').forEach(function (b) { b.onclick = function () { changeTo(b.dataset.label, b.dataset.com); }; });
	}
	function openNot() {
		var item = items[idx];
		d.classList.add('notmode');
		armAt = Date.now();  // the panel's causes sit where the answers were (#66)
		var when = item.dataset.when || '';
		// tick BEFORE choosing the cause (the cause saves at once); the count says what it will reach in this list
		var others = items.filter(function (it) {
			var w = it.dataset.when || '';
			return it !== item && it.dataset.sci === item.dataset.sci && w.slice(0, 13) === when.slice(0, 13) && !verdictOf(it);
		}).length;
		var span = when.slice(0, 10) + ' ' + when.slice(11, 13) + ':00\u2013' + when.slice(11, 13) + ':59';
		d.querySelector('.rp-batchtxt').textContent = others
			? t('str_also_apply_the_cause_to_the_help', {n: others, name: item.dataset.com || t('str_detection_lc'), span: span})
			: t('str_no_other_unreviewed_in', {name: item.dataset.com || t('str_detection_lc'), span: span});
		d.querySelector('.rp-batchbox').checked = false;
		d.querySelector('.rp-batchbox').disabled = !others || !when;
		d.querySelector('.rp-search').value = '';
		d.querySelector('.rp-found').innerHTML = '';
		var box = d.querySelector('.rp-alts');
		box.innerHTML = '<div class="rp-wait">' + t('str_asking_the_stations_model_about_help') + '</div>';
		var asked = item;
		// 40 s: the model may have to load first (scripts/review_worker.py); no answer replaces the waiting line (#68)
		rpRequest('GET', 'play.php?alternatives=' + encodeURIComponent(item.dataset.file), {
			timeout: 40000,
			expect: function (r) { try { return Array.isArray(JSON.parse(r)); } catch (e) { return false; } },
			ok: function (r) {
				if (items[idx] !== asked || !d.classList.contains('notmode')) return;
				var alts = JSON.parse(r);
				box.innerHTML = alts.length ? alts.map(altButton).join('') : '<div class="rp-wait">' + t('str_the_model_found_no_other_help') + '</div>';
				bindAlts(box);
			},
			fail: function (kind) {
				if (items[idx] !== asked || !d.classList.contains('notmode')) return;
				box.innerHTML = '<div class="rp-wait">' + (kind === 'auth' ? t('str_log_in_first') : t('str_the_model_did_not_answer')) + '</div>';
			}
		});
		focusFirst();
	}
	// the labels are fetched once (an empty list or a refusal is not kept: the next letter asks again); only the newest
	// query is drawn (2026-11-06, #68)
	var labelsWait = false, searchSeq = 0, labelsPlain = null;
	function search(q) {
		var found = d.querySelector('.rp-found'), my = ++searchSeq;
		// accents ignored, as every species filter of the app (2026-11-14 review: "sabia" did not find "Sabiá")
		var plain = function (v) { return String(v).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); };
		q = plain(q.trim());
		if (q.length < 2) { found.innerHTML = ''; return; }
		function render() {
			if (my !== searchSeq) return;
			if (!labelsPlain) labelsPlain = labels.map(plain);
			var hits = labels.filter(function (l, i) { return labelsPlain[i].indexOf(q) >= 0; }).slice(0, 8);
			found.innerHTML = hits.map(function (l) { var p = l.split('_'); return altButton({label: l, sci: p[0], com: p.slice(1).join('_') || p[0]}, null); }).join('');
			bindAlts(found);
		}
		if (labels) { render(); return; }
		if (labelsWait) return;  // the reply draws the query typed by then
		labelsWait = true;
		rpRequest('GET', 'play.php?getlabels=1', {
			expect: function (r) { try { var l = JSON.parse(r); return Array.isArray(l) && l.length > 0; } catch (e) { return false; } },
			ok: function (r) { labelsWait = false; labels = JSON.parse(r); search(d.querySelector('.rp-search').value); },
			fail: function (kind) {
				labelsWait = false;
				if (my === searchSeq) found.innerHTML = '<div class="rp-wait">' + (kind === 'auth' ? t('str_log_in_first') : t('str_the_species_list_did_not_load')) + '</div>';
			}
		});
	}
	// Change species renamed the clip, its picture and its line at the station (play.php changefile,
	// birdnet_changeidentification.sh: <date>/<NewSci>/<NewSci><the old name from its date on>, back in By_Date): the item
	// and every Review button of the detection follow (2026-11-16 review: they kept the old name, so going back to the
	// detection found no audio and dropped it from the review, and Clear / Yes on it answered "detection not found").
	// data-sci stays: it is the species of the list being reviewed (the review mode's queue goes by it)
	function renamed(item, label) {
		var old = item.dataset.file || '', parts = old.split('/'), sci = String(label).split('_')[0];
		var safe = sci.replace(/'/g, '').replace(/ /g, '_'), m = parts.length === 3 ? parts[2].match(/-(\d{1,3}-)?\d{4}-\d{2}-\d{2}[-_]/) : null;
		if (!m || !safe) return;
		var file = parts[0] + '/' + safe + '/' + safe + parts[2].slice(m.index);
		var q = window.CSS && CSS.escape ? CSS.escape(old) : old.replace(/"/g, '\\"');
		var same = Array.prototype.slice.call(document.querySelectorAll('[data-ri][data-file="' + q + '"]'));
		if (same.indexOf(item) < 0) same.push(item);
		document.querySelectorAll('button.validatebtn[data-file="' + q + '"]').forEach(function (b) { b.dataset.file = file; });
		same.forEach(function (it) {
			it.dataset.file = file;
			it.dataset.clip = '/By_Date/' + file;
			delete it.dataset.spec;  // <clip>.png, else the archived .jpg (custom-audio-player.js)
			if (it.dataset.dir) it.dataset.dir = it.dataset.dir.replace(/[^\/]+$/, safe);
			it.dataset.changed = '1';  // data-locked stays: the station moves the purge lock to the new name (Gitea #128)
		});
	}
	function changeTo(label, com) {
		var item = items[idx];
		// an answer like the others for the page behind (2026-11-14 review: after only Change species the species page kept
		// its old Precision and a page shown again by Back was not read again)
		answered = true;
		try { localStorage.setItem('bs_answered', String(Date.now())); } catch (e) {}
		// the verdict changes only when the station says OK: nothing to put back on a failure; 40 s, the clip and its
		// picture are moved and renamed (scripts/birdnet_changeidentification.sh)
		rpRequest('POST', 'play.php?changefile=' + encodeURIComponent(item.dataset.file) + '&newname=' + encodeURIComponent(label), {
			timeout: 40000,
			expect: function (r) { return r.trim() === 'OK'; },
			ok: function () { setVerdict(item, 'yes', reviewLabel('yes', 'changed'), 'changed'); renamed(item, label); progress(); },
			fail: function (kind, x) {
				say(kind === 'net' ? t('str_not_saved_no_answer', {what: whatOf(item)}) : t('str_species_not_changed', {msg: String(x.responseText || x.status).slice(0, 200)}));
			}
		});
		d.classList.remove('notmode');
		nextAfter(t('str_changed_to', {name: com}));
	}
	function reject(reason) {
		var item = items[idx];
		if (!d.querySelector('.rp-batchbox').checked) { answer('no', reason); return; }
		var when = item.dataset.when || '', date = when.slice(0, 10), hour = when.slice(11, 13), sci = item.dataset.sci || '';
		// exactly the detections the label counted (2026-10-23 run 3: the station marked the whole hour of every location);
		// at most 500, what the station takes (play.php review_batch), so only those sent are marked
		var batch = items.filter(function (it) {
			var w = it.dataset.when || '';
			return it !== item && !verdictOf(it) && it.dataset.sci === sci && w.slice(0, 10) === date && w.slice(11, 13) === hour;
		}).slice(0, 500);
		// marked here BEFORE the answer below (2026-11-06, #67): its next detection then skips them (Skip reviewed), as the
		// station keeps answers given before (INSERT OR IGNORE) they all were without one; a refusal takes the marks back
		batch.forEach(function (it) { setVerdict(it, 'no', reviewLabel('no', reason), reason); });
		var state = 'sent', undone = false;
		var unmark = function () {
			batch.forEach(function (it) { if (verdictOf(it) === 'no' && it.dataset.reason === reason) setVerdict(it, 'clear'); });
			progress();
		};
		// the Undo of the batch clears each one at the station, one request at a time, after the batch itself has arrived
		var clearAll = function () {
			var k = 0;
			(function next() { if (k < batch.length) send(batch[k++], 'clear', undefined, next, {v: 'no', reason: reason}); })();
		};
		d.querySelector('.rp-batchbox').checked = false;  // one hour per tick (a later one-click cause must not repeat it)
		rpRequest('POST', 'play.php?review_batch=1&sci=' + encodeURIComponent(sci) + '&date=' + date + '&hour=' + parseInt(hour, 10) + '&reason=' + encodeURIComponent(reason) + '&files=' + encodeURIComponent(batch.map(function (it) { return it.dataset.file; }).join('\n')), {
			expect: function (r) { return /^OK \d+/.test(r); },
			ok: function () { state = 'ok'; if (undone) clearAll(); },
			fail: function (kind, x) {
				state = 'failed';
				if (undone) return;
				unmark();
				say(notSaved(kind, x, item, (item.dataset.com || sci) + ', ' + date + ' ' + hour + ':00\u2013' + hour + ':59'));
			}
		});
		// this detection too (it may have had an answer already), then the next one outside that hour
		answer('no', reason, function () {
			undone = true;
			if (state === 'failed') return;
			unmark();
			if (state === 'ok') clearAll();
		});
	}
	d.querySelectorAll('.rp-cause, .rp-qopt').forEach(function (b) { b.onclick = function () { if (!tooSoon()) reject(b.dataset.r); }; });  // also the cause buttons
	d.querySelector('.rp-back').onclick = function () { d.classList.remove('notmode'); focusFirst(); };
	d.querySelector('.rp-search').oninput = function () { search(this.value); };

	//#############################################################################
	// speed: loop of the detected 3 s, 1.5x, preload of the next clip, swipe
	//#############################################################################
	var RATES = [0.5, 0.8, 1, 1.5, 2];
	function spState() {
		var st = {loop: false, rate: 1};
		try {
			st.loop = localStorage.getItem('rp_loop') === '1';
			var r = parseFloat(localStorage.getItem('rp_speed') || '1');
			st.rate = RATES.indexOf(r) >= 0 ? r : 1;
		} catch (e) {}
		return st;
	}
	function applySpeed(a) {
		var st = spState();
		d.querySelector('[data-sp=loop]').classList.toggle('on', st.loop);
		d.querySelectorAll('.rp-rates [data-rate]').forEach(function (b) { b.classList.toggle('on', parseFloat(b.dataset.rate) === st.rate); });
		(a ? [a] : Array.prototype.slice.call(d.querySelectorAll('.rp-player audio'))).forEach(function (x) {
			x.playbackRate = st.rate;
			x.defaultPlaybackRate = st.rate;
			// the clip plays over and over until paused (owner 2026-10-18); Loop 3 s narrows the repeat to the detected window
			x.loop = true;
			if (!x.dataset.loopHooked) {
				x.dataset.loopHooked = '1';
				// the extraction keeps the detected window in the middle of the clip
				x.addEventListener('timeupdate', function () {
					if (!spState().loop || !x.duration) return;
					var start = Math.max(0, (x.duration - 3) / 2), end = Math.min(x.duration, start + 3);
					if (x.currentTime < start - 0.1 || x.currentTime >= end) x.currentTime = start;
				});
			}
		});
	}
	d.querySelectorAll('[data-sp]').forEach(function (b) {
		b.onclick = function () {
			var st = spState(), k = b.dataset.sp;
			try {
				localStorage.setItem('rp_loop', st.loop ? '0' : '1');
			} catch (e) {}
			applySpeed(null);
		};
	});
	// speed buttons: one click picks the speed (remembered in this browser)
	d.querySelectorAll('.rp-rates [data-rate]').forEach(function (b) {
		b.onclick = function () {
			try { localStorage.setItem('rp_speed', b.dataset.rate); } catch (e) {}
			applySpeed(null);
		};
	});
	var preloaded = null;
	// the clip an answer really moves on to (Skip reviewed included), from the address the player will ask for (the
	// hearing aid's lowered sound when it is on), 2026-11-06 #67
	function preloadNext() {
		var j = nextUp(idx), nx = j >= 0 ? items[j] : null;
		if (!nx) return;
		if (preloaded) { preloaded.removeAttribute('src'); preloaded.load(); }
		preloaded = new Audio();
		preloaded.preload = 'auto';
		preloaded.src = window.bsClipSrc ? bsClipSrc(nx.dataset.clip) : nx.dataset.clip;
		(new Image()).src = specSrc(nx);
	}
	// only a swipe on the spectrogram picture answers (2026-11-06, #66: dragging the play bar's seek slider, the palette
	// or the speed buttons gave a Yes or Change species)
	var touch = null;
	d.querySelector('.rp-left').addEventListener('touchstart', function (e) {
		var t = e.changedTouches[0], g = e.target;
		var onPicture = g && g.closest && g.closest('.rp-player') && !g.closest('.cap-controls, input, select, textarea, a');
		touch = onPicture && !d.classList.contains('rp-leaving') ? {x: t.clientX, y: t.clientY} : null;
	}, {passive: true});
	d.querySelector('.rp-left').addEventListener('touchend', function (e) {
		if (!touch) return;
		var t = e.changedTouches[0], dx = t.clientX - touch.x, dy = t.clientY - touch.y;
		touch = null;
		if (Math.abs(dx) > 80 && Math.abs(dy) < 60 && !tooSoon()) answer(dx > 0 ? 'yes' : 'no');
	}, {passive: true});

	// volume (remembered in this browser): steps of 10 %, mute
	function volState() {
		var v = 1, m = false;
		try { v = parseFloat(localStorage.getItem('rp_volume') || '1'); m = localStorage.getItem('rp_muted') === '1'; } catch (e) {}
		return {v: isNaN(v) ? 1 : Math.min(1, Math.max(0, v)), m: m};
	}
	function applyVolume(a) {
		var s = volState();
		(a ? [a] : Array.prototype.slice.call(d.querySelectorAll('.rp-player audio'))).forEach(function (x) { x.volume = s.v; x.muted = s.m; });
		d.querySelector('.rp-vollevel').textContent = s.m ? t('str_muted_lc') : Math.round(s.v * 100) + '%';
		d.querySelectorAll('[data-vol=mute]').forEach(function (b) { b.classList.toggle('on', s.m); b.setAttribute('aria-pressed', s.m ? 'true' : 'false'); });
		d.querySelector('.rp-tmute').innerHTML = s.m ? '&#128263;' : '&#128266;';
	}
	function volume(op) {
		var s = volState();
		if (op === 'mute') s.m = !s.m;
		else { s.m = false; s.v = Math.min(1, Math.max(0, Math.round((s.v + (op === 'up' ? 0.1 : -0.1)) * 10) / 10)); }
		try { localStorage.setItem('rp_volume', String(s.v)); localStorage.setItem('rp_muted', s.m ? '1' : '0'); } catch (e) {}
		applyVolume(null);
	}
	//#############################################################################
	// spectrogram picture: palette / floor / range / contrast (remembered in this browser)
	//#############################################################################
	// The station's settings show the stored picture with its title band cropped off; other values are drawn on demand
	// (play.php?spectro=, scripts/review_worker.py) without a title.
	// shownImg: the picture of the clip shown, also once the clip player took it out (no stored picture on disk)
	var specDefaults = null, specTimer = null, shownImg = null;
	function specOverride() {
		try { return JSON.parse(localStorage.getItem('rp_spec') || 'null'); } catch (e) { return null; }
	}
	function specStored(item) {
		return item.dataset.spec || item.dataset.clip + '.png';  // data-spec: .png or the archived .jpg (common.php)
	}
	// the redrawn picture takes the place of the stored one once loaded, if this detection is still the one shown
	function specSwap(img, item) {
		var url = specSrc(item), pic = new Image(), wrap = img.parentNode;
		img.dataset.want = url;
		pic.onload = function () {
			if (img.dataset.want !== url || !wrap || !wrap.isConnected) return;
			// no stored picture on disk: the clip player took its <img> out (custom-audio-player.js onerror); it goes back
			// with the redrawn one (2026-11-16 review: such a clip showed no spectrogram at all with own picture settings)
			if (!img.isConnected) wrap.insertBefore(img, wrap.firstChild);
			img.src = url; img.classList.remove('rp-crop');
		};
		pic.src = url;
	}
	function specSrc(item) {
		var o = specOverride();
		if (!o) return specStored(item);
		return 'play.php?spectro=' + encodeURIComponent(item.dataset.clip.replace(/^\/(By_Date|Purge)\//, '')) + '&palette=' + encodeURIComponent(o.palette)
			+ '&floor=' + encodeURIComponent(o.floor) + '&range=' + encodeURIComponent(o.range) + '&contrast=' + encodeURIComponent(o.contrast);
	}
	function specSliders() {
		d.querySelectorAll('.rp-spec [data-r]').forEach(function (r) {
			var f = d.querySelector('.rp-spec [data-k="' + r.dataset.r + '"]');
			r.value = f.value;
			r.nextElementSibling.textContent = (window.fmtNum && r.dataset.r === 'contrast') ? window.fmtNum(parseFloat(f.value), 1) : f.value;
		});
	}
	function specFill() {
		var o = specOverride() || specDefaults;
		if (!o) return;
		d.querySelectorAll('.rp-spec [data-k]').forEach(function (f) { f.value = o[f.dataset.k]; });
		specSliders();
	}
	function specInit() {
		var x = new XMLHttpRequest();
		x.onload = function () { try { specDefaults = JSON.parse(this.responseText); } catch (e) {} specFill(); };
		x.open('GET', 'play.php?review_worker=1', true);
		x.send();
		specFill();
		d.querySelectorAll('.rp-spec [data-k]').forEach(function (f) {
			f.addEventListener(f.tagName === 'SELECT' ? 'change' : 'input', function () {
				specSliders();
				clearTimeout(specTimer);
				specTimer = setTimeout(specApply, 500);
			});
		});
		// a slider moves its box and redraws like it (phone)
		d.querySelectorAll('.rp-spec [data-r]').forEach(function (r) {
			r.addEventListener('input', function () {
				var f = d.querySelector('.rp-spec [data-k="' + r.dataset.r + '"]');
				f.value = r.value;
				specSliders();
				clearTimeout(specTimer);
				specTimer = setTimeout(specApply, 500);
			});
		});
		d.querySelector('.rp-specreset').onclick = function () {
			try { localStorage.removeItem('rp_spec'); } catch (e) {}
			specFill();
			specRedraw();
		};
	}
	function specApply() {
		var o = {};
		d.querySelectorAll('.rp-spec [data-k]').forEach(function (f) { o[f.dataset.k] = f.value; });
		var same = specDefaults && Object.keys(o).every(function (k) { return String(o[k]) === String(specDefaults[k]); });
		try { if (same) localStorage.removeItem('rp_spec'); else localStorage.setItem('rp_spec', JSON.stringify(o)); } catch (e) {}
		specRedraw();
	}
	// only the picture changes: the sound keeps playing
	function specRedraw() {
		var img = d.querySelector('.rp-player img') || shownImg, wrap = d.querySelector('.rp-player .custom-audio-player > div');
		if (!img) return;
		// a clip without a stored picture: its picture goes back with the one drawn now (2026-11-16 review 3: with the
		// station's settings it was taken out, so a palette picked then showed nothing)
		if (!img.isConnected) { if (!wrap) return; wrap.insertBefore(img, wrap.firstChild); }
		img.classList.toggle('rp-crop', !specOverride());
		img.dataset.want = img.src = specSrc(items[idx]);  // a slower redraw asked before this one never replaces it
		var nj = nextUp(idx);
		if (nj >= 0) (new Image()).src = specSrc(items[nj]);
	}
	// rp:closed tells the page whether answers were given, so it can refresh what depends on them (species page Precision)
	// the hearing aid on (owner 2026-11-04): the picture is the clip as recorded, so a second scale over its right edge says
	// where each row is heard (heard = real x ratio). It follows the picture's frame (scripts/spectrogram_png.py: 968 px
	// wide, the plot at 58-858 px, 513 px high under a 10 or 34 px top band, 0-12 kHz); another picture gets no scale
	function hearScale() {
		var old = d.querySelector('.rp-hearscale'); if (old) old.remove();
		var h = window.BS_HEARING, img = d.querySelector('.rp-player img'), pl = d.querySelector('.rp-player');
		if (!h || !h.on || !img || !pl || !img.naturalWidth || img.naturalWidth !== 968) return;
		var top = img.naturalHeight === 603 ? 34 : (img.naturalHeight === 579 ? 10 : -1);
		if (top < 0) return;
		var ir = img.getBoundingClientRect(), pr = pl.getBoundingClientRect(), sx = ir.width / 968, sy = ir.height / img.naturalHeight;
		var box = document.createElement('div');
		box.className = 'rp-hearscale';
		box.style.left = (ir.left - pr.left + 858 * sx - 66) + 'px';
		box.style.top = (ir.top - pr.top + top * sy) + 'px';
		box.style.height = (513 * sy) + 'px';
		var head = document.createElement('span');
		head.style.top = '2px'; head.style.fontWeight = '700'; head.textContent = t('str_you_hear');
		box.appendChild(head);
		for (var k = 1000; k / h.r <= 12000; k += 1000) {
			var y = (512 - (k / h.r) * 512 / 12000) * sy;
			if (y < 18 || y > 513 * sy - 6) continue;
			var s1 = document.createElement('span');
			s1.style.top = (y - 7) + 'px'; s1.textContent = t('str_khz_mark', {n: k / 1000});
			box.appendChild(s1);
		}
		pl.appendChild(box);
	}
	d.addEventListener('load', function (e) { if (e.target && e.target.tagName === 'IMG' && e.target.closest('.rp-player')) hearScale(); }, true);
	var onHearing = function () {
		hearScale();
		// the clip playing changes to the new sound, from where it was
		var a = d.querySelector('.rp-player audio'), item = items[idx];
		if (!a || !item) return;
		var at = a.currentTime || 0, was = !a.paused;
		a.src = window.bsClipSrc ? bsClipSrc(item.dataset.clip) : item.dataset.clip;
		a.addEventListener('loadedmetadata', function () { try { a.currentTime = at; } catch (x) {} }, {once: true});
		if (was) a.play().catch(function () {});
	};
	document.addEventListener('bs:hearing', onHearing);
	window.addEventListener('resize', hearScale);
	// every handler of this player and the clip being preloaded go with it
	function dispose() {
		document.removeEventListener('bs:hearing', onHearing);
		window.removeEventListener('resize', hearScale);
		document.removeEventListener('keydown', key);
		window.removeEventListener('popstate', onPop);
		if (preloaded) { preloaded.removeAttribute('src'); preloaded.load(); preloaded = null; }
		// and its timers and observer (2026-11-06 review): a pending "leaving" close, a palette redraw, the Undo offer
		clearTimeout(rpQueueTimer); rpLeaveRestore = null;
		clearTimeout(specTimer); clearTimeout(undoTimer); undoFn = null;
		if (padObserver) { padObserver.disconnect(); padObserver = null; }
		if (window.rpDispose === dispose) window.rpDispose = null;
	}
	// closed once (2026-11-06 review: Esc during the end-of-list message and its timer both closed, so leave() went back twice)
	var closed = false;
	function close() {
		if (closed) return;
		closed = true;
		d.querySelectorAll('audio').forEach(function (a) { a.pause(); });
		d.querySelectorAll('.custom-audio-player').forEach(function (o) { if (o._capDispose) o._capDispose(); });
		d.remove(); dispose();
		if (opener && opener.isConnected && opener.focus) opener.focus(); else if (el && el.isConnected && el.focus) el.focus();
		document.dispatchEvent(new CustomEvent('rp:closed', {detail: {answered: answered}}));
		// the focus goes back to what opened the player (its row's Review button when the opener left the page)
		var back = opener && document.contains(opener) ? opener : (items[idx] && document.contains(items[idx]) ? items[idx].querySelector('button.validatebtn') : null);
		if (back && back.focus) try { back.focus({preventScroll: true}); } catch (e) { back.focus(); }
	}
	// Tab and Shift+Tab cycle through the player's own controls while it is open
	function trap(e) {
		var list = Array.prototype.filter.call(d.querySelectorAll('button, select, input, textarea, a[href], [tabindex="0"]'), function (x) {
			return !x.disabled && x.getClientRects().length && getComputedStyle(x).visibility !== 'hidden';
		});
		if (!list.length) return;
		var i = list.indexOf(document.activeElement);
		if (i < 0) { e.preventDefault(); list[e.shiftKey ? list.length - 1 : 0].focus(); }
		else if (!e.shiftKey && i === list.length - 1) { e.preventDefault(); list[0].focus(); }
		else if (e.shiftKey && i === 0) { e.preventDefault(); list[list.length - 1].focus(); }
	}
	function focusFirst() {
		var b = d.classList.contains('notmode') ? d.querySelector('.rp-cause') : d.querySelector('.rp-opt:not(.rp-qopt)');
		if (b && b.getClientRects().length) try { b.focus({preventScroll: true}); } catch (e) { b.focus(); }
	}
	// the reviewer closes the player (×, Esc, a click outside): a review started from Curation goes back there, at the
	// species reviewed (curation.php scrolls to it), owner 2026-10-20
	// closing goes back to the review's return point (rpReturnGo); review mode without one (an old link) to Validation
	var rpUnhist = function () {};
	function leave() {
		if (closed) return;
		var sci = items[idx] && items[idx].dataset.sci;
		close();
		// a list of its own (a confidence band): the player closes and the page stays
		if (ownList) { rpUnhist(false); return; }
		var reviewMode = /[?&]review=1/.test(location.search);
		if (reviewMode) {
			rpLeaveCancel();
			try { if (sci) sessionStorage.setItem('cur_return', sci); } catch (e) {}
		}
		// the page changes: the player's history entry stays (a Back there opens this page again); else it is taken back
		var r = rpReturnGet();
		var goes = reviewMode || !!(r && r.url && !rpSamePage(r.url));
		rpUnhist(goes);
		if (rpReturnGo()) return;
		if (reviewMode) rpNavigate('views.php?view=Review');
	}
	function key(e) {
		// the Share question (askModal's #spModal, species-modal.js) over the player has the keyboard: no answer, no Esc
		// closing the player, no Tab trap taking its focus (2026-11-06, #66)
		var sm = document.getElementById('spModal');
		if (sm && sm.style.display !== 'none' && sm.getClientRects().length) return;
		// Ctrl / Cmd / Alt + a letter is the browser's or the system's (Ctrl+C copied, Ctrl+R reloaded and answered)
		if (e.ctrlKey || e.metaKey || e.altKey) return;
		if (e.key === 'Tab') { trap(e); return; }
		if (e.defaultPrevented) return;  // already handled (ui-standard.js: Enter / Space on an icon button)
		// greyed out with the "opening next species" / "that was the last" message: only Esc and Undo
		if (d.classList.contains('rp-leaving') && e.key !== 'Escape' && e.key !== 'z' && e.key !== 'Z') return;
		var g = e.target || {}, tag = g.tagName || '', typ = String(g.type || '').toLowerCase();
		if (g.classList && g.classList.contains('rp-search')) { if (e.key === 'Escape') { d.classList.remove('notmode'); focusFirst(); } return; }
		// a field that takes typing (the palette's numbers, a select) keeps every key, before the Change species digits
		// below: a 5 typed in Floor picked the fifth species (#66)
		var typing = tag === 'TEXTAREA' || tag === 'SELECT' || (tag === 'INPUT' && !/^(checkbox|radio|range|button|submit|reset)$/.test(typ));
		if (typing || (g.closest && g.closest('.rp-spec'))) return;
		// Space and the arrows on a checkbox or a slider (the play bar's seek) stay with it (WCAG 2.1.1); Space on a
		// button presses it, except on the answers and causes, where the focus rests on opening (Space there plays / pauses,
		// as the shortcuts line says; Enter presses them)
		if (e.key === ' ' && (tag === 'INPUT' || (tag === 'BUTTON' && !(g.closest && g.closest('.rp-opt, .rp-cause, .rp-mdel, .rp-delete'))))) return;
		if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'ArrowUp' || e.key === 'ArrowDown') && tag === 'INPUT' && typ === 'range') return;
		// a held key repeats: one answer per press (Y N R C X and Z)
		if (e.repeat && /^[ynrcxz]$/i.test(e.key)) return;
		if (d.classList.contains('notmode')) {
			if (e.key === 'Escape') { d.classList.remove('notmode'); focusFirst(); return; }
			var n = parseInt(e.key, 10), alts = d.querySelectorAll('.rp-alts .rp-alt');
			if (n >= 1 && n <= alts.length) { e.preventDefault(); alts[n - 1].click(); }
			return;
		}
		if (e.key === 'Escape') { leave(); return; }
		if (d.classList.contains('rp-leaving')) { if (e.key === 'z' || e.key === 'Z') { e.preventDefault(); doUndo(); } return; }
		var j = e.key === 'ArrowRight' ? step(idx, 1) : (e.key === 'ArrowLeft' ? step(idx, -1) : -2);
		if (j >= 0) { e.preventDefault(); show(j); return; }
		if (j === -1) return;
		if (e.key === ' ') {
			e.preventDefault();
			var a = d.querySelector('.rp-player audio');
			// the hearing aid switched while the clip was paused: the clip player dropped its source for the other sound
			// (custom-audio-player.js bs:hearing), so it is given again here (2026-11-16 review: Space then played nothing)
			if (a && a.paused && !a.getAttribute('src') && items[idx]) a.src = window.bsClipSrc ? bsClipSrc(items[idx].dataset.clip) : items[idx].dataset.clip;
			if (a) { if (a.paused) a.play().catch(function () {}); else a.pause(); }
			return;
		}
		if (e.key === 'l' || e.key === 'L') { e.preventDefault(); d.querySelector('[data-sp=loop]').click(); return; }
		if (e.key === 'z' || e.key === 'Z') { e.preventDefault(); doUndo(); return; }
		// the answer keys keep the 350 ms guard of the buttons (run 19, US30-34: Y right after a new detection answered it)
		if (e.key === 'x' || e.key === 'X') { e.preventDefault(); if (!tooSoon()) reject('ignore'); return; }  // Ignore (owner 2026-10-23)
		var k = {y: 'yes', n: 'no', r: 'unsure', c: 'clear'}[String(e.key || '').toLowerCase()];  // R = Review later (owner 2026-10-23, was U)
		if (k) { e.preventDefault(); if (!tooSoon()) answer(k); }
	}
	// Share (owner 2026-11-01, US-143): a small window (scripts/share.php) hands the clip, its spectrogram and a text to the
	// device's share sheet; browsers allow that only over https, so on http the station switches https on for a moment
	// (scripts/https_temp.php, as the GPS of the location map) and opens the window on https; https goes off when it closes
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
	function share(item) {
		var url = 'scripts/share.php?file=' + encodeURIComponent(item.dataset.file || '');
		if (location.protocol === 'https:') { window.open(url, 'bsshare', 'width=480,height=640'); return; }
		var msg = d.querySelector('.rp-msg');
		var text = t('str_sharing_the_audio_and_the_help') + '\n'
			+ t('str_the_station_few_minutes_help') + '\n'
			+ t('str_the_first_click_advanced_help') + '\n'
			+ t('str_then_tap_share_in_the_window_help');
		askModal(t('str_share_this_detection'), text, t('str_continue'), false, t('str_cancel')).then(function (ok) {
			if (!ok) return;
			var w = window.open('', 'bsshare', 'width=480,height=640');
			if (!w) { msg.textContent = t('str_the_browser_blocked_the_window_help'); return; }
			try { w.document.body.innerHTML = '<p style="font-family:sans-serif">' + t('str_switching_https_on') + '</p>'; } catch (e) {}
			var off = function () { var o = new XMLHttpRequest(); o.open('POST', 'scripts/https_temp.php?off=1', true); o.send(); };
			var x = new XMLHttpRequest();
			x.onload = function () {
				var r = {}; try { r = JSON.parse(this.responseText); } catch (e) {}
				if (this.status === 401) r.error = t('str_log_in_first');
				if (!r.ok) { try { w.close(); } catch (e) {} msg.textContent = r.error || t('str_cannot_switch_https_on'); return; }
				httpsReady('scripts/', function () {
					w.location.href = 'https://' + location.host + '/' + url;
					var watch = setInterval(function () { if (w.closed) { clearInterval(watch); off(); } }, 1000);
				}, function () { try { w.close(); } catch (e) {} off(); msg.textContent = t('str_cannot_switch_https_on'); });
			};
			x.onerror = function () { try { w.close(); } catch (e) {} msg.textContent = t('str_cannot_switch_https_on'); };
			x.open('POST', 'scripts/https_temp.php?on=1', true);
			x.send();
		});
	}
	// tools: protect / share (top right) and delete (bottom), on the current detection
	function tool(which) {
		var item = items[idx], file = item.dataset.file;
		if (which === 'share') { share(item); return; }
		if (which === 'lock') {
			var add = item.dataset.locked !== '1';
			// only the icon changes: the sound keeps playing; a refusal or no answer says so (2026-11-06, #68)
			rpRequest('POST', 'play.php?excludefile=' + encodeURIComponent(file) + (add ? '&exclude_add=true' : '&exclude_del=true'), {
				expect: function (r) { return r.trim() === 'OK'; },
				ok: function () { item.dataset.locked = add ? '1' : '0'; if (items[idx] === item) toolIcons(item); d.querySelector('.rp-msg').textContent = add ? t('str_protected_from_the_disk_purge') : t('str_no_longer_protected'); },
				fail: function (kind, x) { d.querySelector('.rp-msg').textContent = notSaved(kind === 'auth' ? 'reply' : kind, x, item); }
			});
		}
	}
	d.querySelectorAll('.rp-vol [data-vol], .rp-tmute').forEach(function (b) { b.onclick = function () { volume(b.dataset.vol); }; });
	applyVolume(null);
	applySpeed(null);
	d.addEventListener('click', function (e) { var b = e.target.closest && e.target.closest('[data-t]'); if (b && d.contains(b)) tool(b.dataset.t); });
	// the species page opens in a new tab: the clip stops here, it does not go on playing behind it (owner 2026-11-17);
	// a middle click (auxclick) opens it too
	['click', 'auxclick'].forEach(function (ev) {
		d.addEventListener(ev, function (e) {
			if (e.target.closest && e.target.closest('.rp-sppage')) d.querySelectorAll('audio').forEach(function (a) { a.pause(); });
		});
	});
	d.addEventListener('keydown', function (e) { var b = e.target.closest && e.target.closest('[data-t]'); if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); e.stopPropagation(); tool(b.dataset.t); } });
	// Delete became Ignore (owner 2026-10-22): nothing leaves the database in a review, every detection keeps its answer
	d.querySelector('.rp-delete').onclick = function () { if (!tooSoon()) reject('ignore'); };
	d.querySelector('.rp-mdel').onclick = function () { if (!tooSoon()) reject('ignore'); };
	// Previous / Next species (owner 2026-10-18): only in a review started from Curation (review mode + its species list)
	var spnav = d.querySelector('.rp-spnav'), spSci = (items[idx] && items[idx].dataset.sci) || '';
	var inQueue = reviewModeOn(items[idx]) && spSci && (reviewQueueNeighbour(spSci, 1) || reviewQueueNeighbour(spSci, -1));
	// the rows carry Skip reviewed too (owner 2026-11-01): always shown, the species buttons only in a Curation review
	d.querySelector('.rp-mspnav').classList.add('on');
	d.querySelector('.rp-mspnav').classList.toggle('noq', !inQueue);
	spnav.classList.toggle('noq', !inQueue);  // desktop: Skip reviewed is above the detection list  // phone: Skip reviewed is on the lock's row
	d.querySelectorAll('[data-spnav]').forEach(function (b) { b.style.display = inQueue ? '' : 'none'; });
	d.querySelectorAll('[data-spnav]').forEach(function (b) {
		var dir = parseInt(b.dataset.spnav, 10);
		b.disabled = !reviewQueueNeighbour(spSci, dir);
		b.onclick = function () { reviewQueueNext(spSci, 0, null, dir); };
	});
	// Spectrogram / Audio fold their settings on every screen (remembered in this browser, folded at first)
	d.querySelectorAll('.rp-tg').forEach(function (b) {
		var cls = 'show-' + b.dataset.tg, k = 'rp_tg_' + b.dataset.tg;
		var set = function (on) { d.classList.toggle(cls, on); b.classList.toggle('on', on); try { localStorage.setItem(k, on ? '1' : '0'); } catch (e) {} };
		try { set(localStorage.getItem(k) === '1'); } catch (e) { set(false); }
		b.onclick = function () { set(!d.classList.contains(cls)); };
	});
	var padObserver = null;
	// phone (owner 2026-10-25): "Detection 1 of 4" and its bar on top of the fixed answer bar, always in sight, and the
	// page scrolls far enough for nothing to stay under that bar
	if (window.matchMedia('(max-width:800px)').matches) {
		var opts = d.querySelector('.rp-opts'), prog = d.querySelector('.rp-prog');
		if (opts && prog && prog.parentNode !== opts) opts.insertBefore(prog, opts.firstChild);
		var box = d.querySelector('.rp-box');
		if (opts && box && window.ResizeObserver) { padObserver = new ResizeObserver(function () { box.style.paddingBottom = (opts.offsetHeight + 12) + 'px'; }); padObserver.observe(opts); }
	}
	// closing (owner 2026-11-03): ×, Close at the bottom of the phone's bar, Esc, a click beside the box, pulling the box
	// down by its handle, and the phone's Back button (a history entry while the player is open; closing otherwise takes
	// that entry back, so Back afterwards leaves the page as before)
	var rpHist = false;
	// a player opened over one still open keeps that one's entry (Gitea #158: one entry per reopen was left behind)
	try { if (history.state && history.state.rp) rpHist = true; else { history.pushState({rp: 1}, ''); rpHist = true; } } catch (e) {}
	var onPop = function () { rpHist = false; leave(); };
	window.addEventListener('popstate', onPop);
	rpUnhist = function (keep) {
		window.removeEventListener('popstate', onPop);
		if (rpHist && !keep) { try { history.back(); } catch (e) {} }
		rpHist = false;
	};
	d.querySelector('.rp-close').onclick = leave;
	d.querySelector('.rp-mclose').onclick = leave;
	d.onclick = function (e) { if (e.target === d) leave(); };
	(function () {
		var grab = d.querySelector('.rp-grab'), box = d.querySelector('.rp-box'), y0 = null, dy = 0;
		if (!grab || !box) return;
		grab.addEventListener('pointerdown', function (e) { y0 = e.clientY; dy = 0; box.classList.add('rp-pulling'); try { grab.setPointerCapture(e.pointerId); } catch (x) {} });
		grab.addEventListener('pointermove', function (e) { if (y0 === null) return; dy = Math.max(0, e.clientY - y0); box.style.transform = 'translateY(' + dy + 'px)'; });
		var end = function () {
			if (y0 === null) return;
			y0 = null; box.classList.remove('rp-pulling');
			if (dy > 90) leave(); else box.style.transform = '';
		};
		grab.addEventListener('pointerup', end);
		grab.addEventListener('pointercancel', end);
	})();
	// the cause buttons share the look (rp-opt) but answer through reject() (bound above, with the hour option)
	d.querySelectorAll('.rp-opt:not(.rp-qopt)').forEach(function (b) { b.onclick = function () { if (!tooSoon()) answer(b.dataset.v); }; });
	d.querySelectorAll('[data-nav]').forEach(function (b) { b.onclick = function () { var j = step(idx, parseInt(b.dataset.nav, 10)); if (j >= 0) show(j); }; });
	d.querySelector('.rp-bar').onclick = function (e) { if (e.target.dataset.j) show(parseInt(e.target.dataset.j, 10)); };
	// Skip reviewed: on unless switched off in this browser
	var skipBoxes = d.querySelectorAll('.rp-skipbox'), skipOn = true;
	try { skipOn = localStorage.getItem('rp_skip') !== '0'; } catch (e) {}
	skipBoxes.forEach(function (skipBox) {
		skipBox.checked = skipOn;
		skipBox.onchange = function () {
			skipBoxes.forEach(function (o) { o.checked = skipBox.checked; });
			try { localStorage.setItem('rp_skip', skipBox.checked ? '1' : '0'); } catch (e) {}
			// the message as it was, without the text of its Undo button (2026-11-16 review: "...next detectionUndo")
			var m = d.querySelector('.rp-msg').cloneNode(true);
			m.querySelectorAll('button').forEach(function (b) { b.remove(); });
			// the line breaks static/sentence-lines.js put between its sentences come back as spaces ("Yes.That was...")
			m.querySelectorAll('br').forEach(function (b) { b.replaceWith(' '); });
			show(idx, m.textContent);
		};
	});
	specInit();
	document.addEventListener('keydown', key);
	window.rpDispose = dispose;
	show(idx);
	focusFirst();
}
