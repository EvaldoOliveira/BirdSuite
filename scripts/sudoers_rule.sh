#!/usr/bin/env bash
################################################################################
# scripts/sudoers_rule.sh - THE STATION USER'S PASSWORDLESS SUDO LINE OFF / BACK ON
#
# PURPOSE:
#   At the end of the installation the station user keeps only the rule of the two BirdSuite helpers: every line of
#   /etc/sudoers.d that gives that user every command without the password (USER ALL=(ALL) NOPASSWD: ALL, whatever its
#   file is called; Raspberry Pi OS keeps the first user's in 010_pi-nopasswd) is switched off. Only that line, never
#   the file (owner 2026-12-12, run 23 #156: renaming the whole file also switched off the other rules in it): the line
#   gets the marker "#birdsuite-disabled# " in front. "on" takes the marker away again (uninstall); files renamed
#   *.birdsuite-disabled by older installers get their name back.
#   Every changed file is written to a copy first and checked with visudo -cf; a copy that fails is thrown away and the
#   file stays as it was, so a mistake here can never leave sudo unusable. The whole policy is checked at the end.
#
# DEPENDENCIES:
#   - root (sudo), visudo, awk
#
# USAGE:
#   sudo scripts/sudoers_rule.sh off|on <user>
#   (SUDOERS_DIR=<folder> runs it on a copy of the rules, for a test; default /etc/sudoers.d)
#   Referenced by newinstaller.sh (off, at the end) and scripts/uninstall.sh (on); scripts/birdsuite-root carries its
#   own copy of "on" for Go back to BirdNET-Pi (a root helper never runs a file the station user can write)
################################################################################
mode=${1:-}
user=${2:-}
marker='#birdsuite-disabled# '
if [ "$(id -u)" != 0 ] || [[ ! $mode =~ ^(on|off)$ ]] || [[ ! $user =~ ^[A-Za-z_][A-Za-z0-9_.-]*$ ]]; then
	echo "usage (as root): $0 off|on <user>" >&2
	exit 2
fi
# the user's every-command-without-password line, as sudoers writes it
export re="^[[:space:]]*${user//./\\.}[[:space:]]+ALL[[:space:]]*=[[:space:]]*(\\([^)]*\\))?[[:space:]]*NOPASSWD:[[:space:]]*ALL[[:space:]]*\$"
export marker
rc=0
dir=${SUDOERS_DIR:-/etc/sudoers.d}

#===============================================================================
# 1. EACH FILE: CHANGE A COPY, CHECK IT, THEN PUT IT IN PLACE
#===============================================================================
for f in "$dir"/*; do
	[ -f "$f" ] && [ ! -L "$f" ] || continue
	n=${f##*/}
	# older installers renamed the whole file: its name comes back
	if [[ $n == *.birdsuite-disabled ]]; then
		if [ "$mode" = on ] && [ ! -e "${f%.birdsuite-disabled}" ] && grep -Eq "^[[:space:]]*${user//./\\.}[[:space:]]" "$f"; then
			mv -- "$f" "${f%.birdsuite-disabled}"
		fi
		continue
	fi
	# sudo reads no file whose name holds a dot or ends in ~
	case $n in *.* | *~) continue ;; esac
	if [ "$mode" = off ]; then
		grep -Eq "$re" "$f" || continue
	else
		awk 'index($0, ENVIRON["marker"]) == 1 && substr($0, length(ENVIRON["marker"]) + 1) ~ ENVIRON["re"] { f = 1 } END { exit !f }' "$f" || continue
	fi
	tmp=$(mktemp "$dir/.birdsuite.XXXXXX") || { rc=1; continue; }
	cp -p -- "$f" "$tmp"
	if [ "$mode" = off ]; then
		awk '$0 ~ ENVIRON["re"] { print ENVIRON["marker"] $0; next } { print }' "$f" > "$tmp"
	else
		awk 'index($0, ENVIRON["marker"]) == 1 && substr($0, length(ENVIRON["marker"]) + 1) ~ ENVIRON["re"] { print substr($0, length(ENVIRON["marker"]) + 1); next } { print }' "$f" > "$tmp"
	fi
	chown root:root "$tmp"
	chmod u=r,g=r,o= "$tmp"
	if visudo -cqf "$tmp" > /dev/null 2>&1; then
		mv -f -- "$tmp" "$f"
		echo "sudo: ${user}'s passwordless line $([ "$mode" = off ] && echo 'switched off' || echo 'back') in $f"
	else
		rm -f -- "$tmp"
		echo "sudo: $f left unchanged (the changed copy did not pass visudo)" >&2
		rc=1
	fi
done

#===============================================================================
# 2. THE WHOLE POLICY STILL PARSES
#===============================================================================
if ! visudo -cq > /dev/null 2>&1; then
	echo "sudo: visudo -c reports a problem in the sudoers files: check them with 'sudo visudo -c'" >&2
	rc=1
fi
exit $rc
