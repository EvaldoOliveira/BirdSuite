#!/usr/bin/env bash
################################################################################
# scripts/install_hardening.sh - SYSTEM HARDENING OF A FRESH INSTALL
#
# PURPOSE:
#   System hardening of a fresh install (owner 2026-10-23): an inbound firewall of the station's own
#   (nftables, table inet birdsuite), automatic security updates (Debian security archive only, never an
#   automatic reboot) and no root login over ssh. The firewall and the updates are asked by newinstaller.sh
#   (owner 2026-12-12; BIRDSUITE_FIREWALL / BIRDSUITE_AUTO_UPDATES / BIRDSUITE_HARDENING = 0 leave them out); a
#   firewall or unattended-upgrades the machine already has is kept, never doubled. Run as root by install_services.sh; the updater does not run
#   it, existing stations keep what they have. Undo: systemctl disable --now birdsuite-firewall; rm
#   /etc/apt/apt.conf.d/5{2,3}birdsuite-*; rm /etc/ssh/sshd_config.d/10-birdsuite.conf
#
# DEPENDENCIES:
#   - scripts/install_services.sh
#
# USAGE:
#   bash scripts/install_hardening.sh
#   Referenced by scripts/install_services.sh
################################################################################

my_dir=${my_dir:-$(realpath "$(dirname "$0")/..")}

# the firewall and the automatic updates are the owner's choices, asked by newinstaller.sh (2026-12-12): BIRDSUITE_FIREWALL
# and BIRDSUITE_AUTO_UPDATES = 0 leave them out (unset: installed, as before the question)
firewall=${BIRDSUITE_FIREWALL:-1}
auto_updates=${BIRDSUITE_AUTO_UPDATES:-1}
hardening=${BIRDSUITE_HARDENING:-1}
# what the machine already has is kept, never doubled (owner 2026-12-12; 2026-12-12 a home server's firewall got a
# second table that dropped its own services): another firewall (a table of nftables other than the station's, ufw,
# firewalld), automatic updates of its own
before=/var/lib/birdsuite/packages-before
if [ "$firewall" != 0 ]; then
	# a firewall = a table with an input hook, other than the station's own, fail2ban's (started just before, by
	# install_extra_hardening) and NetworkManager's hotspot table
	other=
	while read -r _ fam name; do
		case $name in birdsuite | f2b-table | nm-shared-*) continue ;; esac
		nft list table "$fam" "$name" 2> /dev/null | grep -q 'hook input' && other="$other $fam $name"
	done < <(nft list tables 2> /dev/null)
	if [ -n "$other" ] || systemctl is-active --quiet ufw firewalld 2> /dev/null; then
		firewall=0
		echo "hardening: this machine already has a firewall (${other:-ufw/firewalld}); the station's own is not installed" >&2
	fi
fi
# kept only when they are really on (the package alone, switched off, is no updates at all)
if [ "$auto_updates" != 0 ] && grep -qxF unattended-upgrades "$before" 2> /dev/null \
	&& apt-config dump 2> /dev/null | grep -q '^APT::Periodic::Unattended-Upgrade "1";'; then
	auto_updates=0
	echo "hardening: this machine already had unattended-upgrades; its settings are kept"
fi
pkgs=()
[ "$firewall" = 0 ] || pkgs+=(nftables)
[ "$auto_updates" = 0 ] || pkgs+=(unattended-upgrades)
if [ ${#pkgs[@]} -gt 0 ]; then
	apt-get install -y --no-install-recommends "${pkgs[@]}" || { echo "hardening: packages not installed" >&2; exit 1; }
fi
written_now=()

# firewall: a root-owned copy of the rules (the station user cannot change what root loads) and a unit that loads them
# before the network is up; its own unit and not nftables.service, whose /etc/nftables.conf flushes every table
if [ "$firewall" = 0 ]; then
	echo "hardening: no firewall (the owner's choice)"
else
install -o root -g root -m 0644 "$my_dir/templates/birdsuite-firewall.nft" /etc/birdsuite-firewall.nft
cat > /usr/lib/systemd/system/birdsuite-firewall.service << 'UNIT'
[Unit]
Description=BirdSuite inbound firewall (nftables table inet birdsuite)
DefaultDependencies=no
Before=network-pre.target
Wants=network-pre.target
After=local-fs.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/birdsuite-firewall.nft
ExecReload=/usr/sbin/nft -f /etc/birdsuite-firewall.nft
ExecStop=/usr/sbin/nft delete table inet birdsuite

[Install]
WantedBy=sysinit.target
UNIT
systemctl daemon-reload
systemctl enable --now birdsuite-firewall.service || echo "hardening: firewall not started" >&2
written_now+=(/etc/birdsuite-firewall.nft /usr/lib/systemd/system/birdsuite-firewall.service)
fi

# automatic updates: the security archive only (the BirdSuite program, Caddy and Python packages are updated by the
# station's own update), downloaded and installed daily, no reboot
if [ "$auto_updates" = 0 ]; then
	echo "hardening: no automatic updates (the owner's choice)"
else
cat > /etc/apt/apt.conf.d/52birdsuite-unattended << 'APT'
// BirdSuite (2026-10-23): security updates only, never an automatic reboot
#clear Unattended-Upgrade::Origins-Pattern;
Unattended-Upgrade::Origins-Pattern {
  "origin=Debian,codename=${distro_codename}-security,label=Debian-Security";
  "origin=Debian,codename=${distro_codename},label=Debian-Security";
};
Unattended-Upgrade::Automatic-Reboot "false";
Unattended-Upgrade::Remove-Unused-Dependencies "false";
APT
cat > /etc/apt/apt.conf.d/53birdsuite-periodic << 'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT
systemctl enable --now unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer 2> /dev/null
written_now+=(/etc/apt/apt.conf.d/52birdsuite-unattended /etc/apt/apt.conf.d/53birdsuite-periodic)
fi

if [ "$hardening" = 0 ]; then
	echo "hardening: no ssh drop-in (the owner's choice)"
else
# ssh: no root login (the first user and its sudo stay the way in); password login is left as the image set it.
# 10- sorts before the image's own drop-ins, and sshd keeps the first value it reads
printf '# BirdSuite (2026-10-23)\nPermitRootLogin no\n' > /etc/ssh/sshd_config.d/10-birdsuite.conf
chmod u=rw,go=r /etc/ssh/sshd_config.d/10-birdsuite.conf
if sshd -t; then
	systemctl reload ssh.service 2> /dev/null || systemctl reload sshd.service 2> /dev/null
else
	rm -f /etc/ssh/sshd_config.d/10-birdsuite.conf
	echo "hardening: sshd rejected the drop-in, left out" >&2
fi
written_now+=(/etc/ssh/sshd_config.d/10-birdsuite.conf)
fi
# what uninstall.sh removes again (BS_WRITTEN, 2026-12-11 run 23, #135)
written=${BS_WRITTEN:-/var/lib/birdsuite/installed-files}
mkdir -p "$(dirname "$written")"
for f in "${written_now[@]}"; do
	grep -qxF -- "$f" "$written" 2> /dev/null || printf '%s\n' "$f" >> "$written"
done
exit 0
