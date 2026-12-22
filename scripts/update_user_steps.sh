#!/usr/bin/env bash
################################################################################
# scripts/update_user_steps.sh - THE UPDATE STEPS OF THE STATION USER (NO ROOT)
#
# PURPOSE:
#   What an update does after the code was pulled, all of it as the station user (owner 2026-11-15: root works only
#   at the installation; an update never runs anything as root): the Python packages, the labels, the settings a new
#   version adds, the database schema and the list migrations, the web server configuration, the log policy and the
#   restart of the services. The services and the web server go through the two root helpers the station user is
#   allowed (birdsuite-svc, birdsuite-root caddyfile / logs), as the pages do.
#   What only root can put into the system (units, cron lines, the helpers themselves, system packages, hardening) is
#   NOT done here: when this version changed those files (scripts/system_fingerprint.sh), the update says so and names
#   the one command to run with root.
#
# DEPENDENCIES:
#   - scripts/paths.sh, scripts/install_helpers.sh (get_tf_whl)
#   - scripts/web_password_hash.py, scripts/python_security.sh, scripts/update_species_info.sh, scripts/createdb.sh,
#     scripts/migrate_lists_sci.py, scripts/mic_state.sh, scripts/restart_services.sh, scripts/system_fingerprint.sh
#   - birdsuite-svc, birdsuite-root (sudo helpers)
#
# USAGE:
#   scripts/update_user_steps.sh
#   Run by scripts/update_birdnet.sh (every update) and by scripts/update_birdnet_snippets.sh (after the system steps).
################################################################################

set -x
trap 'exit 1' SIGINT SIGHUP
if [ "$(id -u)" -eq 0 ]; then
	echo "update_user_steps.sh runs as the station user, never as root"
	exit 1
fi
# the settings are read with the trace off: it wrote the stream password, the web password's hash and the API keys
# into the update log, which the log export hands out (2026-11-19 sweep)
{ set +x; } 2> /dev/null
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
set -x
my_dir=$BS_SCRIPTS
source "$my_dir/install_helpers.sh"
USER=$(id -un)
HOME=$(getent passwd "$USER" | cut -d: -f6)

# the web password kept only as its hash (SEC-15): a plain one left by an older station is replaced
"$BS_PYTHON" "$BS_SCRIPTS/web_password_hash.py" 2> /dev/null || python3 "$BS_SCRIPTS/web_password_hash.py" || true
# config/firstrun.ini, the installer's copy of the first settings, held the web and stream passwords as typed, and
# config/ goes into every backup (2026-11-16 review): those two lines go
if [ -f "$BS_CONFIG/firstrun.ini" ] && [ ! -L "$BS_CONFIG/firstrun.ini" ] && grep -q '^\(CADDY_PWD\|ICE_PWD\)=' "$BS_CONFIG/firstrun.ini"; then
	sed -i '/^\(CADDY_PWD\|ICE_PWD\)=/d' "$BS_CONFIG/firstrun.ini"
fi
# the token store (app passwords, bot token), the channel and body files and the named users file (#136, US-56)
# stay private to the station user
for f in "$BS_NOTIFY"/apprise-tokens.txt "$BS_NOTIFY"/apprise.txt "$BS_NOTIFY"/apprise-rare.txt "$BS_NOTIFY"/body.txt "$BS_NOTIFY"/body-rare.txt "$BS_CONFIG"/users.json; do
	[ -f "$f" ] && [ ! -L "$f" ] && chmod u=rw,go= "$f"
done
# the database's folder hands its group to the files SQLite creates in it (2026-10-29)
if [ -d "$BS_DATA" ]; then
	chmod g+s "$BS_DATA" 2> /dev/null || true
	# the second model's database moves from scripts/ to config/data (2026-12-11 run 23, #132): kept by Clear all data,
	# left out of the backup, and inside the program code; never over one already there
	for f in "" -wal -shm; do
		[ -f "$BS_SCRIPTS/birds_shadow.db$f" ] && [ ! -e "$BS_SHADOW_DB$f" ] && mv "$BS_SCRIPTS/birds_shadow.db$f" "$BS_SHADOW_DB$f"
	done
	for f in "$BS_DATA"/birds.db* "$BS_DATA"/birds_shadow.db*; do
		[ -f "$f" ] && [ ! -L "$f" ] && chmod g+rw "$f" 2> /dev/null || true
	done
