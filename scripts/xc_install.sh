#!/usr/bin/env bash
################################################################################
# scripts/xc_install.sh - THE XENO-CANTO SONOGRAMS OF THE SPECIES, INTO THE STATION'S FOLDER
#
# PURPOSE:
#   Installs the sonograms the species page shows (owner 2026-12-17, US-29, Gitea #185): the best xeno-canto
#   recording of each species of the model as state/xc_set/<Genus_species>.webp, with index.json (XC number,
#   recordist, licence, country per species) and CREDIT.txt, from birdsuite-assets (xc/, built by
#   tools/xc_sonograms.py). With the folder the station never asks xeno-canto for a species it holds (its search page
#   is behind a visitor check, its API needs a key). The new folder is built beside the old one and swapped in; one
#   run at a time; the free space is checked first. Without the folder in birdsuite-assets nothing changes.
#
# DEPENDENCIES:
#   - scripts/paths.sh, scripts/fetch_asset.sh
#
# USAGE:
#   bash scripts/xc_install.sh
#   Referenced by scripts/install_birdnet.sh, scripts/update_user_steps.sh, README.md
################################################################################

set -e
# shellcheck source=scripts/paths.sh
source "$(dirname "$(readlink -f "$0")")/paths.sh"

new=$BS_STATE/xc_set.new
old=$BS_STATE/xc_set.old
fetch=$BS_STATE/xc_set.fetch
fail() { echo "$1" >&2; exit 1; }

{ exec 9> "$BS_STATE/xc_set.lock"; } 2> /dev/null || fail "Cannot open $BS_STATE/xc_set.lock (made by another user?): remove it and run again"
flock -n 9 || fail "Another sonogram install is running"
trap 'if [ ! -d "$BS_STATE/xc_set" ] && [ -d "$old" ]; then mv "$old" "$BS_STATE/xc_set"; fi; rm -rf "$new" "$fetch"' EXIT
rm -rf "$new" "$fetch"
if [ ! -d "$BS_STATE/xc_set" ] && [ -d "$old" ]; then mv "$old" "$BS_STATE/xc_set"; fi
rm -rf "$old" 2> /dev/null || fail "Cannot remove $old (made by another user?): remove it and run again"

# the fetch holds the set twice (git's pack and the files) beside the new folder
need_kb=$((1000 * 1024))
free_kb=$(df -Pk "$BS_STATE" | awk 'NR==2 {print $4}')
[ "$free_kb" -ge "$need_kb" ] || fail "Not enough free space: $((need_kb / 1024)) MB needed, $((free_kb / 1024)) MB free"

mkdir -p "$new" "$fetch"
echo "Fetching the xeno-canto sonograms from birdsuite-assets..."
# its temporary clone on the station's disk, not in /tmp (memory on a Pi)
TMPDIR=$fetch bash "$(dirname "$(readlink -f "$0")")/fetch_asset.sh" xc "$new"
rm -rf "$fetch"
[ -s "$new/index.json" ] || fail "The sonograms are not in birdsuite-assets yet (no xc/index.json)"
chmod -R u=rwX,g=rwX,o=rX "$new"

if [ -d "$BS_STATE/xc_set" ]; then mv "$BS_STATE/xc_set" "$old"; fi
mv "$new" "$BS_STATE/xc_set"
rm -rf "$old"
echo "Sonograms installed: $(find "$BS_STATE/xc_set" -maxdepth 1 -type f \( -name '*.webp' -o -name '*.png' \) | wc -l) species in $BS_STATE/xc_set"
