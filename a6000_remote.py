#!/usr/bin/env python3
"""Sony A6000 remote control: HDMI preview and USB control at the same time, in a local web page.

The camera must be set to MENU > Setup > USB Connection > PC Remote. Nothing on the camera is patched.
"""
import argparse
import http.server
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
SONY, PC_REMOTE = 0x054c, 0x094e                    # USB ids: Sony, A6000 in "PC Remote" mode
HINT = 'Set MENU > Setup > USB Connection to "PC Remote" and reconnect the USB cable.'

# PTP operations
OPEN_SESSION, CLOSE_SESSION, GET_OBJECT_INFO, GET_OBJECT = 0x1002, 0x1003, 0x1008, 0x1009
SDIO_CONNECT, EXT_INFO, SET_PROP, CONTROL, ALL_PROPS = 0x9201, 0x9202, 0x9205, 0x9207, 0x9209
OK, BUSY, ALREADY_OPEN = 0x2001, 0x2019, 0x201e
PHOTO = 0xffffc001                                  # the oldest photo waiting in the camera's RAM

# Properties and buttons
FOCUS_MODE, FOCUS_STATE, RAM_PHOTOS, RECORDING, BATTERY = 0x500a, 0xd213, 0xd215, 0xd21d, 0xd218
EXPOSURE_MODE = 0x500e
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
STEPS = {
    0xd20d: ('Shutter', fraction),
    0x5007: ('Aperture', lambda v: 'f/%g' % (v / 100) if 0 < v < 0xffff else '-'),
    0xd21e: ('ISO', iso),
    0x5010: ('Exposure comp.', lambda v: '%+.1f' % (v / 1000) if v else '0'),
}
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

    def shutter(self):
        if MODES.get(self.value(EXPOSURE_MODE), '').startswith('Movie'):    # the camera would silently ignore it
            raise Rejected('The mode dial is on Movie. Turn it to another mode to take photos.')
        try:
            self.press(HALF_PRESS, DOWN)
            self.press(FULL_PRESS, DOWN)
            if self.value(FOCUS_MODE) != 1:         # give autofocus a moment
                self.wait(lambda: self.value(FOCUS_STATE) in (2, 3, 6) or self.value(RAM_PHOTOS), 1)
                if self.value(FOCUS_STATE) == 3:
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

    def step(self, code, direction):
        if code not in STEPS or direction not in (1, -1):
            raise Rejected('This setting is not available.')
        self.ptp.call(CONTROL, code, data=struct.pack('<b', direction))
        # Steps closer together than this get lost in the camera (measured: 1 of 40 at 0.2 s, none at 0.3 s).
        # Held under the session lock, so quick clicks queue up. The next poll shows the new value.
        time.sleep(STEP_GAP)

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
        return Camera(Usb(dev))
    raise Rejected('The camera is in the wrong USB mode. ' + HINT if usb.core.find(idVendor=SONY)
                   else 'No camera found. Is it switched on and connected by USB? ' + HINT)


# ---------------------------------------------------------------- session: connect, poll, save photos

class Session:
    def __init__(self, folder, connect=find):
        self.folder, self.connect = folder, connect
        self.lock, self.camera = threading.Lock(), None
        self.unsaved, self.files, self.message = [], [], 'Looking for the camera ...'

    def state(self):
        cam = self.camera
        if not cam:
            return {'connected': False, 'message': self.message, 'files': self.files, 'folder': self.folder}
        return {'connected': True, 'message': self.message, 'files': self.files, 'folder': self.folder,
                'settings': cam.settings(), 'battery': cam.value(BATTERY, -1),
                'mode': MODES.get(cam.value(EXPOSURE_MODE), 'Scene'), 'recording': cam.value(RECORDING) == 1,
                'focus': cam.value(FOCUS_STATE), 'waiting': cam.value(RAM_PHOTOS) > 0}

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

    def loop(self):
        while True:
            self.poll()
            time.sleep(0.3 if self.camera else 2)

    def close(self):
        with self.lock:
            if self.camera:
                self.camera.close()
                self.camera = None


# ---------------------------------------------------------------- web page

def server(session, port):
    actions = {'shutter': lambda q: ('shutter',), 'focus': lambda q: ('focus', q['on'] is True),
               'movie': lambda q: ('movie', q['on'] is True), 'set': lambda q: ('set', q['code'], q['value']),
               'step': lambda q: ('step', q['code'], q['direction'])}

    class Handler(http.server.BaseHTTPRequestHandler):
        def answer(self, status, body, kind='application/json'):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            for header in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'),
                           ('X-Frame-Options', 'DENY')):
                self.send_header(*header)
            self.end_headers()
            self.wfile.write(body)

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
            if self.path.partition('?')[0] == '/':
                with open(os.path.join(ROOT, 'remote.html'), 'rb') as f:
                    self.answer(200, f.read(), 'text/html; charset=utf-8')
            elif self.path in ('/guide/camera.png', '/guide/ports.png', '/guide/dial.png'):   # optional, not in git
                try:
                    with open(ROOT + self.path, 'rb') as f:
                        self.answer(200, f.read(), 'image/png')
                except FileNotFoundError:
                    self.answer(404, {'error': 'not found'})
            elif self.path.startswith('/photo/'):        # playback: only JPEGs this run has saved
                name = self.path.removeprefix('/photo/')
                try:
                    if name not in session.files or not name.lower().endswith('.jpg'):
                        raise FileNotFoundError
                    with open(os.path.join(session.folder, name), 'rb') as f:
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
                if self.headers.get('Content-Type') != 'application/json':
                    raise ValueError
                query = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 1000)))
                call = actions[self.path.removeprefix('/api/')](query)
            except (KeyError, TypeError, ValueError):
                return self.answer(400, {'error': 'bad request'})
            try:
                session.run(*call)
                self.answer(200, session.state())
            except Rejected as e:
                self.answer(409, {'error': str(e)})

        def log_message(self, *args):
            pass

    return http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)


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
        sys.exit('pyusb is missing, see "Setup" in README.md')
    paths = [None, '/opt/homebrew/lib/libusb-1.0.dylib', '/usr/local/lib/libusb-1.0.dylib']
    if not any(libusb.get_backend(find_library=p and (lambda _, p=p: p)) for p in paths):
        sys.exit('libusb is missing, see "Setup" in README.md')
    folder = os.path.abspath(args.folder or os.path.expanduser('~/Pictures/A6000'))
    os.makedirs(folder, exist_ok=True)
    session = Session(folder)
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