fi
[ -d "$BS_STREAMDATA" ] || mkdir -p "$BS_STREAMDATA"
[ -L "$BS_EXTRACTED/spectrogram.png" ] || ln -sf "$BS_STREAMDATA/spectrogram.png" "$BS_EXTRACTED/spectrogram.png"
# the links of the pages and tools to the program folder (install_helpers.sh), made again: they follow the program folder
install_links

################################################################################
# Python packages: the station user's files, only that user imports them
################################################################################
PIP_UPDATED=0
ensure_pip_updated () {
	[[ $PIP_UPDATED != "UPDATED" ]] && "$BS_PIP" install -U pip && PIP_UPDATED="UPDATED"
}
ensure_python_package () {
	# ensure_python_package pytest pytest==7.1.2
	local status
	status=$("$BS_PYTHON" -c 'import pkgutil; import sys; print("installed" if pkgutil.find_loader(sys.argv[1]) else "not installed")' "$1")
	if [[ "$status" = "not installed" ]]; then
		ensure_pip_updated
		"$BS_PIP" install "$2"
	fi
}
apprise_version=$("$BS_PYTHON" -c "import apprise; print(apprise.__version__)")
[[ $apprise_version != "1.13.1" ]] && "$BS_PIP" install apprise==1.13.1  # CVE fixes (2026-10-23 run 3)
version=$("$BS_PYTHON" -c "import suntime; print(suntime.__version__)")
[[ $version != "1.3.2" ]] && "$BS_PIP" install suntime==1.3.2
tf_version=$("$BS_PYTHON" -c "import tflite_runtime; print(tflite_runtime.__version__)")
if [ "$tf_version" != "2.17.1" ]; then
	# get_tf_whl writes requirements_custom.txt into the current folder (the installer's use): an empty one of its own here
	tf_tmp=$(mktemp -d) && cd "$tf_tmp" || exit 1
	# a wheel that was not downloaded or whose checksum differs is not installed (2026-11-16 review: the result was
	# not looked at, and pip installed the file left in the program folder)
	get_tf_whl || WHL=
	cd / && rm -rf "$tf_tmp"
	# include our numpy dependants so pip can figure out which numpy version to install
	[ -n "$WHL" ] && "$BS_PIP" install "$BS_PROG/$WHL" librosa
fi
# the runtime of the BirdNET+ V3 models (US-08); the tflite runtime above runs BirdNET V2.4 and 6K
ensure_python_package onnxruntime onnxruntime
ensure_python_package inotify inotify
ensure_python_package soundfile soundfile
# Station › Create model writes the Custom models as ONNX files (US-165)
ensure_python_package onnx onnx
# the security floors of the Python packages (requirements-security.txt) and the retired packages removed, every update
"$BS_SCRIPTS/python_security.sh" || echo "the Python security floors could not all be applied: the next update tries again"
[ -z "${SOUND_REPO_PATH}" ] || [ -d "${SOUND_REPO_PATH}" ] || mkdir -p "${SOUND_REPO_PATH}"

################################################################################
# The station's own files
################################################################################
# the Caddyfile written again on every update, checked by Caddy before it is installed (birdsuite-root caddyfile)
set +x
sudo -n "$BS_ROOT_HELPER" caddyfile > /dev/null 2>&1 || echo "the web server configuration could not be written again"
set -x

# the common names of model/labels.txt come from model/l18n/labels_<language>.json: written again on every update, so
# a name fixed in the fork reaches the station (2026-10-28); a station layer's own labels.txt is put back below
(cd "$BS_SCRIPTS" && "$BS_PYTHON" -c 'from utils.helpers import set_label_file; set_label_file()') \
	|| echo "model/labels.txt could not be written again"

# The iNaturalist API upload job of Reports › Export (owner 2026-11-10): the template installed once into config/scripts,
# never over a file that exists (from then on it is the owner's)
if [ ! -e "$BS_CONFIG_SCRIPTS/inaturalist-api-upload.sh" ] && [ -f "$BS_TEMPLATES/inaturalist-api-upload.sh" ]; then
	install -m u=rwx,go=rx "$BS_TEMPLATES/inaturalist-api-upload.sh" "$BS_CONFIG_SCRIPTS/inaturalist-api-upload.sh" \
		|| echo "config/scripts/inaturalist-api-upload.sh could not be installed"
fi

