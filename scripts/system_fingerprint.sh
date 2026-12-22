#!/usr/bin/env bash
################################################################################
# scripts/system_fingerprint.sh - FINGERPRINT OF WHAT THE SYSTEM STEPS INSTALL
#
# PURPOSE:
#   One line: a fingerprint of the files of this version that only root can put into the system (templates/: units,
#   cron, sudoers, udev, the firewall; the two root helpers and the clock keeper; the core definitions; the installer's
#   helpers and the system steps themselves). The system steps (update_birdnet_snippets.sh, root, at the installation or
#   by hand) keep it in BS_LIB/system_steps; an update, which runs without root (owner 2026-11-15), and System › Status
#   compare it with the working copy's: different = this version changed system files and the system steps must be run
#   once.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - git (the working copy's commit: tree and blob names, so only committed content counts)
#
# USAGE:
#   scripts/system_fingerprint.sh          prints the fingerprint ("none" when the program folder is no git clone)
#   scripts/system_fingerprint.sh -c       exit 0 when it equals BS_LIB/system_steps, 1 when the system steps are due
#   Run as the station user. Referenced by scripts/update_birdnet_snippets.sh, scripts/update_user_steps.sh,
#   scripts/status.php
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"

# one git call: the tree name of templates/ and the blob names of the files (a missing one leaves its line out, which
# is a different fingerprint as well)
# (clock_keep.sh: root's copy runs from root's clock units, owner 2026-11-17; harden_engine.sh and install_hardening.sh:
# root's copies run the optional hardening, owner 2026-12-13)
fp=$(git -C "$BS_PROG" rev-parse HEAD:templates HEAD:scripts/birdsuite-root HEAD:scripts/birdsuite-svc HEAD:scripts/core.env \
	HEAD:scripts/core.sh HEAD:scripts/paths.sh HEAD:scripts/install_helpers.sh HEAD:scripts/install_services.sh \
	HEAD:scripts/update_birdnet_snippets.sh HEAD:scripts/clock_keep.sh HEAD:scripts/harden_engine.sh \
	HEAD:scripts/install_hardening.sh 2> /dev/null | sha256sum | cut -c1-40)
git -C "$BS_PROG" rev-parse --verify --quiet HEAD > /dev/null 2>&1 || fp=none
if [ "${1:-}" = -c ]; then
	[ "$fp" != none ] && [ "$fp" = "$(cat "$BS_LIB/system_steps" 2> /dev/null)" ]
	exit $?
fi
echo "$fp"
