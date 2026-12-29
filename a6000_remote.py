#!/usr/bin/env python3
"""Sony A6000 remote control: HDMI preview and USB control at the same time, in a local web page.

The camera must be set to MENU > Setup > USB Connection > PC Remote. Nothing on the camera is patched.
"""
import argparse
import fcntl
import http.server
import json
import math
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
SONY, PC_REMOTE, STORAGE = 0x054c, 0x094e, 0x07c4   # USB ids: Sony, A6000 in "PC Remote" and in "Mass Storage" mode
JS = 'text/javascript; charset=utf-8'
UI = {'index.html': 'text/html; charset=utf-8', 'style.css': 'text/css; charset=utf-8', 'app.js': JS, 'dial.js': JS,
      'compose.js': JS, 'editor.js': JS, 'setup.js': JS, 'intro.js': JS, 'keys.js': JS, 'ready.js': JS, 'Lexend.ttf': 'font/ttf', 'mark.svg': 'image/svg+xml',
      'logo.svg': 'image/svg+xml',
      **{name + '.webp': 'image/webp' for name in ('rig', 'live', 'photos', 'script', 'camera', 'ports', 'mode')}}
MEDIA = {'.jpg': 'image/jpeg', '.arw': 'image/x-sony-arw', '.mov': 'video/quicktime', '.mp4': 'video/mp4'}
HINT = 'Set MENU > Setup > USB Connection to "PC Remote" and reconnect the USB cable.'

# PTP operations
OPEN_SESSION, CLOSE_SESSION, GET_OBJECT_INFO, GET_OBJECT = 0x1002, 0x1003, 0x1008, 0x1009
SDIO_CONNECT, EXT_INFO, SET_PROP, CONTROL, ALL_PROPS = 0x9201, 0x9202, 0x9205, 0x9207, 0x9209
OK, BUSY, ALREADY_OPEN = 0x2001, 0x2019, 0x201e
PHOTO = 0xffffc001                                  # the oldest photo waiting in the camera's RAM

# Properties and buttons
FOCUS_STATE, RAM_PHOTOS, RECORDING, BATTERY = 0xd213, 0xd215, 0xd21d, 0xd218
EXPOSURE_MODE = 0x500e
FOCUS_MODE, MF, AF_C = 0x500a, 1, 0x8004
HALF_PRESS, FULL_PRESS, MOVIE = 0xd2c1, 0xd2c2, 0xd2c8
DOWN, UP = 2, 1

TYPES = {1: 'b', 2: 'B', 3: 'h', 4: 'H', 5: 'i', 6: 'I', 7: 'q', 8: 'Q'}


def fraction(v):
    a, b = v >> 16, v & 0xffff
    if not a or not b:
        return 'Bulb' if v == 0 else '-'
    return '1/%d' % b if a == 1 and b > 1 else '%g"' % (a / b)


def iso(v):
    base = 'Auto' if v & 0xffffff == 0xffffff else str(v & 0xffffff)
    return base + (' NR' if v >> 24 else '')


# Exposure bracketing: number of photos, step and "one press" / "one press per photo" are part of the value
BRACKETS = {n << 8 | 0x8000 | step + single: 'Bracket %s EV, %d photos%s' % (ev, n, '' if single else ', one by one')
            for step, ev in ((0x36, '0.3'), (0x56, '0.5'), (0x76, '0.7'), (0x10, '1'), (0x20, '2'), (0x30, '3'))
            for n in (3, 5) for single in (1, 0)}
# Set directly: code -> (label, {value: text}). Values without a text are not offered.
CHOICES = {
    0x5004: ('Quality', {2: 'JPEG Standard', 3: 'JPEG Fine', 16: 'RAW', 19: 'RAW + JPEG'}),
    0xd203: ('Image size', {1: 'L', 2: 'M', 3: 'S'}),
    0xd211: ('Aspect ratio', {1: '3:2', 2: '16:9'}),
    0x500a: ('Focus mode', {1: 'MF', 2: 'AF-S', 0x8004: 'AF-C', 0x8005: 'AF-A', 0x8006: 'DMF'}),
    0x5013: ('Drive mode', {1: 'Single', 2: 'Continuous', 0x8012: 'Continuous Lo', 0x8015: 'Continuous Mid',
                            0x8005: 'Self-timer 2 s', 0x8004: 'Self-timer 10 s', 0x8008: 'Self-timer 10 s, 3 photos',
                            0x8009: 'Self-timer 10 s, 5 photos', 0x8018: 'Bracket WB Lo', 0x8028: 'Bracket WB Hi',
                            0x8019: 'Bracket DRO Lo', 0x8029: 'Bracket DRO Hi', **BRACKETS}),
    0x5005: ('White balance', {2: 'Auto', 4: 'Daylight', 0x8011: 'Shade', 0x8010: 'Cloudy', 6: 'Incandescent',
                               0x8001: 'Fluor. warm white', 0x8002: 'Fluor. cool white', 0x8003: 'Fluor. day white',
                               0x8004: 'Fluor. daylight', 7: 'Flash', 0x8012: 'Color temperature', 0x8023: 'Custom'}),
    0x500b: ('Metering', {1: 'Multi', 2: 'Center', 4: 'Spot', 0x8001: 'Multi', 0x8002: 'Center', 0x8004: 'Spot'}),
}
# This camera generation only takes "one step up/down" for these: code -> (label, value -> text)
STEP_GAP = 0.3
FAST_GAP = 0.2                                      # loses a step now and then, for callers that check the result
STEPS = {
    0xd20d: ('Shutter', fraction),
    0x5007: ('Aperture', lambda v: 'f/%g' % (v / 100) if 0 < v < 0xffff else '-'),
    0xd21e: ('ISO', iso),
    0x5010: ('Exposure comp.', lambda v: '%+.1f' % (v / 1000) if v else '0'),
}


