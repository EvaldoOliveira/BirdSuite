#!/usr/bin/env bash
################################################################################
# scripts/update_birdnet.sh - UPDATE BIRDSUITE'S GIT REPO
#
# PURPOSE:
#   The BirdSuite update, all of it as the station user, without root (owner 2026-11-15: root works only at the
#   installation): the working copy is brought to the branch (fetch, switch, reset), then the new version's own
#   steps run (update_user_steps.sh: packages, settings, database, web server configuration, restart). What only root
#   can install (units, cron lines, the root helpers) is never touched here; when the new version changed it, the
#   update says so and names the command to run once with root (update_birdnet_snippets.sh).
#   One update at a time (2026-11-03): the automatic check of every 5 minutes steps aside, one by hand waits.
#
# DEPENDENCIES:
#   - scripts/paths.sh
#   - scripts/pre_update.sh
#   - scripts/update_user_steps.sh
#
# USAGE:
#   scripts/update_birdnet.sh [-r <remote name>] [-b <branch name>] [-a]   (-a: the automatic update of the cron line)
#   Referenced by scripts/status.php, homepage/views.php, templates/automatic_update.cron, scripts/lib/station.php
################################################################################

source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/paths.sh"
trap 'exit 1' SIGINT SIGHUP

usage() { echo "Usage: $0 [-r <remote name>] [-b <branch name>] [-a]" 1>&2; exit 1; }

if [ "$(id -u)" -eq 0 ]; then
	echo "The update runs as the station user, without root: $BS_SCRIPTS/update_birdnet.sh"
	exit 1
fi
USER=$(id -un)
HOME=$(getent passwd "$USER" | cut -d: -f6)
my_dir=$BS_SCRIPTS

# Defaults
remote="origin"
# the branch the updater follows: UPDATE_BRANCH in BirdSuite.conf (main); -b overrides it
branch="${UPDATE_BRANCH:-main}"
auto_update=""

while getopts ":r:b:a" o; do
	case "${o}" in
		r)
			remote=${OPTARG}
			git -C $BS_PROG remote show $remote > /dev/null 2>&1
			ret_val=$?

			if [ $ret_val -ne 0 ]; then
				echo "Error: remote '$remote' not found. Add the upstream remote to your repository and try again."
				exit 1
			fi
			;;
		b)
			branch=${OPTARG}
			;;
		a)
			auto_update=1
			;;
		*)
			usage
			;;
	esac
done
shift $((OPTIND-1))

# the station user itself runs every step (kept as a function: the trace of each git step)
sudo_with_user () {
	local ret_val
	set -x
	"$@"
	# keep the exit status of the command: a trailing "set +x" made this function always succeed,
	# so none of the "|| exit 1" guards below could ever fire
	{ ret_val=$?; set +x; } 2> /dev/null
	return $ret_val
}

# git over the network with time limits (2026-11-16 review 4: a stalled connection, WiFi roaming or a NAT that forgot it,
# held the fetch and update.lock for ever, and every later automatic update stepped aside without a word): https gives
# up below 1 kB/s for a minute, ssh after a minute without an answer (only when the station set no ssh command of its
# own), and the whole step after 15 minutes
git_net=(timeout 900 git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60)
if [ -z "${GIT_SSH_COMMAND:-}" ] && [ -z "$(git -C "$BS_PROG" config --get core.sshCommand 2> /dev/null)" ]; then
	git_net=(env GIT_SSH_COMMAND='ssh -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4' "${git_net[@]}")
fi

# the release channel (docs/RELEASING.md): a repository without a "stable" branch (the public one during the beta)
# serves its releases on main, so a station set to stable follows main there instead of failing every update
# (2026-12-11 run 23 NEW34-20); a network failure is not a missing branch (exit 2 = answered, no such branch)
if [ "$branch" = "stable" ]; then
	"${git_net[@]}" -C "$BS_PROG" ls-remote --exit-code --heads "$remote" stable > /dev/null 2>&1
	if [ $? -eq 2 ]; then
		echo "$remote has no stable branch: following main"
		branch=main
	fi
fi

# the automatic update (cron, -a) throws its output away: its outcome goes to syslog (tag birdsuite-update)
log_auto () {
	[ -n "${auto_update}" ] && logger -t birdsuite-update "$1"
	return 0
}

