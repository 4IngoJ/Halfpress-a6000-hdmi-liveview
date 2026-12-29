"""A simulated A6000 for a6000_hdmi.py, without Sony's firmware: A6K_PMCA=testcam. The "flash" is the file $TESTCAM.

$TESTCAM_FAULT: "model", "bad1" (one write stores garbage), "bad2" (every write does), "none" (no camera connected), "denied" (macOS
refuses the USB access), "timeout" (nobody presses OK on the camera), "part" (one partition cannot be read)
$TESTCAM_SLOW: seconds per 100 MB, to watch the app's progress
"""
import hashlib
import os
import re
import sys
import time
import types

tool = sys.modules['__main__']
flash, fault, slow = os.environ['TESTCAM'], os.environ.get('TESTCAM_FAULT', ''), float(os.environ.get('TESTCAM_SLOW', 0))
original = bytearray(tool.SIZE)
for offset, (old, _) in tool.PATCH.items():
    original[offset] = old
tool.FW_SHA256 = hashlib.sha256(original[:tool.FW_SIZE]).hexdigest()
if not os.path.exists(flash):
    with open(flash, 'wb') as f:
        f.write(original)


class Backend:
    def __init__(self, _device):
        self.tmp, self.writes = b'', 0

    def start(self):
        pass

    stop = start

    def _req(self, cmd, *_args):
        return cmd

    def writeFile(self, path, f):
        self._req(b'PUSH')
        assert path == tool.TMP
        self.tmp = f.read()

    def readFile(self, path, f, size_cb=None):
        self._req(b'PULL')
        if fault == 'part' and path == '/dev/nflasha3':
            raise IOError('read error')
        if path == tool.TMP:
            data = self.tmp
        elif path == tool.DEV:
            with open(flash, 'rb') as g:
                data = g.read()
        else:
            data = b'x' * ((tool.PARTS.get(int(re.sub(r'\D', '', path) or 0)) or 1) * tool.MB)
        if size_cb:
            size_cb(len(data))
        for i in range(0, len(data), tool.MB):
            time.sleep(slow / 100)
            f.write(data[i:i + tool.MB])

    def readMemory(self, _offset, size, f):
        f.write(b'x' * size)

    def readBootloader(self):
        yield b'x' * 512

    def interactiveShell(self, conn):
        self._req(b'SHEL')
        m = re.match(r'dd if=\S+ of=\S+ bs=512 seek=(\d+) count=1', conn.recv(4096).decode())
        if m:
            self.writes += 1
            bad = fault == 'bad2' or (fault == 'bad1' and self.writes == 1)
            with open(flash, 'r+b') as g:
                g.seek(int(m[1]) * 512)
                g.write(b'\xff' * 512 if bad else self.tmp)
        conn.sendall(b'A6K_END=0\n')


class Properties:
    def __init__(self, _backend):
        pass

    def getProps(self):
        return [('model', 'Model', 'ILCE-7' if fault == 'model' else tool.MODEL), ('fw', 'Firmware version', tool.FIRMWARE),
                ('serial', 'Serial number', os.environ.get('TESTCAM_SERIAL', '1234567'))]


def updater(driverName, complete):
    if fault == 'none':
        return print('No devices found. Ensure your camera is connected.')
    if fault == 'denied':           # as pyusb and Sony-PMCA-RE report it
        try:
            error = OSError('Other error')
            error.backend_error_code = -99
            raise error
        except OSError:
            raise Exception()
    sys.modules['pmca.commands.usb'].range(60)
    if fault == 'timeout':
        return print('Operation timed out.')
    time.sleep(slow / 5)
    complete(None)


for name, content in {'commands': {}, 'commands.usb': {'updaterShellCommand': updater}, 'platform': {'PropertyInterface': Properties},
                      'platform.backend': {}, 'platform.backend.usb': {'UsbPlatformBackend': Backend}}.items():
    module = types.ModuleType('pmca.' + name)
    module.__dict__.update(content)
    sys.modules['pmca.' + name] = module
sys.modules['pmca.commands'].usb = sys.modules['pmca.commands.usb']
