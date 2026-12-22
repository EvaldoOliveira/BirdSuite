#!/usr/bin/env bash
################################################################################
# scripts/harden_engine.sh - THE OPTIONAL HARDENING, ROOT SIDE
#
# PURPOSE:
#   Installs, removes and reports the three parts of the optional hardening (owner 2026-12-13): the station's
#   firewall, the automatic security updates, the ssh and system hardening. Run as root by birdsuite-root (task
#   harden), only from root's own copy in /usr/local/lib/birdsuite/harden/scripts (installed with the helpers), so the station
#   user cannot change what root runs: the files it uses are the ones beside it (install_helpers.sh,
#   install_hardening.sh, templates/birdsuite-firewall.nft) and root's core definitions.
#   Remove takes away the part's files, their lines in the installed-files list and the packages it added (never one
#   the machine had before the installation; nftables stays while fail2ban is there). What the machine already has is
#   kept, never doubled (install_hardening.sh, install_helpers.sh).
#
# DEPENDENCIES:
#   - /usr/local/lib/birdsuite/core.sh (BS_HOME from birdsuite-root)
#   - install_helpers.sh, install_hardening.sh (root's copies beside this file), ../templates/birdsuite-firewall.nft
#
# USAGE:
#   harden_engine.sh status                          one line: firewall=0|1 updates=0|1 ssh=0|1 other_firewall=0|1
#   harden_engine.sh firewall|updates|ssh on|off     install or remove a part
#   Referenced by scripts/birdsuite-root, scripts/install_helpers.sh (install_root_helpers)
################################################################################

set -u
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
[ "$EUID" = 0 ] || { echo "harden_engine.sh: run by birdsuite-root" >&2; exit 1; }
dir=$(dirname "$(readlink -f "$0")")
lib=/var/lib/birdsuite
written=${BS_WRITTEN:-$lib/installed-files}

# what each part leaves on the system when installed
fw_files=(/etc/birdsuite-firewall.nft /usr/lib/systemd/system/birdsuite-firewall.service)
up_files=(/etc/apt/apt.conf.d/52birdsuite-unattended /etc/apt/apt.conf.d/53birdsuite-periodic)
ssh_files=(/etc/ssh/sshd_config.d/10-birdsuite.conf /etc/ssh/sshd_config.d/50-birdsuite.conf
	/etc/modprobe.d/birdsuite-unused-protocols.conf /etc/fail2ban/jail.d/birdsuite.local
	/etc/fail2ban/filter.d/birdsuite-caddy.conf)
present() { local f; for f in "$@"; do [ -e "$f" ] && return 0; done; return 1; }
on() { present "$@" && echo 1 || echo 0; }
# a firewall of the machine's own: a table with an input hook other than the station's, fail2ban's or the hotspot's
other_firewall() {
	local fam name
	while read -r _ fam name; do
		case $name in birdsuite | f2b-table | nm-shared-*) continue ;; esac
		nft list table "$fam" "$name" 2> /dev/null | grep -q 'hook input' && return 0
	done < <(nft list tables 2> /dev/null)
	systemctl is-active --quiet ufw firewalld 2> /dev/null
}

