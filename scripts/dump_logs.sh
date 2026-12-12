#!/usr/bin/env bash
################################################################################
# scripts/dump_logs.sh - THE LOG DUMPER
#
# PURPOSE:
#   A comprehensive log dumper
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/install_services.sh
#
# USAGE:
#   bash scripts/dump_logs.sh
################################################################################

# set -x # Uncomment to debug
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
LOG_DIR="$BS_PROG/logs"
my_dir=$BS_SCRIPTS
# the station's units by their names of core.env (2026-11-14 review: the list was read from the text of
# install_services.sh, which has not named the station's units since they come from templates/units, so the archive
# held the logs of avahi and icecast only)
services=()
for k in ${!BS_SVC_@}; do [ "$k" = BS_SVC_HELPER ] || services+=("${!k}.service"); done

# Create logs directory
[ -d ${LOG_DIR} ] || mkdir ${LOG_DIR}

# Create services logs
for i in "${services[@]}";do
	if systemctl cat "${i}" > "${LOG_DIR}/${i}" 2> /dev/null;then
		journalctl -u "${i}" -n 100 --no-pager > "${LOG_DIR}/${i}.log"
	else
		rm -f "${LOG_DIR}/${i}"
	fi
done

# Create password-removed BirdSuite.conf
# (2026-11-14 review: also the keys, tokens and the BirdWeather id, which is that station's secret)
# (2026-11-16 review: the heartbeat address, a secret link, and the login inside an address, as in rtsp://user:password@camera)
sed -E -e '/^[A-Za-z_0-9]*(PWD|PASS|KEY|TOKEN|SECRET|BIRDWEATHER_ID|HEARTBEAT_URL)[A-Za-z_0-9]*=/d' \
	-e 's#://[^/[:space:],"]*@#://***@#g' "$BS_CONF" > ${LOG_DIR}/BirdSuite.conf

# Create password-removed Caddyfile
if [ -f /etc/caddy/Caddyfile ];then
	# every account line (a name and its bcrypt hash), however many accounts
	sed -e '/\$2[aby]\$/d' /etc/caddy/Caddyfile > ${LOG_DIR}/Caddyfile
fi

# Get sound card specs
SOUND_CARD="$(aplay -L \
	| awk -F, '/^hw:/ {print $1}' \
	| grep -ve 'vc4' -e 'Head' -e 'PCH' \
	| uniq)"
echo "SOUND_CARD=${SOUND_CARD}" > ${LOG_DIR}/soundcard
script -c "arecord -D ${SOUND_CARD} --dump-hw-params" -a ${LOG_DIR}/soundcard &> /dev/null

# Get system info
# each call a function (2026-11-14 review: the commands were strings run by word splitting, so a data folder with a
# space in its name was searched as two paths)
call_df() { df -h; }
call_free() { free -h; }
call_ifconfig() { ifconfig; }
call_find() { find "${RECS_DIR}"; }
CALLS=(call_df call_free call_ifconfig call_find)

for i in "${CALLS[@]}";do
	"${i}" >> ${LOG_DIR}/sysinfo
	echo "
===============================================================================
===============================================================================

" >> ${LOG_DIR}/sysinfo
done

# TAR the logs into a ball
tar --remove-files -cvpzf "$BS_PROG/logs.tar.gz" ${LOG_DIR} &> /dev/null
# Finished
echo "Your compressed logs are located at $BS_PROG/logs.tar.gz"
