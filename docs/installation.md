# Installing and updating BirdSuite

This guide covers every way to get BirdSuite onto a Raspberry Pi and keep it current.
For the short version, see [Quick start](../README.md#quick-start) in the README.

- [Requirements](#requirements)
- [New installation on a blank card](#new-installation-on-a-blank-card)
- [Opening the station](#opening-the-station)
- [Unattended installation and fleets](#unattended-installation-and-fleets)
- [Coming from BirdNET-Pi](#coming-from-birdnet-pi)
  - [On a new card, with Import](#on-a-new-card-with-import)
  - [On the same card, with the migration](#on-the-same-card-with-the-migration)
- [Updating](#updating)
- [Hardening (optional)](#hardening-optional)
- [Uninstalling](#uninstalling)
- [Advanced installer options](#advanced-installer-options)

---

## Requirements

| | |
|---|---|
| **Board** | Raspberry Pi 5 or Raspberry Pi 4B (the reference hardware). Any 64-bit board (aarch64) or x86_64 machine running Debian installs, but is not tested. |
| **Operating system** | **64-bit** Raspberry Pi OS / Debian 13 **Trixie** (the reference, Python 3.13). Bookworm (Python 3.11) also installs. A 32-bit OS or Bullseye (Python 3.9) is refused. |
| **Storage** | A microSD card (or SSD) of 32 GB or more. *Data › Disk Space* later tells you the smallest disk that fits your station in the long term. |
| **Microphone** | Any USB microphone or USB sound card. An RTSP stream can replace it. |
| **Network** | Internet during the installation (Ethernet or WiFi). Afterwards the station also runs offline. |
| **User** | A normal user (any name, e.g. `pi`). The installer refuses to run as root. |

During the beta the BirdSuite repository is private: the machine that installs must be able to read it (ask for access).
Nothing else is needed besides the internet: no key, no private file.

---

## New installation on a blank card

About 40 to 50 minutes (the species drawings included), unattended.

### 1. Prepare the card

On any computer, install [Raspberry Pi Imager](https://www.raspberrypi.com/software/), insert the card and choose:

- **Device**: your Raspberry Pi model.
- **Operating system**: *Raspberry Pi OS (64-bit)*.
  The version with desktop lets you do everything on the Pi itself, with a keyboard, mouse and monitor.
  *Raspberry Pi OS (64-bit) Lite* is enough when you work from another computer over ssh.
- **Storage**: your card.

When the Imager offers **OS customisation**, click **Edit settings** and set the hostname **`birdsuite`** (lower case: the station is then `birdsuite.local`; the installer also renames a stock `raspberrypi` or a `BirdSuite` to it), a username and password, your WiFi (skip it with a cable), your time zone and keyboard layout.
For a card without keyboard and monitor, also turn on **Enable SSH** in the **Services** tab.
Write the card.

### 2. Start the Pi

Connect the USB microphone (and the keyboard, mouse and monitor if you use them), insert the card and power the Pi.
The first start takes a few minutes.

### 3. Install

Open a terminal on the Pi (or `ssh <username>@<hostname>.local` from another computer) and run one command:

```bash
curl -fsSL https://raw.githubusercontent.com/EvaldoOliveira/BirdSuite/main/newinstaller.sh | bash
```

The installer:

- stops at once, changing nothing, on a machine that already serves the web on port 80 or 443 (a home server with Pi-hole, Apache or nginx): BirdSuite needs a Raspberry Pi of its own;
- asks your password once when sudo needs one (for the installation only);
- installs `git` and `jq` when missing and clones BirdSuite into **`~/BirdSuite`**;
- installs the system packages, the web server, the services, the database, a Python environment with the inference runtime that matches your CPU (its checksum is verified) and the BirdNET+ V3 model files;
- sets up the first USB microphone as a shared device;
- fetches the species drawings of the Now page (about 670 MB);
- asks the password of the **station's own WiFi** (8 to 63 characters, typed twice, not shown): the WiFi the station opens in the field when it has no network, which you join from the phone (its name is `BirdSuite-<last 4 of the MAC>`; the password goes into the QR code of the station's label), so a new station can go to the field at once; not asked without a terminal, with `BIRDNET_UNATTENDED=1`, or when the seed file gives `STATION_WIFI_PASSWORD`;
- asks whether to **switch IPv6 off** (Enter = yes, recommended): the station then works on IPv4 alone, one address family to protect and no address of the provider reaching it past the router; keep IPv6 only for an IPv6-only network. Not asked without a terminal, with `BIRDNET_UNATTENDED=1`, or when the seed file gives `STATION_IPV6` (`off` or `on`); the setting `STATION_IPV6` (System › All settings) keeps the choice for the networks added later;
- asks nothing else, then reboots: the station's settings are made in the browser, on the first visit.

Any failed step ends the installer with an error, never with a false success.
The log is written to `installation-<date>.txt` in the folder you ran the command from (passwords are never traced).

### 4. First Run, in the browser

Besides the station WiFi password, the installer asks no questions: it fills in what the network tells (location, time zone, Brazilian state, species-name language by country), model V3, no web password (the first page, First Run, asks you to choose one) and a random live-stream password.
The first visit to the station opens **First Run** (without login until it is saved; afterwards the button **Start the First Run** of *System › All settings* opens it again, with the login, afterwards), which first asks **whether you already have a settings backup**.
**Yes** restores one: from a folder (the NAS, a USB disk; `~/BirdSuite-Backup/config` by default, *Choose* opens the folder tree) or from this device; the station then has the settings, species lists, notifications and locations of the backup, and First Run is done.
**No** shows these values to check and asks the rest:

1. **Your language**: the interface language (the species names follow it) and the **theme**.
2. **Where is the station?**: the place on a map (**Auto Locate Now**, or the GPS icon for the device's position), the **time zone**, the **species list filter** (none, a station list, a Brazilian state or the state found from the coordinates) and the automatic location; the station is named `BirdSuite-<last 4 digits of the MAC>` and the place *Home*, both renamed later in *Station › Locations*.
3. **How will you use BirdSuite?**: **several locations?** and **several BirdSuite stations?** (default no: the interface stays simple), the **network in the field** (the **phone hotspot** name and password, Plan B: the station joins your phone whenever the hotspot is on; the **station WiFi password** for `BirdSuite-<last 4 digits of the MAC>`, Plan A: it goes on the QR label, never the web password; both can stay empty) and, optionally, a **BirdWeather ID** to share the data. Under *More options* the **model** (BirdNET+ V3, recommended, or BirdNET V2.4).
4. **Test the microphone**: the microphones the station found.
5. **Do you want to be told about birds?** and what the alerts say; Telegram or e-mail is set up right after saving, on its own page.
6. **Protect the station**: a new **web password** for the user `birdsuite` (or none: an open station), who on your network may view and review without the login, and how you recover the password if you forget it.

Saving it starts the detections.
Later, in the menus: the field network and the QR label in *Station › Network*, BirdWeather in *Station › Sharing*, notifications in *Alerts › E-mail* and *Alerts › Telegram*.

A seed file (below) sets everything up front instead, and then First Run is not shown.

---

## Opening the station

After the restart, open **`http://localhost`** on the Pi itself, or from any phone, tablet or computer on the same network:

- **`http://birdsuite.local`** when there is one station on the network, or
- **`http://birdsuite-<MAC>.local`**, the station's own name, never shared by two stations (shown on *Station › Network* and on the QR label).

The name follows the station within seconds when it changes network (cable, WiFi, phone hotspot), so a new address never matters.
A device may keep the old address for a minute or two (Windows: `ipconfig /flushdns`).
Names work on iPhone, iPad and Mac, Android 12 or later, Linux with mDNS (nss-mdns) and Windows 10/11 on a *Private* network.
A device that cannot use names finds the IP address on *Station › Network*, on the label and in the "new address" notification.

The station starts on **Now**, the pictures of the birds singing.
The first detections appear within a few minutes.

### http and https

The station answers on plain **http** and on **https**, at every address; neither sends the browser to the other, so a browser that insists on https (Chrome's *Always use secure connections*) opens the station too.
Its links and notifications use http.
On https the station shows its own certificate, because no public authority can certify a device inside your home network, so the first time on each device the browser warns about it.
Click **Advanced** and **Proceed** (Chrome, Edge), **Accept the Risk and Continue** (Firefox) or **Show Details › visit this website** (Safari).
Browsers give a page the device's GPS position, Share and the phone companion's Bluetooth only over https; the page says what the browser will show before it opens them.

**`HTTPS_ALWAYS`** in *System › All settings* (section *Web access*) chooses this: **2** = http and https (the default), **1** = https only (every http visit is sent to https), **0** = http only (https then comes on for a few minutes only while the GPS, Share or the companion need it, and a browser that tries https by itself is refused or falls back to http).

---

## Unattended installation and fleets

**Answers without typing.**
Copy [`birdsuite-setup.conf.example`](birdsuite-setup.conf.example) to the card's boot partition as `birdsuite-setup.conf`, fill in the values, then install as above; the station then starts set up, without First Run.
The file is read as `KEY=value` lines, never executed; missing keys take the defaults.

**One card for many stations.**
`~/BirdSuite/scripts/prepare_image.sh` turns a working station into a master card: identity, data, logs, WiFi networks, notification secrets and the web password are cleared (unless kept with `--keep-wifi`, `--keep-notifications`, `--keep-password`) and the first-run setup is pending again.
`--dry-run` shows what it would do.
Each clone then comes up as **`BirdSuite-<the last 4 digits of its MAC>`** at *Home* and is set up from a phone through its own WiFi and QR label.

---

## Coming from BirdNET-Pi

BirdSuite reads the database and clips of Nachtzuster's and mcguirepr89's BirdNET-Pi.
There are two ways to move.

### On a new card, with Import

The safe way: the BirdNET-Pi card stays untouched, as your backup and your way back.

1. **Keep the BirdNET-Pi card as it is**, or copy its data to a USB disk or a network share: `~/BirdNET-Pi/scripts/birds.db` and `~/BirdSongs/Extracted/By_Date`.
2. **Install BirdSuite on a new card** ([above](#new-installation-on-a-blank-card)).
3. **Bring the history, if you want it**: open *Data › Backup/Import › Import* and pick the folder with the BirdNET-Pi data (the old card's home in a USB card reader, or the copy).
   - The import finds `birds.db` and the `By_Date` clips by common name, and shows the kind, language and number of detections before it starts.
   - Choose the destination: **Test / Playback** (the default, to check first), a new location, or an existing one.
   - It copies: the source is never changed, and a detection already on the station is never added twice.
   - **Pause**, **Continue** and **Cancel** (Cancel undoes what was imported so far).
4. **Changed your mind?** Put the BirdNET-Pi card back.
   *Data › Backup/Import › Export to BirdNET-Pi* writes the detections BirdSuite made meanwhile as `birds.db` plus `By_Date` by common name; merging them into the old card's database is a manual step.
   Reviews, locations and per-species thresholds exist only in BirdSuite.

### On the same card, with the migration

The installer recognises a BirdNET-Pi installation on the card and computes the space it needs (BirdSuite, a copy of the database and clips in BirdSuite's layout, and a margin).

- **Enough space**: it stops the BirdNET-Pi services, renames its program and sound folders to `*.old`, installs BirdSuite and imports the database and clips **as a copy**. The old installation stays whole.
  If the installation fails, BirdNET-Pi is put back as it was.
- **Not enough space**: it asks first (a `y/N` question in the terminal; without a terminal, or with `BIRDNET_UNATTENDED=1`, the answer is No).
  If you accept, it saves the BirdNET-Pi settings in `config/BIRDNET.OLD.gz`, **moves** (not copies) the database and clips into BirdSuite and removes the old program.
  If you refuse, nothing changes and the installation stops.
- **Not enough space even for a move**: nothing changes and the installation stops.

The import itself runs after the first setup, as soon as the station has its location: the detections are filed under the location of their coordinates and named in the species language you chose.
It runs in the background while the station records; *Data › Backup/Import* shows its progress.

**The 30-day test period.**
*System › Status* then shows a **Migration** section above *Services*: what is kept from BirdNET-Pi (the `*.old` folders, `BIRDNET.OLD.gz`) with their sizes, the days left, and two buttons, each asking for confirmation:

- **Remove the BirdNET-Pi leftovers** deletes the `*.old` folders and `BIRDNET.OLD.gz`; the section disappears. It is possible once the import is done.
- **Go back to BirdNET-Pi** stops and switches off BirdSuite, restores the `*.old` folders as BirdNET-Pi (BirdSuite's sound folder is kept as `*.birdsuite`), puts back the system settings the installation changed (cron lines, web server, PHP, stream server, the passwordless sudo rule) and restarts the station. Take the detections made with BirdSuite along first with *Export to BirdNET-Pi*.
  After a move there is no old program to put back: the button explains the way back (a new BirdNET-Pi installation, *Export to BirdNET-Pi*, and the settings from **Download the BirdNET-Pi settings**).

The section stays until one of them is confirmed, also after the 30 days (a notification says when the period ended).

> Make a full copy of the card before migrating on the same card. With too little space the move is one-way: the copy is then your only way back.

---

## Updating

**From the web page.**
*System › Status* shows the version running ("BirdSuite vX.Y.Z + N commits") and how far it is behind.
When a newer version exists, the button reads **Update to vX.Y.Z** (or *Update to the latest main*).
The update runs on a screen of its own with its live output; recording and analysis stop for about a minute; the app reloads when it is done.

**Automatically.**
Tick **Automatic update** in *System › Status*, then choose the days of the week and the local time.
The update runs within five minutes of that time, only when there is something new, and writes its outcome to the system log (`journalctl -t birdsuite-update`).

**What an update keeps.**
Your settings stay as they are; new settings arrive with their defaults, and a changed factory default replaces your value only while you never changed it.
The species-name labels, the web server configuration, the services and the database indexes are brought to the new version.

**New releases.**
When a new release is out, a badge shows on *System* and *Status* in the menu, and **What's new** lists the notes of every release in between.
Untick the badge with **No update badge in the menu**.

**Rollback.**
To return to an earlier release, set **`UPDATE_BRANCH`** to its tag (e.g. `vX.Y.Z`) in *System › All settings* (section *Updates*) and run the update, from *System › Status* or from a terminal:

```bash
~/BirdSuite/scripts/update_birdnet.sh
```

An update runs as the station user, without root.
When a new version changes what only root can install (services, scheduled tasks, the root helpers), the update and *System › Status* say so.
Run this once on the station, with root:

```bash
sudo ~/BirdSuite/scripts/update_birdnet_snippets.sh
```

Set `UPDATE_BRANCH` back to `main` to follow the development line again.

---

## Hardening (optional)

Installing BirdSuite turns none of these protections on. When you want them, open **System › Hardening** (expert level, administrator): it explains each part and installs or removes it with one button. The same from a terminal, as the station user:

```bash
bash ~/BirdSuite/scripts/harden.sh
```

It asks part by part (Enter = Yes):

1. the station's **firewall**: only the station's own ports open;
2. the **automatic security updates** of the system: Debian's security archive, daily, never a restart;
3. the **ssh and system hardening**: no root login, ssh limits, fail2ban (also for wrong web passwords), unused network protocols off.

What the machine already has is kept, never doubled: another firewall (nftables, ufw, firewalld), automatic updates already switched on, a fail2ban of its own (it gets only the station's web-login jail).
**To undo it**, press Remove on the page, or run the same script again: for each part it installed, it asks whether to remove it (Enter = No), and takes away its files and the packages it added.
`harden.sh -y` installs every missing part without asking; `harden.sh --remove` removes every part it installed; `BIRDSUITE_FIREWALL`, `BIRDSUITE_AUTO_UPDATES`, `BIRDSUITE_HARDENING` = `1` (installed) or `0` (removed) set a part beforehand.
The station's update refreshes only the parts that are installed.

## Uninstalling

```bash
~/BirdSuite/scripts/uninstall.sh
```

`uninstall.sh` removes everything the installation put outside its folder (services, firewall and hardening rules, the udev rule, the audio device (the microphone line BirdSuite wrote in `~/.asoundrc`), the root helpers and their sudo rule, the cron lines, the web server's configuration, and IPv6 back on the connections it switched off) and gives the first user back their sudo rule.
It asks three questions first:

- remove the system packages the installation added (the web server, PHP, Icecast, sox and the rest; never one the machine already had or one you installed later): Yes by default;
- delete the recordings, the backups and the exports (`~/BirdSongs`, `~/BirdSuite-Backup`, `~/BirdSuite-Export`): No by default;
- delete the program folder `~/BirdSuite`: Yes by default.

A station installed before 2026-12-12 has no list of the packages it added: they stay.

---

## Advanced installer options

Environment variables of `newinstaller.sh`:

| Variable | Meaning |
|---|---|
| `BIRDNET_BRANCH` | Branch or tag to install (default `main`). |
| `BIRDNET_UPDATE_BRANCH` | Branch the station's updates follow (default `main`). |
| `BIRDNET_REPO` | Repository address (default the public BirdSuite repository). |
| `BIRDNET_UNATTENDED=1` | Nothing asked at all: the BirdNET-Pi move on a card with too little room is refused instead of asked. |

Pass them in front of `bash`, for example `curl -fsSL …/newinstaller.sh | BIRDNET_BRANCH=vX.Y.Z bash`.

On **x86_64** (mainly for developers): use Debian 12 or 13, with a user that has passwordless sudo.
On Proxmox, one user reported that the inference runtime needs this in `cpu-models.conf`:

```
cpu-model: BirdNet
    flags +sse4.1
    reported-model host
```
