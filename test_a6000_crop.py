"""Error cases without a camera and without Sony's firmware: python3 test_a6000_crop.py"""
import contextlib
import io
import struct

import a6000_crop as c
import a6000_hdmi as h


class Cam:
    """Fake camera: menu state, two copies of the settings. bad = number of syncs that store garbage."""
    def __init__(self, props, menu, bad=0, other=False):
        self.copies, self.mem = [dict(props), dict(props)], dict(props)
        self.menu, self.bad, self.other, self.log = menu, bad, other, []

    def writeBackup(self, i, data):
        assert len(data) == len(self.mem[i])
        self.mem[i] = data

    def getBackupData(self):
        return dict(self.mem)

    def syncBackup(self):
        self.log.append('settings')
        self.copies = [dict(self.mem), dict(self.mem)]
        if self.bad > 0:
            self.copies[1][0x502b9] = b'garbage!'
        self.bad -= 1


def menu_work(cam, mode, orig, patch, other):
    assert patch is h.MENU and other is h.PATCH
    if cam.other or mode == 'check':
        return not cam.other
    want = mode == 'patch'
    if cam.menu != want:
        cam.menu = want
        cam.log.append('menu')
    return True


c.hdmi.work = menu_work
c.parse = dict
c.read_settings = lambda cam: [dict(copy) for copy in cam.copies]

old = {0x0: b'other', c.FORMAT: b'\1'}
for z in range(3):
    for i, slot in enumerate(c.SLOTS):
        w, height = {'3:2': (6000, 4000), '16:9': (6000, 3376)}.get(slot, (0, 0))
        old[c.SIZE[z] + i] = struct.pack('<HHI', w, height, w * height)
        old[c.ASPECT[z] + i] = struct.pack('<HH', w or 4, height or 3)
        for k in range(6):
            old[c.TARGET[z][i] + k] = struct.pack('<I', 9000 if w and k > 1 else 0)
new = c.entries(old.__getitem__)
want = old | new
assert len(new) == 36 and struct.unpack('<HHI', new[0x502bd]) == (6000, 2208, 6000 * 2208)
ours = {i: old[i] for i in new}
part = old | dict(list(new.items())[:9])
foreign = old | {0x502b9: b'whatever'}


def run(props, menu, mode, **kwargs):
    cam = Cam(props, menu, **kwargs)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            result = c.work(cam, mode, b'', ours, new)
        except SystemExit:
            result = 'HALT'
    return result, cam.menu, cam.copies, cam.log


# Saving also writes values that differ only in memory, as on a real camera: no reason to stop.
# Status values may even change in between. Any other change is an error, but no reason to leave the camera hanging.
for i, late, expected in ((0x0, False, True), (0x51000f, True, True), (0x0, True, False)):
    cam = Cam(old | {0x51000f: b'\2'}, False)
    if late:
        cam.getBackupData = lambda data=dict(cam.mem): data
    cam.mem[i] = b'later'
    with contextlib.redirect_stdout(io.StringIO()):
        assert c.work(cam, 'install', b'', ours, new) == expected == cam.menu
    assert cam.copies == [(want if expected else old) | {0x51000f: b'\2'} | {i: b'later'}] * 2

both = lambda props: [props, props]
assert run(old, False, 'install') == (True, True, both(want), ['settings', 'menu'])     # settings first
assert run(want, True, 'restore') == (True, False, both(old), ['menu', 'settings'])     # settings last
assert run(want, True, 'install') == (True, True, both(want), [])
assert run(old, False, 'restore') == (True, False, both(old), [])
assert run(part, False, 'install') == (True, True, both(want), ['settings', 'menu'])    # interrupted before
assert run(part, True, 'restore') == (True, False, both(old), ['menu', 'settings'])
for mode in ('check', 'install', 'restore'):                                            # unknown: write nothing
    assert run(foreign, False, mode) == (False, False, both(foreign), [])
    assert run(old, False, mode, other=True) == (False, False, both(old), [])
chosen = want | {c.FORMAT: b'\0'}                                                       # 4:3 is selected
assert run(chosen, True, 'restore') == (False, True, both(chosen), [])
assert run(old, False, 'install', bad=1) == (False, False, both(old), ['settings'] * 2)  # bad write: undone
assert run(old, False, 'install', bad=2)[0] == 'HALT'
try:
    c.entries(want.__getitem__)
except ValueError:
    print('all cases OK')
else:
    raise AssertionError('a changed backup was accepted')
