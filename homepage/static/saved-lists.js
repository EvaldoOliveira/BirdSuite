//##############################################################################
// homepage/static/saved-lists.js - THE LIST LINE: SAVED LISTS CHOSEN, SAVED, DELETED, CLEARED
//
// PURPOSE:
//   The script of the list line under a table (owner 2026-11-04): a saved list chosen in the picklist is
//   loaded (asked first when the table has changes not saved), Save writes over the current one, Save as asks
//   a name (asked again before one is replaced), Delete a saved list moves one out of the picklist. One
//   implementation for the four species list pages and for the manual confidences of the Species list (owner
//   2026-11-09), which also has Clear all: the values in use are saved first, then every species follows the
//   station's confidence again.
//
// DEPENDENCIES:
//   - static/species-modal.js (bsNotice, bsPrompt, bsPick), static/ui-standard.js (bsAsk, window.t)
//   - scripts/species_lists.php (POST action, kind, name, replace)
//   - the page prints, before this file: LIST_KIND (include, exclude, whitelist, nocturnal, confidence),
//     LIST_NAMES (the saved lists), LIST_CHANGED, LIST_CUR (the current one, '' when none), LIST_DELETABLE
//
// USAGE:
//   <script src="static/saved-lists.js"> in scripts/species_list.php and scripts/species_tools.php
//##############################################################################

//##############################################################################
// the request and its answer
//##############################################################################
function listPost(action, name, replace) {
	const fd = new FormData();
	fd.append('action', action); fd.append('kind', LIST_KIND); fd.append('name', name);
	if (replace) fd.append('replace', '1');
	return fetch('scripts/species_lists.php', {method: 'POST', body: fd, credentials: 'same-origin'})
		.then(r => r.text().then(txt => ({ok: r.ok, status: r.status, txt: txt.trim()})))
		.catch(() => ({ok: false, txt: window.t('str_not_changed_network_error')}));
}
function listDone(r) {
	if (r.status === 401) { bsNotice(window.t('str_log_in_first')); return; }
	bsNotice(r.txt).then(() => location.reload());
}

//##############################################################################
// choose (load), save, save as, delete
//##############################################################################
// a list chosen: loaded; changes not saved are asked about first
function listLoad(sel) {
	const n = sel.value;
	if (!n) return;
	const go = () => listPost('activate', n).then(listDone);
	if (!LIST_CHANGED) { go(); return; }
	bsAsk(window.t('str_discard_changes_and_load', {name: n}), true).then(ok => { if (ok) go(); else sel.value = LIST_CUR; });
}
// Save: over the current list, no name to type
function listSave(n, replace) {
	listPost('save', n, replace).then(r => {
		if (r.txt === 'EXISTS') {
			bsAsk(window.t('str_list_exists_replace', {name: n}), true, window.t('str_replace')).then(ok => { if (ok) listSave(n, true); });
			return;
		}
		listDone(r);
	});
}
// Save as: a name (the current list's to start with), or one of the saved lists picked from the box (a table that came
// from elsewhere updates the list chosen there, owner 2026-11-04); asked again before an existing list is replaced
function listSaveAs() {
	const p = bsPrompt(window.t('str_name_of_the_list'), LIST_CUR);
	const inp = document.querySelector('#spModalText input');
	// a picklist of the saved lists above the name (owner 2026-11-04): one picked = its name in the box (that list is
	// updated, after the question), or a new name typed in the box
	if (inp && LIST_NAMES.length) {
		const pick = document.createElement('select');
		pick.style.cssText = 'width:100%;box-sizing:border-box;margin-bottom:6px';
		pick.setAttribute('aria-label', window.t('str_name_of_the_list'));  // a name for the picklist (run 5, axe select-name)
		pick.innerHTML = '<option value="">' + window.t('str_new_name_below') + '</option>'
			+ LIST_NAMES.map(n => '<option' + (n === LIST_CUR ? ' selected' : '') + '>' + n.replace(/</g, '&lt;') + '</option>').join('');
		pick.onchange = () => { inp.value = pick.value; if (!pick.value) inp.focus(); };
		inp.oninput = () => { pick.value = LIST_NAMES.indexOf(inp.value.trim()) >= 0 ? inp.value.trim() : ''; };
		inp.parentNode.insertBefore(pick, inp);
	}
	p.then(n => {
		if (n === null) return;
		n = n.trim();
		if (!/^[A-Za-z0-9_-]{1,40}$/.test(n)) { bsNotice(window.t('str_name_letters_digits_and_only')); return; }
		listSave(n, false);
	});
}
// a saved list wrong or no longer wanted: picked, asked again, moved out of the picklist (not the active Allowed species)
function listDelete() {
	bsPick(window.t('str_delete_which_saved_list'), LIST_DELETABLE, window.t('str_delete')).then(n => {
		if (!n) return;
		bsAsk(window.t('str_delete_the_saved_list_q', {name: n}), true, window.t('str_delete')).then(ok => { if (ok) listPost('delete', n).then(listDone); });
	});
}

//##############################################################################
// the manual confidences: Clear all, and a value changed in the table
//##############################################################################
// Clear all (owner 2026-11-09): asked first, No is the default; the station saves the values in use before it clears
// them and its answer names the saved list to choose to go back
function listReset() {
	askModal(window.t('str_clear_the_manual_confidences_q'), window.t('str_clear_the_manual_confidences_help'), window.t('str_clear_all'), true)
		.then(ok => { if (ok) listPost('reset', '').then(listDone); });
}
// a value saved in the table: the line shows "changed" and its Save without a reload
function listMarkChanged() {
	LIST_CHANGED = true;
	document.querySelectorAll('.splist-line [data-when-changed]').forEach(el => { el.hidden = false; });
}
