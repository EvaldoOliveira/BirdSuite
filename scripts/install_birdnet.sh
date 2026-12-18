#!/usr/bin/env bash
################################################################################
# scripts/install_birdnet.sh - THE INSTALLATION OF BIRDSUITE
#
# PURPOSE:
#   Installs BirdSuite on the station: the packages, the Python environment and the models, the settings
#   (install_config.sh), the services (install_services.sh), the hardening and the audio; run by
#   newinstaller.sh.
#
# DEPENDENCIES:
#   - scripts/install_helpers.sh
#   - scripts/core.sh
#   - scripts/install_config.sh
#   - scripts/install_services.sh
#   - scripts/paths.sh
#   - scripts/install_audio.sh
#   - scripts/install_language_label.sh
#   - scripts/update_species_info.sh
#
# USAGE:
#   bash scripts/install_birdnet.sh
#   Referenced by newinstaller.sh, scripts/install_audio.sh
################################################################################

set -x # Debugging
exec > >(tee -i installation-$(date +%F).txt) 2>&1 # Make log
set -e # exit installation if anything fails

# the folder layout (core.env): the program folder is the one this script is in
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/core.sh"
my_dir=$BS_PROG
export my_dir=$my_dir

cd $my_dir/scripts || exit 1
git log -n 1 --pretty=oneline --no-color --decorate

source install_helpers.sh

if [ "$(uname -m)" != "aarch64" ] && [ "$(uname -m)" != "x86_64" ];then
	echo "BirdSuite requires a 64-bit OS.
It looks like your operating system is using $(uname -m),
but would need to be aarch64."
	exit 1
fi

#Install/Configure $BS_CONF
./install_config.sh || exit 1
sudo -E HOME=$HOME USER=$USER ./install_services.sh || exit 1
{ set +x; } 2>/dev/null # not traced: BirdSuite.conf carries the passwords
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
set -x

install_birdnet() {
	TMP_SIZE=$(df --output=avail /tmp | tail -n 1)
	if [[ $TMP_SIZE -lt 300000 ]]; then
		mkdir -p $HOME/bird_tmp
		export TMPDIR=$HOME/bird_tmp
	fi
	cd "$BS_PROG" || exit 1
	echo "Establishing a python virtual environment"
	python3 -m venv "$BS_VENV"
	source "$BS_VENV/bin/activate"
	pip3 install wheel
	get_tf_whl
	LOOP_COUNT=2
	while ! pip3 install -U -r ./requirements_custom.txt
	do
		LOOP_COUNT=$(( LOOP_COUNT - 1 ))
		pip3 cache purge
		[ $LOOP_COUNT == 0 ] && exit 1
		sleep 5
	done
	rm -rf $HOME/bird_tmp
}

[ -d ${RECS_DIR} ] || mkdir -p ${RECS_DIR} &> /dev/null

install_birdnet

cd $my_dir/scripts || exit 1

# tzlocal.get_localzone() will fail if the Debian specific /etc/timezone is not in sync
CURRENT_TIMEZONE=$(timedatectl show --value --property=Timezone)
[ -f /etc/timezone ] && echo "$CURRENT_TIMEZONE" | sudo tee /etc/timezone > /dev/null

# USB microphone: shared ALSA device + REC_CARD, PulseAudio kept off the card (US-51b);
# without a USB microphone the PulseAudio default stays
./install_audio.sh || echo "Microphone setup failed - check Settings -> Audio (audio card)"

./install_language_label.sh || exit 1

# what each species is and where it lives: only the labels missing from model/species_info.csv (background, GBIF)
./update_species_info.sh || true

# the system packages this installation added (newinstaller.sh listed the ones before it): uninstall.sh offers to remove
# exactly these, never one the machine had or one installed later by hand
if [ -s /var/lib/birdsuite/packages-before ] && [ ! -s /var/lib/birdsuite/packages-added ]; then
	comm -13 /var/lib/birdsuite/packages-before <(dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' | awk '$1 ~ /^i/ {print $2}' | sort -u) \
		| sudo tee /var/lib/birdsuite/packages-added > /dev/null
fi

# the drawings of the species, the factory picture of the Now page (NOW_DRAWINGS=1, owner 2026-11-18): fetched with the
# program (about 670 MB from birdsuite-assets); the 2026-12-12 clean install showed the Wikipedia photos because only
# a hand run installed them. A failure (no internet, no room) leaves the photos and says how to try again
./drawings_install.sh || echo "The drawings could not be installed (above): the Now page shows the Wikipedia photos until 'bash ${BS_PROG}/scripts/drawings_install.sh' runs"

# the xeno-canto sonograms of the species page (US-29, Gitea #185): fetched with the program from birdsuite-assets; a
# failure (not published yet, no internet) leaves the page asking xeno-canto as before
./xc_install.sh || echo "The sonograms could not be installed (above): the species page asks xeno-canto until 'bash ${BS_PROG}/scripts/xc_install.sh' runs"

# the system hardening is optional and not part of the installation (owner 2026-12-13)
echo "The system is not hardened. For the station's firewall, the automatic security updates and the ssh hardening, run: bash ${BS_PROG}/scripts/harden.sh"

exit 0
