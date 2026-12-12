//##############################################################################
// homepage/companion/sw.js - BIRDSUITE FIELD COMPANION
//
// PURPOSE:
//   BirdSuite field companion: kept on the phone so it opens without any network (US-120)
//
// DEPENDENCIES:
//   - (none beyond the system)
//
// USAGE:
//   navigator.serviceWorker.register('sw.js'), by homepage/companion/index.html
//##############################################################################

// v2 (2026-11-17, #168): v1 could hold the station's main page as './', which the station served for /companion/; v3: the
// read-only companion of a station without a password of its own (US-57); v4: Bluetooth always on by default (2026-11-18)
var CACHE = 'birdsuite-field-v6';  // v6: the texts in the phone's language (i18n.js, bug #170, 2026-12-11)
self.addEventListener('install', function (e) { e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(['./', './index.html', './i18n.js', './manifest.json']); })); });
self.addEventListener('activate', function (e) { e.waitUntil(caches.keys().then(function (k) { return Promise.all(k.filter(function (n) { return n !== CACHE; }).map(function (n) { return caches.delete(n); })); })); });
// the network first, so a new version of the page always wins; the copy kept on the phone only without a network. Only
// a good answer to a GET is kept (2026-11-14 review: an error page of the station, a 404 or a 502 while it restarted,
// replaced the good copy and was what opened offline; a request other than GET cannot be kept and threw)
// A network that does not answer (2026-11-16 review: in the field the phone is on mobile data or a WiFi where the
// station's address leads nowhere, so the request hung until the browser gave up, half a minute or more, before the
// kept copy opened): after 3 s the kept copy is shown, when there is one; the answer of the network, if it still
// comes, is kept for the next opening
self.addEventListener('fetch', function (e) {
	if (e.request.method !== 'GET') return;
	var kept = function () { return caches.match(e.request); };
	// an error answer (the station restarting, a 502 of its web server) opens the kept copy when there is one (2026-11-16
	// review: the error page was shown although the good copy was on the phone)
	var net = fetch(e.request).then(function (r) {
		if (r.ok) { var copy = r.clone(); caches.open(CACHE).then(function (c) { return c.put(e.request, copy); }).catch(function () {}); return r; }
		return kept().then(function (m) { return m || r; });
	});
	var late = new Promise(function (resolve) { setTimeout(function () { kept().then(resolve); }, 3000); });
	e.respondWith(Promise.race([
		net.catch(function () { return kept().then(function (m) { return m || Response.error(); }); }),
		// no kept copy after 3 s: the network's answer, however long it takes
		late.then(function (m) { return m || net.catch(function () { return Response.error(); }); })
	]));
	e.waitUntil(net.catch(function () {}));
});
