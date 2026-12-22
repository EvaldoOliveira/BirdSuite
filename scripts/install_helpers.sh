#!/usr/bin/env bash
################################################################################
# scripts/install_helpers.sh - THE INSTALL FUNCTIONS
#
# PURPOSE:
#   This should only contain functions and assignments, ie source install.sh should not have side effects. The
#   caller has read the core definitions first (core.sh / paths.sh: BS_* and bs_render); USER and HOME are the
#   station user's.
#
# DEPENDENCIES:
#   - scripts/install.sh
#   - scripts/core.sh
#   - scripts/paths.sh
#   - scripts/fetch_asset.sh
#   - scripts/web_console.sh
#   - scripts/clock_keep.sh (installed root-owned as BS_CLOCK_KEEP)
#   - birdsuite-root (sudo helper)
#   - birdsuite-svc (sudo helper)
#
# USAGE:
#   bash scripts/install_helpers.sh
#   Referenced by scripts/install_birdnet.sh, scripts/install_services.sh, scripts/uninstall.sh,
#   scripts/update_birdnet_snippets.sh, scripts/web_console.sh, templates/units/SVC_FILES.service,
#   templates/units/SVC_TERMINAL.service
################################################################################

# A rendered unit is checked before root installs it (security 2026-11-02): it must not make systemd run anything as
# root or hand the station user more than it has. A service runs as the station user (User=
# that user, no + or ! before a command but the radio unblock of the Bluetooth service), with only the directives
# BirdSuite writes; a mount is the RAM drive of StreamData; a timer or a path unit starts a BirdSuite unit.
# The one root service: the clock of a station without a real-time clock (owner 2026-11-17, T4-01), no User=, its
# commands only root's own copy of clock_keep.sh (BS_CLOCK_KEEP, under /usr) and nothing that could change what it runs.
unit_template_ok () {
	local f=$1 k v line kind=${1##*.} users=0 clock=1 env=0
	[ -f "$f" ] && [ ! -L "$f" ] || return 1
	while IFS= read -r line || [ -n "$line" ]; do
		line=${line%$'\r'}
		case "$line" in ''|'#'*|';'*|'['*']') continue ;; esac
		k=${line%%=*}; v=${line#*=}
		[ "$k" != "$line" ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; }
		case "$kind:$k" in
			*:Description|*:Documentation|*:After|*:Before|*:Wants|*:Requires|*:BindsTo|*:PartOf|*:Conflicts|*:DefaultDependencies|*:StartLimitIntervalSec|*:StartLimitBurst|*:RequiresMountsFor|*:ConditionPathExists|*:WantedBy|*:RequiredBy) ;;
			service:Type|service:Restart|service:RestartSec|service:RemainAfterExit|service:TimeoutSec|service:TimeoutStopSec|service:TimeoutStartSec|service:RuntimeMaxSec|service:KillMode|service:KillSignal|service:SyslogIdentifier|service:Nice) ;;
			service:WorkingDirectory|service:Environment|service:RuntimeDirectory|service:RuntimeDirectoryMode|service:RuntimeDirectoryPreserve) env=1 ;;
			# the journal or nothing: systemd opens a file: / append: / truncate: target as root, whatever User= says
			# (2026-11-17 review 4: StandardOutput=file:/etc/... in a template would have written a file of root's)
			service:StandardOutput|service:StandardError)
				case "$v" in inherit|null|tty|journal|kmsg|journal+console|kmsg+console) ;; *) echo "unit template refused, $(basename "$f"): $line"; return 1 ;; esac ;;
			# the sandboxing directives only take away
			service:Protect*|service:Private*|service:Restrict*|service:NoNewPrivileges|service:LockPersonality|service:SystemCallArchitectures|service:MemoryDenyWriteExecute) ;;
			# an empty bounding set takes every capability away; any other value could give one
			service:CapabilityBoundingSet) [ -z "$v" ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;;
			service:User) [ "$v" = "$USER" ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; }; users=1 ;;
			service:Group) [ "$v" = "$(id -gn "$USER")" ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;;
			service:SupplementaryGroups)
				for g in $v; do case "$g" in audio|video|netdev|bluetooth|plugdev|gpio|i2c|spi) ;; *) echo "unit template refused, $(basename "$f"): $line"; return 1 ;; esac; done ;;
			service:ExecStart|service:ExecStartPre|service:ExecStartPost|service:ExecStop|service:ExecStopPost|service:ExecReload)
				# (a "-" alone only ignores the command's exit status)
				case "$v" in [@:+!]*|-[-@:+!]*) [ "$k=$v" = "ExecStartPre=+/usr/sbin/rfkill unblock bluetooth" ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;; esac
				case "$BS_CLOCK_KEEP:$v" in /usr/*:"$BS_CLOCK_KEEP load"|/usr/*:"$BS_CLOCK_KEEP save") ;; *) clock=0 ;; esac ;;
			mount:What) [ "$v" = tmpfs ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;;
			mount:Type) [ "$v" = tmpfs ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;;
			# a root-owned place only (2026-11-17 review 4, T1-01: a mount point in the station user's folders could be swapped
			# for a link to a system folder between systemd's check and the mount)
			mount:Where) [ -n "$BS_STREAMDATA_RAM" ] && [ "$v" = "$BS_STREAMDATA_RAM" ] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;;
			mount:Options) [[ $v =~ ^[A-Za-z0-9=,_.-]+$ ]] && [[ ,$v, == *,nosuid,* ]] && [[ ,$v, == *,nodev,* ]] || { echo "unit template refused, $(basename "$f"): $line"; return 1; } ;;
			timer:OnCalendar|timer:OnBootSec|timer:OnUnitActiveSec|timer:OnUnitInactiveSec|timer:OnActiveSec|timer:Persistent|timer:RandomizedDelaySec|timer:AccuracySec) ;;
			timer:Unit|path:Unit) case " $(bs_unit_names) " in *" $v "*) ;; *) echo "unit template refused, $(basename "$f"): $line"; return 1 ;; esac ;;
			path:PathChanged|path:PathModified|path:PathExists|path:MakeDirectory) ;;
			*) echo "unit template refused, $(basename "$f"): $line"; return 1 ;;
		esac
	done < "$f"
	if [ "$kind" = service ] && [ "$users" = 0 ]; then
		[ "$clock" = 1 ] && [ "$env" = 0 ] && grep -q '^ExecStart=' "$f" || { echo "unit template refused, $(basename "$f"): no User=$USER"; return 1; }
	fi
	return 0
}

get_tf_whl () {
	# the wheels come from the birdsuite-assets repository (scripts/fetch_asset.sh, git/ssh); their
	# SHA256 sums ship with this edition (scripts/tflite_wheels.sha256)

	ARCH=$(uname -m)
	PY_VERSION=$(python3 -c "import sys; print(f'{sys.version_info[0]}{sys.version_info[1]}')")
	case "${ARCH}-${PY_VERSION}" in
		aarch64-311)
			WHL=tflite_runtime-2.17.1-cp311-cp311-linux_aarch64.whl
			;;
		aarch64-312)
			WHL=tflite_runtime-2.17.1-cp312-cp312-linux_aarch64.whl
			;;
		aarch64-313)
			WHL=tflite_runtime-2.17.1-cp313-cp313-linux_aarch64.whl
			;;
		x86_64-311)
			WHL=tflite_runtime-2.17.1-cp311-cp311-linux_x86_64.whl
			;;
		x86_64-312)
			WHL=tflite_runtime-2.17.1-cp312-cp312-linux_x86_64.whl
			;;
		x86_64-313)
			WHL=tflite_runtime-2.17.1-cp313-cp313-linux_x86_64.whl
			;;
		*)
			echo "No tflite version found for ${ARCH}-${PY_VERSION}"
			WHL=''
			;;
	esac
	if [ -n "$WHL" ]; then
		# the downloader and the checksums from the code that runs (root's own copy during an update), not the station user's
		if ! "$BS_HELPERS_DIR/fetch_asset.sh" wheels/$WHL "$BS_PROG"; then
			echo "Could not download $WHL"
			return 1
		fi
		SUMS=$(grep " ${WHL}\$" "$BS_HELPERS_DIR/tflite_wheels.sha256" 2>/dev/null || true)
		if [ -n "$SUMS" ] && ! (cd "$BS_PROG" && echo "$SUMS" | sha256sum -c --quiet -); then
			echo "Checksum mismatch for $WHL"
			return 1
		fi
		sed "s/tensorflow.*/$WHL/" "$BS_PROG/requirements.txt" > requirements_custom.txt
	else
		# no prebuilt tflite_runtime for this platform: fall back to the full tensorflow package
		cp "$BS_PROG/requirements.txt" requirements_custom.txt
	fi
}