installed() { dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' | awk '$1 ~ /^i/ {print $2}' | sort -u; }
had() { grep -qxF -- "$1" "$lib/packages-before" 2> /dev/null; }
# a package the station added goes with its part; one the machine had stays
purge_added() {
	local p
	for p in "$@"; do
		dpkg -s "$p" > /dev/null 2>&1 || continue
		had "$p" && continue
		grep -qxF -- "$p" "$lib/packages-added" 2> /dev/null || continue
		echo "Removing the package $p"
		# its service stopped first: a purge left unattended-upgrades running without its unit (2026-12-13 clean card)
		systemctl disable --now "$p.service" > /dev/null 2>&1
		DEBIAN_FRONTEND=noninteractive apt-get purge -y -qq "$p" > /dev/null && sed -i "\\|^${p}\$|d" "$lib/packages-added"
	done
	# the dependencies they brought that nothing needs any more: only those the station added (apt's autoremove
	# candidates that are in packages-added and not in packages-before), never the rest of the machine's
	local orphans
	orphans=$(apt-get -s autoremove 2> /dev/null | awk '/^Remv /{print $2}' | sort -u \
		| comm -12 - <(sort -u "$lib/packages-added" 2> /dev/null) | comm -23 - <(sort -u "$lib/packages-before" 2> /dev/null))
	if [ -n "$orphans" ]; then
		echo "Removing what they brought: $(echo $orphans)"
		# shellcheck disable=SC2086
		DEBIAN_FRONTEND=noninteractive apt-get purge -y -qq $orphans > /dev/null \
			&& for p in $orphans; do sed -i "\\|^${p}\$|d" "$lib/packages-added"; done
	fi
	systemctl daemon-reload
	systemctl reset-failed > /dev/null 2>&1
}
unrecord() { local f; for f in "$@"; do sed -i "\\|^${f}\$|d" "$written" 2> /dev/null; done; }
# the packages an install added join the list uninstall.sh and a removal here take away again
record_added() {
	local added
	added=$(comm -13 <(printf '%s\n' "$1") <(installed))
	[ -n "$added" ] || return 0
	mkdir -p "$lib"
	{ cat "$lib/packages-added" 2> /dev/null; printf '%s\n' "$added"; } | sort -u > "$lib/packages-added.new" \
		&& mv -f "$lib/packages-added.new" "$lib/packages-added"
}
# the install functions (install_helpers.sh) and the root core definitions they read, as for the station user: its
# name and home from root's own record (install_ssh_hardening reads its authorized keys; under sudo HOME is root's)
helpers() {
	USER=$(cat /usr/local/lib/birdsuite/station_user 2> /dev/null)
	HOME=$(getent passwd "$USER" | cut -d: -f6)
	[ -n "$USER" ] && [ -d "$HOME" ] || { echo "harden_engine.sh: station user unknown" >&2; return 1; }
	export USER HOME
	# shellcheck disable=SC1091
	source /usr/local/lib/birdsuite/core.sh && source "$dir/install_helpers.sh"
}
hardening() {  # hardening FIREWALL AUTO_UPDATES HARDENING (1 = that part)
	BIRDSUITE_FIREWALL=$1 BIRDSUITE_AUTO_UPDATES=$2 BIRDSUITE_HARDENING=$3 BS_WRITTEN=$written my_dir=$(dirname "$dir") \
		bash "$dir/install_hardening.sh"
}

part=${1:-}
state=${2:-}
case "$part $state" in
	"status ")
		echo "firewall=$(on "${fw_files[@]}") updates=$(on "${up_files[@]}") ssh=$(on "${ssh_files[@]}") other_firewall=$(other_firewall && echo 1 || echo 0)"
		exit 0 ;;
	"firewall on" | "updates on" | "ssh on")
		before=$(installed)
		rc=0
		case $part in
			firewall) hardening 1 0 0 || rc=1 ;;
			updates) { helpers && install_unattended_upgrades; } || rc=1; hardening 0 1 0 || rc=1 ;;
			ssh) { helpers && install_ssh_hardening && install_extra_hardening; } || rc=1; hardening 0 0 1 || rc=1 ;;
		esac
		record_added "$before"
		exit "$rc" ;;
	"ssh off")
		echo "Removing the ssh and system hardening"
		rm -f "${ssh_files[@]}"
		unrecord "${ssh_files[@]}"
		if sshd -t; then
			systemctl reload ssh 2> /dev/null || systemctl reload sshd 2> /dev/null
		else
			echo "sshd rejects its settings after the removal: check /etc/ssh/sshd_config.d" >&2
			exit 1
		fi
		purge_added fail2ban
		dpkg -s fail2ban > /dev/null 2>&1 && systemctl restart fail2ban 2> /dev/null
		exit 0 ;;
	"updates off")
		echo "Removing the automatic updates"
		rm -f "${up_files[@]}"
		unrecord "${up_files[@]}"
		# Debian's own switch file, only when it holds exactly what install_unattended_upgrades wrote
		want=$'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";'
		if [ "$(cat /etc/apt/apt.conf.d/20auto-upgrades 2> /dev/null)" = "$want" ] && ! had unattended-upgrades; then
			rm -f /etc/apt/apt.conf.d/20auto-upgrades
		fi
		purge_added unattended-upgrades
		exit 0 ;;
	"firewall off")
		echo "Removing the station's firewall"
		systemctl disable --now birdsuite-firewall.service 2> /dev/null
		nft delete table inet birdsuite 2> /dev/null
		rm -f "${fw_files[@]}"
		unrecord "${fw_files[@]}"
		systemctl daemon-reload
		# fail2ban bans through nftables: the package stays while fail2ban is there
		dpkg -s fail2ban > /dev/null 2>&1 || purge_added nftables
		exit 0 ;;
	*)
		echo "usage: harden_engine.sh status | firewall|updates|ssh on|off" >&2
		exit 2 ;;
esac
