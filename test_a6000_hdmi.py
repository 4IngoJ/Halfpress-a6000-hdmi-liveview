"""Error cases without a camera and without Sony's firmware: python3 test_a6000_hdmi.py"""
import contextlib
import io
import re

import a6000_hdmi as a


class Cam:
    """Fake camera. bad = number of writes that store garbage."""
    def __init__(self, flash, bad=0):
        self.flash, self.bad, self.tmp, self.writes = bytearray(flash), bad, b'', 0

    def _req(self, cmd, *args):
        return cmd

    def writeFile(self, path, f):
        assert path == a.TMP
        self.tmp = f.read()

    def readFile(self, path, f, size_cb=None):
        data = bytes(self.flash) if path == a.DEV else self.tmp
        if size_cb:
            size_cb(len(data))
        f.write(data)

    def interactiveShell(self, conn):
        cmd = conn.recv(4096).decode()
        m = re.match(r'dd if=(\S+) of=(\S+) bs=512 seek=(\d+) count=1 && sync;', cmd)
        if m:
            assert m[1] == a.TMP and m[2] == a.DEV and len(self.tmp) == 512
            at = int(m[3]) * 512
            self.flash[at:at + 512] = b'\xff' * 512 if self.bad > 0 else self.tmp
            self.bad -= 1
            self.writes += 1
        else:
            assert cmd.startswith('sync && echo 3')
        conn.sendall(b'A6K_END=0\n')


def run(flash, mode, bad=0, patch=a.PATCH, other=a.MENU):
    cam = Cam(flash, bad)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            result = a.work(cam, mode, orig, patch, other)
        except SystemExit:
            result = 'HALT'
    return result, bytes(cam.flash), cam.writes


image = bytearray(a.SIZE)
for offset, (old, _) in (a.PATCH | a.MENU).items():
    image[offset] = old
orig = bytes(image)
new = a.patched(orig, a.PATCH)
menu, both = a.patched(orig, a.MENU), a.patched(new, a.MENU)
START, END = 0x22b7200, 0x22b7400
changed = [i for i in range(START, END) if orig[i] != new[i]]
assert changed == list(a.PATCH) and orig[:START] == new[:START] and orig[END:] == new[END:]
image[0x5000000] ^= 1
other = bytes(image)
image = bytearray(orig)
image[START + 3] ^= 1
broken = bytes(image)

assert run(orig, 'check') == (True, orig, 0)
assert run(other, 'check') == (False, other, 0)
assert run(orig, 'patch') == (True, new, 1)
assert run(new, 'patch') == (True, new, 0)
assert run(new, 'restore') == (True, orig, 1)
assert run(other, 'patch') == (False, other, 0)         # other content: write nothing
assert run(other, 'restore') == (False, other, 0)
assert run(broken, 'patch') == (False, broken, 0)
assert run(broken, 'restore') == (True, orig, 1)        # only our sector is damaged: repair it
assert run(orig, 'patch', bad=1) == (False, orig, 2)    # bad write: original comes back
assert run(orig, 'patch', bad=2)[0] == 'HALT'           # twice: stop, leave the camera on

# the patch of a6000_crop.py is independent
assert run(menu, 'patch') == (True, both, 1)
assert run(both, 'restore') == (True, menu, 1)
assert run(new, 'patch', patch=a.MENU, other=a.PATCH) == (True, both, 1)
assert run(both, 'restore', patch=a.MENU, other=a.PATCH) == (True, new, 1)

guard = a.read_only(Cam(b''))
assert guard._req(b'PULL') == b'PULL'
for cmd in (b'PUSH', b'SHEL', b'BKWR', b'BKSY', b'BKDW', b'BKPR', b'AMNT', b'AUMT'):
    try:
        guard._req(cmd)
    except PermissionError:
        continue
    raise AssertionError('not blocked: %r' % cmd)
print('all cases OK')
