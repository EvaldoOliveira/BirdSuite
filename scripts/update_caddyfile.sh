#!/usr/bin/env bash
################################################################################
# scripts/update_caddyfile.sh - THE WEB SERVER CONFIGURATION (CADDYFILE)
#
# PURPOSE:
#   Writes the Caddyfile from the settings (the login on or off, the users, the site address, the trusted LAN)
#   and reloads Caddy; run by birdsuite-root caddyfile after a save of Station › Access.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/update_birdnet_snippets.sh
#   - scripts/web_password_hash.py
#   - scripts/settings_history.py
#   - scripts/field_daemon.py
#   - birdsuite-root (sudo helper)
#   - birdsuite-svc (sudo helper)
#
# USAGE:
#   bash scripts/update_caddyfile.sh
#   Referenced by scripts/install_services.sh, scripts/update_birdnet_snippets.sh
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
my_dir=$BS_SCRIPTS
set -x
# CADDYFILE_OUT set (owner 2026-10-23, least privilege): only write the configuration to that file, as the station user,
# for birdsuite-root caddyfile to check and install; unset: the installer / updater (root) writes and reloads it itself
OUT=${CADDYFILE_OUT:-$BS_CADDYFILE}
if [ -z "${CADDYFILE_OUT:-}" ]; then
	[ -d "$(dirname "$BS_CADDYFILE")" ] || mkdir "$(dirname "$BS_CADDYFILE")"
	if [ -f "$BS_CADDYFILE" ];then
		cp "$BS_CADDYFILE" "$BS_CADDYFILE.original"
	fi
fi
# Written into both variants (2026-10-23 test run; update_birdnet_snippets.sh writes the file again when it lacks them):
# - security headers: no MIME sniffing, no referrer to other sites, framed only by the station's own pages (the menu
#   frames its views), no plugins, no foreign <base>; scripts are not restricted, the pages use inline scripts
# - the files under /scripts that are not pages (shell and Python sources, databases, JSON / text data, logs, the
#   gotty binaries, the root helpers birdsuite-root / birdsuite-svc) answer 404 instead of downloading; no page fetches them (the chart JSON lives under /Charts)
# - the phones' and computers' internet checks (Android generate_204, Apple hotspot-detect, Windows connecttest, Firefox
#   canonical / success) go to the home page: on the station WiFi every name is the station, so the phone sees a login
#   page and opens the site by itself (owner 2026-10-25: Android got a 404, which reads as "no internet", and stayed put)
#   asked with the phone's own host name (the station WiFi answers every name with the station), they go to the station's
#   own address (10.42.N.1); any other foreign name is sent there too (below)
# - only the station's own names (2026-11-17 review 4, DNS rebinding: a site on the internet whose name was pointed at the
#   station's address was one origin with the station's pages, admin rights on an open station): any IPv4 / IPv6
#   address, localhost, the host name and host name.local, birdsuite-*.local (the field name, the fleet's names), the
#   host of BIRDNETPI_URL and EXTRA_HOST_NAMES; any other name is redirected to the station's own WiFi address (421 when
#   the station has none) and never gets a page (the pages check it too: lib/auth.php
#   station_host_ok)
# - no directory listings (no page links to the /By_Date folders; the recordings open from their pages)
# - pages, scripts and JSON compressed (zstd / gzip; Caddy leaves audio and pictures alone): a species list page went
#   from 1.6 MB to under 0.3 MB (2026-11-02 release run 4, PERF-50)
# - the live spectrogram (spectrogram.png, redrawn every few seconds) is always asked again, and answered 304 by its
#   ETag / Last-Modified while it did not change (owner 2026-11-06, Gitea #78): kept by the browser, never shown stale
# - the stylesheets, scripts, fonts and pictures of the pages asked with ?v=<version> (the file's time, printed by the
#   pages) are kept by the browser for a year without asking (2026-11-18 run 22: with no max-age every navigation asked
#   for each of them again); a changed file has another address. Only good answers (2xx): a 401 of the login or a 404
#   is never kept. Files asked without ?v=, the pages and the PHP endpoints are not touched (their ETag / own headers)
read -r -d '' HARDENING << 'EOF'
  encode zstd gzip
  header {
    X-Content-Type-Options nosniff
    Referrer-Policy same-origin
    X-Frame-Options SAMEORIGIN
    Content-Security-Policy "frame-ancestors 'self'; object-src 'none'; base-uri 'self'"
  }
  @livespec path /spectrogram.png
  header @livespec Cache-Control no-cache
  @versioned {
    path /static/* /images/* /style.css
    query v=*
  }
  header @versioned {
    Cache-Control "max-age=31536000, immutable"
    match status 2xx
  }
  @captive {
    path /generate_204 /gen_204 /hotspot-detect.html /library/test/success.html /ncsi.txt /connecttest.txt /canonical.html /success.txt
    not expression `@HOSTOK@`
  }
  redir @captive @CAPTIVE@ 302
  @captiveown {
    path /generate_204 /gen_204 /hotspot-detect.html /library/test/success.html /ncsi.txt /connecttest.txt /canonical.html /success.txt
    expression `@HOSTOK@`
  }
  redir @captiveown / 302
  @foreignhost {
    not expression `@HOSTOK@`
  }
  @FOREIGN@
  @internal path_regexp "^/scripts/(.*[.](sh|py|pyc|db|db-journal|db-wal|db-shm|json|txt|log|conf|sha256|csv|whl|env)|gotty.*|birdsuite-(root|svc)|(.*/)?__pycache__/.*)$"
  respond @internal 404