################################################################################
# what BirdSuite installs into the system, from templates/ (owner 2026-11-02)
################################################################################
# The templates of the code that runs: root's own copy of the program during an update, the clone during the installation.
# templates/units/<KEY>.<type> is a unit: SVC_ANALYSIS.service installs as $BS_SVC_ANALYSIS.service, STREAMDATA.mount as
# the mount unit of the data folder's RAM drive; @BS_KEY@, @USER@ and @GROUP@ are filled by bs_render (core.sh).
# this file's own folder, taken when it is sourced: the installer sources it by a relative name ("source
# install_helpers.sh" in scripts/) and then works in the program folder, where "$(dirname "${BASH_SOURCE[0]}")" is "."
# and fetch_asset.sh is not found (2026-11-03: every new installation since 2026-11-02 stopped at the tflite wheel)
BS_HELPERS_DIR=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
BS_TPL=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../templates" && pwd)
BS_UNIT_MARK='# BirdSuite unit'

# the unit file a template installs as (nothing for a key core.env does not have)
bs_unit_name () {
	local b k
	b=$(basename "$1"); k=BS_${b%.*}
	case "$b" in
		STREAMDATA.mount) systemd-escape -p --suffix=mount "$BS_STREAMDATA_RAM" ;;
		*) [ -n "${!k:-}" ] && echo "${!k}.${b##*.}" ;;
	esac
}

# the RAM drive of the data folder by the Pi's memory (owner 2026-11-03): under 2 GB none (the V3 analysis needs the
# memory), 2 to 4 GB at most 512 MB (about 80 minutes of recordings waiting), 4 GB and more at most 1 GB (about 3 hours);
# the size is the tmpfs' limit, the files only take what they use
bs_ramdisk_size () {
	local kb
	kb=$(awk '/^MemTotal:/{print $2}' /proc/meminfo 2>/dev/null)
	kb=${kb:-0}
	if [ "$kb" -lt 1900000 ]; then echo ''; elif [ "$kb" -lt 3800000 ]; then echo 512M; else echo 1G; fi
}
# on or off by the memory, unless the owner chose in System › Status (BS_RAMDISK_CHOICE); a change takes effect at the next
# start (a remount now would hide the recordings being written)
apply_ramdisk_policy () {
	local n want choice
	n=$(systemd-escape -p --suffix=mount "$BS_STREAMDATA_RAM")
	[ -f "$BS_UNIT_DIR/$n" ] || return 0
	choice=$(cat "$BS_RAMDISK_CHOICE" 2>/dev/null)
	case "$choice" in
		on|off) want=$choice ;;
		*) [ -n "$(bs_ramdisk_size)" ] && want=on || want=off ;;
	esac
	if [ "$want" = on ]; then systemctl enable "$n" > /dev/null 2>&1; else systemctl disable "$n" > /dev/null 2>&1; fi
	echo "RAM drive: $want at the next start ($([ -n "$choice" ] && echo "the owner's choice" || echo "by the memory, at most $(bs_ramdisk_size)"))"
}

