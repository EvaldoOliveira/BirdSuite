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
#   - scripts/core.sh (BS_ROOT_HELPER)
#   - birdsuite-root harden (root's copy of scripts/harden_engine.sh does the work; the station's sudo rule allows it)
#
# USAGE:
#   bash ~/BirdSuite/scripts/harden.sh [-y | --remove]
#     -y         install every part not there yet, nothing asked (and nothing removed)
#     --remove   remove every part installed, nothing asked
#   BIRDSUITE_FIREWALL, BIRDSUITE_AUTO_UPDATES, BIRDSUITE_HARDENING = 1 (installed) | 0 (removed) set a part
#   beforehand; without a terminal and without them, missing parts are installed and nothing is removed
#   Referenced by README.md, docs/installation.md; the same work as System › Hardening (scripts/hardening_page.php)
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
# the state of each part, from root's engine (the same one System › Hardening uses)
st=$(sudo "$BS_ROOT_HELPER" harden status) || { echo "The hardening needs the station's root helper of this version: run the update first." >&2; exit 1; }
val() { sed -n "s/.*\b$1=\([01]\).*/\1/p" <<< "$st"; }
[ "$(val running)" = 1 ] && { echo "A hardening change is running (System › Hardening): try again when it ends." >&2; exit 1; }
[ "$(val other_firewall)" = 1 ] && [ "$(val firewall)" = 0 ] && echo "This machine has a firewall of its own: the station's is not installed over it."
decide BIRDSUITE_FIREWALL "$(val firewall)" "1. The station's firewall (only the station's own ports open)"
decide BIRDSUITE_AUTO_UPDATES "$(val updates)" "2. The automatic security updates of the system (daily, never a restart)"
decide BIRDSUITE_HARDENING "$(val ssh)" "3. The ssh and system hardening (no root login, ssh limits, fail2ban, unused network protocols off)"
if [ -z "$BIRDSUITE_FIREWALL$BIRDSUITE_AUTO_UPDATES$BIRDSUITE_HARDENING" ]; then
	echo "Nothing to change."
	exit 0
fi
rc=0
# removals first, then installs (a part removed and another installed in one run)
for want in 0 1; do
	[ "$BIRDSUITE_HARDENING" = "$want" ] && { sudo "$BS_ROOT_HELPER" harden ssh "$([ "$want" = 1 ] && echo on || echo off)" || rc=1; }
	[ "$BIRDSUITE_AUTO_UPDATES" = "$want" ] && { sudo "$BS_ROOT_HELPER" harden updates "$([ "$want" = 1 ] && echo on || echo off)" || rc=1; }
	[ "$BIRDSUITE_FIREWALL" = "$want" ] && { sudo "$BS_ROOT_HELPER" harden firewall "$([ "$want" = 1 ] && echo on || echo off)" || rc=1; }
done
if [ "$rc" = 0 ]; then
	echo "Done. Run this script again (or System › Hardening) to remove a part; uninstall.sh removes everything with the station."
else
	echo "Finished with errors (above)." >&2
fi
exit "$rc"
