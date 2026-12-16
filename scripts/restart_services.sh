#!/usr/bin/env bash
################################################################################
# scripts/restart_services.sh - RESTART OF ALL SERVICES
#
# PURPOSE:
#   Restarts ALL services and removes ALL unprocessed audio
#
# DEPENDENCIES:
#   - scripts/paths.sh
#
# USAGE:
#   bash scripts/restart_services.sh
#   Referenced by homepage/views.php, scripts/backup_data.sh, scripts/clear_all_data.sh,
#   scripts/factory_settings.sh, scripts/microphone_page.php, scripts/model_page.php,
#   scripts/notifications_page.php …
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
set -x
my_dir=$BS_SCRIPTS


services=("$BS_SVC_SPECTROGRAM.service"
	"$BS_SVC_ICECAST.service"
	"$BS_SVC_RECORDING.service"
	"$BS_SVC_ANALYSIS.service"
	"$BS_SVC_LOG.service")

# What comes back: a unit that is enabled, or that was running when this started. A unit both switched off and
# stopped stays so: Stop recording on the pages disables its unit, and the recording stopped for the rain was started
# again by every update, restore and settings save (2026-11-19 sweep). A unit running although disabled (started by hand
# from System > Status) keeps running with the new settings; one stopped for an update or a restore is enabled, so it
# comes back as before.
declare -A back=()
# the units the update or the restore itself stopped a moment ago (their note, two hours old at most)
were=$BS_STATE/services_were_running
if [ -f "$were" ] && [ -n "$(find "$were" -mmin -120 2> /dev/null)" ]; then
	while IFS= read -r i; do [ -n "$i" ] && back[$i]=1; done < "$were"
fi
rm -f "$were"
for i in "${services[@]}"; do
	case "$(systemctl is-enabled "${i}" 2> /dev/null)" in
		disabled | masked | masked-runtime) systemctl is-active --quiet "${i}" && back[$i]=1 ;;
		*) back[$i]=1 ;;
	esac
done

[ -n "${back[$BS_SVC_RECORDING.service]:-}" ] && sudo -n "$BS_SVC_HELPER" stop "$BS_SVC_RECORDING.service"

for i in "${services[@]}"; do
	if [ -n "${back[$i]:-}" ]; then
		sudo -n "$BS_SVC_HELPER" restart "${i}"
	else
		echo "${i} is switched off: left as it is"
	fi
done

for i in {1..5}; do
	# (nothing to wait for when the analysis is switched off: every settings save waited 25 s)
	[ -n "${back[$BS_SVC_ANALYSIS.service]:-}" ] || break
	# We want to loop here (5*5seconds) until the analysis service is running
	systemctl is-active --quiet "$BS_SVC_ANALYSIS.service" \
		&& logger "[$0] $BS_SVC_ANALYSIS.service is running" \
		&& break

	sleep 5
done

# no USB microphone plugged in (owner 2026-12-16, bug #183): an update, a restore or a settings save started recording
# and the live stream again while the microphone was out for the rain, and arecord failed every 3 s. The hot-plug
# handler is the one place that knows what an absent microphone means (it leaves an RTSP or non-USB station alone):
# asked once now, in the background, it stops them again and lets the analysis empty its queue
if ! { ls /proc/asound/card*/usbid > /dev/null 2>&1 && grep -qs '^Capture:' /proc/asound/card*/stream*; }; then
	sudo -n "$BS_SVC_HELPER" restart "$BS_SVC_MIC_HOTPLUG.service" > /dev/null 2>&1 &
fi
