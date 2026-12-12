//##############################################################################
// homepage/static/detection-actions.js - DETECTION ACTIONS SHARED BY THE RECORDINGS, TODAY'S DETECTIONS AND
//
// PURPOSE:
//   Detection actions shared by the Recordings, Today's Detections and Overview pages: delete, change the
//   species, protect from purge (lock) and frequency shift — all through play.php (owner 2026-10-08). US-122:
//   window.t comes from ui_js() in the page head; a page opened on its own without it shows the English text
//
// DEPENDENCIES:
//   - homepage/static/ui-standard.js
//   - homepage/static/review-player.js
//
// USAGE:
//   <script src="static/detection-actions.js">, loaded by scripts/detection.php, scripts/overview.php,
//   scripts/play.php, scripts/species_page.php; named in homepage/static/overview.js,
//   homepage/static/species-page.js
//##############################################################################

if (typeof window.t !== 'function') window.t = function (s, v) { if (v) for (var k in v) s = s.split('{' + k + '}').join(v[k]); return s; };
function deleteDetection(filename,copylink=false) {
	// asked through the app's modal (bsAsk, static/ui-standard.js), No is the default answer
	bsAsk(t("str_delete_this_detection_it_leaves_help"), true).then(function (ok) {
		if (!ok) return;
		const xhttp = new XMLHttpRequest();
		xhttp.onload = function() {
			if(this.responseText == "OK"){
				if(copylink == true) {
					window.top.close();
				} else {
					location.reload();
				}
			} else {
				bsNotice(this.responseText);
			}
		}
		xhttp.onerror = function() { bsNotice(t("str_not_changed_network_error")); };
		// the name as one value of the address (2026-11-14 review: a "&", "#" or "+" in a folder or file name cut or changed it)
		xhttp.open("POST", "play.php?deletefile="+encodeURIComponent(filename), true);
		xhttp.send();
	});
}

function toggleLock(filename, type, elem) {
	const xhttp = new XMLHttpRequest();
	const was = elem.getAttribute("src");
	// refused or no answer: the icon it had comes back (2026-11-14 review: the spinner stayed for good) with the reason
	const failed = function (why) { elem.setAttribute("src", was); bsNotice(why); };
	xhttp.onload = function() {
		if(this.responseText == "OK"){
			if(type == "add") {
				elem.setAttribute("src","images/lock.svg");
				elem.setAttribute("title", t("str_this_file_is_excluded_from_help"));
			} else {
				elem.setAttribute("src","images/unlock.svg");
				elem.setAttribute("title", t("str_this_file_will_be_deleted_when_help"));
			}
			// the next click does the opposite, with the same file (2026-11-14 review: the onclick text was rewritten with
			// replace("del","add"), which hit the first "del" or "add" of the file name instead, e.g. Corythopis_delalandi,
			// so the third click sent a wrong name and the clip could not be protected again)
			elem.onclick = function () { toggleLock(filename, type == "add" ? "del" : "add", elem); };
		} else {
			failed(this.status === 401 ? t("str_log_in_first") : this.responseText);
		}
	}
	xhttp.onerror = function() { failed(t("str_not_changed_network_error")); };
	xhttp.open("POST", "play.php?excludefile="+encodeURIComponent(filename)+(type == "add" ? "&exclude_add=true" : "&exclude_del=true"), true);
	xhttp.send();
	elem.setAttribute("src","images/spinner.gif");
}


// Review: reviewDetection() lives in static/review-player.js (the one review widget of the interface)