EOF
# the station's names (above): each one checked (letters, digits, - and . only, so nothing else reaches the Caddyfile), a
# dot matched as [.], case ignored; the regular expression has no { } or backslash (Caddy reads {...} as a placeholder)
host_names=$(hostname 2>/dev/null)
host_names="$host_names $host_names.local"
url_host=${BIRDNETPI_URL:-}
url_host=${url_host#*://}; url_host=${url_host%%[/:]*}
host_names="$host_names $url_host ${EXTRA_HOST_NAMES:-}"
HOST_RE='localhost|[0-9.]+|[][0-9a-f:.]*:[][0-9a-f:.]*|birdsuite(-[0-9a-f]+)?[.]local'
for n in ${host_names,,}; do
	n=${n%.}
	[[ $n =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?([.][a-z0-9]([a-z0-9-]*[a-z0-9])?)*$ ]] && [ ${#n} -le 253 ] || continue
	HOST_RE="$HOST_RE|${n//./[.]}"
done
HOSTOK="{http.request.host}.matches(\"(?i)^($HOST_RE)[.]?\$\")"
# the phones' internet checks under a foreign name, on the station WiFi: to the station's own address there
# (scripts/field_net.py ap_addr, 10.42.N.1); unknown, the page of the name asked (refused as foreign)
CAPTIVE=/
ap=$(cd "$BS_SCRIPTS" && python3 -c 'import field_net; print(field_net.ap_addr())' 2>/dev/null)
[[ $ap =~ ^10[.]42[.][0-9]{1,3}[.]1$ ]] && CAPTIVE="http://$ap/"
HARDENING=${HARDENING//@HOSTOK@/$HOSTOK}
HARDENING=${HARDENING//@CAPTIVE@/$CAPTIVE}
# any other foreign name goes to the station's own address too, not 421 (owner 2026-12-14: a Samsung phone checks the
# internet at its own addresses, got 421, said "no internet" and never showed the station's login page; it worked before
# the 421 of 2026-11-17); a redirect gives no page under the foreign name, so DNS rebinding stays closed. Without the
# station WiFi address there is nowhere to send it: 421 as before
# A foreign name that arrived on an IPv4 address goes to that same address (bug #191, owner 2026-12-20): a browser on
# the home network that used a name the station does not know (the router's birdsuite.lan, a Pi-hole name) opens the
# station at the address it reached, with the same path; on the station WiFi that address is 10.42.N.1, the captive
# portal as before. The redirect names an address, so DNS rebinding stays closed (no page under the foreign name).
# Arrived on IPv6 (an address that cannot go in a URL as it is): the station WiFi address, or 421 without one
if [ "$CAPTIVE" != / ]; then FOREIGN="redir @foreignhost $CAPTIVE 302"; else FOREIGN="respond @foreignhost 421"; fi
FOREIGN="@foreignv4 {
    not expression \`$HOSTOK\`
    expression \`{http.request.local.host}.matches(\"^[0-9.]+\$\")\`
  }
  redir @foreignv4 {http.request.scheme}://{http.request.local.host}{uri} 302
  $FOREIGN"
HARDENING=${HARDENING//@FOREIGN@/$FOREIGN}
# the password of the pages, when one is set: the same paths as before behind it
# (the pages of the Simple menu used to open without the password; since 2026-11-02 everything asks for it)
PUBLIC_SCRIPTS_RETIRED="/scripts/gps.php /scripts/location_switch.php /scripts/stations.php /scripts/ui_lang.php /scripts/status.php /scripts/curation.php /scripts/species_tools.php /scripts/species_page.php /scripts/ebird.php /scripts/detections_dashboard.php /scripts/seasonality.php /scripts/appearance.php /scripts/email_settings.php /scripts/telegram_settings.php /scripts/network.php /scripts/models.php"
AUTH=
# a password on everything (owner 2026-11-02): every page, endpoint, stream, log, terminal and file view asks for the
# web login; while no password is set the factory one (BS_WEB_PASSWORD_DEFAULT) is asked, so a station is never open, and
# it opens only Station › Access, to set the station's own (bug #60, common.php login_user()).
# The station's own calls (localhost: the cache warmer, the notification pictures) do not log in.
# the stored password is its bcrypt hash (SEC-15; scripts/web_password_hash.py) and goes in as it is; the factory
# password, or a plain value left by an older station, is hashed here
{ set +x; } 2>/dev/null # neither the plaintext nor the hash must reach a trace
if [[ ${CADDY_PWD:-} =~ ^\$2[aby]\$ ]]; then
	HASHWORD=$CADDY_PWD
else
	HASHWORD=$(caddy hash-password --plaintext "${CADDY_PWD:-$BS_WEB_PASSWORD_DEFAULT}")
fi
set -x
WEB_USER=${CADDY_USER:-birdsuite}
{ set +x; } 2>/dev/null # the accounts and their hashes never reach a trace
# the accounts (US-56): the web login of Station › Access, then every other named user of config/users.json (its own
# bcrypt hash; the file is read, never sourced; a name is letters and digits, a hash only bcrypt characters)
CREDS="    ${WEB_USER} ${HASHWORD}"
# what has no page in front and reaches the machine (terminal, files, the database editor, the hardware page): the
# admins only, the main user and the named users of role admin (2026-11-16 review 4: every named user passed, a viewer
# opened Adminer; US-56 gives those to the admin role only)
ADMIN_CREDS=$CREDS
if [ -r "$BS_CONFIG/users.json" ]; then
	while IFS=' ' read -r u h r; do
		[[ $u =~ ^[A-Za-z0-9]{1,32}$ ]] && [[ $h =~ ^\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}$ ]] && [ "$u" != "$WEB_USER" ] || continue
		CREDS="$CREDS
    $u $h"
		[ "$r" = admin ] && ADMIN_CREDS="$ADMIN_CREDS
    $u $h"
	done < <(python3 -c 'import json,sys
d=json.load(open(sys.argv[1]))
for e in d.get("users", []):
    if not e.get("main") and e.get("hash"): print(e.get("name", ""), e["hash"], e.get("role", "viewer"))' "$BS_CONFIG/users.json" 2>/dev/null)
fi
# who is asked (US-53, owner 2026-11-04):
# - WEB_LOGIN=off: an open station, no login anywhere, no dialog (the pages' own checks answer yes too, common.php)
# - LAN_TRUST=everyone (the factory value): every request that is not the station's own asks, as since 2026-11-02
# - LAN_TRUST=household: a device on a private network (the LAN, the station WiFi, the VPN) opens the pages without the
#   login, the pages themselves ask where they show something sensitive and for every change (views.php, the view
#   registry); what has no page in front (the log, terminal and files services, the live audio, the database editor,
#   the hardware page) still asks there; every other device asks for everything
# no password set yet (bug #60): the factory password is never a login, so what has no page in front (terminal, files,
# the database editor, the hardware page, the live stream, the clips) sends to Station › Access, where the station's own
# password is set; and no login is asked at all (owner 2026-12-13: a new installation opens without a password, First
# Run sets one): the factory password is public, so asking for it protected nothing, and PHP gives a request without a
# login exactly what it gave the factory one (First Run, Station › Access; lib/auth.php factory_login)
NOPWD=
# the factory one stored as its hash counts as none (a new install writes it so); checked by PHP's bcrypt, the values
# passed in the environment, never on a command line
pwd_is_factory() {
	[ -z "${CADDY_PWD:-}" ] && return 0
	# still the typed value (the installation writes the Caddyfile before web_password_hash.py turns it into its hash;
	# 2026-12-13 clean install: the factory password as typed was taken for one of the station's own, and the new
	# station asked for the login)
	if ! [[ $CADDY_PWD =~ ^\$2[aby]\$ ]]; then
		[ "$CADDY_PWD" = "$BS_WEB_PASSWORD_DEFAULT" ]
		return
	fi
	BS_H=$CADDY_PWD BS_F=$BS_WEB_PASSWORD_DEFAULT php -r 'exit(password_verify(getenv("BS_F"), getenv("BS_H")) ? 0 : 1);' 2> /dev/null
}
if [ "${WEB_LOGIN:-on}" != off ] && pwd_is_factory; then
	NOPWD="  @nopwd {
    not remote_ip 127.0.0.1 ::1
    path /terminal* /files* /scripts/adminer.php* /phpsysinfo/* /log /log/* /stream /stream/* /By_Date/*
  }
  redir @nopwd /views.php?view=Access
"
fi
case "${WEB_LOGIN:-on}" in
	off) AUTH= ;;
	*)
		# (2026-11-16 review 4) the path matcher is exact without a "*": /scripts/adminer.php/x ran Adminer (PATH_INFO)
		# outside the login; both basicauth handlers run, an admin's login passes both, another role's fails this one
		ADMINONLY="  @adminonly {
    not remote_ip 127.0.0.1 ::1
    path /terminal* /files* /scripts/adminer.php* /phpsysinfo/* /log /log/*
  }
  basicauth @adminonly {
${ADMIN_CREDS}
  }
"
		if [ "${LAN_TRUST:-everyone}" = household ]; then
			AUTH="  @remote not remote_ip 127.0.0.1 ::1 private_ranges fe80::/10
  basicauth @remote {
${CREDS}
  }
  @lanadmin {
    not remote_ip 127.0.0.1 ::1
    path /log* /stream*
  }
  basicauth @lanadmin {
${CREDS}
  }
${ADMINONLY}"
		else
			# the page of a forgotten password opens from a private network without the login (US-53, scripts/password_reset.php)
			AUTH="  @remote {
    not remote_ip 127.0.0.1 ::1
    not {
      remote_ip private_ranges fe80::/10
      path /scripts/password_reset.php
    }
  }
  basicauth @remote {
${CREDS}
  }
${ADMINONLY}"
		fi
		;;
esac
# no password of the station's own: nothing asks for the factory one (see NOPWD above)
[ -n "$NOPWD" ] && AUTH=
set -x
# the access log (owner 2026-10-31): the origin of each settings change in state/settings_history.log
# (scripts/settings_history.py); readable by the web server's group, which the station user is in; rolled by Caddy
read -r -d '' ACCESS_LOG << 'EOF'
  log {
    output file /var/log/caddy/access.log {
      roll_size 10MiB
      roll_keep 5
      roll_keep_for 720h
      mode 0640
    }
  }
EOF
# the log, terminal and files services by their own path and what is under it (2026-11-14 review: /log* also took any
# other name starting with those letters at the top of the site, a /login.php or /logo.png, away from the pages);
# the live stream is only listened to through Caddy (2026-11-16 review 4: Icecast takes a source by PUT /stream with the
# source password, which the Services output shows on ffmpeg's command line)
# the phone companion by its folder (2026-11-17, #168): php_fastcgi looks for an index.php only, so /companion/ fell
# through to the site's index.php and served the main page; its own index.html is named here, and /companion goes to
# the folder so the page's relative links (sw.js, manifest.json) stay inside it
# an address that is no file of the site answers 404 (2026-12-11 run 23, #172): php_fastcgi's default try_files ends with
# index.php, so every unknown path got the home page with 200
read -r -d '' BODY << EOF
  root * ${BS_EXTRACTED}
${HARDENING}
  redir /companion /companion/ 308
  rewrite /companion/ /companion/index.html
  file_server
  handle /By_Date/* {
    respond @foreignhost 421
    file_server
  }
${NOPWD}${AUTH}  @streamread {
    path /stream
    method GET HEAD
  }
  reverse_proxy @streamread localhost:${BS_PORT_ICECAST}
  php_fastcgi unix//run/php/php-fpm.sock {
    try_files {path} {path}/index.php =404
  }
  # a login dialog cancelled or refused shows the way back (owner 2026-12-22; it was an empty page): the user name, the
  # forgotten-password page and the other ways (scripts/login_help.php, still a 401 that asks again)
  handle_errors 401 {
    rewrite * /scripts/login_help.php
    php_fastcgi unix//run/php/php-fpm.sock
  }
  @bslog path /log /log/*
  reverse_proxy @bslog localhost:${BS_PORT_LOG}
  @bsterminal path /terminal /terminal/*
  reverse_proxy @bsterminal localhost:${BS_PORT_TERMINAL}
  @bsfiles path /files /files/*
  reverse_proxy @bsfiles localhost:${BS_PORT_FILES}
EOF
# http by default (owner 2026-10-29, US-126): the pages, the links and the installer use http, no certificate warning.
# HTTPS_ALWAYS=1 (System › All settings): the site over https only, http sends the browser there (a temporary redirect).
# HTTPS_ALWAYS=2 (the factory default, owner 2026-12-25): http and https both, always, neither sends to the other; a
# browser that insists on https (Chrome "Always use secure connections") opens the page instead of "connection refused".
# 0: http only; https comes on for the few minutes of the temporary https (scripts/https_temp.php, state/https_temp)
# and goes off again (owner 2026-12-11, below).
# The https side has a certificate of the station's own (Caddy's local CA, tls internal), made at the first visit for the
# name or address the browser used (birdsuite-xx.local, 192.168.x.y, 10.42.N.1 in the field); the browser warns once per
# device. On-demand certificates are only issued for names the ask endpoint approves: here any name that reaches the
# station, since the station's own CA is trusted by nobody else.
HTTPS_MODE=off
if [ "${HTTPS_ALWAYS:-0}" = 1 ]; then
	HTTPS_MODE=always
elif [ "${HTTPS_ALWAYS:-0}" = 2 ]; then
	HTTPS_MODE=both
else
	until=$(cat "$BS_STATE/https_temp" 2>/dev/null)
	[[ "$until" =~ ^[0-9]+$ ]] && [ "$until" -gt "$(date +%s)" ] && HTTPS_MODE=temp
fi
HTTP_BODY=$BODY
# a temporary redirect (2026-11-18): https can be switched off again (Settings, the temporary https of the companion and
# the GPS), and a browser keeps a permanent one (308) for ever: the owner's phone kept going to https after it was off
# and got 'connection refused' on http too
[ "$HTTPS_MODE" = always ] && HTTP_BODY='  redir https://{host}{uri} 307'
# the Custom URL in the http block by its http form (2026-11-19 sweep: an https Custom URL with HTTPS_ALWAYS put the
# redirect on that very https address, which then sent the browser to itself for ever); its https side is the https
# block below, as for every other name
HTTP_URL=${BIRDNETPI_URL}
HTTPS_OWN=
if [ "$HTTPS_MODE" = always ] && [[ "$BIRDNETPI_URL" == https://* ]]; then
	HTTP_URL=${BIRDNETPI_URL/#https:\/\//http://}
	# and the address keeps a block of its own with the pages, so its certificate stays the one it had
	HTTPS_OWN=$BIRDNETPI_URL
fi
# Caddy's check runs as the station user, who may not write the access log (2026-10-31: the check failed on it and
# the GPS https was gone): the check gets the same file without the log block, the installed file has it
# skip_install_trust: the station's CA is for the browsers only; without it Caddy tries to add it to the system trust
# store through sudo at the first https start, which the caddy user may not do (2026-11-03: a "caddy : user NOT in
# sudoers" alert e-mail each time the GPS https came on)
write_https() {
cat << EOF
{
  skip_install_trust
  # a stop waits at most 3 s for the requests still open (2026-11-19 sweep: a restart waited for the live stream, a
  # download or the very request that asked for it, up to the unit's 5 minutes, with every page down meanwhile)
  grace_period 3s
  on_demand_tls {
    ask http://localhost:5555/
  }
}
http://localhost:5555 {
  respond 200
}
http:// ${HTTP_URL} {
${1}${HTTP_BODY}
}
$(if [ -n "$HTTPS_OWN" ]; then printf '%s {\n%s%s\n}' "$HTTPS_OWN" "${1}" "$BODY"; fi)
https:// {
  tls internal {
    on_demand
  }
${1}${BODY}
}
EOF
}
write_https "${ACCESS_LOG}
" > "$OUT.https"
write_https '' > "$OUT.check"

# only when Caddy accepts it; else the pages over http alone, as before (the station never loses its web server)
cat << EOF > "$OUT.http"
http:// ${BIRDNETPI_URL} {
${ACCESS_LOG}
${BODY}
}
EOF
# https only when it is needed (owner 2026-12-11, public release, replacing "https always answers" of 2026-11-18): the
# station's own certificate makes the phone ask whether to go on, which confuses a new user; so with HTTPS_ALWAYS off
# https listens only during the temporary https of the GPS (scripts/https_temp.php), and every link of the station is
# http. A browser that upgrades to https by itself falls back to http when https does not answer.
if [ "$HTTPS_MODE" = off ]; then
	mv -f "$OUT.http" "$OUT"; rm -f "$OUT.https"
elif caddy validate --adapter caddyfile --config "$OUT.check" > /dev/null 2>&1; then
	mv -f "$OUT.https" "$OUT"; rm -f "$OUT.http"
else
	echo "update_caddyfile.sh: Caddy refused the https part - the pages stay on http only" >&2
	mv -f "$OUT.http" "$OUT"; rm -f "$OUT.https"
fi
rm -f "$OUT.check"

if [ -n "${CADDYFILE_OUT:-}" ]; then
	caddy fmt --overwrite "$OUT"
else
	sudo caddy fmt --overwrite "$OUT"
	# a restart, not a reload (2026-11-18: after reloads Caddy kept the lock of an expired on-demand certificate, the one
	# of the station's IP address, and every https request to that address hung while http answered); a second or two
	# without pages, then https is checked at the address the browsers use and Caddy restarted once more if it hangs
	sudo systemctl restart caddy
	ip=$(hostname -I 2>/dev/null | awk '{print $1}')
	if grep -q "tls internal" "$OUT" 2> /dev/null && [ -n "$ip" ] && ! curl -sk -o /dev/null -m 20 "https://$ip/" 2>/dev/null; then
		echo "update_caddyfile.sh: https did not answer at $ip, Caddy restarted again" >&2
		sudo systemctl restart caddy
	fi
fi
