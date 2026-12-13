#!/usr/bin/env python3
################################################################################
# scripts/field_ble.py - BLUETOOTH FIELD SERVICE
#
# PURPOSE:
#   Bluetooth field service (US-120, owner 2026-10-20) — the Bluetooth field service, as root, through BlueZ
#   over D-Bus (python3-dbus + GLib, both on Raspberry Pi OS). A phone (the field companion, static/companion)
#   finds the station by the name it advertises, BirdSuite-<the whole MAC>, with or without any network:
#
# DEPENDENCIES:
#   - scripts/utils/core.py
#   - scripts/field_net.py
#
# USAGE:
#   python3 scripts/field_ble.py <arguments> (see main)
#   Referenced by scripts/field_cli.php, scripts/lib/auth.php, templates/units/SVC_BLE.service
################################################################################

"""Bluetooth field service (US-120, owner 2026-10-20) — the Bluetooth field service, as the station user, through BlueZ
over D-Bus (python3-dbus + GLib, both on Raspberry Pi OS). A phone (the field companion, static/companion) finds the station by
the name it advertises, BirdSuite-<the whole MAC>, with or without any network:

  info    (encrypted read, notify)  JSON: station, location, mac, ip list, network, station WiFi on/clients, time confirmed,
                          recording, mDNS name, the result of the last command — from /run/birdsuite/field_state.json
  command (encrypted write) "time:<epoch>"            the phone's clock (scripts/field_net.py time)
                          "gps:<lat>,<lon>[,<name>]" the phone's position: that location becomes the current one
                                                     (scripts/field_cli.php gps)
                          "ap:on" / "ap:off"        the station WiFi (then the phone joins it and opens the site)
                          "identify"                blink the activity LED (several stations in range)
                          Every command starts with "pw:<password>;" (the station's own web password; never the
                          factory one; 5 wrong within 10 minutes refuse every command for 10 minutes). A station with
                          no password of its own (an open one included) takes no command: Bluetooth shows its state
                          only (owner 2026-11-17, US-57); the info says so ("own": false).
It advertises as BLE_MODE says (owner 2026-11-17, US-57): always (the default since 2026-11-18), boot = BLE_BOOT_MIN
minutes after start-up, or off; read every 15 s, a phone already connected stays connected.
Both characteristics need an encrypted link: the phone pairs once (Just Works, LE Secure Connections).
The classic Bluetooth audio of the station (a speaker) is not affected.
"""
import hmac
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import dbus
import dbus.exceptions
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import field_net
from utils import core

BLUEZ = 'org.bluez'
GATT_MANAGER = 'org.bluez.GattManager1'
ADV_MANAGER = 'org.bluez.LEAdvertisingManager1'
DBUS_OM = 'org.freedesktop.DBus.ObjectManager'
DBUS_PROP = 'org.freedesktop.DBus.Properties'
SERVICE_UUID = 'f00d0001-b5d1-4e7a-9a2b-3c4d5e6f7a80'
INFO_UUID = 'f00d0002-b5d1-4e7a-9a2b-3c4d5e6f7a80'
CMD_UUID = 'f00d0003-b5d1-4e7a-9a2b-3c4d5e6f7a80'
STATE = os.path.join(field_net.STATE_DIR, 'field_state.json')
HERE = os.path.dirname(os.path.abspath(__file__))
last_result = {'cmd': '', 'ok': None, 'msg': ''}


def conf_value(key):
    try:
        for line in Path(core.BS_CONF).read_text(encoding='utf-8').splitlines(keepends=True):
            k, sep, v = line.strip().partition('=')
            if sep and k == key:
                return v.strip().strip('"')
    except OSError:
        pass
    return ''


