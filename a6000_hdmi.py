#!/usr/bin/env python3
"""Sony A6000 (firmware 3.21): show the live view instead of playback when HDMI is connected.

  backup    read the camera's flash to ./backup (required before patching)
  check     read only: is the camera original or patched?
  patch     write the 2-byte patch, read everything back, undo it if anything differs
  restore   write the original bytes back
"""
import argparse
import glob
import hashlib
import io
import os
import signal
import socket
import sys
import threading
import time
import warnings

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
warnings.filterwarnings('ignore', category=SyntaxWarning)         # old regex strings in Sony-PMCA-RE
# A6K_PMCA points at a Sony-PMCA-RE checkout with the emulator's "socket" driver (see docs/how-it-works.md)
EMULATOR = os.environ.get('A6K_PMCA')
sys.path.insert(0, EMULATOR or os.path.join(ROOT, 'vendor', 'Sony-PMCA-RE'))

MODEL, FIRMWARE = 'ILCE-6000', '3.21'
MB = 1024 * 1024
DEV, SIZE = '/dev/nflasha15', 100 * MB
# The part of nflasha15 that Sony's 3.21 updater writes. The rest differs from camera to camera.
FW_SIZE = 84042977
FW_SHA256 = 'e3530a89b8bd24813ab790ec33a429f06e22b4d3b0c5d140fbffbfcd115871f4'
PATCH = {0x22b720c: (0x73, 0x0e), 0x22b720d: (0xb9, 0xe0)}      # offset: (original, patched), all in one sector
MENU = {0x3274543: (0x23, 0x00), 0x3274544: (0xb9, 0xbf)}       # the patch of a6000_crop.py, may be there too
TMP = '/tmp_updater/a6k_sector'                                 # RAM, the only writable place in updater mode
MARK = 'A6K_END'

# partition: size in MB from Sony's mount.conf (small and irreplaceable data first)
PARTS = {2: 13, 4: 10, 1: 6, 6: 5, 7: 4, 23: 1, 18: 20, 3: 30, 5: 60, 15: 100, 16: None, 17: None, 11: 6}
READ_ONLY = {b'TEST', b'PULL', b'BLDR', b'RMEM', b'BKRD', b'BKST', b'BKDA', b'EXIT'}


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


# ---------------------------------------------------------------- backup

def read_only(backend):
    """Refuse every camera command that could change something."""
    send = backend._req

    def guarded(cmd, *args, **kwargs):
        if cmd not in READ_ONLY:
            raise PermissionError('blocked write command: %r' % cmd)
        return send(cmd, *args, **kwargs)
    backend._req = guarded
    return backend


def save(out, name, fill, expected=None):
    path, start = os.path.join(out, name), time.time()
    with open(path + '.part', 'wb') as f:
        announced = fill(f)
    size = os.path.getsize(path + '.part')
    if size == 0 or (announced and announced != size) or (expected and expected != size):
        raise IOError('incomplete: %s bytes, announced %s, expected %s' % (size, announced, expected))
    os.rename(path + '.part', path)
    with open(os.path.join(out, 'SHA256SUMS'), 'a') as f:
        f.write('%s  %s\n' % (sha256(path), name))
    print('  OK %-12s %7.1f MB  %4.0f s' % (name, size / MB, time.time() - start), flush=True)


def backup(backend, props):
    read_only(backend)
    out = os.path.join(ROOT, 'backup', time.strftime('a6000-%Y%m%d-%H%M%S'))
    os.makedirs(out, mode=0o700)
    failed = []

    def step(name, fill, expected=None):
        try:
            save(out, name, fill, expected)
        except Exception as e:
            failed.append(name)
            print('  FAILED %s: %s' % (name, e), flush=True)

    def pull(remote):
        def fill(f):
            size = []
            backend.readFile(remote, f, size.append)
            return size[0]
        return fill

    print('Reading the camera to %s' % out, flush=True)
    try:
        with open(os.path.join(out, 'info.txt'), 'w') as f:
            f.writelines('%s: %s\n' % p for p in props.items())
        step('Backup.bin', pull('/setting/Backup.bin'))
        for n, mb in PARTS.items():
            step('nflasha%d' % n, pull('/dev/nflasha%d' % n), mb and mb * MB)
        step('nflasha', pull('/dev/nflasha'))
        # Not needed to restore, and a failed read here can end the connection: keep these last
        try:
            for i, data in enumerate(backend.readBootloader(), 1):
                step('boot%d' % i, lambda f, d=data: f.write(d))
        except Exception as e:
            failed.append('bootloader')
            print('  FAILED bootloader: %s' % e, flush=True)
        step('bootrom', lambda f: backend.readMemory(0xffff0000, 0x6000, f), 0x6000)
    finally:
        if 'SUDO_UID' in os.environ:
            for p in [os.path.dirname(out), out] + glob.glob(os.path.join(out, '*')):
                os.chown(p, int(os.environ['SUDO_UID']), int(os.environ['SUDO_GID']))
    if failed:
        print('Not readable: %s' % ', '.join(failed))
    if 'nflasha15' in failed:
        return False
    load(out)
    print('The backup is good enough to patch and restore. Keep a copy, do not share it (serial number, settings).')
    return True