def steps(code, text):
    """Where a value is on its scale, in the camera's steps of a third of a stop, or None: ISO 'Auto' -> 0, '100' -> 1, '200' -> 4"""
    text = text.removesuffix(' NR').removeprefix('f/').replace('Auto', '0')
    try:
        if code == 0xd20d:                          # '1/200', or '2"' for two seconds
            return 3 * math.log2(float(text[2:]) if text.startswith('1/') else 1 / float(text.removesuffix('"')))
        number = float(text)
        if code == 0x5010:
            return 3 * number
        if code == 0xd21e:
            return 1 + 3 * math.log2(number / 100) if number else 0
        return 6 * math.log2(number)
    except (ValueError, ZeroDivisionError):
        return None


MODES = {1: 'M', 2: 'P', 3: 'A', 4: 'S', 0x8000: 'Intelligent Auto', 0x8001: 'Superior Auto', 0x8041: 'Panorama',
         0x8050: 'Movie P', 0x8051: 'Movie A', 0x8052: 'Movie S', 0x8053: 'Movie M', 0x8054: 'Movie'}


class Disconnected(Exception):
    pass


class PtpError(Exception):
    def __init__(self, code):
        super().__init__('the camera is busy' if code == BUSY else 'the camera refused the command (%#x)' % code)
        self.code = code


class Rejected(Exception):
    """A request that cannot be carried out; the text is meant for the user."""


# ---------------------------------------------------------------- USB and PTP

class Usb:
    """The bulk endpoints of the camera."""
    CHUNK = 1 << 20

    def __init__(self, dev):
        import usb.core
        import usb.util
        self.dev, self.error = dev, usb.core.USBError
        self.dispose = lambda: usb.util.dispose_resources(dev)
        try:
            self.claim(usb.util)
            ends = {(e.bmAttributes & 3, e.bEndpointAddress & 0x80): e.bEndpointAddress
                    for e in dev.get_active_configuration()[(0, 0)]}
            self.out, self.inp = ends[2, 0], ends[2, 0x80]
        except (self.error, KeyError):
            self.dispose()
            raise

    def claim(self, util):
        for attempt in range(20):
            try:
                return util.claim_interface(self.dev, 0)
            except self.error:
                if sys.platform != 'darwin' or attempt == 19:
                    raise
                # macOS' own photo import service got there first; the system starts it again by itself
                subprocess.run(['killall', '-9', 'ptpcamerad'], stderr=subprocess.DEVNULL)

    def write(self, data):
        try:
            self.dev.write(self.out, data, 10000)
        except self.error as e:
            raise Disconnected(str(e))

    def read(self):
        """One PTP container."""
        try:
            data = b''
            while not data:                         # an empty packet can end the previous container
                data = bytes(self.dev.read(self.inp, self.CHUNK, 10000))
            if len(data) < 12:
                raise Disconnected('garbled answer')
            data, size = bytearray(data), struct.unpack_from('<I', data)[0]
            while len(data) < size:
                more = self.dev.read(self.inp, self.CHUNK, 10000)
                if not len(more):
                    raise Disconnected('incomplete answer')
                data += more
            return bytes(data)
        except self.error as e:
            raise Disconnected(str(e))

    def reset(self):
        """PTP device reset: ends an operation that was interrupted earlier."""
        try:
            self.dev.ctrl_transfer(0x21, 0x66, 0, 0, None, 2000)
        except self.error:
            pass


class Ptp:
    def __init__(self, usb):
        self.usb, self.transaction = usb, 0

    def call(self, op, *args, data=None, accept=()):
        """Run one operation -> data sent by the camera."""
        tid = self.transaction
        self.transaction += 1
        self.usb.write(struct.pack('<IHHI%dI' % len(args), 12 + 4 * len(args), 1, op, tid, *args))
        if data is not None:
            self.usb.write(struct.pack('<IHHI', 12 + len(data), 2, op, tid) + data)
        answer = b''
        while True:
            packet = self.usb.read()
            _, kind, code, got = struct.unpack_from('<IHHI', packet)
            if got != tid:                          # left over from an interrupted operation
                continue
            if kind == 3:
                if code != OK and code not in accept:
                    raise PtpError(code)
                return answer
            answer = packet[12:]


def parse_props(data):
    """Answer of ALL_PROPS -> {code: (type, enabled, value, choices)}"""
    props, p = {}, 8
    while p + 6 <= len(data):
        code, kind, _, enabled = struct.unpack_from('<HHBB', data, p)
        if kind not in TYPES:                       # strings are not used by this camera
            break
        fmt, size = '<' + TYPES[kind], struct.calcsize(TYPES[kind])
        value = struct.unpack_from(fmt, data, p + 6 + size)[0]
        p += 6 + 2 * size
        form, choices = data[p], []
        p += 1
        if form == 1:
            p += 3 * size
        elif form == 2:
            n = struct.unpack_from('<H', data, p)[0]
            choices = [c[0] for c in struct.iter_unpack(fmt, data[p + 2:p + 2 + n * size])]
            p += 2 + n * size
        props[code] = kind, enabled, value, choices
    return props