# every unit this version ships, space separated
bs_unit_names () {
	local t
	for t in "$BS_TPL"/units/*.*; do bs_unit_name "$t"; done | tr '\n' ' '
}

# the units of $BS_UNIT_DIR that are the station's: written from templates/units (the mark on their first line) or, from
# before the mark, run as the station user, the RAM drive of the data folder (on StreamData itself until 2026-11-17), or a
# timer / path unit that starts one of these
bs_owned_units () {
	local f own=' '
	for f in "$BS_UNIT_DIR"/*.service "$BS_UNIT_DIR"/*.mount; do
		[ -f "$f" ] || continue
		if head -1 "$f" | grep -qF "$BS_UNIT_MARK" || grep -qx "User=$USER" "$f" \
			|| { [ "${f##*.}" = mount ] && grep -q "^Where=$BS_RECS/" "$f"; }; then
			own="$own$(basename "$f") "
		fi
	done
	for f in "$BS_UNIT_DIR"/*.timer "$BS_UNIT_DIR"/*.path; do
		[ -f "$f" ] || continue
		if head -1 "$f" | grep -qF "$BS_UNIT_MARK" || [[ $own == *" $(sed -n 's/^Unit=//p' "$f" | head -1) "* ]]; then
			own="$own$(basename "$f") "
		fi
	done
	echo $own
}

# what a unit does, to carry the state of a unit that changed its name: the programs and scripts of its command by their
# last part (folder and venv paths left out) and the web path of a gotty page (--path); a timer or a path unit by the
# command of the unit it starts (found in DIR)
bs_unit_key () {
	local f=$1 dir=$2 t
	case "$f" in
		*.timer|*.path) t=$(sed -n 's/^Unit=//p' "$f" | head -1); [ -f "$dir/$t" ] || return 0; echo "${f##*.}:$(bs_unit_key "$dir/$t" "$dir")" ;;
		*) sed -n 's/^ExecStart=//p' "$f" | head -1 \
			| awk '{ for (i = 1; i <= NF; i++) { if ($i ~ /\// || $i ~ /\.(sh|py)$/) { n = split($i, a, "/"); printf "%s ", a[n] } else if ($i == "--path") printf "%s ", $(i + 1) } }' ;;
	esac
}

# The station's units = the templates of this version: those it no longer ships are stopped, disabled and removed
# (with their sandboxing drop-in); the shipped ones installed as root-owned copies when they changed. A new unit takes
# the state of a removed one that ran the same command (a renamed unit keeps the owner's choice: off stays off), else
# it is enabled (and started with --start); a changed one that runs is restarted (with --start). Returns 0 when
# something changed.
install_units () {
	local start=${1:-} tmp t n f key changed=1 st act
	local -A was=()
	local -a gone=() fresh=() moved=()
	local refused=' '
	tmp=$(mktemp -d)
	for t in "$BS_TPL"/units/*.*; do
		n=$(bs_unit_name "$t")
		[ -n "$n" ] || continue
		{ echo "$BS_UNIT_MARK (templates/units/$(basename "$t")), written by the installer and every update: do not edit"; bs_render "$t"; } > "$tmp/$n"
		# the RAM drive gets the limit of this Pi's memory (2 GB and more; under 2 GB it stays off, apply_ramdisk_policy)
		if [ "$(basename "$t")" = STREAMDATA.mount ] && [ -n "$(bs_ramdisk_size)" ]; then sed -i "s/^Options=\(.*\)$/Options=\1,size=$(bs_ramdisk_size)/" "$tmp/$n"; fi
		# a template this version ships but the check refuses: the installed unit stays as it is (2026-11-02 release run 6:
		# a refused template was taken for a unit no longer shipped, and four running services were removed)
		unit_template_ok "$tmp/$n" || { rm -f "$tmp/$n"; refused="$refused$n "; }
	done
	for n in $(bs_owned_units); do
		[ -f "$tmp/$n" ] && continue
		[[ $refused == *" $n "* ]] && continue
		key=$(bs_unit_key "$BS_UNIT_DIR/$n" "$BS_UNIT_DIR")
		st=$(systemctl is-enabled "$n" 2>/dev/null); act=$(systemctl is-active "$n" 2>/dev/null)
		[ -n "$key" ] && was[$key]="${st:-disabled} ${act:-inactive}"
		gone+=("$n")
	done
	for n in "${gone[@]}"; do
		# a RAM drive is never unmounted here: that empties it and the recordings waiting there are lost (2026-11-17 review 4:
		# the drive of before, on StreamData itself, stays mounted until the next start)
		case "$n" in
			*.mount) systemctl disable "$n" > /dev/null 2>&1 ;;
			*) systemctl disable --now "$n" > /dev/null 2>&1 ;;
		esac
		rm -f "$BS_UNIT_DIR/$n"
		echo "systemd: $n removed (this version no longer ships it)"
		changed=0
	done
	# the sandboxing drop-ins are BirdSuite's by their name: one of a unit that is not shipped goes too
	for f in /etc/systemd/system/*.d/10-birdsuite-hardening.conf; do
		[ -f "$f" ] || continue
		n=$(basename "$(dirname "$f")"); n=${n%.d}
		[ -f "$tmp/$n" ] && continue
		rm -f "$f"; rmdir "$(dirname "$f")" 2> /dev/null
		changed=0
	done
	for f in "$tmp"/*; do
		[ -f "$f" ] || continue
		n=$(basename "$f")
		if [ -f "$BS_UNIT_DIR/$n" ]; then cmp -s "$f" "$BS_UNIT_DIR/$n" && continue; moved+=("$n"); else fresh+=("$n"); fi
		install -o root -g root -m 0644 "$f" "$BS_UNIT_DIR/$n" && changed=0
	done
	rm -rf "$tmp"
	[ "$changed" = 0 ] && systemctl daemon-reload
	# a changed unit that runs takes its new definition now (with --start); never the RAM drive (a remount empties it)
	if [ "$start" = --start ]; then
		for n in "${moved[@]}"; do
			# nor the clock unit: started again on a running station it marked a good clock as an estimate
			case "$n" in *.mount | "$BS_UNIT_CLOCK.service") ;; *) systemctl try-restart "$n" ;; esac
		done
	fi
	for n in "${fresh[@]}"; do
		grep -q '^\[Install\]' "$BS_UNIT_DIR/$n" || continue
		key=$(bs_unit_key "$BS_UNIT_DIR/$n" "$BS_UNIT_DIR")
		st=${was[$key]:-}
		case "$st" in
			# a new RAM drive only from the next start (StreamData follows it then: scripts/streamdata_link.sh)
			'') systemctl enable "$n"; [ "$start" = --start ] && [ "${n##*.}" != mount ] && systemctl start "$n" ;;
			enabled*) systemctl enable "$n"; [ "${st#* }" = active ] && systemctl start "$n" ;;
			*) [ "${st#* }" = active ] && systemctl start "$n" ;;
		esac
		echo "systemd: $n installed${st:+ (as the unit it replaces was: $st)}"
	done
	return $changed
}

# the station's lines of /etc/crontab = the templates/*.cron of this version. The station's lines are those that run
# as the station user, with the one-word comment just above each; written again only when they differ
install_cron () {
	local want cur
	want=$(for t in "$BS_TPL"/*.cron; do bs_render "$t"; done)
	cur=$(awk -v u="$USER" -v mode=mine -f <(bs_cron_awk) /etc/crontab)
	[ "$want" = "$cur" ] && return 1
	{ awk -v u="$USER" -v mode=other -f <(bs_cron_awk) /etc/crontab; printf '%s\n' "$want"; } > /etc/crontab.birdsuite
	cat /etc/crontab.birdsuite > /etc/crontab && rm -f /etc/crontab.birdsuite
	echo "cron: the station's lines of /etc/crontab written again"
}
bs_cron_awk () {
	cat << 'AWK'
function owner(l,  f) { split(l, f, /[ \t]+/); return (f[1] ~ /^@/) ? f[2] : f[6] }
{
  if ($0 ~ /^#[A-Za-z]+$/) { if (held != "") { if (mode == "other") print held } held = $0; next }
  mine = ($0 !~ /^[ \t]*#/ && NF > 1 && owner($0) == u)
  if (held != "") { if (mine && mode == "mine") print held; if (!mine && mode == "other") print held; held = "" }
  if (mine == (mode == "mine")) print
}
END { if (held != "" && mode == "other") print held }
AWK
}

# the station user's sudo rule (only the two root helpers); another rule naming the helpers is an older one of BirdSuite's
install_sudo_rule () {
	# sudo does not read a file whose name has a dot or ends in ~ (a user "first.last" got a rule nobody read)
	local rule=$BS_SUDOERS-${USER//[.~]/_} f
	bs_render "$BS_TPL/sudoers" > "$rule.new"
	if visudo -cf "$rule.new" > /dev/null; then
		chmod 0440 "$rule.new" && mv "$rule.new" "$rule"
	else
		rm -f "$rule.new"
		echo "the BirdSuite sudo rule did not pass visudo"
		return 1
	fi
	for f in "$(dirname "$BS_SUDOERS")"/*; do
		[ "$f" = "$rule" ] || [ ! -f "$f" ] && continue
		grep -qF -e "$BS_SVC_HELPER" -e "$BS_ROOT_HELPER" "$f" && rm -f "$f" && echo "sudo: $(basename "$f") removed (an older BirdSuite rule)"
	done
	return 0
}

# the udev rules of templates/udev (first line: # BirdSuite); one of BirdSuite's that this version does not ship goes
install_udev_rules () {
	local t f changed=1
	for f in "$BS_UDEV_DIR"/*.rules; do
		[ -f "$f" ] && head -1 "$f" | grep -q '^# BirdSuite' || continue
		[ -f "$BS_TPL/udev/$(basename "$f")" ] && continue
		rm -f "$f" && changed=0 && echo "udev: $(basename "$f") removed (this version no longer ships it)"
	done
	for t in "$BS_TPL"/udev/*.rules; do
		f=$BS_UDEV_DIR/$(basename "$t")
		bs_render "$t" > "$f.new"
		if cmp -s "$f.new" "$f"; then rm -f "$f.new"; else mv -f "$f.new" "$f" && chmod 0644 "$f" && changed=0; fi
	done
	[ "$changed" = 0 ] && udevadm control --reload-rules
	return 0
}

# the pages run as the station user (owner 2026-10-23, least privilege): every PHP pool runs as that user, the socket
# stays Caddy's (it hands the requests over without any right on the station's files), and the web server has no sudo
# rule at all. Run by the installer and by every update, so a station installed before that day is brought in line
# (2026-11-02 release run: a pilot still ran its pages as caddy with sudo for everything). PHP restarts only on a change.
install_php_pool () {
	local pool changed=0
	for pool in /etc/php/*/fpm/pool.d/www.conf; do
		[ -f "$pool" ] || continue
		local before
		before=$(md5sum < "$pool")
		sed -i -e "s/^user = .*/user = $USER/" -e "s/^group = .*/group = $USER/" \
			-e 's/^listen.owner = .*/listen.owner = caddy/' -e 's/^listen.group = .*/listen.group = caddy/' \
			-e 's/^;\?listen.mode = .*/listen.mode = 0660/' \
			-e 's/^pm.max_children = .*/pm.max_children = 12/' -e 's/^pm.start_servers = .*/pm.start_servers = 3/' \
			-e 's/^pm.max_spare_servers = .*/pm.max_spare_servers = 6/' "$pool"
		[ "$(md5sum < "$pool")" = "$before" ] || changed=1
	done
	if [ -e /etc/sudoers.d/010_caddy-nopasswd ]; then
		rm -f /etc/sudoers.d/010_caddy-nopasswd
		changed=1
	fi
	if [ "$changed" = 1 ]; then
		# files the pages wrote as the web server become the station user's (the pages are that user from now on)
		find "$BS_PROG" "$BS_RECS" -user caddy -exec chown "$USER:$USER" {} + 2>/dev/null
		systemctl restart 'php*-fpm.service'
	fi
	return 0
}