# ---------------------------------------------------------------- patch

def patched(orig, patch):
    new = bytearray(orig)
    for offset, (old, value) in patch.items():
        if new[offset] != old:
            raise ValueError('unexpected byte at %#x' % offset)
        new[offset] = value
    return bytes(new)


def find_backup():
    found = [p for p in glob.glob(os.path.join(ROOT, 'backup', '*')) if os.path.exists(p + '/nflasha15')]
    if len(found) != 1:
        raise ValueError('Found %d backups in ./backup. Run "backup" first or choose one with --backup DIR.' % len(found))
    return found[0]


def sums(path):
    with open(os.path.join(path, 'SHA256SUMS')) as f:
        return {name: digest for digest, name in (line.split() for line in f)}


def load(path=None):
    """-> original image, only from an undamaged backup of an unpatched 3.21."""
    path = path or find_backup()
    with open(os.path.join(path, 'nflasha15'), 'rb') as f:
        orig = f.read()
    if len(orig) != SIZE or hashlib.sha256(orig).hexdigest() != sums(path).get('nflasha15'):
        raise ValueError('The backup of nflasha15 is damaged.')
    if hashlib.sha256(orig[:FW_SIZE]).hexdigest() != FW_SHA256:
        raise ValueError('The backup is not an unmodified firmware %s. Nothing will be written.' % FIRMWARE)
    return orig


def shell(backend, command):
    """Run one command in the updater shell; raise unless it exits with 0."""
    ours, theirs = socket.socketpair()
    errors = []

    def pump():
        try:
            backend.interactiveShell(theirs)
        except Exception as e:
            errors.append(e)
        finally:
            theirs.close()
    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    ours.settimeout(60)
    out = b''
    try:
        ours.sendall(('%s; echo %s=$?; exit\n' % (command, MARK)).encode())
        while True:
            data = ours.recv(4096)
            if not data:
                break
            out += data
    finally:
        ours.close()
        thread.join(60)
    if errors:
        raise errors[0]
    if MARK + '=0' not in out.decode('latin1'):
        raise IOError('command failed: ' + out.decode('latin1'))


def read_all(backend):
    shell(backend, 'sync && echo 3 > /proc/sys/vm/drop_caches')     # read from flash, not from the cache
    f, size = io.BytesIO(), []
    backend.readFile(DEV, f, size.append)
    if size != [SIZE] or len(f.getvalue()) != SIZE:
        raise IOError('incomplete read: %d bytes' % len(f.getvalue()))
    return f.getvalue()


def write_sector(backend, image, sector):
    data, f = image[sector * 512:sector * 512 + 512], io.BytesIO()
    backend.writeFile(TMP, io.BytesIO(data))
    backend.readFile(TMP, f)
    if f.getvalue() != data:
        raise IOError('transfer error, nothing written')
    shell(backend, 'dd if=%s of=%s bs=512 seek=%d count=1 && sync' % (TMP, DEV, sector))


