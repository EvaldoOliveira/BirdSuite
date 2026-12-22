#!/usr/bin/env bash
################################################################################
# scripts/drawings_install.sh - THE DRAWINGS OF THE SPECIES, INTO THE STATION'S FOLDER
#
# PURPOSE:
#   Installs the drawings the Now page shows (owner 2026-11-18, US-22): the huashu-bird-sticker collection
#   (https://github.com/alchaincyf/huashu-bird-sticker, AI-illustrated stickers of 11,000+ bird species, CC BY 4.0)
#   as one flat folder the station looks up by the scientific name: state/drawings/<Genus_species>.webp, plus
#   aliases.json (a name the collection knew before, such as a species now filed as a subspecies, to its file) and
#   CREDIT.txt (the credit the licence asks for; the Now page shows its checkbox only when it is there).
#   Without an argument the folder comes ready from birdsuite-assets (drawings/, scripts/fetch_asset.sh, about
#   670 MB), with the full aliases.json made by tools/drawings_aliases.py (the names the station's models and lists
#   use for birds the collection files under another name). With the folder of the collection itself (its tree is stickers/<Order>/<Family>/) the drawings are
#   copied into the flat folder and only the collection's own former names become aliases (data/species.csv); of a
#   folder already flat (it has CREDIT.txt) the drawings, aliases.json, CREDIT.txt and the licence files are copied,
#   nothing else. The new folder is built beside the old one and swapped in, so the page never sees half a set; one
#   run at a time; the free space is checked first; what a run that was cut left behind is removed by the next.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/fetch_asset.sh (without a source folder), python3 (with the collection's own tree)
#
# USAGE:
#   bash scripts/drawings_install.sh [<folder of the collection, or a flat drawings folder>]
#   Referenced by README.md
################################################################################

set -e
# shellcheck source=scripts/paths.sh
source "$(dirname "$(readlink -f "$0")")/paths.sh"