# the system files the installation writes, recorded one path a line in BS_WRITTEN: uninstall.sh removes what is listed
# there (2026-12-11 run 23, #135: a fixed list in uninstall.sh fell behind the installer, the captive portal, the web
# server override and the station WiFi stayed); a path already listed is not added again
bs_record_written () {
	local f s=
	[ "$EUID" = 0 ] || s=sudo
	$s mkdir -p "$(dirname "$BS_WRITTEN")"
	for f in "$@"; do
		$s grep -qxF -- "$f" "$BS_WRITTEN" 2> /dev/null || printf '%s\n' "$f" | $s tee -a "$BS_WRITTEN" > /dev/null
	done
}

# ssh of a distributed station (owner 2026-11-02, release run 4): the owner's own keys are never on it, so password
# login stays, made harder to abuse: no root login, few tries per connection, a short login window, unauthenticated
# connections throttled, no empty password, no X11. 2026-11-03 (lynis SSH-7408, US-49): 3 tries, 2 sessions per
# connection, no agent forwarding, port forwarding only to the station itself (an ssh tunnel to its own pages, as the
# tests use, keeps working; nothing can be relayed through it), idle connections closed after 10 minutes, the logins
# logged with their key. A drop-in (Debian reads sshd_config.d first, so it wins); checked
# with sshd -t before ssh is reloaded, removed again when the check fails. Nothing happens when it is already in place.
# the machine had this package before the installation (newinstaller.sh listed them): its own service and settings are
# kept, the installation adds none of its own (owner 2026-12-12)
bs_had_package () {
	grep -qxF -- "$1" /var/lib/birdsuite/packages-before 2> /dev/null
}

