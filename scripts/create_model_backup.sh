#!/usr/bin/env bash
################################################################################
# scripts/create_model_backup.sh - CREATE MODEL: ITS DATA IN A BACKUP (US-165)
#
# PURPOSE:
#   What a station backup keeps of Create model (scripts/backup_data.sh): the Custom models (model/Custom_*, every
#   version), the names of their new species (model/l18n/custom_names_*.json) and the training sounds (the custom
#   root without its embeddings cache, made again from the sounds). The parameters are in config/ (custom_model.json),
#   which the backup keeps anyway. import puts them back; an archive is data, so links in it are dropped first.
#
# DEPENDENCIES:
#   - scripts/paths.sh (the station's layout)
#
# USAGE:
#   scripts/create_model_backup.sh export <folder> | import <folder>    (run by scripts/backup_data.sh)
################################################################################

set -u
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
# shellcheck source=/dev/null
source "$here/paths.sh"
dir=${2:?folder}

# the folder of the training sounds: the module's setting when it is a folder of its own inside the station user's home
# (not the home itself, not inside the program or the recordings), else ~/Custom; the setting may come from the
# archive being restored, so it is never trusted further
custom_root() {
	local r
	r=$(python3 -c 'import json,sys
try: print((json.load(open(sys.argv[1])).get("@settings") or {}).get("root") or "")
except Exception: print("")' "$BS_CONFIG/custom_model.json")
	r=$(realpath -m -- "${r:-$BS_HOME/Custom}" 2> /dev/null)
	case "$r" in
		"$BS_HOME"/?*) ;;
		*) r=$BS_HOME/Custom ;;
	esac
	case "$r/" in
		"$BS_PROG"/* | "$BS_RECS"/* | "$BS_HOME"/.*) r=$BS_HOME/Custom ;;
	esac
	echo "$r"
}

# a hard link where the folder is on the same disk, a copy otherwise
link_copy() { cp -al "$1" "$2" 2> /dev/null || cp -a "$1" "$2"; }

case "${1:-}" in
	export)
		mkdir -p "$dir/model/l18n" "$dir/root"
		for m in "$BS_MODEL"/Custom_*; do
			[[ "$(basename "$m")" =~ ^Custom_[A-Za-z0-9_-]+(\.[1-9]|_Labels\.txt)?$ ]] && link_copy "$m" "$dir/model/"
		done
		for m in "$BS_MODEL"/l18n/custom_names_*.json; do [ -f "$m" ] && link_copy "$m" "$dir/model/l18n/"; done
		croot=$(custom_root)
		if [ -d "$croot" ]; then
			for e in "$croot"/* "$croot"/.[!.]*; do
				[ -e "$e" ] && [ "$(basename "$e")" != ".embeddings" ] && link_copy "$e" "$dir/root/"
			done
		fi
		;;
	import)
		find "$dir" -type l -delete
		for m in "$dir"/model/Custom_*; do
			[ -e "$m" ] || continue
			[[ "$(basename "$m")" =~ ^Custom_[A-Za-z0-9_-]+(\.[1-9]|_Labels\.txt)?$ ]] || continue
			# a model comes back with its own versions (Custom_X.1..3): the station's older versions of it go first
			[[ "$(basename "$m")" =~ ^Custom_[A-Za-z0-9_-]+$ ]] && rm -rf "${BS_MODEL:?}/$(basename "$m")".[1-9]
			rm -rf "${BS_MODEL:?}/$(basename "$m")"
			cp -a "$m" "$BS_MODEL/"
		done
		for m in "$dir"/model/l18n/custom_names_*.json; do [ -f "$m" ] && cp -a "$m" "$BS_MODEL/l18n/"; done
		# only what the module keeps there: the class folders, the excluded list and the removed sounds (no dot files)
		if [ -d "$dir/root" ]; then
			croot=$(custom_root)
			mkdir -p "$croot"
			for e in BirdSongs Removed; do
				[ -d "$dir/root/$e" ] && mkdir -p "$croot/$e" && (cd "$dir/root/$e" && find . -mindepth 1 -name '.*' -prune -o -type f -print0 | cpio -0pdmu --quiet "$croot/$e")
			done
			[ -f "$dir/root/excluded.txt" ] && cp "$dir/root/excluded.txt" "$croot/excluded.txt"
		fi
		;;
	*) echo "usage: backup.sh export|import <folder>" >&2; exit 2 ;;
esac
exit 0
