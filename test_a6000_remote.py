"""The remote control against a simulated camera: python3 test_a6000_remote.py

The simulation answers with real PTP packets. Property codes, types and values are those of a real A6000
(dump sony-a6000.txt in libgphoto2). Run with "serve" to open the web page with the simulated camera.
"""
import contextlib
import io
import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

import a6000_remote as a


# The values the real camera steps through (shutter as numerator << 16 | denominator)
SPEEDS = [1 << 16 | d for d in (4000, 3200, 2500, 2000, 1600, 1250, 1000, 800, 640, 500, 400, 320, 250, 200, 160, 125, 100, 80,
                                60, 50, 40, 30, 25, 20, 15, 13, 10)][::-1]
STOPS = [160, 180, 200, 220, 250, 280, 320, 350, 400, 450, 500, 560, 630, 710, 800, 900, 1000, 1100, 1300, 1400, 1600]


class FakeUsb(a.Usb):
    """Simulated A6000 at the level of USB transfers, so a.Usb.read() is tested as well."""
    error = OSError
    out, inp = 2, 0x81

    def __init__(self):
        self.dev, self.queue, self.buttons, self.log = self, [], {}, []
        self.photos, self.phase, self.broken, self.focus_result, self.card = [], 0, False, 2, True
        self.shots, self.hold_data = 0, None
        self.props = {                              # code: [type, enabled, value, choices or None for a range]
            0x5004: ['B', 1, 3, [2, 3, 16, 19]], 0x5005: ['H', 1, 2, [1, 2, 4, 32785, 32784, 6, 32769]],
            0x5007: ['H', 1, 500, None], 0x500a: ['H', 2, 2, [1, 2, 32772, 32773, 32774]],
            0x500b: ['H', 2, 1, [4, 1, 32770]], 0x500e: ['H', 0, 3, [1, 2, 3, 4, 32768]],
            0x5010: ['h', 1, 0, [t * 1000 + r for t in range(5) for r in (0, 300, 700)] + [-t * 1000 - r for t in range(5) for r in (0, 300, 700) if t or r]], 0x5013: ['H', 1, 1, [1, 2, 32773, 32772]],
            0xd203: ['B', 1, 1, [1, 2, 3]], 0xd20d: ['I', 1, 1 << 16 | 100, None], 0xd211: ['B', 0, 1, [1, 2]],
            0xd213: ['B', 1, 1, [1, 2, 3, 5, 6, 7]], 0xd215: ['H', 1, 0, None], 0xd218: ['b', 1, 67, None],
            0xd21d: ['B', 1, 0, [0, 1]], 0xd21e: ['I', 1, 0xffffff, [0xffffff, *(100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6400)]]}

    # the parts of pyusb that a.Usb uses
    def write(self, *args):
        if len(args) == 1:
            return a.Usb.write(self, args[0])
        if self.broken:
            raise OSError('unplugged')
        size, kind, code, tid = struct.unpack_from('<IHHI', args[1])
        assert size == len(args[1])
        if kind == 1:
            params = struct.unpack_from('<%dI' % ((size - 12) // 4), args[1], 12)
            if code in (a.SET_PROP, a.CONTROL):
                self.hold_data = params[0]
            else:
                self.reply(code, tid, params)
        else:
            getattr(self, 'on_set' if code == a.SET_PROP else 'on_control')(self.hold_data, args[1][12:])
            self.packet(3, a.OK, tid)

    def read(self, *args):
        if not args:
            return a.Usb.read(self)
        if self.broken:
            raise OSError('unplugged')
        assert self.queue, 'read without an answer'
        data = self.queue.pop(0)
        if len(data) > args[1]:
            self.queue.insert(0, data[args[1]:])
        return data[:args[1]]

    def reset(self):
        pass

    dispose = reset

    def packet(self, kind, code, tid, data=b''):
        self.queue.append(struct.pack('<IHHI', 12 + len(data), kind, code, tid) + data)
        if len(self.queue[-1]) % 512 == 0:
            self.queue.append(b'')                  # real devices end such transfers with an empty packet

    def reply(self, op, tid, params):
        data = None
        if op == a.SDIO_CONNECT:
            assert params[0] == self.phase + 1, 'wrong order'
            self.phase, data = params[0], bytes(8)
        elif op == a.EXT_INFO:
            assert self.phase == 2
            data = struct.pack('<HI', 0xc8, 0)
        elif op == a.ALL_PROPS:
            assert self.phase == 3
            self.expose()
            self.props[0xd215][2] = 0x8000 + len(self.photos) if self.photos else 0
            data = struct.pack('<II', len(self.props), 0) + b''.join(self.descriptor(*p) for p in self.props.items())
        elif op in (a.GET_OBJECT_INFO, a.GET_OBJECT):
            assert params == (a.PHOTO,) and self.photos, 'this would crash the camera'
            name, photo = self.photos[0]
            data = photo
            if op == a.GET_OBJECT:
                del self.photos[0]
            else:
                data = bytes(52) + bytes([len(name) + 1]) + (name + '\0').encode('utf-16-le') + bytes(3)
        if data is not None:
            self.packet(2, op, tid, data)
        self.packet(3, a.OK, tid)

    @staticmethod
    def descriptor(code, prop):
        fmt, enabled, value, choices = prop
        kind = {v: k for k, v in a.TYPES.items()}[fmt]
        out = struct.pack('<HHBB', code, kind, 0, enabled) + struct.pack('<2' + fmt, value, value)
        if choices is None:
            return out + b'\1' + struct.pack('<3' + fmt, 0, 1, 1)
        return out + b'\2' + struct.pack('<H%d%s' % (len(choices), fmt), len(choices), *choices)

    def expose(self):
        """Like the real camera, takes the photo a moment after the press, and none if the button is up again by then"""
        if not self.buttons.get(a.FULL_PRESS) or self.focus_result != 2:
            return
        self.delay -= 1
        if self.delay == 0:
            self.shots += 1
            kinds = {3: ['JPG'], 2: ['JPG'], 16: ['ARW'], 19: ['ARW', 'JPG']}[self.props[0x5004][2]]
            self.photos += [('DSC0%04d.%s' % (self.shots, k), k.encode() * 1500000) for k in kinds]

    def on_set(self, code, data):
        self.log.append((code, data))
        self.props[code][2] = struct.unpack('<' + self.props[code][0], data)[0]

    def on_control(self, code, data):
        if code in a.STEPS:
            n, prop = struct.unpack('b', data)[0], self.props[code]
            order = {0xd20d: SPEEDS, 0x5007: STOPS, 0xd21e: prop[3]}.get(code) or sorted(prop[3])
            prop[2] = order[max(0, min(len(order) - 1, order.index(prop[2]) + n))]
            return
        down = struct.unpack('<H', data)[0] == a.DOWN
        self.buttons[code] = down
        if code == a.HALF_PRESS:
            self.props[0xd213][2] = self.focus_result if down else 1
        if code == a.FULL_PRESS and down:
            self.delay = 3
        if code == a.MOVIE:
            self.props[0xd21d][2] = int(down and self.card)


def session(folder, usb, support=None):
    return a.Session(folder, support, connect=lambda: a.Camera(usb))


def rejected(function, *args):
    try:
        function(*args)
    except a.Rejected as e:
        return str(e)
    raise AssertionError('not rejected')


def test():
    a.time.sleep = lambda _: None                   # no waiting in the tests (Camera.wait still uses the clock)
    with tempfile.TemporaryDirectory() as folder:
        cam = FakeUsb()
        s = session(folder, cam)
        s.poll()
        state = s.state()
        text = {p['label']: p.get('text', p.get('value')) for p in state['settings']}
        assert state['connected'] and state['battery'] == 67 and state['mode'] == 'A'
        assert (text['Shutter'], text['Aperture'], text['ISO'], text['Exposure comp.']) == ('1/100', 'f/5', 'Auto', '0')

        # photos: full size, nothing overwritten, buttons released, several files per shot
        s.run('shutter')
        assert cam.buttons == {a.HALF_PRESS: False, a.FULL_PRESS: False}
        s.poll()
        with open(folder + '/DSC00001.JPG', 'rb') as f:
            assert f.read() == b'JPG' * 1500000
        cam.shots = 0
        s.run('set', 0x5004, 19)
        assert cam.log[-1] == (0x5004, b'\x13')
        s.run('shutter')
        s.poll()
        s.poll()
        assert sorted(os.listdir(folder)) == ['DSC00001.ARW', 'DSC00001.JPG', 'DSC00001_2.JPG']

        # continuous autofocus is in focus already, or the last photo is still in the camera: the button is held all the same
        for code, value in (0xd213, 6), (0xd215, 0x8001):
            shots, cam.props[code][2] = cam.shots, value
            if code == 0xd215:
                cam.photos.append(('OLD.JPG', b'JPG'))
            s.run('shutter')
            assert cam.shots == shots + 1
            while cam.photos:
                s.poll()
        for name in os.listdir(folder):
            if name not in ('DSC00001.ARW', 'DSC00001.JPG', 'DSC00001_2.JPG'):
                os.remove(os.path.join(folder, name))

        # no focus: message, no photo, buttons released
        cam.focus_result = 3
        s.run('shutter')
        assert 'no focus' in s.message and not any(cam.buttons.values())
        cam.focus_result = 2

        # mode dial on Movie: say so instead of doing nothing
        assert 'on Movie' in rejected(s.run, 'lock_focus')
        cam.props[0x500e][2] = 0x8051
        cam.props[0x500a][2] = 32772
        for after in 1, 32772, 1:                   # locks, goes back to AF-C, locks again
            s.run('lock_focus')
            assert cam.props[0x500a][2] == after and not cam.buttons[a.HALF_PRESS]
        cam.focus_result, now = 3, a.time.monotonic
        cam.props[0x500a][2] = 32772
        a.time.monotonic = lambda t=iter(range(0, 9999, 2)): next(t)        # does not wait four seconds
        assert 'no focus' in rejected(s.run, 'lock_focus') and cam.props[0x500a][2] == 32772 and not cam.buttons[a.HALF_PRESS]
        a.time.monotonic, cam.focus_result = now, 2
        s.poll()
        assert 'mode dial' in rejected(s.run, 'shutter')
        cam.props[0x500e][2] = 3
        s.poll()

        # settings: values without a name are not offered, except the current one
        cam.props[0x5013][3] += [33591, 34134, 0x9999]
        s.poll()
        drive = {p['label']: p for p in s.state()['settings']}['Drive mode']['choices']
        assert [33591, 'Bracket 0.3 EV, 3 photos'] in drive and [34134, 'Bracket 0.5 EV, 5 photos, one by one'] in drive
        assert 0x9999 not in dict(drive)
        pauses = []
        quiet, a.time.sleep = a.time.sleep, pauses.append
        s.run('step', 0xd21e, 1)
        s.run('step', 0x5010, -1)
        a.time.sleep = quiet
        assert pauses == [a.STEP_GAP] * 2                               # quick clicks are spaced, not lost
        assert cam.props[0xd21e][2] == 100 and cam.props[0x5010][2] == -300
        assert 'current mode' in rejected(s.run, 'set', 0xd211, 2)      # disabled by the camera
        s.camera.props[a.RAM_PHOTOS] = 4, 1, 0x8001, []
        assert 'transferred' in rejected(s.run, 'set', 0xd211, 2)
        s.poll()
        rejected(s.run, 'set', 0x5004, 99)
        rejected(s.run, 'set', 0xd218, 1)
        rejected(s.run, 'step', 0x5004, 1)

        # looks: set by name or one after the other, also when the lens rounds differently or ends early
        place = lambda code, *texts: [None if n is None else round(n) for n in (a.steps(code, t) for t in texts)]
        assert place(0xd21e, 'Auto', '100', '200', '400 NR') == [0, 1, 4, 7] and place(0x5010, '-3.3', '0', '+0.7') == [-10, 0, 2]
        assert place(0xd20d, 'Bulb', '-') == [None, None] and place(0x5007, '-') == [None]
        for code, order in (0xd20d, SPEEDS), (0x5007, STOPS):           # neighbours are one step apart, whatever the rounding
            texts = [a.STEPS[code][1](v) for v in order]
            assert all(round(a.steps(code, y) - a.steps(code, x)) == 1 for x, y in zip(texts, texts[1:])), code
        assert 'No look' in rejected(s.wear)
        looks = {'Day': {'53773': '1/100', '20487': 'f/5', '53790': 'Auto', '20485': 2}, 'Evening': {'53773': '1/50', '20487': 'f/2', '53790': '800', '20485': 4},
                 'Lens': {'20487': 'f/1.7'}}
        s.saved = {'looks': [{'name': n, 'settings': v} for n, v in looks.items()]}
        shown = lambda: [a.STEPS[c][1](cam.props[c][2]) for c in (0xd20d, 0x5007, 0xd21e)] + [cam.props[0x5005][2]]
        s.wear('Evening')
        assert shown() == ['1/50', 'f/2', '800', 4], shown()
        real, lost = cam.on_control, []
        def lossy(code, data):                                          # the camera misses a step now and then
            lost.append(code) if code in a.STEPS and len(lost) < 2 else real(code, data)
        cam.on_control = lossy
        s.wear('Day'), s.wear('Evening')
        assert shown() == ['1/50', 'f/2', '800', 4] and len(lost) == 2, shown()
        cam.on_control = real
        kept, s.camera = s.camera, None                                 # the cable comes off halfway
        for call in (s.current, lambda: s.reach(0xd21e, '800')):
            try:
                call()
                assert False, 'must be rejected'
            except a.Rejected as e:
                assert 'No camera' in str(e)
        s.camera = kept
        s.wear('Lens')
        assert shown()[1] in ('f/1.6', 'f/1.8') and s.worn == 'Lens'    # the two it has around f/1.7
        s.wear()                                                        # after the last one comes the first
        assert shown() == ['1/100', 'f/5', 'Auto', 2] and s.worn == 'Day'
        cam.props[0xd20d][1] = 2                                        # mode A: the camera sets the shutter itself
        s.poll()
        s.wear()
        assert shown() == ['1/100', 'f/2', '800', 4] and s.worn == 'Evening'
        cam.props[0xd20d][1] = 1
        s.poll()
        s.saved['looks'].append({'name': 'Wide', 'settings': {'20487': 'f/1.2'}})
        clock, a.time.monotonic = a.time.monotonic, iter(range(10000)).__next__
        assert rejected(s.wear, 'Wide') == 'Wide is set, except aperture. The camera did not reach it.' and shown()[1] == 'f/1.6'
        a.time.monotonic = clock
        assert 'not there' in rejected(s.wear, 'Gone')
        with s.wearing:
            assert 'still' in rejected(s.wear)

        # movie
        s.run('movie', True)
        assert s.state()['recording']
        s.run('movie', False)
        assert not s.state()['recording']
        cam.card = False
        clock, a.time.monotonic = a.time.monotonic, iter(range(1000)).__next__
        assert 'memory card' in rejected(s.run, 'movie', True) and not cam.buttons[a.MOVIE]
        a.time.monotonic = clock

        # a photo that cannot be saved is kept
        s.run('shutter')
        s.folder = folder + '/missing'
        s.poll()
        assert 'NOT SAVED' in s.message and s.unsaved
        s.folder = folder
        while s.unsaved or cam.photos:
            s.poll()
        assert s.message == '' and len(os.listdir(folder)) == 5

        # interval shooting: one photo when it is due, never a burst to catch up, stops by itself
        rejected(s.interval, 3, 1), rejected(s.interval, True, 5), rejected(s.interval, 10000, 5)
        shots = cam.shots
        s.interval(2, 5)
        s.tick(), s.tick()
        assert cam.shots == shots + 1 and s.state()['interval']['left'] == 1 and s.state()['interval']['next'] == 5
        s.due -= 60
        s.tick(), s.tick()
        assert cam.shots == shots + 2 and s.left == 0
        for _ in range(2):
            s.poll()

        # cable unplugged and connected again
        cam.broken = True
        s.poll()
        assert not s.state()['connected'] and 'lost' in s.message
        rejected(s.run, 'shutter')
        cam.broken, cam.phase, cam.queue = False, 0, []
        s.poll()
        assert s.state()['connected']

        assert a.object_name(bytes(52) + b'\x0c' + '../../x.JPG\0'.encode('utf-16-le')) == 'x.JPG'
        assert [a.fraction(v) for v in (1 << 16 | 4000, 300 << 16 | 10, 4 << 16 | 10, 0)] == ['1/4000', '30"', '0.4"', 'Bulb']

        # web interface: works from its own page only
        web = a.server(s, 0)
        threading.Thread(target=web.serve_forever, daemon=True).start()

        def http(path, data=None, **headers):
            headers = {k.replace('_', '-'): v for k, v in headers.items()}
            url = 'http://127.0.0.1:%d%s' % (web.server_port, path)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data, headers)) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()
        kind = 'application/json'
        assert http('/?menu')[0] == 200 and http('/guide/../a6000_remote.py')[0] == 404
        assert http('/')[0] == 200 and json.loads(http('/api/state')[1])['connected']
        for name in ('a.JPG', 'b.ARW', 'c.mov', 'notes.txt', '.hidden.JPG'):     # the library shows photos and movies only
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(b'0123456789')
        names = [f['name'] for f in json.loads(http('/api/library')[1])]
        assert {'a.JPG', 'b.ARW', 'c.mov'} < set(names) and not {'notes.txt', '.hidden.JPG'} & set(names)
        assert http('/media/a.JPG') == (200, b'0123456789')
        assert http('/media/c.mov', Range='bytes=2-4') == (206, b'234') and http('/media/c.mov', Range='bytes=7-') == (206, b'789')
        assert http('/media/c.mov', Range='bytes=10-')[0] == 416
        for name in ('notes.txt', '.hidden.JPG', 'gone.JPG', '../a.JPG', '..%2Fa.JPG', '%2Fetc%2Fhosts', ''):
            assert http('/media/' + name)[0] == http('/preview/' + name)[0] == 404, name
        assert http('/media/a.JPG', Host='example.com')[0] == http('/media/a.JPG', Sec_Fetch_Site='cross-site')[0] == 403
        for used in re.findall(r'(?:src|href)="(/ui/[^"]+)"', http('/')[1].decode()):       # everything the page asks for
            assert http(used)[0] == 200, used
        assert http('/ui/app.js')[0] == 200 and http('/ui/../a6000_remote.py')[0] == http('/ui/')[0] == 404
        # settings, LUTs and edited pictures
        cube, jpeg = b'TITLE "x"\nLUT_3D_SIZE 2\n' + b'0 0 0\n' * 8, b'\xff\xd8\xff rest'
        with tempfile.TemporaryDirectory() as support:
            s.support = support
            os.mkdir(support + '/luts')
            assert http('/api/store', b'{"looks": [1], "view": {"grid": true}}', Content_Type=kind)[0] == 200
            assert http('/api/store', b'{"view": null}', Content_Type=kind)[0] == 200 and http('/api/store', b'[1]', Content_Type=kind)[0] == 400
            assert json.loads(http('/api/store')[1])['saved'] == {'looks': [1]} == a.Session(folder, support).saved
            assert json.loads(http('/api/add?My%20Film.cube', cube, Content_Type='application/x-cube')[1])['name'] == 'My Film.cube'
            assert http('/lut/My%20Film.cube') == (200, cube) and http('/lut/..%2Fsettings.json')[0] == 404
            assert http('/api/add?x.cube', b'no lut', Content_Type='application/x-cube')[0] == 409
            assert http('/api/droplut', b'{"name": "../settings.json"}', Content_Type=kind)[0] == 409
            assert http('/api/droplut', b'{"name": "My Film.cube"}', Content_Type=kind)[0] == 200 and s.luts() == []
            assert [json.loads(http('/api/add?a%20edit.jpg', jpeg, Content_Type='image/jpeg')[1])['name'] for _ in (1, 2)] == ['a edit.jpg', 'a edit 2.jpg']
            assert json.loads(http('/api/add?../../x.jpg', jpeg, Content_Type='image/jpeg')[1])['name'] == 'x.jpg' and os.path.exists(folder + '/x.jpg')
            for bad in ('a.html', '.jpg', 'a.cube'):
                assert http('/api/add?' + bad, jpeg, Content_Type='image/jpeg')[0] == 400
            assert http('/api/add?b.jpg', b'<html>', Content_Type='image/jpeg')[0] == 400
            assert http('/api/add?b.jpg', jpeg, Content_Type='image/jpeg', Origin='http://evil.example')[0] == 403
            s.folder = support + '/unplugged'
            assert http('/api/library')[0] == http('/api/add?b.jpg', jpeg, Content_Type='image/jpeg')[0] == 409
            s.folder = folder
            assert http('/api/folder', b'{"path": "relative"}', Content_Type=kind)[0] == 409
            assert http('/api/folder', json.dumps({'path': support}).encode(), Content_Type=kind)[0] == 200 and s.folder == support
            assert a.Session(None, support).folder == support                                   # remembered
            with open(support + '/settings.json', 'w') as f:
                f.write('{broken')
            assert a.Session(folder, support).saved == {} and os.path.exists(support + '/settings-broken.json')
            s.folder, s.support = folder, None
        assert http('/api/reveal', b'{"name": "../x.JPG"}', Content_Type=kind)[0] == 409
        assert http('/api/focus', b'{"on": true}', Content_Type=kind)[0] == 200 and cam.buttons[a.HALF_PRESS]
        assert http('/api/set', b'{"code": 53777, "value": 2}', Content_Type=kind)[0] == 409
        for bad in (b'', b'[]', b'{}', b'x'):
            assert http('/api/focus', bad, Content_Type=kind)[0] == 400
        assert http('/api/shutter', b'{}', Content_Type='text/plain')[0] == 400
        assert http('/api/shutter', b'{}', Content_Type=kind, Origin='https://example.com')[0] == 403
        assert http('/api/state', Host='example.com')[0] == 403
        assert http('/api/close', b'{}', Content_Type=kind)[0] == 400
        web.shutdown()
    print('all cases OK')


if __name__ == '__main__':
    if sys.argv[1:2] == ['serve']:                  # optional second argument: the port
        port = int(sys.argv[2]) if sys.argv[2:] else 6321
        simulated = session(sys.argv[3] if sys.argv[3:] else tempfile.mkdtemp(), FakeUsb(), tempfile.mkdtemp())     # third: photo folder
        threading.Thread(target=simulated.loop, daemon=True).start()
        print('http://127.0.0.1:%d/' % port, flush=True)
        a.server(simulated, port).serve_forever()
    with contextlib.redirect_stdout(io.StringIO()) as output:
        test()
    print(output.getvalue().splitlines()[-1])