install_ssh_hardening () {
	local f=/etc/ssh/sshd_config.d/50-birdsuite.conf tmp
	[ -d /etc/ssh/sshd_config.d ] || return 0
	tmp=$(mktemp)
	cat > "$tmp" << 'EOF2'
# Managed by BirdSuite (install_helpers.sh install_ssh_hardening)
PermitRootLogin no
PermitEmptyPasswords no
MaxAuthTries 3
MaxSessions 2
LoginGraceTime 30
MaxStartups 10:30:60
X11Forwarding no
AllowAgentForwarding no
AllowTcpForwarding local
PermitOpen 127.0.0.1:* [::1]:* localhost:*
ClientAliveInterval 300
ClientAliveCountMax 2
TCPKeepAlive no
LogLevel VERBOSE
EOF2
	# passwords only until the station user has an authorized key (run 6 HRD-10, 2026-11-07): with a key, key only; a
	# station without one keeps the password login, else nobody could get in
	if [ -f "$HOME/.ssh/authorized_keys" ] && [ ! -L "$HOME/.ssh/authorized_keys" ] && [ -s "$HOME/.ssh/authorized_keys" ] && grep -q '^\(ssh-\|ecdsa-\|sk-\)' "$HOME/.ssh/authorized_keys"; then
		printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' >> "$tmp"
	fi
	bs_record_written "$f"
	if cmp -s "$tmp" "$f"; then rm -f "$tmp"; return 0; fi
	install -o root -g root -m 0644 "$tmp" "$f"
	rm -f "$tmp"
	if sshd -t 2>/dev/null; then
		systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || true
	else
		rm -f "$f"
		echo "ssh hardening not applied: sshd -t refused it"
	fi
	return 0
}

# more hardening (2026-11-03, lynis, US-49): repeated failed ssh logins banned for a while (fail2ban, sshd jail,
# nftables, the station itself never banned), and the network protocols a station never uses (dccp, sctp, rds, tipc)
# kept out of the kernel. Nothing happens when it is already in place.
# The web login too (2026-11-17 review 4, T1-06): 5 wrong web passwords in 10 minutes from one address, 10 minutes
# banned (jail birdsuite-caddy on Caddy's access log: a 401 answered to a request that carried a login; the first
# request of a browser, without one, only asks and is not counted).
install_extra_hardening () {
	local f=/etc/modprobe.d/birdsuite-unused-protocols.conf tmp
	tmp=$(mktemp)
	printf '# Managed by BirdSuite (install_helpers.sh install_extra_hardening)\n' > "$tmp"
	for m in dccp sctp rds tipc; do printf 'install %s /bin/false\nblacklist %s\n' "$m" "$m" >> "$tmp"; done
	cmp -s "$tmp" "$f" || install -o root -g root -m 0644 "$tmp" "$f"
	bs_record_written "$f"
	rm -f "$tmp"
	# a fail2ban the machine already had keeps its own defaults: the station's jails then carry their settings
	# themselves, with no [DEFAULT] section (its sshd jail, if it has one, is left as it is)
	local own_f2b=1
	bs_had_package fail2ban && own_f2b=0
	if ! dpkg -s fail2ban > /dev/null 2>&1; then
		DEBIAN_FRONTEND=noninteractive apt-get -y -qq install fail2ban > /dev/null 2>&1 || { echo "fail2ban could not be installed"; return 0; }
	fi
	f=/etc/fail2ban/jail.d/birdsuite.local
	tmp=$(mktemp)
	if [ "$own_f2b" = 1 ]; then
	cat > "$tmp" << 'EOF2'
# Managed by BirdSuite (install_helpers.sh install_extra_hardening)
[DEFAULT]
banaction = nftables-multiport
backend = systemd
ignoreip = 127.0.0.1/8 ::1
bantime = 10m
findtime = 10m
maxretry = 5

[sshd]
enabled = true

[birdsuite-caddy]
enabled = true
backend = polling
port = http,https
logpath = /var/log/caddy/access.log
EOF2
	else
	cat > "$tmp" << 'EOF2'
# Managed by BirdSuite (install_helpers.sh install_extra_hardening): the machine's own fail2ban, only the station's jail
[birdsuite-caddy]
enabled = true
banaction = nftables-multiport
backend = polling
port = http,https
logpath = /var/log/caddy/access.log
bantime = 10m
findtime = 10m
maxretry = 5
EOF2
	fi
	# Caddy's JSON access log: the address, then the request headers (a login is logged as "REDACTED"), then the status
	local filt=/etc/fail2ban/filter.d/birdsuite-caddy.conf ftmp changed=1
	ftmp=$(mktemp)
	cat > "$ftmp" << 'EOF2'
# Managed by BirdSuite (install_helpers.sh install_extra_hardening): a wrong web password (Caddy basic auth or a page)
[Definition]
failregex = ^\{.*"remote_ip":"<HOST>".*"Authorization":\["REDACTED"\].*"status":401[,}]
ignoreregex =
datepattern = "ts":{EPOCH}
EOF2
	if ! cmp -s "$ftmp" "$filt"; then install -o root -g root -m 0644 "$ftmp" "$filt"; changed=0; fi
	bs_record_written "$filt"
	rm -f "$ftmp"
	# the log must be there when fail2ban starts (a missing log stops the jail); Caddy's own file, as Caddy writes it
	if [ ! -e /var/log/caddy/access.log ] && getent passwd caddy > /dev/null; then
		install -d -o caddy -g caddy -m 0755 /var/log/caddy
		install -o caddy -g caddy -m 0640 /dev/null /var/log/caddy/access.log
	fi
	if ! cmp -s "$tmp" "$f"; then
		install -o root -g root -m 0644 "$tmp" "$f"
		changed=0
	fi
	bs_record_written "$f"
	[ "$changed" = 0 ] && { systemctl restart fail2ban > /dev/null 2>&1 || true; }
	rm -f "$tmp"
	systemctl enable --now fail2ban > /dev/null 2>&1 || true
}

# the operating system's security updates by themselves (owner 2026-11-02): Debian's unattended-upgrades with its own
# origins (the Debian and Debian-Security archives; no automatic reboot), the package lists refreshed daily
install_unattended_upgrades () {
	# automatic updates the machine already had stay as they were
	if bs_had_package unattended-upgrades; then echo "unattended-upgrades was already there: its settings are kept"; return 0; fi
	if ! dpkg -s unattended-upgrades > /dev/null 2>&1; then
		apt-get -qq update > /dev/null 2>&1
		DEBIAN_FRONTEND=noninteractive apt-get -y -qq install unattended-upgrades > /dev/null 2>&1 || { echo "unattended-upgrades could not be installed"; return 0; }
	fi
	local f=/etc/apt/apt.conf.d/20auto-upgrades want
	want=$'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";'
	[ "$(cat "$f" 2>/dev/null)" = "$want" ] || printf '%s\n' "$want" > "$f"
	systemctl enable --now unattended-upgrades.service > /dev/null 2>&1 || true
	return 0
}