# no argument = the fetch; an empty one (an unset variable of a caller) is a mistake, not a 670 MB download
[ $# -eq 0 ] || [ -n "$1" ] || { echo "Empty folder name" >&2; exit 1; }
# the folder itself, not a link to it: find and du do not follow a link given without a slash
src=${1:+$(readlink -f -- "$1" || true)}
[ $# -eq 0 ] || [ -n "$src" ] || src=$1
new=$BS_STATE/drawings.new
old=$BS_STATE/drawings.old
fetch=$BS_STATE/drawings.fetch
fail() { echo "$1" >&2; exit 1; }

# one run at a time: a second one deleted the first one's half-built folder
{ exec 9> "$BS_STATE/drawings.lock"; } 2> /dev/null || fail "Cannot open $BS_STATE/drawings.lock (made by another user?): remove it and run again"
flock -n 9 || fail "Another drawings install is running"
# on any exit the half-built folder goes; stopped between the two moves of the swap, the old set goes back first
trap 'if [ ! -d "$BS_STATE/drawings" ] && [ -d "$old" ]; then mv "$old" "$BS_STATE/drawings"; fi; rm -rf "$new" "$fetch"' EXIT
# what a run that was cut (power, kill) left behind. Cut between the two moves of the swap, only the old set is left:
# it goes back in place first, whatever this run was asked to do, it is the station's set
rm -rf "$new" "$fetch"
if [ ! -d "$BS_STATE/drawings" ] && [ -d "$old" ]; then mv "$old" "$BS_STATE/drawings"; fi

# what the argument is, before the free space: a mistyped path must say so, not "not enough free space"
kind=fetch
if [ -n "$src" ]; then
	if [ -f "$src/CREDIT.txt" ]; then kind=flat; elif [ -d "$src/stickers" ]; then kind=tree; else fail "Neither a flat drawings folder (CREDIT.txt) nor the collection (stickers/) in $src"; fi
fi
# an old set that cannot be removed (made by another user) stops here, before anything is downloaded
rm -rf "$old" 2> /dev/null || fail "Cannot remove $old (made by another user?): remove it and run again"

# free space first: the fetch holds the set twice (git's pack and the files) beside the new folder; a copy needs the
# size of its source. Without the check a nearly full station purged recordings or stopped its services (disk_check.sh)
# for space the install gives back minutes later
need_kb=$((2700 * 1024))
[ "$kind" != fetch ] && need_kb=$(($(du -sk "$src" | cut -f1) * 12 / 10))
free_kb=$(df -Pk "$BS_STATE" | awk 'NR==2 {print $4}')
[ "$free_kb" -ge "$need_kb" ] || fail "Not enough free space: $((need_kb / 1024)) MB needed, $((free_kb / 1024)) MB free"

mkdir -p "$new"
if [ "$kind" = fetch ]; then
	# the ready folder of birdsuite-assets, beside the program's own repository. Its temporary clone on the station's
	# disk, in a folder of a fixed name, not in /tmp: on a Pi /tmp is memory (tmpfs, half of the RAM), and the clone
	# holds the 670 MB twice, more than a 2 GB board has there (2026-11-18 deep test)
	echo "Fetching the drawings from birdsuite-assets (about 670 MB)..."
	mkdir -p "$fetch"
	TMPDIR=$fetch bash "$(dirname "$(readlink -f "$0")")/fetch_asset.sh" drawings "$new"
	rm -rf "$fetch"
elif [ "$kind" = flat ]; then
	# a folder already flat: its drawings and the four kinds of file that belong to a set, as regular files only (a
	# link named like a species would be served as its target)
	find "$src" -maxdepth 1 -type f \( -name '*.webp' -o -name 'aliases.json' -o -name 'CREDIT.txt' -o -name 'LICENSE*' \) -exec cp -t "$new" {} +
else
	# the collection's own tree: every drawing into the one folder; a name seen twice would be a fault of the
	# collection, the first one stays. The list first: a folder that cannot be read stops the install (a half set
	# went in with exit 0)
	list=$new/.list
	find "$src/stickers" -type f -name '*.webp' -print0 > "$list" || fail "Cannot read all of $src/stickers: nothing installed"
	while IFS= read -r -d '' f; do
		b=$(basename "$f")
		[ -e "$new/$b" ] || cp "$f" "$new/$b"
	done < "$list"
	rm -f "$list"
	# the names the collection knew before: a species now filed as a subspecies shows its own drawing
	# (<Genus_species>.<subspecies>.webp) when there is one, else the species it went into
	python3 - "$src/data/species.csv" "$new" << 'EOF'
import csv, json, os, re, sys
path, new = sys.argv[1], sys.argv[2]
files = {f[:-5] for f in os.listdir(new) if f.endswith('.webp')}
alias = {}
if os.path.isfile(path):
    with open(path, encoding='utf-8') as fh:
        for row in csv.DictReader(fh):
            for prev in re.split(r'[;|, ]+', row.get('previous_ioc_ids') or ''):
                if not prev or prev == row['id'] or prev in files or '_' not in prev:
                    continue
                epithet = prev.split('_', 1)[1]
                own = sorted(f for f in files if f.startswith(row['id'] + '.') and f.endswith('.' + epithet))
                target = own[0] if own else row['id']
                if target in files:
                    alias[prev.replace('_', ' ')] = target
with open(os.path.join(new, 'aliases.json'), 'w', encoding='utf-8') as fh:
    json.dump(alias, fh, ensure_ascii=False, indent=0, sort_keys=True)
print(f'{len(alias)} older names point to a drawing')
EOF
	if [ -f "$src/LICENSE.md" ]; then cp "$src/LICENSE.md" "$new/LICENSE-huashu-bird-sticker.md"; fi
fi
n=$(find "$new" -maxdepth 1 -type f -name '*.webp' | wc -l)
[ "$n" -ge 1000 ] || fail "Only $n drawings found: nothing installed"
[ -f "$new/aliases.json" ] || echo '{}' > "$new/aliases.json"

# the credit the licence asks for; a set that brings its own keeps it
if [ ! -s "$new/CREDIT.txt" ]; then
	cat > "$new/CREDIT.txt" << 'EOF'
Bird drawings: huashu-bird-sticker by Huashu (Bird Album, birdalbum.com), CC BY 4.0
https://github.com/alchaincyf/huashu-bird-sticker
https://creativecommons.org/licenses/by/4.0/
The files were renamed into one folder; the drawings themselves are unchanged.
EOF
fi
chmod -R a+rX "$new"

# swapped in: the old set leaves only when the new one is in place
if [ -d "$BS_STATE/drawings" ]; then mv "$BS_STATE/drawings" "$old"; fi
mv "$new" "$BS_STATE/drawings"
rm -rf "$old" || echo "The new set is in place; the old one could not be removed: $old" >&2
echo "$n drawings installed in $BS_STATE/drawings"
