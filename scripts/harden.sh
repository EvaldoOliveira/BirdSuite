#!/usr/bin/env bash
################################################################################
# scripts/harden.sh - THE OPTIONAL HARDENING OF THE STATION
#
# PURPOSE:
#   The station's system hardening, apart from the installation (owner 2026-12-13: the setup installs none of it;
#   the owner runs this when he wants it, and a distributed station must be able to undo it). For each part: not
#   there, it asks to install it (Enter = Yes); already installed by an earlier run, it asks to remove it (Enter =
#   No), which takes away its files and the packages it added and gives the system back as it was:
#     1. the station's inbound firewall (nftables table inet birdsuite: only the station's own ports open);
#     2. the automatic security updates of the system (Debian security archive, daily, never a restart);
#     3. ssh and system hardening (no root login, ssh limits, fail2ban with the station's web-login jail, unused
#        network protocols off).
#   What the machine already has is kept, never doubled: another firewall (an nftables table with an input hook,
#   ufw, firewalld), automatic updates already switched on, a fail2ban of its own (it only gets the station's jail).
#   Every file it writes goes into the list uninstall.sh removes, and the packages it adds into the list of packages
#   the installation added (uninstall.sh offers to remove them). The station's update keeps refreshing only the
#   parts this script installed.
#
# DEPENDENCIES:
#   - scripts/core.sh, scripts/install_helpers.sh (install_ssh_hardening, install_extra_hardening,
#     install_unattended_upgrades)
#   - scripts/install_hardening.sh (firewall, automatic updates, the root login drop-in)
#   - sudo (asks the station user's password once)
#
# USAGE:
#   bash ~/BirdSuite/scripts/harden.sh [-y | --remove]
#     -y         install every part not there yet, nothing asked (and nothing removed)
#     --remove   remove every part installed, nothing asked
#   BIRDSUITE_FIREWALL, BIRDSUITE_AUTO_UPDATES, BIRDSUITE_HARDENING = 1 (installed) | 0 (removed) set a part
#   beforehand; without a terminal and without them, missing parts are installed and nothing is removed
#   Referenced by README.md, docs/installation.md
################################################################################

if [ "$EUID" = 0 ]; then
	echo "Run it as the station user (it calls sudo itself): bash $0" >&2
	exit 1
fi
scripts=$(dirname "$(readlink -f "$0")")
# shellcheck source=scripts/core.sh
source "$scripts/core.sh"
mode=ask
case "${1:-}" in
	-y) mode=install ;;
	--remove) mode=remove ;;
	"") ;;
	*) echo "Usage: bash $0 [-y | --remove]" >&2; exit 2 ;;
esac
lib=/var/lib/birdsuite

# what each part leaves on the system when installed (install_hardening.sh, install_helpers.sh)
fw_files=(/etc/birdsuite-firewall.nft /usr/lib/systemd/system/birdsuite-firewall.service)
up_files=(/etc/apt/apt.conf.d/52birdsuite-unattended /etc/apt/apt.conf.d/53birdsuite-periodic)
hd_files=(/etc/ssh/sshd_config.d/10-birdsuite.conf /etc/ssh/sshd_config.d/50-birdsuite.conf
	/etc/modprobe.d/birdsuite-unused-protocols.conf /etc/fail2ban/jail.d/birdsuite.local
	/etc/fail2ban/filter.d/birdsuite-caddy.conf)
present() { local f; for f in "$@"; do [ -e "$f" ] && return 0; done; return 1; }

# the wanted state of a part: 1 install, 0 remove, "" leave as it is
decide() {  # decide VAR installed(0|1) "what it is"
	local var=$1 inst=$2 what=$3 a=
	if [ -n "${!var:-}" ]; then
		:
	elif [ "$mode" = install ]; then
		printf -v "$var" 1
	elif [ "$mode" = remove ]; then
		printf -v "$var" 0
	elif (: < /dev/tty) 2> /dev/null; then
		if [ "$inst" = 1 ]; then
			read -r -p "$what is installed. Remove it? [y/N] " a < /dev/tty
			[[ $a =~ ^[YySs] ]] && printf -v "$var" 0 || printf -v "$var" 1
		else
			read -r -p "Install $what? [Y/n] " a < /dev/tty
			[[ ${a:-y} =~ ^[YySs] ]] && printf -v "$var" 1 || printf -v "$var" 0
		fi
	else
		printf -v "$var" 1
	fi
	# nothing to do when the part is already as wanted
	{ [ "${!var}" = 1 ] && [ "$inst" = 1 ]; } || { [ "${!var}" = 0 ] && [ "$inst" = 0 ]; } && printf -v "$var" ''
	return 0
}
fw_inst=0; present "${fw_files[@]}" && fw_inst=1
up_inst=0; present "${up_files[@]}" && up_inst=1
hd_inst=0; present "${hd_files[@]}" && hd_inst=1
decide BIRDSUITE_FIREWALL "$fw_inst" "1. The station's firewall (only the station's own ports open)"
decide BIRDSUITE_AUTO_UPDATES "$up_inst" "2. The automatic security updates of the system (daily, never a restart)"
decide BIRDSUITE_HARDENING "$hd_inst" "3. The ssh and system hardening (no root login, ssh limits, fail2ban, unused network protocols off)"
if [ -z "$BIRDSUITE_FIREWALL$BIRDSUITE_AUTO_UPDATES$BIRDSUITE_HARDENING" ]; then
	echo "Nothing to change."
	exit 0