def object_name(info):
    """File name from an ObjectInfo answer, reduced to harmless characters."""
    n = info[52] if len(info) > 52 else 0
    name = re.sub(r'[^A-Za-z0-9_.-]', '', info[53:53 + 2 * n].decode('utf-16-le', 'ignore')).lstrip('.')
    if name:
        return name
    raw = len(info) > 6 and struct.unpack_from('<H', info, 4)[0] == 0xb101
    return time.strftime('A6000_%Y%m%d_%H%M%S') + ('.ARW' if raw else '.JPG')


# ---------------------------------------------------------------- camera

class Camera:
    """One connected camera. All methods talk to it, so only one thread may use it at a time."""

    def __init__(self, usb):
        self.usb, self.ptp, self.props = usb, Ptp(usb), {}
        try:
            self.ptp.call(OPEN_SESSION, 1, accept=(ALREADY_OPEN,))
            self.ptp.call(SDIO_CONNECT, 1, 0, 0)
            self.ptp.call(SDIO_CONNECT, 2, 0, 0)
            for _ in range(20):
                if len(self.ptp.call(EXT_INFO, 0xc8)) > 2:
                    break
                time.sleep(0.1)
            self.ptp.call(SDIO_CONNECT, 3, 0, 0)
            self.refresh()
        except (Disconnected, PtpError):
            usb.reset()
            usb.dispose()
            raise

    def close(self):
        try:
            self.ptp.call(CLOSE_SESSION)
        except (Disconnected, PtpError):
            pass
        self.usb.dispose()

    def refresh(self):
        self.props.update(parse_props(self.ptp.call(ALL_PROPS)))

    def value(self, code, default=0):
        return self.props[code][2] if code in self.props else default

    def press(self, button, position):
        self.ptp.call(CONTROL, button, data=struct.pack('<H', position))

    def wait(self, done, seconds):
        end = time.monotonic() + seconds
        while True:
            self.refresh()
            if done():
                return True
            if time.monotonic() > end:
                return False
            time.sleep(0.05)

    def focus(self, on):
        self.press(HALF_PRESS, DOWN if on else UP)

    def lock_focus(self):
        """Movie mode: focus once and lock it there, or go back to AF-C if it is locked. The lock is the camera's manual focus:
        letting the button go ends its own lock at once, and holding it blocks ISO."""
        self.refresh()
        if not MODES.get(self.value(EXPOSURE_MODE), '').startswith('Movie'):
            raise Rejected('This works with the mode dial on Movie.')
        if self.value(FOCUS_MODE) == MF:
            return self.set(FOCUS_MODE, AF_C)
        try:
            self.focus(True)
            if not self.wait(lambda: self.value(FOCUS_STATE) in (2, 6), 4):
                raise Rejected('The camera found no focus. More light on your face helps.')
            self.set(FOCUS_MODE, MF)
        finally:                                    # never leave the button pressed
            self.focus(False)

    def shutter(self):
        self.refresh()                              # what the last poll saw may belong to an earlier press
        if MODES.get(self.value(EXPOSURE_MODE), '').startswith('Movie'):    # the camera would silently ignore it
            raise Rejected('The mode dial is on Movie. Turn it to another mode to take photos.')
        before = self.value(RAM_PHOTOS) & 0x7fff
        try:
            self.press(HALF_PRESS, DOWN)
            self.press(FULL_PRESS, DOWN)
            # Hold until the camera counts the photo: letting go earlier loses it (measured: 2 of 4 on an A6000)
            if not self.wait(lambda: self.value(RAM_PHOTOS) & 0x7fff > before, 3) and self.value(FOCUS_STATE) == 3:
                return 'The camera found no focus and may not have taken a photo.'
        finally:                                    # never leave the button pressed
            try:
                self.press(FULL_PRESS, UP)
            finally:
                self.press(HALF_PRESS, UP)

    def movie(self, on):
        self.refresh()
        if (self.value(RECORDING) == 1) == on:
            return
        self.press(MOVIE, DOWN if on else UP)
        if not self.wait(lambda: (self.value(RECORDING) == 1) == on, 3):
            if not on:                              # in case the camera treats the button as a toggle
                self.press(MOVIE, DOWN)
            self.press(MOVIE, UP)
            if not on and self.wait(lambda: self.value(RECORDING) != 1, 3):
                return
            raise Rejected('Recording did not start. Is there a memory card in the camera, and is its menu closed?'
                           if on else 'Recording did not stop. Press the MOVIE button on the camera.')

    def set(self, code, value):
        kind, enabled, _, choices = self.props.get(code, (0, 0, 0, []))
        if code not in CHOICES or value not in choices:
            raise Rejected('This setting is not available.')
        if not enabled and self.value(RAM_PHOTOS):  # the camera locks some settings until the photo is transferred
            raise Rejected('The last photo is still being transferred. Try again in a moment.')
        if not enabled:
            raise Rejected('%s cannot be changed in the current mode.' % CHOICES[code][0])
        self.ptp.call(SET_PROP, code, data=struct.pack('<' + TYPES[kind], value))
        self.wait(lambda: self.value(code) == value, 3)     # it takes about a second to settle

    def step(self, code, direction, gap=STEP_GAP, goal=None):
        if code not in STEPS or direction not in (1, -1):
            raise Rejected('This setting is not available.')
        self.ptp.call(CONTROL, code, data=struct.pack('<b', direction))
        # Steps closer together than this get lost in the camera (measured: 1 of 40 at 0.2 s, none at 0.3 s).
        # Held under the session lock, so quick clicks queue up. The next poll shows the new value.
        time.sleep(gap)
        if goal:                                    # the last of several: give the camera time to get there
            self.wait(lambda: STEPS[code][1](self.value(code)) == goal, 0.7)

    def photo(self):
        """-> (name, data) of the next finished photo, or None"""
        if self.value(RAM_PHOTOS) <= 0x8000:        # asking earlier crashes the camera
            return None
        name = object_name(self.ptp.call(GET_OBJECT_INFO, PHOTO))
        return name, self.ptp.call(GET_OBJECT, PHOTO)

    def settings(self):
        out = []
        for code, (label, text) in STEPS.items():
            if code in self.props:
                out.append({'code': code, 'label': label, 'text': text(self.value(code)),
                            'enabled': self.props[code][1] == 1})     # 2: display only
        for code, (label, names) in CHOICES.items():
            if code in self.props:
                _, enabled, value, choices = self.props[code]
                every = [c for c in choices if c in names or c == value]
                if value not in every:
                    every.insert(0, value)
                out.append({'code': code, 'label': label, 'value': value, 'enabled': bool(enabled),
                            'choices': [[c, names.get(c, 'Other (%#x)' % c)] for c in every]})
        return out


