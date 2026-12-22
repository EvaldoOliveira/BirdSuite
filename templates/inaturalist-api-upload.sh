#!/usr/bin/env bash
################################################################################
# config/scripts/inaturalist-api-upload.sh - INATURALIST API UPLOAD (THE STATION OWNER'S UPLOAD JOB)
#
# PURPOSE:
#   The job the periodic export of Reports › Export runs after each export that wrote an iNaturalist file,
#   when "Run the upload job after each export" is on (EBIRD_EXPORT_UPLOAD=1; the box is offered only while
#   the iNaturalist file is ticked in "File formats to export"). It creates in YOUR iNaturalist account one
#   observation per line of the period's iNaturalist file and attaches the WAV sounds of that species and
#   day when "With sounds" is on.
#   It is your script: the station installs this template once (never over a file that exists) and the web
#   page never writes it. Edit it as you need.
#
#   What the station does:
#   - It calls: bash config/scripts/inaturalist-api-upload.sh <folder>, with the period's folder as $1 (and as
#     the current folder), as the station user, after every file of the period is written whole.
#   - It runs the job only when it is a regular file of the station user that nobody else can change
#     (chmod u=rwx,go=rx). Anything else is refused and the page says so.
#   - It stops the job after 1 hour.
#   - It keeps the exit status and the last line the job printed; Reports › Export shows them on the status
#     line ("upload job: exit 0: iNaturalist: 12 observation(s), 12 sound(s)").
#   - A period with nothing confirmed by ear writes no folder and runs no job.
#
#   What the job reads in the folder: <name>_iNaturalist_<...>.csv (the iNaturalist CSV import, ISO-8859-1:
#   Taxon name, Date observed, Description, Place name, Latitude, Longitude, Tags, Geoprivacy), or the zip of
#   the same name with that CSV and the sounds date_HHhMM_common_scientific_confidence.wav ("With sounds").
#
#   The other platforms have no upload API (checked 2026-11-10): eBird's API 2.0 only reads (checklists go
#   in with eBird › Submit › Import data, sounds with Add media); xeno-canto's API searches and downloads;
#   WikiAves has no public API; GBIF takes data from registered publishers. Observation.org has an API whose
#   endpoints were not verified here. Their files are uploaded by hand from the export folder.
#
#   Secrets never go in this file. They go in config/scripts/inaturalist-api-upload.env, a file of the
#   station user that only it can read (chmod u=rw,go=); the job refuses an .env others can read:
#     INAT_LIVE=0                                     # 0 = only say what would be sent (default); 1 = send
#     INAT_API_TOKEN="..."                            # a JWT from inaturalist.org/users/api_token (24 hours)
#     INAT_CLIENT_ID="..." INAT_CLIENT_SECRET="..."   # or an OAuth app of yours (inaturalist.org/oauth/apps)
#     INAT_USERNAME="..." INAT_PASSWORD="..."         #   with your login, so the job gets a new token itself
#   A token of 24 hours suits a test by hand; a periodic job needs the OAuth app.
#
#   Every observation is public in your account, with the geoprivacy of the file (obscured unless you chose
#   otherwise). A list of what was sent is kept in the folder (.inat_sent), so a second run never makes an
#   observation twice. One request a second, as iNaturalist asks of scripts.
#
# DEPENDENCIES:
#   - bash, python3 (standard library only)
#   - the iNaturalist API v1 (api.inaturalist.org/v1: taxa, observations, observation_sounds) and
#     www.inaturalist.org (oauth/token, users/api_token)
#   - scripts/ebird_report.py (export(), run_upload(): the caller)
#
# USAGE:
#   bash config/scripts/inaturalist-api-upload.sh <folder>
#   Run by scripts/ebird_report.py run_upload() after each periodic export; by hand to test it on a folder.
#   As shipped (no .env) it only counts what it would send and ends with exit 3 "not set up".
################################################################################

set -u
set -o pipefail

FOLDER="${1:-}"
HERE="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
ENV_FILE="$HERE/inaturalist-api-upload.env"

if [ -z "$FOLDER" ] || [ ! -d "$FOLDER" ]; then
	echo "no folder given"
	exit 2
fi

################################################################################
# The settings: inaturalist-api-upload.env, only when it is a file of the station user that only it can read
################################################################################
SET_UP=0
if [ -f "$ENV_FILE" ]; then
	if [ "$(stat -c %u "$ENV_FILE")" != "$(id -u)" ] || [ -n "$(find "$ENV_FILE" -perm /go=rwx)" ]; then
		echo "refused: inaturalist-api-upload.env must be a file of the station user only it can read (chmod u=rw,go=)"
		exit 4
	fi
	# shellcheck disable=SC1090
	source "$ENV_FILE"
	SET_UP=1
fi