fi
sudo -v || { echo "sudo is needed to change the hardening." >&2; exit 1; }

installed() { dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' | awk '$1 ~ /^i/ {print $2}' | sort -u; }
had() { grep -qxF -- "$1" "$lib/packages-before" 2> /dev/null; }
# a package this script (or the installation) added goes with its part; one the machine had stays
purge_added() {
	local p
	for p in "$@"; do
		dpkg -s "$p" > /dev/null 2>&1 || continue
		had "$p" && continue
		grep -qxF -- "$p" "$lib/packages-added" 2> /dev/null || continue
		sudo apt-get purge -y -qq "$p" > /dev/null && sudo sed -i "\\|^${p}\$|d" "$lib/packages-added"
	done
}
unrecord() {
	local f
	for f in "$@"; do sudo sed -i "\\|^${f}\$|d" "$BS_WRITTEN" 2> /dev/null; done
}
rc=0

# removals first (the packages go before an install may need them again)
if [ "$BIRDSUITE_HARDENING" = 0 ]; then
	echo "Removing the ssh and system hardening..."
	sudo rm -f "${hd_files[@]}"
	unrecord "${hd_files[@]}"
	if sudo sshd -t; then
		sudo systemctl reload ssh 2> /dev/null || sudo systemctl reload sshd 2> /dev/null
	else
		echo "sshd rejects its settings after the removal: check /etc/ssh/sshd_config.d" >&2; rc=1
	fi
	purge_added fail2ban
	dpkg -s fail2ban > /dev/null 2>&1 && sudo systemctl restart fail2ban 2> /dev/null
fi
if [ "$BIRDSUITE_AUTO_UPDATES" = 0 ]; then
	echo "Removing the automatic updates..."
	sudo rm -f "${up_files[@]}"
	unrecord "${up_files[@]}"
	# Debian's own switch file, only when it holds exactly what install_unattended_upgrades wrote
	want=$'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";'
	[ "$(cat /etc/apt/apt.conf.d/20auto-upgrades 2> /dev/null)" = "$want" ] && ! had unattended-upgrades \
		&& sudo rm -f /etc/apt/apt.conf.d/20auto-upgrades
	purge_added unattended-upgrades
fi
if [ "$BIRDSUITE_FIREWALL" = 0 ]; then
	echo "Removing the station's firewall..."
	sudo systemctl disable --now birdsuite-firewall.service 2> /dev/null
	sudo nft delete table inet birdsuite 2> /dev/null
	sudo rm -f "${fw_files[@]}"
	unrecord "${fw_files[@]}"
	sudo systemctl daemon-reload
	# fail2ban bans through nftables: the package stays while fail2ban is there
	dpkg -s fail2ban > /dev/null 2>&1 || purge_added nftables
fi

# installs
if [[ $BIRDSUITE_FIREWALL$BIRDSUITE_AUTO_UPDATES$BIRDSUITE_HARDENING == *1* ]]; then
	before=$(installed)
	if [ "$BIRDSUITE_HARDENING" = 1 ]; then
		echo "Installing the ssh and system hardening..."
		sudo -E HOME="$HOME" USER="$USER" bash -c "source '$scripts/core.sh' && source '$scripts/install_helpers.sh' && install_ssh_hardening && install_extra_hardening" || rc=1
	fi
	if [ "$BIRDSUITE_AUTO_UPDATES" = 1 ]; then
		echo "Installing the automatic updates..."
		sudo -E HOME="$HOME" USER="$USER" bash -c "source '$scripts/core.sh' && source '$scripts/install_helpers.sh' && install_unattended_upgrades" || rc=1
	fi
	# install_hardening.sh does the parts set to 1 (unset = 0 here: a part left as it is is not touched)
	sudo BIRDSUITE_FIREWALL="${BIRDSUITE_FIREWALL:-0}" BIRDSUITE_AUTO_UPDATES="${BIRDSUITE_AUTO_UPDATES:-0}" \
		BIRDSUITE_HARDENING="${BIRDSUITE_HARDENING:-0}" BS_WRITTEN="$BS_WRITTEN" "$scripts/install_hardening.sh" || rc=1
	# the packages this run added join the list uninstall.sh (and a removal here) take away again
	added=$(comm -13 <(printf '%s\n' "$before") <(installed))
	if [ -n "$added" ]; then
		sudo mkdir -p "$lib"
		{ sudo cat "$lib/packages-added" 2> /dev/null; printf '%s\n' "$added"; } | sort -u | sudo tee "$lib/packages-added.new" > /dev/null \
			&& sudo mv "$lib/packages-added.new" "$lib/packages-added"
	fi
fi

if [ "$rc" = 0 ]; then
	echo "Done. Run this script again to remove a part; uninstall.sh removes everything with the station."
else
	echo "Finished with errors (above)." >&2
fi
exit "$rc"
