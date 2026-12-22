#!/usr/bin/env bash
################################################################################
# scripts/uninstall.sh - UNINSTALL
#
# PURPOSE:
#   Uninstall script to remove everything
#
# DEPENDENCIES:
#   - scripts/install_helpers.sh
#   - scripts/paths.sh
#
# USAGE:
#   bash scripts/uninstall.sh
################################################################################

#set -x # Uncomment to debug
trap 'rm -f ${TMPFILE}' EXIT
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
my_dir=$BS_SCRIPTS
source "$my_dir/install_helpers.sh"
SCRIPTS=($(ls -1 ${my_dir}) ${HOME}/.gotty)

# what goes besides the station's system files (owner 2026-12-12: "limpa realmente tudo"), asked first, done at the end:
# the system packages the installation added (install_birdnet.sh listed them at its end, so a package the machine
# already had or one installed later by hand stays), the recordings and backups (the data: No unless asked), the program folder
ask() {  # ask "question" Y|N -> 0 for yes; without a terminal the default
	local a=
	if (: < /dev/tty) 2> /dev/null; then
		read -r -p "$1 [$([ "$2" = Y ] && echo Y/n || echo y/N)] " a < /dev/tty
	fi
	a=${a:-$2}
	[[ $a =~ ^[YySs] ]]
}
added_packages=()
if [ -s /var/lib/birdsuite/packages-added ]; then
	# those still installed (install_birdnet.sh wrote the list at the end of the installation)
	mapfile -t added_packages < <(comm -12 <(sort -u /var/lib/birdsuite/packages-added) <(dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' | awk '$1 ~ /^i/ {print $2}' | sort -u))
fi
del_packages='' del_data='' del_prog=''
if [ ${#added_packages[@]} -gt 0 ]; then
	echo "The installation added ${#added_packages[@]} system packages: ${added_packages[*]}"
	ask "Remove them (the web server, PHP, Icecast, sox and the rest)?" Y && del_packages=1
else
	echo "No list of the packages the installation added (a station installed before 2026-12-12): the system packages stay."
fi
ask "Also delete the recordings, the backups and the exports ($BS_RECS, $BS_BACKUPS, $BS_EXPORT)?" N && del_data=1
ask "Delete the program folder $BS_PROG?" Y && del_prog=1
set -x
# every unit the station has (install_helpers.sh: the templates/units of this version and any older one of the station's)
services=($(bs_unit_names) $(bs_owned_units) birdsuite-firewall.service "$BS_SVC_CONSOLE_SSH.socket" "$BS_SVC_CONSOLE_SSH@.service")

remove_services() {
	for i in "${services[@]}"; do
		if [ -L /etc/systemd/system/multi-user.target.wants/"${i}" ];then
			sudo systemctl disable --now "${i}"
		fi
		sudo systemctl disable --now "${i}" 2> /dev/null
		sudo rm -f "$BS_UNIT_DIR/$i"
		if [ -f /etc/systemd/system/"${i}" ];then
			sudo rm /etc/systemd/system/"${i}"
		fi
		if [ -d /etc/systemd/system/"${i}" ];then
			sudo rm -drf /etc/systemd/system/"${i}"
		fi
		# the sandboxing drop-in (install_helpers.sh hardening_dropin)
		sudo rm -f /etc/systemd/system/"${i}".d/10-birdsuite-hardening.conf
		sudo rmdir /etc/systemd/system/"${i}".d 2> /dev/null
	done
	set +x
	remove_icecast
	remove_crons
	remove_avahi_services
}

remove_avahi_services() {
	sudo rm -v "/etc/avahi/services/http.service"
}

# the station's lines of /etc/crontab (install_helpers.sh: those run as the station user, with their comment)
remove_crons() {
	# a file of its own name (2026-11-14 review: a fixed name in /tmp, written as the user and read by root)
	local tmp
	tmp=$(mktemp) || return 1
	awk -v u="$USER" -v mode=other -f <(bs_cron_awk) /etc/crontab > "$tmp" && sudo sh -c 'cat "$1" > /etc/crontab' _ "$tmp"
	rm -f "$tmp"
}

remove_icecast() {
	if [ -f /etc/init.d/icecast2 ];then
		sudo /etc/init.d/icecast2 stop
		sudo systemctl disable --now icecast2
	fi
}

remove_scripts() {
	for i in "${SCRIPTS[@]}";do
		if [ -L "$BS_BIN/${i}" ];then
			sudo rm -v "$BS_BIN/${i}"
		fi
	done
	# what the installer put in the home folder (install_services.sh install_gotty_links, install_phpsysinfo): an
	# uninstall on 2026-12-12 left both
	[ -L "${HOME}/.gotty" ] && rm -f "${HOME}/.gotty"
	[ -d "${HOME}/phpsysinfo/.git" ] && rm -rf --one-file-system "${HOME}/phpsysinfo"
}

# what this edition installs outside the repository: the microphone hot-plug (unit + udev rule), the
# shared microphone device, the sound-repository upload timer and the installer's sudoers rules
remove_edition_files() {
	sudo systemctl daemon-reload
	# the hardening of a fresh install: firewall rules, security-update and ssh drop-ins (the packages stay)
	sudo rm -f /etc/birdsuite-firewall.nft /etc/apt/apt.conf.d/52birdsuite-unattended /etc/apt/apt.conf.d/53birdsuite-periodic /etc/ssh/sshd_config.d/10-birdsuite.conf
	# and what the installation and the system steps add (install_helpers.sh install_ssh_hardening / install_extra_hardening,
	# birdsuite-root logs; 2026-11-16 review 3: they stayed, the ssh rules of the station among them)
	sudo rm -f /etc/ssh/sshd_config.d/50-birdsuite.conf /etc/fail2ban/jail.d/birdsuite.local \
		/etc/fail2ban/filter.d/birdsuite-caddy.conf \
		/etc/modprobe.d/birdsuite-unused-protocols.conf /etc/systemd/journald.conf.d/birdsuite.conf
	# every system file the installation and the system steps listed as written (BS_WRITTEN, 2026-12-11 run 23, #135),
	# only under /etc and /usr/lib/systemd; with the files a station installed before the list existed (the captive
	# portal, the web server override, zram)
	local f
	{
		sudo cat "$BS_WRITTEN" 2> /dev/null
		printf '%s\n' /etc/NetworkManager/dnsmasq-shared.d/birdsuite-captive.conf /etc/systemd/system/caddy.service.d/override.conf
		sudo grep -qs '^Description=Swap with zram' /etc/systemd/system/zram.service \
			&& printf '%s\n' /etc/modules-load.d/zram.conf /etc/modprobe.d/zram.conf /etc/udev/rules.d/99-zram.rules /etc/systemd/system/zram.service
	} | sort -u | while IFS= read -r f; do
		case "$f" in /etc/* | /usr/lib/systemd/*) ;; *) continue ;; esac
		case "$f" in *..*) continue ;; esac
		[ "$f" = /etc/systemd/system/zram.service ] && sudo systemctl disable --now zram.service 2> /dev/null
		sudo rm -f -- "$f"
		# only the folders the installer made (a package's own, sshd_config.d or jail.d, stay)
		case "${f%/*}" in */caddy.service.d | */getty@tty1.service.d | */dnsmasq-shared.d | */journald.conf.d) sudo rmdir -- "${f%/*}" 2> /dev/null ;; esac
	done
	# the station WiFi and the fleet network (scripts/field_net.py AP, FLEET); the WiFi networks the owner added stay,
	# so the station keeps its way onto the network
	sudo nmcli connection delete birdsuite-ap birdsuite-fleet > /dev/null 2>&1
	# IPv6 back as it was on the connections the installer switched it off on (scripts/field_net.py ipv6_off)
	if sudo test -f /var/lib/birdsuite/ipv6-before; then
		sudo cat /var/lib/birdsuite/ipv6-before | while IFS=$'\t' read -r name method; do
			[ -n "$name" ] && [ -n "$method" ] && sudo nmcli connection modify "$name" ipv6.method "$method" > /dev/null 2>&1
		done
		sudo rm -f /var/lib/birdsuite/ipv6-before
	fi
	# the web server's configuration goes back to the package's own (the 2026-12-12 clean card kept the station's
	# Caddyfile after an uninstall and answered 404 to every address): the copy the station wrote and its .original
	# (the station's previous one) go, the package puts its conffile back; without the package archive (no network) the
	# web server is stopped rather than left serving the station's rules
	if head -1 "$BS_CADDYFILE" 2> /dev/null | grep -q '^http'; then
		sudo rm -f "$BS_CADDYFILE" "$BS_CADDYFILE.original"
		if sudo apt-get install -y --reinstall -o Dpkg::Options::=--force-confmiss caddy > /dev/null 2>&1 && [ -f "$BS_CADDYFILE" ]; then
			sudo systemctl restart caddy 2> /dev/null
		else
			sudo systemctl disable --now caddy 2> /dev/null
		fi
	fi
	sudo systemctl daemon-reload
	# the saved clock (clock_keep.sh, 2026-11-17) and the list above; its units went with the others, its script with
	# BS_LIB below
	sudo rm -rf /var/lib/birdsuite
	sudo systemctl reload ssh 2> /dev/null || sudo systemctl reload sshd 2> /dev/null
	sudo systemctl try-restart fail2ban systemd-journald 2> /dev/null
	# the udev rules of templates/udev (first line: # BirdSuite)
	for f in "$BS_UDEV_DIR"/*.rules; do
		[ -f "$f" ] && head -1 "$f" | grep -q '^# BirdSuite' && sudo rm -f "$f"
	done
	sudo udevadm control --reload-rules
	sudo rm -f /etc/alsa/conf.d/60-birdnet-mic.conf
	# only the file the installer wrote (one line), never a client.conf of the user's own
	if [ "$(cat ${HOME}/.config/pulse/client.conf 2> /dev/null)" = "autospawn = no" ];then
		rm -f ${HOME}/.config/pulse/client.conf
	fi
	# the least-privilege pieces (2026-10-23): the two root helpers, their rule, the raw recording line of the crontab;
	# the first user's passwordless rule the installer switched off comes back
	sudo rm -f "$BS_SVC_HELPER" "$BS_ROOT_HELPER" "$BS_SUDOERS-${USER}" "$BS_SUDOERS-${USER//[.~]/_}"
	sudo rm -rf "$BS_LIB"
	sudo rm -f /etc/polkit-1/rules.d/50-birdsuite-networkmanager.rules
	crontab -l 2> /dev/null | grep -v 'birdsuite-raw-recording' | crontab - 2> /dev/null
	# the passwordless line of this user the installer switched off comes back, checked by visudo (#156)
	sudo bash "$(dirname "$(readlink -f "$0")")/sudoers_rule.sh" on "${USER}"
}

remove_services
remove_scripts
remove_edition_files
if [ -f "$BS_CONF" ];then sudo rm -f "$BS_CONF";fi
if [ -n "$del_packages" ]; then
	sudo apt-get purge -y "${added_packages[@]}"
	# the web server's repository the installation added (install_services.sh), in its old and its new apt format
	sudo rm -f /etc/apt/sources.list.d/caddy-stable.list /etc/apt/sources.list.d/caddy-stable.list.bak \
		/etc/apt/sources.list.d/caddy-stable.sources /usr/share/keyrings/caddy-stable-archive-keyring.gpg
	# what a purge leaves: the copy of Icecast's settings the installation kept, the web server's logs
	sudo rm -f /etc/icecast2/icecast.xml.prebirdnetpi && sudo rmdir /etc/icecast2 2> /dev/null
	sudo rm -rf /var/log/caddy
	sudo apt-get update -qq
fi
# last: the installer's passwordless-sudo rule for this user (nothing after this needs sudo)
sudo rm -f /etc/sudoers.d/zz-birdsuite-${USER}-nopasswd
cd "$HOME" || exit 1
# the microphone of the station user's ALSA file, only when it is the one install_audio.sh wrote (a file of the user's
# own stays); the export folder when empty (owner 2026-12-13: both stayed after an uninstall)
head -n 1 "$BS_ASOUNDRC" 2> /dev/null | grep -q '^# Managed by BirdSuite' && rm -f "$BS_ASOUNDRC"
[ -n "$del_data" ] && rm -rf --one-file-system "$BS_RECS" "$BS_BACKUPS" "$BS_EXPORT"
rmdir "$BS_EXPORT" 2> /dev/null
if [ -n "$del_prog" ]; then
	rm -rf --one-file-system "$BS_PROG"
	# the installation's log (install_birdnet.sh writes it in the home folder)
	rm -f "$HOME"/installation-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].txt
	echo "Uninstall finished: the program folder is gone too."
else
	echo "Uninstall finished. Remove the program folder with 'rm -rf $BS_PROG' to finish."
fi