################################################################################
# The upload (python3, standard library): the CSV of the folder (or the CSV in its zip), the taxon looked up by
# its scientific name, one observation per line, then the WAV sounds of that species and day attached
################################################################################
OUT=$(INAT_LIVE="${INAT_LIVE:-0}" INAT_API_TOKEN="${INAT_API_TOKEN:-}" INAT_CLIENT_ID="${INAT_CLIENT_ID:-}" \
	INAT_CLIENT_SECRET="${INAT_CLIENT_SECRET:-}" INAT_USERNAME="${INAT_USERNAME:-}" INAT_PASSWORD="${INAT_PASSWORD:-}" \
	python3 - "$FOLDER" << 'PY'
import csv, glob, io, json, os, sys, time, urllib.parse, urllib.request, uuid, zipfile

folder = sys.argv[1]
live = os.environ.get('INAT_LIVE') == '1'
API, WEB = 'https://api.inaturalist.org/v1', 'https://www.inaturalist.org'


def call(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=dict(headers or {}, **{'User-Agent': 'BirdSuite-export'}))
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode('utf-8') or '{}')


def token():
    """A JWT: the one given, else from your OAuth app and login (password grant, then users/api_token)."""
    if os.environ.get('INAT_API_TOKEN'):
        return os.environ['INAT_API_TOKEN']
    form = urllib.parse.urlencode({'client_id': os.environ.get('INAT_CLIENT_ID', ''), 'client_secret': os.environ.get('INAT_CLIENT_SECRET', ''),
                                   'grant_type': 'password', 'username': os.environ.get('INAT_USERNAME', ''),
                                   'password': os.environ.get('INAT_PASSWORD', '')}).encode()
    access = call(WEB + '/oauth/token', form)['access_token']
    return call(WEB + '/users/api_token', headers={'Authorization': 'Bearer ' + access})['api_token']


# the iNaturalist file of the folder and the sounds in its zip
rows, wavs = [], []
for path in sorted(glob.glob(os.path.join(folder, '*_iNaturalist_*'))):
    if path.endswith('.zip'):
        z = zipfile.ZipFile(path)
        for n in z.namelist():
            if n.endswith('.csv'):
                rows += list(csv.DictReader(io.StringIO(z.read(n).decode('latin-1'))))
            elif n.endswith('.wav'):
                wavs.append((z, n))
    elif path.endswith('.csv'):
        with open(path, encoding='latin-1') as f:
            rows += list(csv.DictReader(f))
if not rows:
    print('iNaturalist: no iNaturalist file in the folder')
    sys.exit(0)

done_file = os.path.join(folder, '.inat_sent')
done = set(open(done_file).read().split('\n')) if os.path.exists(done_file) else set()
auth = {'Authorization': token()} if live else {}
made = sounds = 0
for r in rows:
    sci, when = r['Taxon name'], r['Date observed']
    key = f'{sci}|{when}|{r["Place name"]}'
    if key in done:
        continue
    # the sounds of this species on this day: date_HHhMM_common_Genus_species_confidence.wav
    mine = [(z, n) for z, n in wavs if n.startswith(when[:10] + '_') and '_' + sci.replace(' ', '_') + '_' in n]
    if not live:
        made, sounds = made + 1, sounds + len(mine)
        continue
    taxa = call(f'{API}/taxa?' + urllib.parse.urlencode({'q': sci, 'is_active': 'true', 'per_page': 5}))['results']
    taxon = next((t['id'] for t in taxa if t['name'].lower() == sci.lower()), None)
    obs = {'species_guess': sci, 'observed_on_string': when, 'description': r['Description'], 'place_guess': r['Place name'],
           'latitude': float(r['Latitude']), 'longitude': float(r['Longitude']), 'tag_list': r['Tags'],
           'geoprivacy': r['Geoprivacy'] or 'open'}
    if taxon:
        obs['taxon_id'] = taxon
    res = call(API + '/observations', json.dumps({'observation': obs}).encode(), dict(auth, **{'Content-Type': 'application/json'}))
    oid = res.get('id') or (res.get('results') or [{}])[0].get('id')
    time.sleep(1)
    for z, n in mine:
        # multipart: observation_sound[observation_id] and the file
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="observation_sound[observation_id]"\r\n\r\n{oid}\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{n}"\r\nContent-Type: audio/wav\r\n\r\n').encode() \
            + z.read(n) + f'\r\n--{b}--\r\n'.encode()
        call(API + '/observation_sounds', body, dict(auth, **{'Content-Type': 'multipart/form-data; boundary=' + b}))
        sounds += 1
        time.sleep(1)
    with open(done_file, 'a') as f:
        f.write(key + '\n')
    made += 1
print(f'iNaturalist: {made} observation(s), {sounds} sound(s)' + ('' if live else ' would be sent (dry run: INAT_LIVE=1 in the .env to send)'))
PY
) || { echo "iNaturalist upload failed: ${OUT:-see the station log}"; exit 1; }

if [ "$SET_UP" != "1" ]; then
	echo "not set up: write config/scripts/inaturalist-api-upload.env (${OUT})"
	exit 3
fi
echo "$OUT"
exit 0