def find():
    """-> an A6000 in PC Remote mode"""
    import usb.core
    dev = usb.core.find(idVendor=SONY, idProduct=PC_REMOTE)
    if dev:
        try:
            return Camera(Usb(dev))
        except usb.core.USBError as e:
            if e.errno in (13, 16):                 # no access, busy
                raise Rejected('Another program is using the camera. Quit it, and the camera connects by itself.')
            raise
    raise Rejected('The camera is in the wrong USB mode. ' + HINT if usb.core.find(idVendor=SONY)
                   else 'No camera found. Is it switched on and connected by USB? ' + HINT)


# ---------------------------------------------------------------- setup: change the camera's firmware with a6000_hdmi.py

class Setup:
    """Runs a6000_hdmi.py as administrator, because macOS does not release the camera otherwise, and follows its output."""
    MODES = ('backup', 'patch', 'restore')
    PROMPT = 'Halfpress needs your password to talk to the camera in updater mode.'
    ASK = ['on run argv', 'do shell script (item 1 of argv) with prompt (item 2 of argv) with administrator privileges', 'end run']

    def __init__(self, support):
        self.backups, self.log = os.path.join(support, 'backup'), os.path.join(support, 'setup.log')
        self.process, self.mode, self.storage, self.error = None, None, False, ''
        self.lock = threading.RLock()
        # Did it end badly while this program was not running? Then the warning still counts.
        if not self.busy() and os.path.exists(self.log) and time.time() - os.path.getmtime(self.log) < 3600:
            self.mode = 'patch'
            if self.state()['result'] != 'halt':
                self.mode = None

    def busy(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                return True
            if not os.path.isdir(self.backups):
                return False
            folder = os.open(self.backups, os.O_RDONLY)     # the tool holds this lock: it goes on when this program ends
            try:
                fcntl.flock(folder, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return False
            except OSError:
                self.mode = self.mode or 'patch'                         # the log says which it really is
                return True
            finally:
                os.close(folder)

    def look(self):
        """Is a camera connected that the tool can talk to?"""
        import usb.core
        try:
            self.storage = usb.core.find(idVendor=SONY, idProduct=STORAGE) is not None
        except usb.core.USBError:
            self.storage = False

    def start(self, mode):
        if mode not in self.MODES:
            raise ValueError
        with self.lock:
            if self.busy():
                raise Rejected('The camera is being changed right now.')
            os.makedirs(self.backups, mode=0o700, exist_ok=True)
            if mode == 'backup' and shutil.disk_usage(self.backups).free < 1.5e9:
                raise Rejected('The backup needs 1.5 GB of free space on this Mac.')
            open(self.log, 'w').close()             # so that it belongs to the user, not to the administrator
            tool = [sys.executable, os.path.join(ROOT, 'a6000_hdmi.py'), mode, '--app', '--backups', self.backups]
            # caffeinate: a Mac that falls asleep would cut the connection. launchctl asuser: in Mass Storage mode the camera is a
            # removable volume to macOS, and only inside the user's login session can it ask whether Halfpress may use it.
            command = ('SUDO_UID=%d SUDO_GID=%d PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHONPATH=%s '
                       '/usr/bin/caffeinate -i /bin/launchctl asuser %d %s > %s 2>&1') % (
                os.getuid(), os.getgid(), shlex.quote(os.environ.get('PYTHONPATH', '')), os.getuid(), shlex.join(tool), shlex.quote(self.log))
            if os.environ.get('A6K_PMCA'):          # a simulated camera needs no administrator
                ask = ['/bin/sh', '-c', command + ' || { echo "($?)" >&2; exit 1; }']
            else:
                ask = ['/usr/bin/osascript', *(x for line in self.ASK for x in ('-e', line)), command, self.PROMPT]
            # A session of its own: it must go on if this program ends in the middle of writing
            self.process = subprocess.Popen(ask, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                            text=True, start_new_session=True)
            self.mode, self.error = mode, ''

    def state(self):
        with self.lock:
            busy, facts, text = self.busy(), {}, []         # busy first: once it is over, the log is complete
            if self.mode:
                with open(self.log, encoding='utf-8', errors='replace') as f:
                    for line in f.read().splitlines():
                        if line.startswith('@'):
                            try:
                                facts.update(json.loads(line[1:]))
                            except ValueError:              # half a line, the rest comes with the next look
                                pass
                        elif line.strip():
                            text.append(line.strip())
            if self.mode and not busy and 'result' not in facts:
                facts['result'] = self.guess(facts.get('step'))
            return {'busy': busy, 'mode': self.mode and facts.get('mode', self.mode), 'storage': self.storage, 'backup': self.saved(),
                    'text': '\n'.join(text[-6:]), **{k: facts.get(k) for k in ('step', 'done', 'total', 'result')}}

    def guess(self, step):
        """The result when the log has none, for example because the disk is full. In doubt, the camera must stay on."""
        if self.process and self.process.returncode == 0:
            return 'ok'
        if self.process and not self.error:
            self.error = self.process.stderr.read().strip() or '?'
        if step in ('write', 'verify') or self.error.endswith('(3)'):       # HALT in a6000_hdmi.py
            return 'halt'
        return 'cancelled' if self.error.endswith('(-128)') else 'failed'   # osascript's number for a closed password dialog

    def saved(self):
        """Is there a complete backup? The tool checks it in detail."""
        return os.path.isdir(self.backups) and any(
            os.path.exists(os.path.join(self.backups, name, 'nflasha15')) and not name.endswith('-incomplete') for name in os.listdir(self.backups))


# ---------------------------------------------------------------- session: connect, poll, save photos

class Session:
    def __init__(self, folder, support=None, connect=find):
        self.folder, self.connect = folder, connect
        self.lock, self.camera, self.previews, self.keeping = threading.Lock(), None, None, threading.Lock()
        self.few = threading.Semaphore(4)
        self.support, self.saved, self.version = support, {}, 1     # what the page keeps: looks, styles, tools
        if support:
            os.makedirs(os.path.join(support, 'luts'), exist_ok=True)
            try:
                with open(os.path.join(support, 'settings.json'), encoding='utf-8') as f:
                    self.saved = {k: v for k, v in json.load(f).items() if isinstance(v, (dict, list, str, int, float))}
            except FileNotFoundError:
                pass
            except (OSError, ValueError, AttributeError) as e:      # keep the unreadable file for a look, start fresh
                print('Settings cannot be read: %s' % e, file=sys.stderr)
                os.replace(os.path.join(support, 'settings.json'), os.path.join(support, 'settings-broken.json'))
        chosen = self.saved.get('folder')
        if folder is None:
            self.folder = chosen if isinstance(chosen, str) and os.path.isdir(chosen) else os.path.expanduser('~/Pictures/A6000')
            os.makedirs(self.folder, exist_ok=True)
        self.setup = Setup(support) if support and sys.platform == 'darwin' else None
        self.unsaved, self.files, self.message = [], [], 'Looking for the camera ...'
        self.left, self.every, self.due = 0, 0, 0       # interval shooting: photos left, seconds between, next one
        self.wearing, self.worn = threading.Lock(), None    # looks: one at a time, and the name of the last one

    def state(self):
        cam = self.camera
        out = {'connected': bool(cam), 'message': self.message, 'files': self.files, 'folder': self.folder, 'stored': self.version,
               'setup': self.setup and self.setup.state()}
        if not cam:
            return out
        return {**out,
                'settings': cam.settings(), 'battery': cam.value(BATTERY, -1),
                'mode': MODES.get(cam.value(EXPOSURE_MODE), 'Scene'), 'recording': cam.value(RECORDING) == 1,
                'focus': cam.value(FOCUS_STATE), 'waiting': cam.value(RAM_PHOTOS) > 0,
                'interval': {'left': self.left, 'every': self.every, 'next': max(0, round(self.due - time.monotonic()))}}

    def interval(self, count, every):
        """Take `count` photos, one every `every` seconds; 0 stops."""
        if type(count) is not int or type(every) is not int or not 0 <= count <= 9999 or not 2 <= every <= 3600:
            raise Rejected('Interval shooting takes up to 9999 photos, 2 seconds to 1 hour apart.')
        if count and not self.camera:
            raise Rejected('No camera connected.')
        self.left, self.every, self.due = count, every, time.monotonic()

    def tick(self):
        """The next photo of an interval, if it is time."""
        if self.left and self.camera and time.monotonic() >= self.due:
            self.due += self.every * max(1, (time.monotonic() - self.due) // self.every)    # never catch up in a burst
            try:
                self.run('shutter')
                self.left -= 1
            except Rejected as e:
                self.left, self.message = 0, 'Interval shooting stopped. %s' % e

    def current(self):
        """code -> what a look keeps of it, for everything that can be changed now"""
        cam = self.camera                           # the cable can come off at any time
        if not cam:
            raise Rejected('No camera connected.')
        return {s['code']: s['value'] if 'value' in s else s['text'] for s in cam.settings() if s['enabled']}

    def wear(self, name=None):
        """Set everything a saved look keeps. Without a name: the look after the one in use."""
        looks = {look['name']: {int(code): value for code, value in look['settings'].items()} for look in self.saved.get('looks', [])}
        if not self.camera:
            raise Rejected('No camera connected.')
        if not looks:
            raise Rejected('No look saved yet. Save one under Live, Looks.')
        if name is None:
            now, names = self.current(), list(looks)
            used = [n for n in names if all(now.get(code, value) == value for code, value in looks[n].items())]
            last = self.worn if self.worn in used else used[0] if used else names[-1]
            name = names[(names.index(last) + 1) % len(names)]
        if name not in looks:
            raise Rejected('This look is not there any more.')
        if not self.wearing.acquire(blocking=False):
            raise Rejected('Halfpress is still setting the last look.')
        try:
            for code, value in looks[name].items():
                if code in CHOICES and self.current().get(code, value) != value:
                    self.run('set', code, value)
            missed = [STEPS[code][0].lower() for code, text in looks[name].items() if code in STEPS and not self.reach(code, text)]
            self.worn = name
        finally:
            self.wearing.release()
        if missed:
            raise Rejected('%s is set, except %s. The camera did not reach it.' % (name, ' and '.join(missed)))

    def reach(self, code, text):
        """Step until the camera shows this value -> whether it did. All steps go out at once and the result is checked, because
        waiting for the camera after each one takes several times as long."""
        goal, last, same = steps(code, text), None, 0
        for _ in range(8):
            now = self.current().get(code, text)        # what cannot be changed in this mode counts as reached
            if now == text or goal is None:
                return now == text
            place = steps(code, now)
            if place is None:
                return False
            left = round(goal - place)
            if not left:                            # lenses round differently: f/1.7 where another says f/1.8
                return True
            same = same + 1 if now == last else 0
            if same == 2:                           # the end of the lens, or the camera does not listen
                return False
            last = now
            for n in range(abs(left), 0, -1):
                self.run('step', code, 1 if left > 0 else -1, FAST_GAP, text if n == 1 else None)
        return False

    def drop(self, error):
        if self.camera:
            self.camera.usb.reset()
            self.camera.usb.dispose()
        self.camera, self.message = None, 'Connection lost (%s). Trying again ...' % error

    def run(self, name, *args):
        """Run one camera action for the web page."""
        with self.lock:
            if not self.camera:
                raise Rejected('No camera connected.')
            try:
                self.message = getattr(self.camera, name)(*args) or ''
            except Disconnected as e:
                self.drop(e)
                raise Rejected(self.message)
            except PtpError as e:
                raise Rejected('Not possible right now: %s.' % e)

    def poll(self):
        with self.lock:
            if not self.camera:
                try:
                    self.camera, self.message = self.connect(), ''
                except Exception as e:              # also USB errors: show the reason and try again
                    self.message = str(e)
                    return
            try:
                self.camera.refresh()
                if self.message.startswith('Warning'):
                    self.message = ''
                photo = self.camera.photo()
                if photo:
                    self.unsaved.append(photo)
            except PtpError as e:
                if e.code != BUSY:                  # busy is normal during an exposure
                    self.message = 'Warning: %s.' % e
            except Disconnected as e:
                self.drop(e)
        self.save()

    def save(self):
        while self.unsaved:
            name, data = self.unsaved[0]
            try:
                self.files.insert(0, self.store(name, data))
            except OSError as e:                    # keep the photo: the camera has no other copy
                self.message = 'PHOTO NOT SAVED YET (%s). Free up space or check the folder %s. ' \
                               'Do not close this program.' % (e.strerror, self.folder)
                return
            del self.unsaved[0]
            if self.message.startswith('PHOTO NOT SAVED'):
                self.message = ''

    def store(self, name, data):
        base, ext = os.path.splitext(name)
        n = 1
        while os.path.exists(os.path.join(self.folder, name)):
            n += 1
            name = '%s_%d%s' % (base, n, ext)
        path = os.path.join(self.folder, name)
        try:
            with open(path + '.part', 'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.rename(path + '.part', path)
        except OSError:
            if os.path.exists(path + '.part'):
                os.remove(path + '.part')
            raise
        print('Saved %s (%.1f MB)' % (path, len(data) / 1e6), flush=True)
        return name

    def keep(self, changes):
        """Keep settings of the page across restarts; None removes one."""
        if not isinstance(changes, dict):
            raise ValueError
        with self.keeping:
            saved = {k: v for k, v in {**self.saved, **changes}.items() if v is not None}
            if self.support:
                target = os.path.join(self.support, 'settings.json')
                try:
                    with open(target + '.part', 'w', encoding='utf-8') as f:
                        json.dump(saved, f, ensure_ascii=False, indent=1)
                    os.replace(target + '.part', target)
                except OSError as e:
                    raise Rejected('The settings cannot be saved: %s' % e.strerror)
            self.saved, self.version = saved, self.version + 1

    def move(self, folder):
        """Save photos somewhere else from now on. Files that are there already stay where they are."""
        if not isinstance(folder, str) or not os.path.isabs(folder) or not os.path.isdir(folder):
            raise Rejected('This folder does not exist.')
        if not os.access(folder, os.W_OK):
            raise Rejected('This folder cannot be written to. Choose another one.')
        self.keep({'folder': folder})
        self.folder = folder

    def add(self, name, data, lut):
        """An edited picture into the photo folder, or a LUT into the app's own. -> the name it got"""
        stem, ending = os.path.splitext(os.path.basename(name))
        stem = re.sub(r'[^\w .()+-]', '_', stem).strip(' .')[:100]
        if not stem or ending.lower() != ('.cube' if lut else '.jpg'):
            raise ValueError
        if lut:
            if not re.search(rb'^\s*LUT_[13]D_SIZE\s+\d+', data, re.M):
                raise Rejected('%s is not a .cube LUT.' % name)
            folder = os.path.join(self.support, 'luts') if self.support else None
            if not folder:
                raise Rejected('LUTs cannot be saved here.')
        else:
            if data[:3] != b'\xff\xd8\xff':
                raise ValueError
            folder = self.folder
        for n in range(1, 10000):
            path = os.path.join(folder, stem + (' %d' % n if n > 1 else '') + ending.lower())
            try:
                with open(path, 'xb') as f:         # never overwrites
                    f.write(data)
                return os.path.basename(path)
            except FileExistsError:
                continue
            except OSError as e:                    # the disk is full: half a picture is worse than none
                if os.path.exists(path):
                    os.remove(path)
                raise Rejected('%s cannot be saved: %s' % (os.path.basename(path), e.strerror))
        raise Rejected('Too many files are called %s.' % stem)

    def luts(self):
        folder = self.support and os.path.join(self.support, 'luts')
        return sorted(n for n in os.listdir(folder) if n.endswith('.cube') and not n.startswith('.')) if folder else []

    def path(self, name):
        """A photo or movie in the folder -> its path, or None for anything else"""
        path = os.path.join(self.folder, name)
        if name == os.path.basename(name) and not name.startswith('.') and \
                os.path.splitext(name)[1].lower() in MEDIA and os.path.isfile(path):
            return path

    def library(self):
        out = []
        with os.scandir(self.folder) as entries:
            for e in entries:
                if not self.path(e.name):
                    continue
                out.append({'name': e.name, 'size': e.stat().st_size, 'time': e.stat().st_mtime})
        return sorted(out, key=lambda f: (-f['time'], f['name']))

    def preview(self, name, size):
        """A smaller JPEG of a photo, also of a RAW file. macOS makes it; elsewhere the original has to do."""
        source = self.path(name)
        if not source or not os.path.splitext(name)[1].lower() in ('.jpg', '.arw'):
            raise FileNotFoundError
        if sys.platform != 'darwin':
            return source
        if not self.previews:
            self.previews = tempfile.mkdtemp(prefix='a6000-')
        small = os.path.join(self.previews, '%d-%d-%s.jpg' % (size, os.stat(source).st_mtime_ns, name))
        if not os.path.exists(small):
            part = '%s.%d.jpg' % (small, threading.get_ident())
            with self.few:                          # a full library asks for many at once
                done = subprocess.run(['sips', '-s', 'format', 'jpeg', '-Z', str(size), source, '--out', part],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            if done.returncode or not os.path.exists(part):
                raise FileNotFoundError
            os.replace(part, small)
        return small

    def loop(self):
        while True:
            if not (self.setup and self.setup.busy()):      # leave the USB bus alone while the firmware is changed
                self.poll()
                self.tick()
                if self.setup and not self.camera:
                    self.setup.look()
            time.sleep(0.3 if self.camera else 2)

    def close(self):
        with self.lock:
            if self.camera:
                self.camera.close()
                self.camera = None
        if self.previews:
            shutil.rmtree(self.previews, ignore_errors=True)


# ---------------------------------------------------------------- web page

def server(session, port):
    camera = {'shutter': lambda q: ('shutter',), 'focus': lambda q: ('focus', q['on'] is True),
              'lock': lambda q: ('lock_focus',),
              'movie': lambda q: ('movie', q['on'] is True), 'set': lambda q: ('set', q['code'], q['value']),
              'step': lambda q: ('step', q['code'], q['direction'])}

    def reveal(name):
        path = session.path(name)
        if not path:
            raise Rejected('This file is not there any more.')
        if sys.platform == 'darwin':
            subprocess.run(['open', '-R', path])

    def setup(mode):
        if not session.setup:
            raise Rejected('This works on a Mac only.')
        if mode == 'show':
            subprocess.run(['open', session.setup.backups])
        else:
            session.setup.start(mode)

    def drop(name):
        if name not in session.luts():
            raise Rejected('This LUT is not there any more.')
        os.remove(os.path.join(session.support, 'luts', name))

    actions = {**{name: lambda q, call=call: session.run(*call(q)) for name, call in camera.items()},
               'interval': lambda q: session.interval(q['count'], q['every']), 'reveal': lambda q: reveal(str(q['name'])),
               'store': lambda q: session.keep(q), 'folder': lambda q: session.move(q['path']), 'droplut': lambda q: drop(str(q['name'])),
               'setup': lambda q: setup(q['mode']), 'wear': lambda q: session.wear(q['name'] if 'name' in q else None)}

    class Handler(http.server.BaseHTTPRequestHandler):
        def answer(self, status, body, kind='application/json'):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            for header in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'),
                           ('X-Frame-Options', 'DENY')):
                self.send_header(*header)
            self.end_headers()
            self.wfile.write(body)

        def file(self, path):
            """A whole file or the part asked for; Safari plays movies only in parts."""
            size, kind = os.path.getsize(path), MEDIA[os.path.splitext(path)[1].lower()]
            part = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
            start = int(part[1]) if part else 0
            end = min(int(part[2]) if part and part[2] else size - 1, size - 1)
            if part and start > end:
                return self.answer(416, {'error': 'no such part'})
            self.send_response(206 if part else 200)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(end - start + 1))
            self.send_header('Accept-Ranges', 'bytes')
            if part:
                self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
            self.end_headers()
            with open(path, 'rb') as f:
                f.seek(start)
                left = end - start + 1
                while left > 0 and (data := f.read(min(left, 1 << 18))):
                    try:
                        self.wfile.write(data)
                    except (BrokenPipeError, ConnectionResetError):
                        return                      # the player jumped somewhere else
                    left -= len(data)

        def local(self):
            """Other web sites must not be able to use the camera through the browser."""
            hosts = ['%s:%d' % (h, self.server.server_port) for h in ('127.0.0.1', 'localhost')]
            origin = self.headers.get('Origin')
            if self.headers.get('Host') in hosts and (not origin or origin in ['http://' + h for h in hosts]):
                return True
            self.answer(403, {'error': 'forbidden'})

        def do_GET(self):
            if not self.local():
                return
            path, _, query = self.path.partition('?')
            path = urllib.parse.unquote(path)
            if path == '/' or path.startswith('/ui/') and path[4:] in UI:
                name = path[4:] or 'index.html'
                with open(os.path.join(ROOT, 'ui', name), 'rb') as f:
                    self.answer(200, f.read(), UI[name])
            elif path.startswith('/media/') or path.startswith('/preview/'):
                if self.headers.get('Sec-Fetch-Site', 'none') not in ('none', 'same-origin'):
                    return self.answer(403, {'error': 'forbidden'})     # other sites must not embed the photos
                _, kind, name = path.split('/', 2)
                try:
                    if kind == 'media':
                        self.file(session.path(name))
                    else:
                        with open(session.preview(name, 2400 if query == 'large' else 560), 'rb') as f:
                            self.answer(200, f.read(), 'image/jpeg')
                except (OSError, TypeError, subprocess.TimeoutExpired):
                    self.answer(404, {'error': 'not found'})
            elif path == '/api/store':
                self.answer(200, {'saved': session.saved, 'luts': session.luts()})
            elif path.startswith('/lut/') and path[5:] in session.luts():
                with open(os.path.join(session.support, 'luts', path[5:]), 'rb') as f:
                    self.answer(200, f.read(), 'text/plain; charset=utf-8')
            elif path == '/api/library':
                try:
                    self.answer(200, session.library())
                except OSError as e:                    # for example on a drive that was unplugged
                    self.answer(409, {'error': 'The photo folder cannot be read: %s' % e.strerror})
            elif self.path in ('/docs/before.jpg', '/docs/after.jpg'):
                try:
                    with open(ROOT + self.path, 'rb') as f:
                        self.answer(200, f.read(), 'image/jpeg')
                except FileNotFoundError:
                    self.answer(404, {'error': 'not found'})
            elif self.path == '/api/state':
                self.answer(200, session.state())
            elif self.path == '/api/props':             # everything the camera reports, for bug reports
                cam = session.camera
                self.answer(200, {'%#x' % code: prop for code, prop in cam.props.copy().items()} if cam else {})
            else:
                self.answer(404, {'error': 'not found'})

        def do_POST(self):
            if not self.local():
                return
            try:
                kind, size = self.headers.get('Content-Type'), int(self.headers.get('Content-Length', 0))
                if kind in ('image/jpeg', 'application/x-cube') and self.path.startswith('/api/add?'):
                    if not 0 < size <= 80 << 20:
                        raise ValueError
                    name = urllib.parse.unquote(self.path.partition('?')[2])
                    return self.answer(200, {'name': session.add(name, self.rfile.read(size), kind != 'image/jpeg')})
                if kind != 'application/json' or not 0 <= size <= 4 << 20:
                    raise ValueError
                query = json.loads(self.rfile.read(size))
                action = actions[self.path.removeprefix('/api/')]
                action(query)
                self.answer(200, session.state())
            except (KeyError, TypeError, ValueError):
                self.answer(400, {'error': 'bad request'})
            except Rejected as e:
                self.answer(409, {'error': str(e)})

        def log_message(self, *args):
            pass

    class Server(http.server.ThreadingHTTPServer):
        request_queue_size = 64                     # a page of thumbnails arrives at once

    return Server(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--folder', help='where photos are saved (default: Pictures/A6000)')
    parser.add_argument('--port', type=int, default=6321)
    parser.add_argument('--no-browser', action='store_true', help='do not open the page')
    parser.add_argument('--exit-with-stdin', action='store_true', help=argparse.SUPPRESS)    # for the Mac app
    args = parser.parse_args()
    if sys.platform == 'darwin' and os.geteuid() == 0:
        sys.exit('Please run without sudo. Otherwise the photos would belong to the administrator.')
    try:
        import usb.backend.libusb1 as libusb
    except ImportError:
        sys.exit('pyusb is missing, see "Setup" in docs/terminal.md')
    paths = [os.path.join(ROOT, 'lib', 'libusb-1.0.dylib'), None, '/opt/homebrew/lib/libusb-1.0.dylib', '/usr/local/lib/libusb-1.0.dylib']
    if not any(libusb.get_backend(find_library=p and (lambda _, p=p: p)) for p in paths):
        sys.exit('libusb is missing, see "Setup" in docs/terminal.md')
    folder = args.folder and os.path.abspath(args.folder)
    if folder:
        os.makedirs(folder, exist_ok=True)
    support = os.path.expanduser('~/Library/Application Support/Halfpress' if sys.platform == 'darwin' else '~/.config/halfpress')
    session = Session(folder, support)
    folder = session.folder
    web = server(session, args.port)
    threading.Thread(target=session.loop, daemon=True).start()
    url = 'http://127.0.0.1:%d/' % args.port
    print('Photos are saved to %s\nOpen %s in Chrome or Safari. Stop with Ctrl-C.' % (folder, url), flush=True)
    if not args.no_browser and sys.platform == 'darwin':
        subprocess.run(['open', url])
    if args.exit_with_stdin:                        # the app is gone, however it ended: release the camera
        threading.Thread(target=lambda: (sys.stdin.buffer.read(), web.shutdown()), daemon=True).start()
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    session.close()
    if session.unsaved:
        sys.exit('WARNING: %d photos could not be saved.' % len(session.unsaved))


if __name__ == '__main__':
    main()