# The backups folder of before (owner 2026-11-08): ~/BirdSuite-backups held the settings archives of Factory settings;
# the defaults are now ~/BirdSuite-Backup/config (settings) and ~/BirdSuite-Backup/BirdSongs (detections and sounds).
# Its archives move to config/, anything else to BirdSongs/; the old folder goes when empty. Nothing is overwritten.
if [ -d "$BS_BACKUPS_OLD" ] && [ ! -L "$BS_BACKUPS_OLD" ]; then
	mkdir -p "$BS_BACKUPS_CONFIG" "$BS_BACKUPS_DATA"
	for f in "$BS_BACKUPS_OLD"/* "$BS_BACKUPS_OLD"/.[!.]*; do
		[ -e "$f" ] || continue
		case "$(basename "$f")" in
			settings-*.tar | settings-*.tar.xz | backup-settings-*.tar | backup-settings-*.tar.xz) mv -n "$f" "$BS_BACKUPS_CONFIG/" ;;
			*) mv -n "$f" "$BS_BACKUPS_DATA/" ;;
		esac
	done
	rmdir "$BS_BACKUPS_OLD" 2> /dev/null && echo "backups: ~/BirdSuite-backups moved into ~/BirdSuite-Backup"
fi

# Station layer (fork): update_birdnet.sh resets the tree to the branch, which puts the upstream model files back over
# the station's own (custom/<layer>/model). The analyzer loads them at start, so re-apply them before
# restart_services.sh below; otherwise the detections get the upstream common names (2026-09-17: a CBRO station wrote
# 36 detections with Portugal-Portuguese names after a webui deploy).
# STATION_LAYER comes from BirdSuite.conf; empty or missing = no layer, nothing to do.
if [ -n "${STATION_LAYER}" ] && [ -d "$BS_CONFIG/custom/${STATION_LAYER}/model" ]; then
	layer_model="$BS_CONFIG/custom/${STATION_LAYER}/model"
	for src in "$layer_model"/labels.txt "$layer_model"/l18n/labels_*.json; do
		[ -f "$src" ] || continue
		dst="$BS_MODEL/${src#"$layer_model"/}"
		# model/labels.txt may be a language symlink on stock installs - leave those alone
		[ -L "$dst" ] && continue
		if ! cmp -s "$src" "$dst"; then
			install -m 664 "$src" "$dst" \
				&& echo "station layer ${STATION_LAYER}: re-applied ${dst#"$BS_PROG"/}"
		fi
	done
fi

# the field services run their code from start-up: restarted when the update brought a newer one (2026-10-29: the https
# time-out of US-126 never ran, the service still had the code of three days before)
for svc in "$BS_SVC_FIELD":field_daemon "$BS_SVC_BLE":field_ble; do
	unit=${svc%%:*}.service
	systemctl is-active --quiet "$unit" || continue
	since=$(date -d "$(systemctl show -p ActiveEnterTimestamp --value "$unit")" +%s 2> /dev/null) || continue
	newest=$(stat -c %Y "$BS_SCRIPTS/${svc#*:}.py" "$BS_SCRIPTS/field_net.py" 2> /dev/null | sort -n | tail -1)
	[ -n "$newest" ] && [ "$newest" -gt "$since" ] && sudo -n "$BS_SVC_HELPER" restart "$unit"
done

# the sound repository is BirdSuiteNest (owner 2026-12-21, was BirdDB-Br, briefly SoundNet and SoundNest): its keys
# ACTIVATE_BIRDDB and BIRDDB_ENABLED (or the SOUNDNET and SOUNDNEST ones) become ACTIVATE_BIRDSUITENEST and BIRDSUITENEST_ENABLED with the
# station's values, in the settings and in the copy of the last defaults
for f in "$BS_CONF" "$BS_CONFIG/.factory_defaults.applied"; do
	[ -f "$f" ] && [ ! -L "$f" ] && grep -q 'ACTIVATE_BIRDDB\|BIRDDB_ENABLED\|ACTIVATE_SOUNDNET\|SOUNDNET_ENABLED\|ACTIVATE_SOUNDNEST\|SOUNDNEST_ENABLED' "$f" \
		&& sed -i -e 's/ACTIVATE_BIRDDB\|ACTIVATE_SOUNDNET\|ACTIVATE_SOUNDNEST/ACTIVATE_BIRDSUITENEST/g' -e 's/BIRDDB_ENABLED\|SOUNDNET_ENABLED\|SOUNDNEST_ENABLED/BIRDSUITENEST_ENABLED/g' -e 's/BirdDB-Br\|SoundNet\b\|SoundNest/BirdSuiteNest/g' "$f" \
		&& echo "${f##*/}: sound repository keys renamed to BirdSuiteNest"