# Icecast's relay, admin and master passwords, each its own random value (2026-11-17 review 4, T1-S05): they were the
# stream's source password (ICE_PWD), which the Services output shows on ffmpeg's command line, and the admin password
# opens Icecast's administration. Only those still equal to the source password (or to the package's "hackme") change;
# the source password stays ICE_PWD (scripts/livestream.sh). Never traced. Returns 0 when the file changed (the caller
# restarts Icecast).
icecast_own_passwords () {
	local f=${1:-/etc/icecast2/icecast.xml} src cur k p changed=1 xt=
	[ -f "$f" ] || return 1
	case $- in *x*) xt=1 ;; esac
	{ set +x; } 2> /dev/null
	src=$(sed -n 's:.*<source-password>\(.*\)</source-password>.*:\1:p' "$f" | head -1)
	for k in relay admin master; do
		cur=$(sed -n "s:.*<$k-password>\(.*\)</$k-password>.*:\1:p" "$f" | head -1)
		[ -n "$cur" ] && { [ "$cur" = "$src" ] || [ "$cur" = hackme ]; } || continue
		p=$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')
		[ ${#p} -eq 24 ] || continue
		sed -i "s:<$k-password>.*</$k-password>:<$k-password>$p</$k-password>:g" "$f" && changed=0
	done
	[ -n "$xt" ] && set -x
	return $changed
}

# the root side: the two helpers and the clock keeper (copies, root-owned, so the station user cannot change them), the
# core definitions they read (BS_LIB/core.env and core.sh), the station user's name and the sudo rule
install_root_helpers () {
	local src
	src=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
	install -d -o root -g root -m 0755 "$BS_LIB"
	printf '%s\n' "$USER" > "$BS_LIB/station_user"
	chmod 0644 "$BS_LIB/station_user"
	install -o root -g root -m 0644 "$src/core.env" "$src/core.sh" "$BS_LIB/"
	install -o root -g root -m 0755 "$src/birdsuite-svc" "$BS_SVC_HELPER"
	install -o root -g root -m 0755 "$src/birdsuite-root" "$BS_ROOT_HELPER"
	# the clock of a station without a real-time clock, run by root's units (owner 2026-11-17, T4-01)
	install -o root -g root -m 0755 "$src/clock_keep.sh" "$BS_CLOCK_KEEP"
	# the optional hardening run by birdsuite-root harden (owner 2026-12-13): root's own copy of its engine and the files
	# it uses, so what root runs is never the station user's
	# (the program's own layout, scripts/ and templates/, which install_helpers.sh and install_hardening.sh expect)
	rm -f "$BS_LIB/harden/harden_engine.sh" "$BS_LIB/harden/install_hardening.sh" "$BS_LIB/harden/install_helpers.sh"
	install -d -o root -g root -m 0755 "$BS_LIB/harden" "$BS_LIB/harden/scripts" "$BS_LIB/harden/templates"
	install -o root -g root -m 0755 "$src/harden_engine.sh" "$src/install_hardening.sh" "$BS_LIB/harden/scripts/"
	install -o root -g root -m 0644 "$src/install_helpers.sh" "$BS_LIB/harden/scripts/"
	install -o root -g root -m 0644 "$src/../templates/birdsuite-firewall.nft" "$BS_LIB/harden/templates/"
	# root's own copy of the program and its address, of the updates that ran system steps (until 2026-11-15), go. Not the
	# copy this code runs from (2026-11-16 review 3: a station still on the older helper runs these steps from that copy;
	# removed here, its templates were gone for the steps below, and every unit, cron line and udev rule of the station
	# was removed as "no longer shipped"): the next system steps, from the program folder, take it away
	rm -rf "$BS_LIB/src.new" "$BS_LIB/origin"
	case "$src/" in "$BS_LIB/src/"*) ;; *) rm -rf "$BS_LIB/src" ;; esac
	install_sudo_rule
}

# what the system steps installed, for the updates (which run without root) to compare with: root's own record of
# scripts/system_fingerprint.sh, written at the end of the installation and of update_birdnet_snippets.sh
record_system_steps () {
	install -d -o root -g root -m 0755 "$BS_LIB"
	local fp
	# the working copy's fingerprint, what the updates compare with: its own script, run as the station user (2026-11-16
	# review 3: run from root's copy of an older helper, sudo drops BS_HOME and that copy took itself for the program folder)
	fp=$(sudo -u "$USER" -H "$BS_SCRIPTS/system_fingerprint.sh") && [ -n "$fp" ] || return 1
	printf '%s\n' "$fp" > "$BS_LIB/system_steps.new" && chown root:root "$BS_LIB/system_steps.new" \
		&& chmod 0644 "$BS_LIB/system_steps.new" && mv -f "$BS_LIB/system_steps.new" "$BS_LIB/system_steps"
}

