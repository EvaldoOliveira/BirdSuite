#!/usr/bin/env bash
################################################################################
# scripts/install_zram_service.sh - THE ZRAM SERVICE
#
# PURPOSE:
#   Configures zram (compressed swap in RAM) and installs its service; a reboot makes it effective.
#
# DEPENDENCIES:
#   - (none beyond the system)
#
# USAGE:
#   bash scripts/install_zram_service.sh
################################################################################

echo "Configuring zram.service"
sudo touch /etc/modules-load.d/zram.conf
echo 'zram' | sudo tee /etc/modules-load.d/zram.conf
sudo touch /etc/modprobe.d/zram.conf
echo 'options zram num_devices=1' | sudo tee /etc/modprobe.d/zram.conf
sudo touch /etc/udev/rules.d/99-zram.rules
echo 'KERNEL=="zram0", ATTR{comp_algorithm}="zstd", ATTR{disksize}="500M", TAG+="systemd"' \
	| sudo tee /etc/udev/rules.d/99-zram.rules
sudo touch /etc/systemd/system/zram.service
echo "Installing zram.service"
cat << EOF | sudo tee /etc/systemd/system/zram.service
[Unit]
Description=Swap with zram
After=multi-user.target
[Service]
Type=oneshot 
RemainAfterExit=true
ExecStartPre=/sbin/mkswap /dev/zram0
ExecStart=/sbin/swapon -p 15 /dev/zram0
ExecStop=/sbin/swapoff /dev/zram0
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl enable zram
# what uninstall.sh removes again (2026-12-11 run 23, #135)
for f in /etc/modules-load.d/zram.conf /etc/modprobe.d/zram.conf /etc/udev/rules.d/99-zram.rules /etc/systemd/system/zram.service; do
	sudo grep -qxF -- "$f" /var/lib/birdsuite/installed-files 2> /dev/null \
		|| { sudo mkdir -p /var/lib/birdsuite && printf '%s\n' "$f" | sudo tee -a /var/lib/birdsuite/installed-files > /dev/null; }
done
echo "You'll need to reboot for this to take effect."