done
# Create model is part of the program since 2026-12-21: the copy the old module installed in scripts/modules/ goes
# (its data stays: the Custom models, config/custom_model.json and the training sounds)
if [ -d "${BS_SCRIPTS:?}/modules/create_model" ] && [ ! -L "$BS_SCRIPTS/modules/create_model" ]; then
	rm -rf --one-file-system "${BS_SCRIPTS:?}/modules/create_model" && echo "Create model: the old module copy removed (now part of the program)"
fi
# the station's rclone remote of the sound repository follows the name (owner 2026-12-21): a section [birddb] or [soundnest]
# becomes [birdsuitenest] (only its header, so the token in use is kept) when no [birdsuitenest] exists yet, and SOUND_REPO_REMOTE
# moves from birddb: or soundnest: to birdsuitenest:; the config file is never printed
rc_conf="${RCLONE_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/rclone/rclone.conf}"
for old in birddb soundnest; do
	if [ -f "$rc_conf" ] && [ ! -L "$rc_conf" ] && grep -qx "\[$old\]" "$rc_conf" && ! grep -qx '\[birdsuitenest\]' "$rc_conf"; then
		sed -i "s/^\[$old\]\$/[birdsuitenest]/" "$rc_conf" && echo "rclone: remote $old renamed to birdsuitenest (its token kept)"
	fi
done
# (only when the old section is gone: with both [birdsuitenest] and the old one, the remote in use keeps its token)
for old in birddb soundnest; do
	if [ -f "$BS_CONF" ] && [ ! -L "$BS_CONF" ] && grep -q "^SOUND_REPO_REMOTE=\"\\?$old:" "$BS_CONF" \
		&& ! { [ -f "$rc_conf" ] && grep -qx "\[$old\]" "$rc_conf"; }; then
		sed -i "s/^SOUND_REPO_REMOTE=\\(\"\\?\\)$old:/SOUND_REPO_REMOTE=\\1birdsuitenest:/" "$BS_CONF" && echo "SOUND_REPO_REMOTE now points at the birdsuitenest remote"
	fi
done

# a changed default reaches the stations (owner 2026-10-25): config/.factory_defaults.applied keeps the defaults of the
# last update; a key whose value in BirdSuite.conf is still that old default takes the new one, a value the owner set
# is left alone
BS_APPLIED=$BS_CONFIG/.factory_defaults.applied
if [ -f "$BS_CONFIG/factory_defaults.conf" ]; then
	[ -f "$BS_APPLIED" ] || cp "$BS_CONFIG/factory_defaults.conf" "$BS_APPLIED"
	changed=''
	while IFS= read -r line; do
		case "$line" in [A-Z]*=*) ;; *) continue ;; esac
		key=${line%%=*}
		old=$(grep -m1 "^${key}=" "$BS_APPLIED") || continue
		[ "$old" = "$line" ] && continue
		[ "$(grep -m1 "^${key}=" "$BS_CONF")" = "$old" ] || continue
		NEW_LINE="$line" awk -v k="$key=" 'index($0, k) == 1 && !done { print ENVIRON["NEW_LINE"]; done = 1; next } { print }' \
			"$BS_CONF" > "$BS_CONF.tmp" && cat "$BS_CONF.tmp" > "$BS_CONF"
		rm -f "$BS_CONF.tmp"
		changed="${changed} ${key}"
	done < "$BS_CONFIG/factory_defaults.conf"
	[ -n "$changed" ] && echo "BirdSuite.conf: the new default of${changed}"
	cp "$BS_CONFIG/factory_defaults.conf" "$BS_APPLIED"

	# US-121 (2026-10-20): every key of factory_defaults.conf (the defaults) that BirdSuite.conf lacks is added with its
	# default and its comment, so the shell scripts that source BirdSuite.conf see a new setting too; keys already there
	# keep their value. The program's own comment line of a key ('## KEY: ...') follows the defaults' text (owner
	# 2026-12-21: a station kept "hidden (default)" after the default became shown)
	awk 'BEGIN { banner = 0 } banner < 3 && /^#####/ { banner++; next } banner >= 3' "$BS_CONFIG/factory_defaults.conf" | {
		comments=''
		added=''
		renewed=''
		while IFS= read -r line; do
			case "$line" in
				'##'*)
					comments="${comments}${line}"$'\n'
					ckey=$(printf '%s\n' "$line" | sed -n 's/^## \([A-Z][A-Z0-9_]*\): .*/\1/p')
					if [ -n "$ckey" ]; then
						cur=$(grep -m1 "^## ${ckey}: " "$BS_CONF") || cur=''
						if [ -n "$cur" ] && [ "$cur" != "$line" ]; then
							NEW_LINE="$line" awk -v k="## $ckey: " 'index($0, k) == 1 && !done { print ENVIRON["NEW_LINE"]; done = 1; next } { print }' \
								"$BS_CONF" > "$BS_CONF.tmp" && cat "$BS_CONF.tmp" > "$BS_CONF"
							rm -f "$BS_CONF.tmp"
							renewed="${renewed} ${ckey}"
						fi
					fi ;;
				[A-Z]*=*)
					key=${line%%=*}
					if ! grep -q "^${key}=" "$BS_CONF"; then
						[ -z "$added" ] && printf '\n## Added by an update from factory_defaults.conf (the defaults, US-121)\n' >> "$BS_CONF"
						printf '%s%s\n' "$comments" "$line" >> "$BS_CONF"
						added="${added} ${key}"
					fi
					comments='' ;;
				*) comments='' ;;
			esac
		done
		[ -n "$renewed" ] && echo "BirdSuite.conf: the comment of${renewed} follows the defaults"
		[ -n "$added" ] && echo "BirdSuite.conf: added the default of${added}"
	} || true