# the station user's tools by name in BS_BIN, for its cron lines and units. Never under the name of a system command
# (2026-11-14 review: BS_BIN comes before /usr/bin in root's PATH, so a file the station user named systemctl or ls in
# scripts/ ran as root at the next update); a link of the station's that stands in for one goes
install_script_links () {
	local f n d
	for f in "$BS_SCRIPTS"/*; do
		[ -e "$f" ] || continue
		n=$(basename "$f")
		for d in /usr/sbin /usr/bin /sbin /bin; do
			if [ -e "$d/$n" ] || [ -L "$d/$n" ]; then
				[ -L "$BS_BIN/$n" ] && [[ $(readlink "$BS_BIN/$n") == "$BS_HOME"/* ]] && rm -f "$BS_BIN/$n"
				echo "scripts/$n not linked into $BS_BIN: $d/$n is a system command"
				continue 2
			fi
		done
		ln -sfn "$f" "$BS_BIN/$n"
	done
	return 0
}

# the links of the pages and tools to the program folder (the data folder's web root, phpsysinfo, the gotty settings),
# made as the station user; a dangling one there that points into the station user's home (an older place of the
# program) goes first. ~/.bashrc and ~/.gotty are refreshed only when they already are links
install_links () {
	local u="" l
	[ "$(id -u)" -eq 0 ] && u="sudo -u $USER"  # as root (installer, system steps); the station user makes them itself
	for l in "$BS_EXTRACTED"/* "$BS_EXTRACTED/scripts" "$HOME"/phpsysinfo/* "$HOME"/phpsysinfo/templates/* "$HOME/.bashrc" "$HOME/.gotty" "$BS_SCRIPTS/labels.txt"; do
		[ -L "$l" ] && [ ! -e "$l" ] && [[ $(readlink "$l") == "$BS_HOME"/* ]] && rm -f "$l"
	done
	$u ln -fs "$BS_HOMEPAGE"/* "$BS_EXTRACTED"
	$u ln -fs "$BS_MODEL/labels.txt" "$BS_SCRIPTS"
	$u ln -fs "$BS_SCRIPTS" "$BS_EXTRACTED"
	for l in play.php spectrogram.php overview.php todays_detections.php; do $u ln -fs "$BS_SCRIPTS/$l" "$BS_EXTRACTED"; done
	$u ln -fs "$BS_HOMEPAGE/images/favicon.ico" "$BS_EXTRACTED"
	if [ -d "$HOME/phpsysinfo" ]; then
		$u ln -fs "$HOME/phpsysinfo" "$BS_EXTRACTED"
		$u ln -fs "$BS_TEMPLATES/phpsysinfo.ini" "$HOME/phpsysinfo/"
		$u ln -fs "$BS_TEMPLATES/green_bootstrap.css" "$HOME/phpsysinfo/templates/"
		$u ln -fs "$BS_TEMPLATES/index_bootstrap.html" "$HOME/phpsysinfo/templates/html"
	fi
	[ -L "$HOME/.gotty" ] && $u ln -sfn "$BS_TEMPLATES/gotty" "$HOME/.gotty"
	[ -L "$HOME/.bashrc" ] && $u ln -sfn "$BS_TEMPLATES/bashrc" "$HOME/.bashrc"
	return 0
}

# the phone finds the station quickly over Bluetooth (2026-11-17, #167): BlueZ advertises at the kernel's default, every
# 1.28 s, and a phone's scan caught few of those (a Raspberry Pi nearby: 7 in 60 s; the owner's phone listed nothing for a while). The
# LE advertising interval of the adapter is set to 152.5 ms (244 x 0.625 ms, the interval Apple's accessory guidelines
# name), in /etc/bluetooth/main.conf [LE], which BlueZ loads into the kernel at its start; bluetooth restarts only when
# the file changed (the field service, birdsuite_ble, follows it: Requires=bluetooth, Restart=always)
install_ble_advertising () {
	local f=/etc/bluetooth/main.conf tmp
	[ -f "$f" ] || return 0
	tmp=$(mktemp)
	awk -v v=244 '
		function put() { print "MinAdvertisementInterval=" v; print "MaxAdvertisementInterval=" v; done = 1 }
		/^\[/ { if (le && !done) put(); le = ($0 == "[LE]") ; if (le) { print; next } }
		le && /^#?[ \t]*(Min|Max)AdvertisementInterval[ \t]*=/ { if (!done) put(); next }
		{ print }
		END { if (le && !done) put(); else if (!done) { print ""; print "[LE]"; put() } }
	' "$f" > "$tmp"
	if [ -s "$tmp" ] && ! cmp -s "$tmp" "$f"; then
		install -o root -g root -m 0644 "$tmp" "$f"
		systemctl try-restart bluetooth.service 2> /dev/null || true
	fi
	rm -f "$tmp"
	return 0
}

# NetworkManager for the station user (the Network page and the field services run as that user, least privilege): only
# what they do (2026-11-17 review 4, T1-08: every NetworkManager action was given, the host name, the global DNS, the
# whole network off and checkpoints among them): connections up and down and device settings (network-control), the
# station's connections made, changed, deleted and their passwords read (settings.modify.system), the station WiFi
# (wifi.share.protected / wifi.share.open), the WiFi radio on and off (enable-disable-wifi) and the scan (wifi.scan)
install_polkit_rule () {
	mkdir -p /etc/polkit-1/rules.d
	cat > /etc/polkit-1/rules.d/50-birdsuite-networkmanager.rules << PKEOF
// BirdSuite (least privilege): the station user manages the station's network connections without root
polkit.addRule(function(action, subject) {
  var allowed = [
    "org.freedesktop.NetworkManager.network-control",
    "org.freedesktop.NetworkManager.settings.modify.system",
    "org.freedesktop.NetworkManager.wifi.share.protected",
    "org.freedesktop.NetworkManager.wifi.share.open",
    "org.freedesktop.NetworkManager.enable-disable-wifi",
    "org.freedesktop.NetworkManager.wifi.scan"
  ];
  if (subject.user == "$USER" && allowed.indexOf(action.id) >= 0) {
    return polkit.Result.YES;
  }
});
PKEOF
	chmod 0644 /etc/polkit-1/rules.d/50-birdsuite-networkmanager.rules
	bs_record_written /etc/polkit-1/rules.d/50-birdsuite-networkmanager.rules
}

install_tmp_mount() {
	STATE=$(systemctl is-enabled tmp.mount 2>&1 | grep -E '(enabled|disabled|static)')
	! [ -f /usr/share/systemd/tmp.mount ] && echo "Warning: no /usr/share/systemd/tmp.mount found"
	if [ -z $STATE ]; then
		cp -f /usr/share/systemd/tmp.mount /etc/systemd/system/tmp.mount
		bs_record_written /etc/systemd/system/tmp.mount
		systemctl daemon-reload
		systemctl enable tmp.mount
	else
		echo "tmp.mount is $STATE, skipping"
	fi
}

# systemd sandboxing of the station's services (2026-10-23 run 3, HRD-01): one root-owned drop-in per unit, written by
# the installer and refreshed by every update. Conservative on purpose:
# - the services that never use sudo get the full set (no new privileges, read-only system, private /tmp, kernel and
#   clock protected, no set-uid, no namespaces); without a sound device when they do not record or stream
# - the ones that start services or set the clock through sudo (birdsuite-svc / birdsuite-root: microphone hot-plug,
#   field network, Bluetooth set-up) only the protections a root helper does not need
# - field, Bluetooth and the password reset from the card (bug #61, run 5 HRD-01: 8.0 / 8.0 / 7.9): what their root
#   steps leave room for, since sudo inherits the sandbox: the system read-only but for the files the helper writes
#   (Caddyfile, captive portal, timezone, the card's reset file; /var, where the saved clock is, stays writable), the
#   homes read-only but the station user's, private /tmp, no namespaces, only local, netlink and internet sockets, the system-service calls plus the
#   clock (the time from the phone), no devices but the clock, rfkill and the sound cards (the gain read)
# - the web terminal and the file browser (bug #61): the login is an ssh session to the station itself
#   (scripts/web_console.sh), so the service itself only runs gotty and the ssh client: everything taken away, the
#   network limited to the station itself
hardening_dropin () {
	local unit=$1 level=$2 dir="/etc/systemd/system/$1.d"
	local common="ProtectKernelModules=yes
ProtectKernelLogs=yes
LockPersonality=yes
SystemCallArchitectures=native"
	local body
	case "$level" in
		full|full-devices)
			body="NoNewPrivileges=yes
RestrictSUIDSGID=yes
PrivateTmp=yes
ProtectSystem=full
ProtectKernelTunables=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictNamespaces=yes
RestrictAddressFamilies=AF_UNIX AF_NETLINK AF_INET AF_INET6
$common"
			[ "$level" = full ] && body="$body
PrivateDevices=yes
RestrictRealtime=yes" ;;
		sudo)
			body="ProtectControlGroups=yes
RestrictRealtime=yes
$common" ;;
		console)
			body="NoNewPrivileges=yes
RestrictSUIDSGID=yes
PrivateTmp=yes
PrivateDevices=yes
PrivateUsers=yes
PrivateIPC=yes
ProtectSystem=strict
ProtectHome=read-only
ProtectKernelTunables=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
ProtectProc=invisible
ProcSubset=pid
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
MemoryDenyWriteExecute=yes
CapabilityBoundingSet=
AmbientCapabilities=
SystemCallFilter=@system-service
SystemCallFilter=~@privileged
SystemCallErrorNumber=EPERM
IPAddressDeny=any
IPAddressAllow=localhost
RemoveIPC=yes
UMask=0077
$common" ;;
		sudo-net)
			body="ProtectControlGroups=yes
RestrictRealtime=yes
PrivateTmp=yes
ProtectSystem=full
ReadWritePaths=-/etc/caddy -/etc/NetworkManager/dnsmasq-shared.d -/etc/timezone -/boot/firmware -/boot
ProtectHome=read-only
ReadWritePaths=${BS_HOME}
RestrictNamespaces=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_UNIX AF_NETLINK AF_INET AF_INET6
SystemCallFilter=@system-service @clock
SystemCallErrorNumber=EPERM
DevicePolicy=closed
DeviceAllow=char-rtc rw
DeviceAllow=char-alsa rw
DeviceAllow=/dev/rfkill rw
RemoveIPC=yes
ProtectProc=invisible
$common" ;;
		*) return 1 ;;
	esac
	mkdir -p "$dir"
	printf '# written by BirdSuite (install_helpers.sh hardening_dropin), refreshed by every update\n[Service]\n%s\n' "$body" > "$dir/10-birdsuite-hardening.conf.new"
	chown root:root "$dir/10-birdsuite-hardening.conf.new"; chmod 0644 "$dir/10-birdsuite-hardening.conf.new"
	if cmp -s "$dir/10-birdsuite-hardening.conf.new" "$dir/10-birdsuite-hardening.conf"; then
		rm -f "$dir/10-birdsuite-hardening.conf.new"; return 1
	fi
	mv -f "$dir/10-birdsuite-hardening.conf.new" "$dir/10-birdsuite-hardening.conf"
}

# the web console's ssh (bug #61): an sshd for the station itself only, 127.0.0.1:BS_PORT_CONSOLE_SSH, started per
# connection by systemd (sshd -i), whatever the owner chose for ssh on the network (the image's ssh may be off); the
# station's sshd_config applies (no root login, the BirdSuite drop-ins), the password allowed, since only the web
# terminal and files, behind the web login, reach it; only the station user, 2 tries per connection (2026-11-17 review 4,
# T1-06: its failures come from 127.0.0.1, which fail2ban never bans). Root-owned units in /etc/systemd/system, refreshed by every
# update; returns 0 when something changed
install_console_ssh () {
	local n=$BS_SVC_CONSOLE_SSH dir=/etc/systemd/system changed=1 f body sshd=/usr/sbin/sshd
	[ -x "$sshd" ] || { echo "web console: openssh-server is not installed, the web terminal and files cannot log in" >&2; return 1; }
	# the host keys, when the image never started ssh (only the missing ones are made)
	ssh-keygen -A > /dev/null 2>&1
	for f in socket service; do
		if [ $f = socket ]; then
			body="[Unit]
Description=BirdSuite web console login (ssh on the station itself only)
[Socket]
ListenStream=127.0.0.1:${BS_PORT_CONSOLE_SSH}
Accept=yes
MaxConnections=8
[Install]
WantedBy=sockets.target"
			f=$dir/$n.socket
		else
			body="[Unit]
Description=BirdSuite web console login session
[Service]
ExecStart=-${sshd} -i -o PasswordAuthentication=yes -o KbdInteractiveAuthentication=yes -o MaxAuthTries=2 -o AllowUsers=${USER}
StandardInput=socket
StandardError=journal
RuntimeDirectory=sshd
RuntimeDirectoryMode=0755
RuntimeDirectoryPreserve=yes"
			f=$dir/$n@.service
		fi
		printf '# written by BirdSuite (install_helpers.sh install_console_ssh), refreshed by every update\n%s\n' "$body" > "$f.new"
		chown root:root "$f.new"; chmod 0644 "$f.new"
		if cmp -s "$f.new" "$f"; then rm -f "$f.new"; else mv -f "$f.new" "$f"; changed=0; fi
	done
	[ $changed = 1 ] || systemctl daemon-reload
	systemctl is-enabled --quiet "$n.socket" 2> /dev/null || { systemctl enable "$n.socket" > /dev/null 2>&1; changed=0; }
	[ $changed = 1 ] && systemctl is-active --quiet "$n.socket" || systemctl restart "$n.socket" 2> /dev/null
	return $changed
}

# returns 0 when a drop-in changed (the caller reloads systemd and restarts what runs)
install_unit_hardening () {
	local changed=1 u
	for u in "$BS_SVC_ANALYSIS" "$BS_SVC_SPECTROGRAM" "$BS_SVC_LOG" "$BS_SVC_LOCATION_CHECK" "$BS_SVC_SOUND_UPLOAD"; do
		hardening_dropin "$u.service" full && changed=0
	done
	for u in "$BS_SVC_RECORDING" "$BS_SVC_LIVESTREAM"; do
		hardening_dropin "$u.service" full-devices && changed=0
	done
	hardening_dropin "$BS_SVC_MIC_HOTPLUG.service" sudo && changed=0
	for u in "$BS_SVC_TERMINAL" "$BS_SVC_FILES"; do
		hardening_dropin "$u.service" console && changed=0
	done
	install_console_ssh && changed=0
	for u in "$BS_SVC_FIELD" "$BS_SVC_BLE" "$BS_SVC_PWRESET"; do
		hardening_dropin "$u.service" sudo-net && changed=0
	done
	return $changed
}