can_auto_update () {
	if [ -z ${AUTOMATIC_UPDATE} ] || [ "${AUTOMATIC_UPDATE}" == 0 ]; then
		echo "Auto update is not enabled"
		exit 0
	fi
	# the days and the time chosen in System › Status (owner 2026-10-25): cron calls this every 5 minutes, local time
	at=${AUTOMATIC_UPDATE_TIME:-03:00}
	# minutes after the chosen time, across midnight too (2026-11-19 sweep: a time of 23:56 to 23:59 never ran, its only
	# call falls on 00:00 of the next day); the day is the one the chosen time belongs to
	late=$(( (10#$(date +%H) * 60 + 10#$(date +%M) - 10#${at%%:*} * 60 - 10#${at##*:} + 1440) % 1440 ))
	[ "$late" -lt 5 ] || exit 0
	case ",${AUTOMATIC_UPDATE_DAYS:-0}," in *",$(date -d "$late minutes ago" +%w),"*) ;; *) exit 0 ;; esac
	sudo_with_user "${git_net[@]}" -C $BS_PROG fetch --tags --force $remote $branch || { log_auto "fetch of $remote $branch failed (offline?): not updated"; exit 1; }
	# compare with what was just fetched, not with the upstream of the checked-out branch: after a
	# change of UPDATE_BRANCH those differ and "No updates" would be reported forever
	behind_count=$(sudo_with_user git -C $BS_PROG rev-list --count HEAD..FETCH_HEAD)
	# the steps of the last update did not reach their end (power cut, killed; 2026-11-16 review: the code was already
	# the new one, so "No updates" was said for ever and the packages, database and restart steps never ran): again
	if [ "${behind_count}" -eq 0 ] && [ -e "$BS_STATE/update_steps_pending" ]; then
		log_auto "the steps of the last update did not finish: run again"
		return 0
	fi
	if [ "${behind_count}" -eq 0 ]; then
		echo "No updates"
		log_auto "no updates on $remote/$branch"
		exit 0
	fi
}

# one update at a time (2026-11-03: the automatic check of every 5 minutes ran into an update started by hand, and the
# pilot lost its microphone device): the automatic one steps aside, one by hand waits up to 30 minutes. The lock is
# kept by the steps that follow (update_user_steps.sh inherits it)
mkdir -p "$BS_STATE"
exec 9> "$BS_STATE/update.lock"
if [ -n "${auto_update}" ]; then
	flock -n 9 || exit 0
else
	flock -w 1800 9 || { echo "another update is still running"; exit 1; }
fi

[ -n "${auto_update}" ] && can_auto_update

# git's own locks left by an update stopped half way (a power cut during the switch): every later update failed on them
# for good (2026-11-16 review 3); only old ones, never the lock of a git command that runs now
find "$BS_PROG/.git" "$BS_PROG/.git/refs/heads" -maxdepth 1 -type f -name '*.lock' -mmin +10 -delete 2> /dev/null

# Get current HEAD hash
commit_hash=$(sudo_with_user git -C $BS_PROG rev-parse HEAD)

# Reset current HEAD to remove any local changes
sudo_with_user git -C $BS_PROG reset --hard

# Fetches latest changes
# a single-branch clone only follows its own branch: "switch --track" refuses any other one until the
# clone is told to follow it too (a tag or a commit is not a branch and is simply fetched by name)
if sudo_with_user "${git_net[@]}" -C $BS_PROG ls-remote --exit-code --heads $remote $branch > /dev/null 2>&1; then
	fetch_specs=$(git -C $BS_PROG config --get-all remote.$remote.fetch)
	if [[ "$fetch_specs" != *"refs/heads/*"* && "$fetch_specs" != *"refs/heads/$branch:"* ]]; then
		sudo_with_user git -C $BS_PROG remote set-branches --add $remote $branch || { echo "Error: could not follow '$remote/$branch'"; log_auto "could not follow $remote/$branch: update stopped"; exit 1; }
	fi
fi
sudo_with_user "${git_net[@]}" -C $BS_PROG fetch --tags --force $remote $branch || { echo "Error: fetch of '$remote $branch' failed"; log_auto "fetch of $remote $branch failed: update stopped"; exit 1; }

# marked until update_user_steps.sh reaches its end (it removes the mark); set before the code changes (2026-11-16 review 3:
# set after the switch, a stop between the two left the new code without its steps and without the mark)
: > "$BS_STATE/update_steps_pending"
# Switches git to specified branch (or checks out a tag/commit detached)
if sudo_with_user git -C $BS_PROG show-ref --verify --quiet refs/remotes/$remote/$branch; then
	sudo_with_user git -C $BS_PROG switch -C $branch --track $remote/$branch || { echo "Error: switch to '$remote/$branch' failed"; log_auto "switch to $remote/$branch failed: update stopped"; exit 1; }
else
	sudo_with_user git -C $BS_PROG -c advice.detachedHead=false checkout $branch || { echo "Error: checkout of '$branch' failed"; log_auto "checkout of $branch failed: update stopped"; exit 1; }
fi

# Prints out changes
sudo_with_user git --no-pager -C $BS_PROG diff --stat $commit_hash HEAD

$my_dir/pre_update.sh

log_auto "updated from ${commit_hash:0:8} to $(sudo_with_user git -C "$BS_PROG" rev-parse --short HEAD) ($remote/$branch)"
# the steps of the version just pulled, in a new shell (this file may have changed under the running one); the last
# line of this script on purpose
exec "$my_dir/update_user_steps.sh"
