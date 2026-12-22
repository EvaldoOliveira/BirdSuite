# BirdSuite user guide

A tour of every page, in menu order, with the details the README leaves out.
Pages marked 🔒 ask for the login when they open; every change on any page asks for it.

- [The interface](#the-interface)
- [Now](#now)
- [Latest](#latest)
- [Sonogram](#sonogram)
- [The review player](#the-review-player)
- [Sharing a detection](#sharing-a-detection)
- [Species](#species): [Review](#review), [Species](#species-1), [the species page](#the-species-page)
- [Reports](#reports): [By Hour](#by-hour), [By Week](#by-week), [Export](#export)
- [Station](#station)
- [Alerts](#alerts)
- [Species lists](#species-lists)
- [Field](#field)
- [Data](#data)
- [System](#system)
- [Locations and stations](#locations-and-stations)
- [One place, one station](#one-place-one-station)
- [The life cycle of the sounds](#the-life-cycle-of-the-sounds)
- [Where the station keeps its files](#where-the-station-keeps-its-files)

---

## The interface

**Menu.**
Now · **Watch** (Latest, Sonogram, Analysis log) · Review · **Species** (Species, Allowed species, Never accept, Always accept, Night-only species) · **Reports** (By Hour, By Week, Export) · **Alerts** (What and when, Telegram, E-mail) · **Station** (Locations, Microphone, Model, Create model, Model comparison, Network, Sharing, Themes, Access) · **Field** (Raw Recording) · **Data** (Disk Space, Backup/Import, Data, Database) · **System** (Status, Stations, Kiosk, Terminal, Hardening, All settings).
Installed [modules](../scripts/modules/README.md) add their own pages to the menu, after the page they name.

- **Level** under the menu: **Essential**, **Birder** or **Expert**, the pages the menu shows on this station (a change asks for the login); **Show all pages** shows every page in this browser.
- Under it, who is using the station, with **Log in**, **Switch user** and **Log out**.
- The **language flags** under it switch the whole interface.
- **«** collapses the menu to a narrow column; on a phone the **☰** button opens it.
- Every page has its own address, `/?view=<English menu name>` (e.g. `/?view=Species`; the old names still open their pages), so pages can be bookmarked and opened in new tabs.

**Header.**
The station logo and name, the BirdSuite wordmark and the **Live** button (▶ / ■ with a volume slider): listen to the microphone on any page while it keeps working.
With several stations the station name opens the [station list](#locations-and-stations); with several locations the location name beside it opens the location list.

**One standard on every page.**
The same sortable tables (numbers and dates largest first, text A to Z, accents ignored), the same pager ("Last 10 / 25 / 50 / 100", Newer, Older), the same period control (◀ picklist ▶), and the **Filter** and **Sort** icons always at the right edge of their line.

- **The Filter icon rule**: folding the filter line switches its filters and search off, so the list shows everything; unfolding brings back exactly the same filters. The icon is filled while the line is open.
- **Species names**: every species table has one species column whose header is a picklist, **Common**, **Scientific** or **English (Model)** (the model's own English name, BirdNET+ V3); the Common name follows *Station › Model › Common name Language*.
- **Counts**: every detection counts, the ones answered Ignore included; the reports, the species page, the Species list and the Kiosk show how many were ignored beside the total.
- **Set as default** (a pill with a dashed border) appears only while the controls beside it differ from the station default, and saves them.
- A **yellow field** differs from its factory value.
- Every question is the app's own dialog; for anything destructive **No** is the default.
- Pictures are always whole, never cropped (the Now wallpaper is the one exception).
- Everything is reachable with the keyboard (WCAG 2.2 AA).

---

## Now

The start page: the **picture of every bird singing now**, one card per species, the latest singer top left.
A species that sings again moves to the front with a short glow and starts its period over; the page updates by itself.

- **Period** (last 1, 5, 15 minutes, 1, 4, 8 or 12 hours) and **Minimum confidence** (10 to 90 %).
- **Pictures only** (the default) or each card with its name, time and confidence; a **Size** slider (120 to 520 px).
  These four choices are kept in each browser.
- A click on a picture opens the [review player](#the-review-player) on that species' newest detection; closing it returns to Now as it was.
- Detections answered No / Ignore or Review later never show.
- Each card's colour follows the confidence of its last detection: dark blue 80-100 %, light blue 60-80, yellow 40-60, orange 20-40, red 20 or less; with **Pictures only** it is a thin frame around the picture. A legend of the five colours sits at the foot of the page.
- **Drawings** (installed with the station, about 670 MB; again by hand with `bash scripts/drawings_install.sh`): each bird shows as a drawing from the huashu-bird-sticker collection (Huashu, CC BY 4.0), its Wikipedia photo only when it has no drawing. The drawing is the factory choice; untick **Drawings** for the photos (kept per browser). The species page, Today's Detections and the notifications follow the same pick; the credit shows at the foot.
- A species without a picture shows the BirdSuite logo; "Recording stopped." shows while the recording is off.
- **Wallpaper**: the background icon sets a picture of your garden behind the bird pictures, **one per location** (upload, reuse any saved picture, clear, and a **Prominence** slider). With the location picker on *All*, the change goes to every location except Test / Playback.

---

## Latest

The latest detections, the state of the analysis and its settings at hand.

- **Analysis line**, refreshed every 5 s: "hh:mm:ss, Waiting: N, Delay: Ns" (the recording being analysed, recordings waiting, how far behind real time); it turns to the warning colour when the analysis is stopped or falls behind.
- **Views**: **Simple** (time, species, confidence, probability), **Full** (adds the settings in force when each detection was made) and **Sonogram** (cards with each clip's sonogram, and **Now Recording**, the picture of the recording being analysed).
- **Filters** (combinable): **Uncommon** (heard at most N times since yesterday), **Rare** (not heard in the N days before today), **Uncertain**, **Unlikely here**; **Sound type** (any type or one, shown when the station's detections have types); period Today / 7 days / All; a search box (common, scientific or folder name, accent-insensitive; `NOT text` leaves matches out).
- **Param.**: Min. Conf., Min. Prob., Sensitivity, Recording length and Overlap, one click away, applied from the next recording.
- **Set as default** saves the view, count, period and filter values for the station.
- A click on a species name or a row opens the [review player](#the-review-player); the card icon opens the species page. The list has no Review buttons: the player knows the earlier answers of every detection.
- When the clock is not confirmed (no internet since the boot), a warning offers **Use this device's time**.

---

## Sonogram

A live waterfall of the microphone, scrolling right to left, with the **name of each new detection written at the moment of its sound**.

- **Palette** (Turbo by default, Inferno, Roseus, SoX heat, Classic, Viridis, Ocean, Grayscale), **Contrast**, **Floor** and **Range**, tuned while it runs; **All settings** puts them back.
  These colours drive **every sonogram picture** of the station: clips, the review player, shares.
- **Height** (% of the page), an **RTSP stream** picker (when the station records streams), **Silent**, **Compression** and **Freq shift** (pitch-shifts the live audio for listeners who do not hear high calls).
- Where the browser cannot draw the stream (iPhone), the picture of the recording being analysed shows instead.

---
- **🦻 (the ear beside Live Audio, at the top of every page)**: for hearing loss, the frequency lowering a hearing aid or a SongFinder does, switched for this device only. On, what goes to its speaker is lowered: the live sound (in the browser) and every clip played (Now, Latest, Review). The recordings and the analysis never change. While it is on, the gear at its left opens two scales: **Real**, with the band of the songs you care about (its bottom cuts wind and traffic below it), and **You hear**, the same band lowered; drag it down and it shrinks with it. Saved when you let go (the band is the station's). The Sonogram and the review player then show the real frequency on the left and **You hear** on the right.

## The review player

One player everywhere: every species name of every list (and the Review buttons of the species page lists), the Now pictures, Review and the species pages open it.

- The clip's sonogram with its play bar, looping; **Loop 3 s** repeats only the detected seconds; speeds 0.5× to 2×.
- Tools: **File** (the clip's folder in your own file manager over SFTP), **Palette**, **Audio**, **Share**, delete to the Removed folder, protect from purge.
- Answers: **Yes, this bird**, **Change species** (the station's model proposes the species it hears in the clip, or search any species), **Review later**, **Clear the review** and **No / Ignore**.
  No / Ignore can be applied to the other unreviewed detections of the same species in that hour.
- Keys: **Y** yes, **N** change species, **R** review later, **X** no / ignore, **C** clear, **Z** undo, **← →** previous / next, **Space** play / pause, **L** loop. On a phone: swipe right = Yes, left = Change species.
- **Undo** for 5 s after every answer; **Skip reviewed** jumps over answered detections; progress marks show where you are.
- On a desktop, Conf. and the Species card sit on top and the side panel holds the common name, the scientific name and the model's English name (BirdNET+ V3), then the detection's date and time above **Skip reviewed**.
- Nothing leaves the database in a review: every answer is kept with its detection, and the Review buttons where a list has them name it (✓ Yes / Changed, ✗ No / Ignore, ? Review later).

---

## Sharing a detection

The **Share** icon of the review player sends the song, its sonogram and a short text (name, date and time, location, confidence, station) through the phone's share sheet: WhatsApp, Telegram, e-mail.

- Where the phone can, the song goes as a **short video** (the sonogram over the audio) with the text as its caption.
- Otherwise the audio, the picture, a WhatsApp text and downloads are offered.
- Firefox on Android shares only text: **Open in Chrome** opens the same window there.
- On an http station the share switches https on for a few minutes in a small window (the browser warns once about the station's own certificate).

---

## Species

### Review

How far the review has gone, species by species, and the way through what is left.

- **Period**: Last 24 h / 7 days (default) / 30 days / Date range / All.
- **Sound type** and **Type conf.** (its minimum score), when the detections have types: the counts and the review of a species follow them.
- **Cards**: reviewed detections, species confirmed and validated, Yes, Changed, Review later, Ignored.
- **Table**: per species the detections, highest confidence, manual confidence, the location model's probability this week, Confirmed / Whitelist / Excluded, the **Notification** tier, and the review progress.
- **Seven colour-coded groups**, in order: *Unlikely here*, *Not reviewed*, *Yes*, *Changed*, *Review later*, *Others* (excluded species), *Ignored*. Chips hide or show each.
- The species name opens its review; the card icon its species page.
- **Start review** walks through every unanswered detection of the period, species by species; the first Yes confirms an unconfirmed species.
- **Last reviews** lists your latest answers, each with **Undo**.
- **Calibrate thresholds** suggests a manual confidence for every species whose reviews are enough, at a precision target of 80, 90 or 95 %; tick, adjust and **Apply** them in one go.
- **Delete** moves every detection of a species to the Removed folder (restorable in *Data › Data*).

### Species

Every species detected (or **All** the station can detect), with count (and an **Ignored** column beside it), days, clips on disk, confidences, **Manual Conf.**, the probability of occurrence, the **Notification** tier (Normal, Muted, Rare) and Confirmed / Whitelist / Excluded, each editable in place.
Sorted by count, **taxonomy** (field-guide order) or A to Z.

### The species page

Everything about one species in one place:

- its **picture**: the drawing when drawings are picked on Now and the species has one (with the collection's credit), else its photo from Wikipedia, whole, with its author and licence (kept on the station and refreshed every few weeks), and the sonogram of its **best recording on xeno-canto** (installed with the station, so it shows without asking xeno-canto);
- links to **WikiAves** (with Brazilian names), **Wikipedia**, **eBird**, **Birds of the World** and **xeno-canto** (recordings of the location's country, best first);
- cards: what the location model **expects here by week**, the **last 12 months** as a calendar, the weeks of all years and the **time of day**;
- **Species Settings**: Manual Conf., Min. Prob., **Files to keep**, notification tier, Confirmed / Whitelist / Excluded, and restore or purge of deleted detections;
- the **Reviews** card, the **best detections** and the **latest detections**;
- **Sound types** (when the detections have types, from a model made in *Create model*): per type the detections, first and last day, mean type score, and its best clip in the review player;
- **Precision**: from which confidence, and which probability of occurrence, the detections are real.
  Right (Yes) against False (the causes and changed species) at every threshold, weighted by how many detections each confidence band really has (a stratified estimate), with a guaranteed value (95 % lower bound) and the real detections each threshold would lose.
  The suggestion is the lowest threshold that reaches the target with at least 20 reviews and 80 % of the detections covered, shown beside the logistic threshold of Wood & Kahl (2024, *Journal of Ornithology*); **Apply** sets it.
  *Where to review* lists the confidence bands still waiting, the most uncertain one starred.

---

## Reports

### By Hour

Every species by **half hour of the day**, as a heat table, over Today / Last 7 days (default) / Last 30 days / a date range / All.

- Four cards: **Detections** (with the change against the previous period and a sparkline; every detection counts, "N ignored" under it), **Confirmed species**, **Validated species**, **New species**.
- An **Ignored** column beside Count, in the table and in the CSV.
- A click on a row shows only that species (a chip returns to all); sorted by count, taxonomy or A to Z; **CSV** download.
- Under the table, **Occurrences by calendar week** over every date recorded.

### By Week

Every species by **ISO calendar week** of the year, over This year / Last 2 years / a year range / All years (default): residents, migrants, arrivals and departures at a glance.

- The same four cards and controls as By Hour.
- A cell opens By Hour for that species and that week; weeks without any recording are light grey.

### Export

Turn detections into eBird checklists, iNaturalist observations and files for other biodiversity platforms.

- The species of a **day, week or month**, filtered by **All**, **Confirmed** (by ear in the review player) or a **Minimum confidence**, one column per day.
- **Review** and **Confirmed sounds** columns: the button is green (✓ Yes) when the species has a sound confirmed by ear in the period. Click a name or its button to review that species, most confident sound first; after the first Yes the review opens the next species not confirmed yet.
- **Only confirmed species are sent**: the filter changes what the table shows, but every file, sound pack and e-mail carries only the species with a sound confirmed by ear in the period. The others have their box locked.
- Under the table, **To be downloaded (only Confirmed)** counts the species and the sounds confirmed in the period: All and Minimum confidence are only for reference.
- **Download file:** the eBird, iNaturalist, Darwin Core, Observation.org, xeno-canto and WikiAves files, in one row. The notes of every file are folded under *About these files*.
- **With sounds** (one box above the row, kept per browser): each file comes in a zip with the sounds confirmed by ear in the format best for its platform: WAV for eBird (the Macaulay Library), iNaturalist, Darwin Core and Observation.org; the button asks how many of each species (5 proposed for eBird, 1 for the others). Off, only the data of the species. xeno-canto and WikiAves always carry their MP3 sounds.
- **eBird file**: the eBird Record Format for *eBird › Submit › Import data*, one Stationary checklist per day and location, birds only, with the weather per species from Open-Meteo.
- **iNaturalist file**: a CSV for *inaturalist.org/observations/import* (tab "Import from CSV"), one observation per species, day and location, any period in one file. The button asks how iNaturalist shows the place: **Obscured** (proposed), **Open** or **Private**. Every line becomes an observation in your account, so import a file only once.
- **Other platforms** (on the same Download file row). The station sends nothing to these sites: you download the file and send it with your own account.
  - **Darwin Core file**: the occurrence table of GBIF and the national biodiversity portals (SiBBr in Brazil), one machine observation per species, day and location, saying whether it was confirmed by ear.
  - **Observation.org file**: a plain table (date, time, species, number, place, coordinates, remark) to match to the import form of Observation.org or one of its national sites.
  - **xeno-canto (zip)** and **WikiAves (zip)**: the sounds confirmed by ear as MP3 (1 of each species proposed, up to 20), a data sheet and a README with the steps and the site's rules. WikiAves takes only sounds of your own station and no human voices or machine noise: listen to each clip first.
  - The Darwin Core, Observation.org and xeno-canto downloads ask how exact the place is: **Rounded** to about 10 km (proposed) or **Exact**. The WikiAves sheet has no coordinates.
- A **periodic e-mail** (daily or weekly, at a chosen time, named by a template): the table in the body and, attached, the files ticked in **File formats (e-mail and export)** (with **With sounds** each in its zip), up to about 15 MB; a file past that is named in the e-mail and left out.
- **Periodic export**: on the same schedule, the files you tick (eBird, iNaturalist, Darwin Core, Observation.org, xeno-canto, WikiAves) are written into a folder of the station (**Choose** opens the folder tree; default `~/BirdSuite-Export`), one subfolder per period. **With sounds** there too: each data file in a zip with its WAV sounds. A period with nothing confirmed writes nothing.
  - **Upload the iNaturalist file through its API** (offered only while the iNaturalist file is ticked): after each export that wrote it the station runs `config/scripts/inaturalist-api-upload.sh` with the period's folder. The update installs it once from a template; from then on it is yours (the page never writes it). It creates one observation per line in your iNaturalist account and attaches the WAV sounds when With sounds is on. Put your token (or an OAuth app and your login) in `config/scripts/inaturalist-api-upload.env`, readable only by the station user, and `INAT_LIVE=1` to send: until then it only counts what it would send. eBird, xeno-canto and WikiAves have no upload API: their files are sent by hand from the export folder.

---

## Station

- **Themes**: six themes (**Ocean**, Dark, Forest, Blossom, White & Grey, Red) and any number of your own, six colours each with a live preview; apply to the current location or as the system default.
- **Locations** 🔒: the places of the station, with a map, radius, time zone, species list and theme each; **Make current**, order, remove; the boot check of [Did the station move?](#locations-and-stations).
  With one station its **name** is set here too.
- **Model** 🔒: the **Official** and **Shadow** models with their confidence, sensitivity, minimum probability and overlap; **Swap Models**; the **defaults table** (BirdSuite, Cornell, BirdNET-Pi values for each model) with **Use**; **Avoid duplicity**; the **Privacy Threshold**; the Species List Tester (V2.4); the species-name language and the species information site.
  Each section's **Apply** writes and restarts only what changed, and says *Nothing to save* otherwise.
- **Create model** 🔒: train your own classes on top of BirdNET+ V3.0 on the station (a species V3 does not know, the sound types of a species, noises) from your confirmed clips and your own folders, with a triage that groups a species' clips by sound; the result, **BirdNET+ V3 + Custom_<name>**, is chosen in *Model* and can run first as the shadow model.
- **Model comparison**: the official and shadow models side by side, per species (found by both, only one) and record by record, a click to listen.
- **Microphone** 🔒: the microphones with their USB ports, the one in use, the live sonogram and the gain; the audio source (sound card, channels, **RTSP streams**); the audio loss (the last 24 hours, discarding detections that lost audio, the link to check them). The recording length is in *Model*, the clips' length and format in *Data*.
- **Network**: known WiFi networks, the **station WiFi** (in the field without internet) with its *WiFi in the field* mode (always, cycle, off), the **phone hotspot** (in the field with internet), **Bluetooth (phone companion)**, the printable **QR label**, the **answer file** for new stations (`birdsuite-setup.conf`), the **Clock** (*Use this device's time*), *Identify (blink LED)*.
  **Bluetooth (phone companion)**: how the companion finds the station: **always** (the factory default), only the **first N minutes** after it is switched on, or **off** (a paired speaker still plays); the way to the companion (*Field › Phone companion*, which switches https on for a few minutes; `http://<this address>/companion` leads there too; Chrome on Android with Location on, or Bluefy on iPhone); its commands need a password of the station's own, without one it only shows the state.
- **Sharing** 🔒: [BirdWeather](https://app.birdweather.com) (one token, or one per location) and the **BirdSuiteNest** contribution (off by default): the rclone remote and path (`birdsuitenest:...`, checked as typed) and how often the clips are uploaded.
- **Access** 🔒: the web user name and password (Show, change, remove) and an optional custom URL.
  **Web login: On / Off** (Off = an open station: no password and no login dialog anywhere), **On your network** (every page asks, or only my household: viewing, reviews and lists without the login) and **How will you recover it?** (a reset link by e-mail or Telegram, or the SD card file `reset-web-password`).

---

## Alerts

- **E-mail** and **Telegram**: guided step by step (a Gmail or a new Gmail for the station; a Telegram bot from zero, your own bot, groups found as soon as the bot joins them).
  A channel sends only after you confirm its test arrived, and has an on / off switch.
- **What and when** 🔒: when a Normal species notifies (each detection with a **repetition limit**, the first of the day, infrequent species; one message with every reason), the default tier, and the texts of the **Normal** and **Rare** messages with their variables (`$common_name`, `$conf_pct`, `$station`, `$location`, …) and their **quiet hours**.
- **Tiers**: each species is **Normal**, **Muted** or **Rare**. Rare species notify every detection to the Rare channel (a second Telegram group, or e-mail); **region-rare alerts** send species the location model does not expect here ("vagrant here", "out of season here") to Rare with the reason.
- Messages carry the **clip** and the species picture. Made offline, they wait and go out with their original time.
- The station also tells you when its **address changes**, when it **moved**, when the **microphone** is removed or reconnected and when the recording watchdog restarted the recording.
- **Test / Playback** never notifies.

---

## Species lists

In the **Species** group. **Allowed species**, **Never accept**, **Always accept** and **Night-only species** share one layout: the species still available beside the list, filtered by group (birds, mammals, amphibians, insects, domestic) and by continent, from [GBIF](https://www.gbif.org).

- **Allowed species**: the include list of the current location: none, one of your saved lists, or a **Brazilian state** built from its WikiAves records with CBRO names.
- **Never accept**: never detected. **Always accept**: detected even when the location model does not expect them.
- **Night-only species**: species that only sing at night are dropped by day, from N minutes after sunrise to N minutes before sunset at the location (30 / 30 by default, today's times shown).
- Every list can be saved under a name and loaded again.

---

## Field

- **Field page**: the station's state for a phone, in large text: recording, the last detection, the disk, the power, the clock and how the phone is connected, with **Start / Stop recording**, **Raw Recording**, **Shut down safely** and **Phone companion** (opens the Bluetooth companion over https, for where there is no network); it works over the station WiFi without internet and refreshes every 30 seconds.
- Without internet every page says so under its title: maps, species pictures, alerts and updates wait, and the alerts go out later with their original time.
- **Raw Recording**: long unprocessed WAV recordings of the **dawn chorus** on chosen days, once or recurrent, with start, end and segment length, made **while the analysis keeps running**; **Record now**, **Stop recording**, and the 30 newest sessions. Raw files are never deleted automatically.
- The group shows at the **Expert** level, and at every level on a station that runs outdoors (First Run: *Where will it run?*).

---

## Data

- **Disk Space**: what fills the card over the last 90 days and the next 10 projected, a **capacity forecast**, the **disk size needed in the long term** with two columns to simulate other values and the **smallest disk that fits**, and the **logs** (sizes, how long the journal is kept, **Export logs**, **Clean now**).
- **Backup/Import**: each section keeps **a folder of its own** (by default `~/BirdSuite-Backup/BirdSongs` for Backup Detections and Import, `~/BirdSuite-Backup/config` for Backup Settings); type or paste the path (a Windows network path `\\server\share\...` is understood, a missing folder is made), **Choose** opens the folder tree, **Default** puts it back.
  in this order: **Backup Detections** of one location or all, full or **incremental**, as **one compressed file** (`.tar.zst`), plus **Export to BirdNET-Pi**;
  **Import** lists the backups of its folder, newest first (BirdSuite archives, folders of earlier versions, BirdNET-Pi folders);
  **Backup Settings** at the foot, in two parts, each with what it does: **Backup** (*Back up now* writes a `.tar.xz` of the current settings into the folder, *Download to this computer* saves the same backup on this computer) and **Restore** (a backup of the folder with *Restore* or *Download*, or *Restore from a file…* of this computer).
  Jobs run in the background with **Pause**, **Continue** and **Cancel** (Cancel undoes them); the job box shows at once after Start, a Start refused because another job runs shows that job, and the page refreshes when a job ends.
- **External files** (linked from Backup/Import): analyse the recordings of a folder (portable recorder, AudioMoth, phone) with the station's model **as recorded at** a location of the station or a new one; the results are saved **in that folder** (`birdsuite-external.json`, `birdsuite-external-detections.csv`, `birdsuite-external-species.csv`; results of older versions named `birdnet-external*` are read and renamed at the next use); listen to the top 50 of each species; **Import** files them at that location if you want.
- **Data**: a table per location (**Detections**, **Confirmed**, **To review**, **Ignored**, **In the trash**) and four guided flows under it, each choosing the locations and showing a preview before it acts:
  **Move** (to another location: everything, the confirmed ones or those to review; or to another station) - the detections take the place of the destination (GPS, biome, land cover, setting, time zone);
  **Delete** (to the trash, restorable: every detection, the ignored records, or a period and / or one species);
  **Restore** (from the trash, back where they were);
  **Empty the trash** (erased for good).
  Then the **life cycle of the sounds** with its settings, and the Danger zone (**Factory settings**, **Clear ALL data**, which offers a backup first).
- **Database**: each database with its size and row counts; **Check**, **Optimise**, **Download** (a consistent copy while the station runs) and the **Advanced editor** for SQL.

---

## System

- **Status**: the version with **Reboot**, **Update**, **Shutdown**, **Automatic update** and **What's new** (the update runs as the station user; when a version changes system files, the page shows the one command to run with sudo, `sudo ~/BirdSuite/scripts/update_birdnet_snippets.sh`); the **Services** table (Stop / Restart / Disable / Enable, the experimental RAM drive, Restart Core Services); the **Checks** (microphone, recording, analysis backlog, recording watchdog, privacy filter, detections, disk, model, notifications, web password, file permissions, last backup, clock, power, temperature), each with a one-click fix where possible and also as JSON for monitoring; the **Migration** section after a same-card migration.
- **Stations** 🔒 (with several stations): see [Locations and stations](#locations-and-stations).
- **First Run** (the button **Start the First Run** of *All settings*; a new station opens on it by itself): six steps, one save: your language, where is the station, how you will use BirdSuite (and where it runs), a microphone test on the live sonogram, the alerts, and how the station is protected. A choice writes only settings still at their factory value.
- **Kiosk** (when activated with `ACTIVATE_KIOSK` in *System › All settings › Other*): today's detections for a wall screen in its own tab: six indicator cards, the latest 40 with their pictures and a plain player, **Load 40 More**, no menu, nothing that changes data, no login.
- **Terminal**: a terminal in the page, with a system user's login.
- **Hardening** 🔒: the optional hardening, explained part by part (station firewall, automatic security updates, ssh and system hardening with fail2ban), each installed or removed with one button; `bash ~/BirdSuite/scripts/harden.sh` does the same from a terminal.
- **Files**: Midnight Commander in the page.
- **All settings** 🔒: every setting with its factory default and this station's value; **Show only changes**, a **Default** button per row, and **named sets** of settings (Save, Load set, Delete, Factory defaults).
  Every setting has its note and, where its values are known, a picklist; a link to one setting (`#dfl-KEY`) opens its row.
  Each group of settings links to the page that sets it.
- **Analysis log** 🔒 (in *Watch*): the live log of the station's services, with log levels for Recording, Sonogram and Live audio.

The night clean-up, the disk check, the watchdog and the automatic update write their outcome to the system log with tags `birdsuite-*` (e.g. `journalctl -t birdsuite-disk_check`).

---

## Locations and stations

**Locations.**
Take the station to the farm or on a trip and each place keeps its own records.
Every detection is tagged with the location it was recorded at, so two locations can even share the same coordinates (a microphone at another window).

- **Station › Locations** lists them; each row has **Make current**, the order arrows, **Edit** (name, coordinates on a map with GPS, radius, time zone, species list, theme, in one window), **Clone** (a copy with another name) and **Remove**; **New location** asks its questions in a window.
- The current location's name sits beside the station name; a click on another one starts the **change of location**: stop the recording, analyse what was already recorded at the old place, switch, start again, each step shown in a window.
- Pages with detections have a **Loc:** picker (the current location, any other, or **All**).
- Each location has its own species list, colour theme and Now wallpaper.
- Two built-in locations: **Home** and **Test / Playback** (red theme, for tests and for playing recordings to the station: nothing is notified or uploaded, and its detections stay apart).
- Each location knows its **biome and ecoregion** (RESOLVE 2017; the IBGE biome in Brazil), its **land cover** (ESA WorldCover) and its **setting** (Urban, Peri-urban, Natural); every detection carries them, so exported data can be filtered by them.

**Did the station move?**
At every boot the station compares its network position (WiFi networks around it, else the public IP) with its coordinates.
After a move farther than the location's radius and the *Minimum distance* (30 km by default), it notifies you and every page asks: **Use this location** or **Not moved** (in simple mode, **Update this location** or **New location**).
Nothing changes without your answer.
Switch the check in *Station › Locations* (*Detect at boot whether the station changed location*).

**Microphone reconnected.**
With several locations, after the USB microphone is plugged back every page asks *Where is the station now?* for five minutes; no answer keeps the same place.

**Stations.**
With more than one station, click the station name at the top of any page: a click on another one opens **the same page on the other station**.
Each station keeps several addresses (home network, VPN, host name) and the first that answers is used.
*System › Stations* registers them (Test, order, **Sync with a station**, **Search the network**, export / import) and shows them on a **map**: green when they answer, red at their last known position, their other locations in yellow (an offline world map without internet).
A station is identified by the MAC of the Pi's own network port, so two stations may share a name.
This station is always first in the list.


**Fleet.**
*System › Stations* (with several stations) shows each station's health in the **Fleet** table: whether it answered, its release (with the commits after it, e.g. `v0.35.1+3`), recording, last detection, disk, clock and internet, read by your browser from each station with the login saved for it.
New stations are set up the same way with the **answer file** of *Station › Network*: it carries the level, the First Run's answer, where the stations run, the access and, ticked, this station's changed settings as a profile (never a password, token, coordinate or name).
---

## One place, one station

The First Run asks whether you will use several locations and several stations (with *Research or field work*).
With two "no" answers (the default) the interface leaves out what you do not need: the location picker and list, the location in the header and the lists, *System › Stations*, *Move to location* and *Move to station*.
Nothing is lost: *System › All settings* (section *Locations and stations*) or *First Run* switches them on again.

---

## The life cycle of the sounds

Every detection leaves a short clip and its sonogram (stored as JPEG, about a quarter of a PNG) and a database row.
The limits remove only the sound: **the detection keeps counting** in every statistic.

**Never removed automatically**: clips with a padlock, clips answered **Yes** or **Review later**, and the **best N of every species** (`PURGE_PROTECT_TOP_N`, 50 by default).

**Every night (02:00)**:

1. Clips answered No / Ignore move to a purge folder and are deleted after `IGNORED_PURGE_DAYS` (5); until then they still play, and changing the answer brings them back.
2. Each species keeps its `MAX_FILES_SPECIES_DAY` (50) best clips of each day.
3. Outside the last `PURGE_RECENT_DAYS` (3) days, each species keeps its best `MAX_FILES_SPECIES` (100) clips, or its own **Files to keep**.

**When the disk is full** (`PURGE_THRESHOLD`, 70 %): **Purge** the oldest unprotected clips (the default), **Keep** (nothing removed; a full disk stops the recording) or **External backup** (the clips are moved to a NAS share or USB disk chosen in the folder tree; when that folder cannot be used, the station follows `FULL_DISK_FALLBACK`: Keep or Purge).

**Manual removal** (the review player, Review, Species, *Delete all*, *Remove by period*) moves clips to the Removed folder, restorable in *Data › Data* until **Purge Removed**.

---

## What every detection keeps

The database row and the clip's tags (`metaflac --list`, any player's tag view): species, time, confidence, the settings in force (minimum confidence, manual confidence, sensitivity, overlap, location threshold, recording length), the location with its biome and land cover, the **microphone**, its **USB port** and its **gain**, the **time zone** and UTC offset, the **model**, the **BirdSuite version**, the **species list**, the **audio lost** by the recorder in that recording, sample rate and channels, and a **scenario id**.
The id names `config/data/scenarios/<id>.json`: every setting (never a password, token, key, notification address or share link), the contents of the lists in force, model, version, time zone and microphone, written the first time it is used.
*Station › Microphone › Audio loss* shows the audio lost in the last 24 hours and can drop a detection that lost more than a limit inside its own seconds (off by default, 20 ms).
A raw recording's `.recording` file has the same: device, rate, format, channels, microphone, port, gain, the analysis settings, the species list, the scenario id and, at its end, the audio lost in the session.

## Where the station keeps its files

- **`~/BirdSuite/config/`**: everything that is the station's own: the settings (`BirdSuite.conf`, beside the factory defaults `factory_defaults.conf`), saved settings sets, custom themes, species lists and per-species thresholds, notification texts, locations and their wallpapers, the other stations, the database (`data/birds.db`) and the station layer. Saving this folder (plus the audio, if wanted) saves the whole station.
- **`~/BirdSuite/state/`**: the running state (jobs, the offline notification queue, logs). Not settings, so not backed up.
- **`~/BirdSongs/`**: recordings, clips and spectrograms.

**Settings history.**
Every change of `BirdSuite.conf`, whoever made it (a page, a loaded set, an update, a service, the command line), becomes one line of `~/BirdSuite/state/settings_history.log`: time (in the station's time zone, with its UTC offset), setting, old and new value, and the web request that made it.
Passwords, tokens and addresses show as `***`.