def work(backend, mode, orig, patch=PATCH, other=MENU):
    """Install, remove or check one patch. The other one stays as it is."""
    print('Reading the camera (100 MB) ...', flush=True)
    now = read_all(backend)
    if all(now[offset] == value for offset, (_, value) in other.items()):
        orig = patched(orig, other)
    new, sector = patched(orig, patch), min(patch) // 512
    start, end = sector * 512, sector * 512 + 512
    state = 'original' if now == orig else 'patched' if now == new else 'unknown'
    print('State: ' + state, flush=True)
    if mode == 'check':
        return state != 'unknown'
    if state == 'unknown' and (mode != 'restore' or now[:start] != orig[:start] or now[end:] != orig[end:]):
        # Only exception: "restore" may repair our own sector if everything else is intact
        print('STOPPED: the camera does not match the backup. Nothing written.')
        return False
    want = new if mode == 'patch' else orig
    if now == want:
        print('Nothing to do.')
        return True
    signal.signal(signal.SIGINT, signal.SIG_IGN)        # Ctrl-C must not stop between writing and verifying
    for label, image in ((mode, want), ('undo', orig)):
        print('Writing 1 sector (%s). DO NOT TURN OFF THE CAMERA ...' % label, flush=True)
        try:
            write_sector(backend, image, sector)
            if read_all(backend) == image:
                print('VERIFIED: all 100 MB match (%s).' % label, flush=True)
                return image is want
            print('Read-back differs.', flush=True)
        except Exception as e:
            print('Error: %s' % e, flush=True)
    raise SystemExit('WARNING: the sector could not be verified. Do NOT turn off the camera, do NOT unplug USB.\n'
                     'Save this output and ask for help first.')


# ---------------------------------------------------------------- main

def connect(action):
    """Start the updater shell and run action(backend, props) on an A6000 with firmware 3.21."""
    if not EMULATOR:
        if sys.platform == 'darwin' and os.geteuid() != 0:
            sys.exit('Please run with sudo (macOS does not release the camera otherwise).')
        try:
            import usb.backend.libusb1 as libusb
        except ImportError:
            sys.exit('pyusb is missing, see "Setup" in README.md')
        paths = [None, '/opt/homebrew/lib/libusb-1.0.dylib', '/usr/local/lib/libusb-1.0.dylib']
        if not any(libusb.get_backend(find_library=p and (lambda _, p=p: p)) for p in paths):
            sys.exit('libusb is missing, see "Setup" in README.md')
    try:
        from pmca.commands import usb as pmca_usb
        from pmca.platform import PropertyInterface
        from pmca.platform.backend.usb import UsbPlatformBackend
    except ImportError as e:
        sys.exit('%s. See "Setup" in README.md (git submodule update --init)' % e)
    result = []

    def complete(device):
        backend = UsbPlatformBackend(device)
        backend.start()
        try:
            props = {name: value for _, name, value in PropertyInterface(backend).getProps()}
            if props.get('Model') != MODEL or props.get('Firmware version') != FIRMWARE:
                print('STOPPED: this is %s with firmware %s, only %s with %s is supported. Nothing written.' % (
                    props.get('Model'), props.get('Firmware version'), MODEL, FIRMWARE))
            else:
                result.append(action(backend, props))
        except Exception as e:      # work() handles every error after the first write itself
            print('Error, nothing written: %s' % e, flush=True)
        try:
            backend.stop()          # not reached after SystemExit: the camera stays in updater mode
        except Exception as e:
            print('The camera no longer responds (%s). Switch it off; if it does not react, remove the battery.' % e)
    try:
        pmca_usb.updaterShellCommand(driverName='socket' if EMULATOR else 'libusb', complete=complete)
    except Exception:
        if not result:              # the work is done, only saying goodbye to the camera failed
            raise
    return result == [True]


def confirm(mode):
    print('This changes the firmware of your camera. If it goes wrong, the camera may not start again.\n'
          'Battery full? USB cable firmly connected? HDMI unplugged?')
    if input('Type "%s" to continue: ' % mode).strip() != mode:
        sys.exit('Cancelled, nothing written.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=('backup', 'check', 'patch', 'restore'))
    parser.add_argument('--backup', metavar='DIR', help='backup folder, if there is more than one')
    args = parser.parse_args()
    if args.mode == 'backup':
        action = backup
    else:
        try:
            orig = load(args.backup)
        except (OSError, ValueError) as e:
            sys.exit(str(e))
        if args.mode != 'check':
            confirm(args.mode)

        def action(backend, _props):
            return work(backend, args.mode, orig)
    ok = connect(action)
    print('\nRESULT: ' + ('OK' if ok else 'NOT SUCCESSFUL'))
    sys.exit(not ok)


if __name__ == '__main__':
    main()