fi

# species table: look up, in the background, the labels missing from model/species_info.csv (a new model)
# (its background job must not keep the update lock, descriptor 9)
"$BS_SCRIPTS/update_species_info.sh" 9>&- || true
# the database schema of this version: tables, indexes, triggers and the columns added since (createdb.sh, idempotent;
# owner 2026-11-04: the microphone columns Mic, Mic_Port, Mic_Gain)
# the analysis of the old version stopped while the schema changes (2026-11-05: it kept writing a column the
# migration had just dropped until restart_services.sh below, and 24 detections were not written); started again there
analysis_unit=$BS_SVC_ANALYSIS.service
# noted for restart_services.sh: a unit that ran although switched off (disabled) is started again only when it was
# running before this stop
if systemctl is-active --quiet "$analysis_unit"; then
	# (an enabled unit comes back by itself and needs no note: a note for it started a recording the owner switched off
	# after a stop)
	find "$BS_STATE/services_were_running" -mmin +120 -delete 2> /dev/null  # an old note first: the append made its lines look fresh
	case "$(systemctl is-enabled "$analysis_unit" 2> /dev/null)" in disabled | masked | masked-runtime) echo "$analysis_unit" >> "$BS_STATE/services_were_running" ;; esac
	sudo -n "$BS_SVC_HELPER" stop "$analysis_unit" || true
fi
"$BS_SCRIPTS/createdb.sh" || true
# the species lists in one scientific name per line (one index only, 2026-11-05; once, then nothing to do)
"$BS_PYTHON" "$BS_SCRIPTS/migrate_lists_sci.py" || true
# the microphone the detections keep, written once now (the field service keeps it current)
"$BS_SCRIPTS/mic_state.sh" > /dev/null 2>&1 || true

# the log policy (owner 2026-11-01, Data › Disk Space): journal LOG_RETENTION_DAYS days and 200 MB, rotated logs
# compressed, applied again with the current setting
log_days=$(sed -n 's/^LOG_RETENTION_DAYS=//p' "$BS_CONF" | tr -d '"')
sudo -n "$BS_ROOT_HELPER" logs "${log_days:-30}" 2> /dev/null || sudo -n "$BS_ROOT_HELPER" logs 30 || true

"$my_dir/restart_services.sh"

# the xeno-canto sonograms of the species page (US-29, Gitea #185): a station without them fetches them once from
# birdsuite-assets, in the background (a few hundred MB), so the update does not wait; nothing when they are not
# published yet or already installed
if [ ! -s "$BS_STATE/xc_set/index.json" ]; then
	nohup bash "$my_dir/xc_install.sh" > "$BS_STATE/xc_install.log" 2>&1 &
fi

# every step ran: an update stopped half way (power cut, killed) is taken up again by the next automatic update
# (update_birdnet.sh; 2026-11-16 review)
rm -f "$BS_STATE/update_steps_pending"

# what only root can install: said when this version changed it, never done here
set +x
if ! "$my_dir/system_fingerprint.sh" -c; then
	echo
	echo "This version changed files of the system (services, cron lines or the root helpers)."
	echo "Run once on the station, with root:  sudo $BS_SCRIPTS/update_birdnet_snippets.sh"
	logger -t birdsuite-update "the system steps are due: sudo $BS_SCRIPTS/update_birdnet_snippets.sh"
fi
exit 0