def info_json():
    try:
        st = json.loads(Path(STATE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        st = {}
    lan = [i['ip'] for i in st.get('ips', [])]
    net = [a['name'] for a in st.get('active', []) if a.get('name') != field_net.AP]
    data = {'s': st.get('station', ''), 'l': st.get('location', ''), 'mac': field_net.mac_suffix(), 'ip': lan,
            'net': net, 'ap': st.get('ap_on', False), 'apc': st.get('ap_clients', 0), 'ssid': st.get('ap_ssid', field_net.ap_ssid()),
            't': st.get('time_confirmed', False), 'now': st.get('time', ''), 'rec': st.get('recording', False),
            'mdns': st.get('mdns', ''), 'pw': True, 'own': own_password(), 'res': last_result}
    # at most 512 bytes (the longest value BlueZ serves) and always whole JSON: the last command's message is shortened
    # first, then the lists (2026-11-14 review: the text was cut at byte 512, mid-JSON, and the phone could not read it)
    def packed():
        return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    raw = packed()
    msg = str(last_result.get('msg', ''))
    while len(raw) > 512 and msg:
        msg = msg[:max(0, len(msg) - max(1, (len(raw) - 512) // 6))]
        data['res'] = dict(last_result, msg=msg)
        raw = packed()
    for key in ('net', 'ip'):
        while len(raw) > 512 and len(data[key]) > 1:
            data[key] = data[key][:-1]
            raw = packed()
    return raw[:512]


def stored_password():
    """CADDY_PWD as stored (a bcrypt hash, or the plain value of an older station); '' = none set."""
    stored = conf_value('CADDY_PWD') or ''
    if len(stored) >= 2 and stored[0] == stored[-1] == "'":
        stored = stored[1:-1]
    return stored


def php_verify(given, stored):
    """True / False as PHP's password_verify says; None when PHP could not answer."""
    try:
        r = subprocess.run(['php', '-r', '$a = explode("\\n", stream_get_contents(STDIN), 2); exit(password_verify($a[0], $a[1] ?? "") ? 0 : 1);'],
                           input=given + '\n' + stored, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.returncode == 0 if r.returncode in (0, 1) else None


_own = {'mtime': None, 'value': False}


def own_password():
    """True when the station has a web password of its own (set, and not the factory one): only then does Bluetooth take
    commands (owner 2026-11-17, US-57: an open station, or one still on the factory password, is reached by anyone in
    range, who pairs without a code). Worked out again only when BirdSuite.conf changed (PHP's bcrypt check is slow)."""
    try:
        mtime = os.stat(core.BS_CONF).st_mtime
    except OSError:
        return False
    if _own['mtime'] != mtime:
        stored = stored_password()
        if not stored:
            value = False
        elif not stored.startswith('$2'):
            value = not is_factory(stored)
        else:
            answer = php_verify(core.BS_WEB_PASSWORD_DEFAULT, stored)
            if answer is None:
                # PHP did not answer (a timeout at start-up): asked again at the next call, not remembered as "no
                # password of its own" until the settings file changes
                return False
            value = answer is False
        _own.update(mtime=mtime, value=value)
    return _own['value']


def password_ok(given):
    """The web password in force: the stored bcrypt hash (checked by PHP's password_verify, the plain value on stdin), or
    a plain value left by an older station. The factory password (public in the program) is never a login over Bluetooth
    (bug #60 rule, as lib/auth.php login_user; 2026-11-17 review 4, T1-S02): run_command says to set the station's own
    password first."""
    stored = stored_password()
    # compared as bytes: two texts with an accent raised TypeError, and the phone got no answer at all (2026-11-16 review)
    if not stored or is_factory(given):
        return False
    if not stored.startswith('$2'):
        return hmac.compare_digest(given.encode('utf-8'), stored.encode('utf-8'))
    return php_verify(given, stored) is True  # PHP missing or stuck: refused, with its message to the phone


def is_factory(given):
    return hmac.compare_digest(given.encode('utf-8'), core.BS_WEB_PASSWORD_DEFAULT.encode('utf-8'))


# wrong passwords over Bluetooth (2026-11-17 review 4, T1-06): 5 within 10 minutes refuse every command for 10 minutes
# (each guess cost one bcrypt check and nothing counted them)
WRONG_MAX, WRONG_WINDOW, WRONG_LOCK = 5, 600, 600
_wrong = []  # time.monotonic() of the recent wrong passwords
_locked_until = 0.0


def password_refusal(given):
    """None when the password is right, else the message for the phone (wrong, factory, or too many wrong)."""
    global _locked_until
    now = time.monotonic()
    if now < _locked_until:
        return field_net.t('str_too_many_wrong_station_passwords_help')
    # no password of its own: no command at all, and nothing counted as a wrong password
    if not own_password():
        return field_net.t('str_set_the_station_own_password_first')
    if given is not None and is_factory(given):
        return field_net.t('str_set_the_station_own_password_first')
    if given is not None and password_ok(given):
        _wrong.clear()
        return None
    _wrong[:] = [x for x in _wrong if now - x < WRONG_WINDOW] + [now]
    if len(_wrong) >= WRONG_MAX:
        _wrong.clear()
        _locked_until = now + WRONG_LOCK
        return field_net.t('str_too_many_wrong_station_passwords_help')
    return field_net.t('str_wrong_or_missing_station_password')


def run_command(text):
    global last_result
    # a password (owner 2026-11-02): the one set (kept as a bcrypt hash, SEC-15), never the factory one (T1-S02); an open
    # station (WEB_LOGIN=off) too: anyone in range pairs without a code, so with no password of its own the station takes
    # no command over Bluetooth, it only shows its state (owner 2026-11-17, US-57; until then an open station took every
    # command with no password)
    # the command is what follows the LAST semicolon (no command holds one), so a password with a semicolon set before the
    # password rule excluded it still works
    given = text[3:text.rindex(';')] if text.startswith('pw:') and ';' in text else None
    why = password_refusal(given)
    if why:
        last_result = {'cmd': text.split(';')[-1].split(':')[0], 'ok': False, 'msg': why}
        return
    text = text[text.rindex(';') + 1:]
    verb, _, arg = text.partition(':')
    try:
        if verb == 'time':
            out = subprocess.run([sys.executable, os.path.join(HERE, 'field_net.py'), 'time', arg], capture_output=True, text=True, timeout=30, check=False)
        elif verb == 'gps':
            parts = arg.split(',', 2)
            lat, lon = float(parts[0]), float(parts[1])
            name = parts[2] if len(parts) > 2 else ''
            out = subprocess.run(['php', os.path.join(HERE, 'field_cli.php'), 'gps', str(lat), str(lon), name], capture_output=True, text=True,
                timeout=60, check=False)
        elif verb == 'identify':
            out = subprocess.run([sys.executable, os.path.join(HERE, 'field_net.py'), 'identify'], capture_output=True, text=True, timeout=10, check=False)
        elif verb == 'ap' and arg in ('on', 'off'):
            out = subprocess.run([sys.executable, os.path.join(HERE, 'field_net.py'), 'ap-' + arg] + (['bluetooth'] if arg == 'on' else []),
                                 capture_output=True, text=True, timeout=60, check=False)
        else:
            last_result = {'cmd': verb, 'ok': False, 'msg': field_net.t('str_unknown_command')}
            return
        msg = (out.stdout or out.stderr).strip()[:200]
        last_result = {'cmd': verb, 'ok': out.returncode == 0, 'msg': msg}
    except (ValueError, subprocess.TimeoutExpired, OSError) as e:
        last_result = {'cmd': verb, 'ok': False, 'msg': str(e)[:200]}


class Application(dbus.service.Object):
    def __init__(self, bus):
        self.path = '/org/birdsuite'
        self.services = []
        dbus.service.Object.__init__(self, bus, self.path)

    @dbus.service.method(DBUS_OM, out_signature='a{oa{sa{sv}}}')
    def GetManagedObjects(self):
        out = {}
        for s in self.services:
            out[s.get_path()] = s.get_properties()
            for c in s.characteristics:
                out[c.get_path()] = c.get_properties()
        return out


class Service(dbus.service.Object):
    def __init__(self, bus, index, uuid):
        self.path = f'/org/birdsuite/service{index:d}'
        self.uuid = uuid
        self.characteristics = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def get_properties(self):
        return {'org.bluez.GattService1': {'UUID': self.uuid, 'Primary': True,
                                           'Characteristics': dbus.Array([c.get_path() for c in self.characteristics], signature='o')}}


class Characteristic(dbus.service.Object):
    def __init__(self, bus, index, uuid, flags, service):
        self.path = service.path + f'/char{index:d}'
        self.uuid, self.flags, self.service = uuid, flags, service
        self.notifying = False
        dbus.service.Object.__init__(self, bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def get_properties(self):
        return {'org.bluez.GattCharacteristic1': {'Service': self.service.get_path(), 'UUID': self.uuid,
                                                  'Flags': self.flags, 'Descriptors': dbus.Array([], signature='o')}}

    @dbus.service.method(DBUS_PROP, in_signature='s', out_signature='a{sv}')
    def GetAll(self, interface):
        return self.get_properties()['org.bluez.GattCharacteristic1']

    @dbus.service.signal(DBUS_PROP, signature='sa{sv}as')
    def PropertiesChanged(self, interface, changed, invalidated):
        pass


class InfoCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        # encrypted (2026-11-17 review 4, T1-05): the station's names and addresses only over a paired, encrypted link
        Characteristic.__init__(self, bus, index, INFO_UUID, ['encrypt-read', 'notify'], service)
        self.last = b''
        GLib.timeout_add_seconds(5, self.tick)

    @dbus.service.method('org.bluez.GattCharacteristic1', in_signature='a{sv}', out_signature='ay')
    def ReadValue(self, options):
        offset = int(options.get('offset', 0))
        return dbus.Array(info_json()[offset:], signature='y')

    @dbus.service.method('org.bluez.GattCharacteristic1')
    def StartNotify(self):
        self.notifying = True

    @dbus.service.method('org.bluez.GattCharacteristic1')
    def StopNotify(self):
        self.notifying = False

    def tick(self):
        v = info_json()
        if self.notifying and v != self.last:
            self.PropertiesChanged('org.bluez.GattCharacteristic1', {'Value': dbus.Array(v, signature='y')}, [])
        self.last = v
        return True


class CommandCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        # the command carries the web password: never over an unencrypted link (2026-11-17 review 4, T1-05: it went in clear
        # and could be replayed); BlueZ asks the phone to pair once (LE Secure Connections)
        Characteristic.__init__(self, bus, index, CMD_UUID, ['encrypt-write'], service)

    @dbus.service.method('org.bluez.GattCharacteristic1', in_signature='aya{sv}')
    def WriteValue(self, value, options):
        text = bytes(value).decode('utf-8', 'replace').strip()
        # the work runs after the reply, so the phone does not wait on it
        GLib.idle_add(lambda: (run_command(text), False)[1])


class Advertisement(dbus.service.Object):
    def __init__(self, bus):
        self.path = '/org/birdsuite/advertisement0'
        dbus.service.Object.__init__(self, bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    @dbus.service.method(DBUS_PROP, in_signature='s', out_signature='a{sv}')
    def GetAll(self, interface):
        return {'Type': 'peripheral', 'ServiceUUIDs': dbus.Array([SERVICE_UUID], signature='s'),
                'LocalName': dbus.String(field_net.ap_ssid()), 'Includes': dbus.Array(['tx-power'], signature='s')}

    @dbus.service.method('org.bluez.LEAdvertisement1')
    def Release(self):
        pass


AGENT_PATH = '/org/birdsuite/agent'


class Rejected(dbus.DBusException):
    _dbus_error_name = 'org.bluez.Error.Rejected'


class PairingAgent(dbus.service.Object):
    """The pairing agent of the encrypted characteristics (2026-11-17 review 4, T1-05): NoInputNoOutput, so the phone
    pairs by Just Works (LE Secure Connections: safe from passive sniffing; the password still guards every command).
    Without an agent BlueZ keeps the adapter non-bondable (AlwaysPairable=false, the default) and refuses the
    confirmation it asks for a re-pairing. Only a Bluetooth Low Energy link is accepted: a classic (BR/EDR) pairing or
    service request is refused, as it was with no agent at all (the speakers are paired by hand, with their own agent)."""

    def __init__(self, bus):
        self.bus = bus
        dbus.service.Object.__init__(self, bus, AGENT_PATH)

    def low_energy(self, device):
        try:
            obj = self.bus.get_object(BLUEZ, device)
            props = dbus.Interface(obj, DBUS_PROP).GetAll('org.bluez.Device1')
        except dbus.exceptions.DBusException:
            return False
        if str(props.get('AddressType', '')) == 'random':
            return True  # a phone's LE address (classic devices always have a public one)
        try:
            return bool(dbus.Interface(obj, DBUS_PROP).Get('org.bluez.Bearer.LE1', 'Connected'))  # BlueZ 5.81+, experimental
        except dbus.exceptions.DBusException:
            pass
        # without the bearer interface (Raspberry Pi OS's BlueZ 5.82 runs without the experimental one): a classic device
        # sends its Class of Device with its connection, an LE link has none (2026-12-13 clean card: a computer's LE link
        # with a public address was refused as "not Bluetooth Low Energy", so it could never pair)
        return 'Class' not in props

    def allow(self, device):
        if not self.low_energy(device):
            print('pairing refused (not Bluetooth Low Energy):', device, flush=True)
            raise Rejected('only the field companion pairs here')
        print('paired (Just Works):', device, flush=True)

    @dbus.service.method('org.bluez.Agent1', in_signature='', out_signature='')
    def Release(self):
        pass

    @dbus.service.method('org.bluez.Agent1', in_signature='o', out_signature='')
    def RequestAuthorization(self, device):
        self.allow(device)

    @dbus.service.method('org.bluez.Agent1', in_signature='ou', out_signature='')
    def RequestConfirmation(self, device, passkey):
        self.allow(device)

    @dbus.service.method('org.bluez.Agent1', in_signature='os', out_signature='')
    def AuthorizeService(self, device, uuid):
        raise Rejected('no service is authorized here')

    @dbus.service.method('org.bluez.Agent1', in_signature='o', out_signature='s')
    def RequestPinCode(self, device):
        raise Rejected('no PIN here')

    @dbus.service.method('org.bluez.Agent1', in_signature='o', out_signature='u')
    def RequestPasskey(self, device):
        raise Rejected('no passkey here')

    @dbus.service.method('org.bluez.Agent1', in_signature='ouq', out_signature='')
    def DisplayPasskey(self, device, passkey, entered):
        pass

    @dbus.service.method('org.bluez.Agent1', in_signature='os', out_signature='')
    def DisplayPinCode(self, device, pincode):
        pass

    @dbus.service.method('org.bluez.Agent1', in_signature='', out_signature='')
    def Cancel(self):
        pass


def register_agent(bus):
    """The agent above, as the default one (the incoming pairing of a phone asks the default agent)."""
    agent = PairingAgent(bus)
    manager = dbus.Interface(bus.get_object(BLUEZ, '/org/bluez'), 'org.bluez.AgentManager1')
    try:
        manager.RegisterAgent(AGENT_PATH, 'NoInputNoOutput')
        manager.RequestDefaultAgent(AGENT_PATH)
        print('pairing agent registered (NoInputNoOutput)', flush=True)
    except dbus.exceptions.DBusException as e:  # the GATT service still runs; a phone then may fail to pair
        print('pairing agent not registered:', e, flush=True)
    return agent


CHECK_SEC = 15


def uptime():
    try:
        return float(Path('/proc/uptime').read_text(encoding='ascii').split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def advertise_wanted():
    """BLE_MODE (owner 2026-11-17, US-57): always (the default since 2026-11-18, also for a missing or unknown value);
    off; boot = only BLE_BOOT_MIN minutes after the station started (its uptime, so a restart of this service does not
    open the window again)."""
    mode = conf_value('BLE_MODE').strip("'").lower() or 'always'
    if mode == 'off':
        return False
    if mode != 'boot':
        return True
    try:
        minutes = int(conf_value('BLE_BOOT_MIN').strip("'") or 30)
    except ValueError:
        minutes = 30
    return uptime() < max(1, minutes) * 60


class Advertiser:
    """Registers the advertisement while BLE_MODE wants it and takes it away when not; a phone already connected stays
    connected (the GATT service stays registered), and the classic Bluetooth of a speaker is not touched."""

    def __init__(self, bus, path, adv, loop):
        self.manager = dbus.Interface(bus.get_object(BLUEZ, path), ADV_MANAGER)
        self.adv = adv
        self.loop = loop
        self.on = False
        self.busy = False

    def check(self):
        want = advertise_wanted()
        if want != self.on and not self.busy:
            self.busy = True
            if want:
                self.manager.RegisterAdvertisement(self.adv.get_path(), {}, reply_handler=self.registered, error_handler=self.failed)
            else:
                self.manager.UnregisterAdvertisement(self.adv.get_path(), reply_handler=self.unregistered, error_handler=self.failed)
        return True

    def registered(self):
        self.on, self.busy = True, False
        print('advertising as', field_net.ap_ssid(), flush=True)

    def unregistered(self):
        self.on, self.busy = False, False
        print('advertising off (BLE_MODE ' + (conf_value('BLE_MODE') or 'always') + ')', flush=True)

    def failed(self, e):
        self.busy = False
        print('advertisement change failed:', e, flush=True)
        if not self.on:
            self.loop.quit()  # the advertisement could not start: systemd starts the service again


def adapter_path(bus):
    om = dbus.Interface(bus.get_object(BLUEZ, '/'), DBUS_OM)
    for path, ifaces in om.GetManagedObjects().items():
        if GATT_MANAGER in ifaces and ADV_MANAGER in ifaces:
            return path
    raise SystemExit('no Bluetooth adapter with BLE peripheral support')


def main():
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    path = adapter_path(bus)
    adapter_props = dbus.Interface(bus.get_object(BLUEZ, path), DBUS_PROP)
    adapter_props.Set('org.bluez.Adapter1', 'Powered', dbus.Boolean(1))
    app = Application(bus)
    svc = Service(bus, 0, SERVICE_UUID)
    svc.characteristics = [InfoCharacteristic(bus, 0, svc), CommandCharacteristic(bus, 1, svc)]
    app.services = [svc]
    adv = Advertisement(bus)
    agent = register_agent(bus)  # noqa: F841  kept alive with the loop
    loop = GLib.MainLoop()
    dbus.Interface(bus.get_object(BLUEZ, path), GATT_MANAGER).RegisterApplication(
        app.path, {}, reply_handler=lambda: print('GATT service registered', flush=True),
        error_handler=lambda e: (print('GATT registration failed:', e, flush=True), loop.quit()))
    advertiser = Advertiser(bus, path, adv, loop)
    if not advertise_wanted():
        print('not advertising (BLE_MODE ' + (conf_value('BLE_MODE') or 'always') + ')', flush=True)
    advertiser.check()
    GLib.timeout_add_seconds(CHECK_SEC, advertiser.check)
    loop.run()


if __name__ == '__main__':
    main()
