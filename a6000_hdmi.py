#!/usr/bin/env python3
"""Sony A6000 (firmware 3.21): show the live view instead of playback when HDMI is connected.

  backup    read the camera's flash to ./backup (required before patching)
  check     read only: is the camera original or patched?
  patch     write the 2-byte patch, read everything back, undo it if anything differs
  restore   write the original bytes back
"""
import argparse
import fcntl
import glob
import hashlib
import io
import json
import os
import signal
import socket
import sys
import threading
import time
import warnings

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKUPS = os.path.join(ROOT, 'backup')                          # --backups changes it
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
PATCH = {0x22b720c: (0x73, 0x0e), 0x22b720d: (0xb9, 0xe0)}      # offset: (original, patched)
SECTOR = 0x22b720c // 512
START, END = SECTOR * 512, SECTOR * 512 + 512
TMP = '/tmp_updater/a6k_sector'                                 # RAM, the only writable place in updater mode
MARK = 'A6K_END'
CONFIRM = 180                                                   # seconds to press OK on the camera
NO_ACCESS = -99                                                 # libusb's "other error": macOS refuses the removable volume
HALT = 3                                                        # exit status: the camera may be damaged and must stay on

# partition: size in MB from Sony's mount.conf (small and irreplaceable data first)
PARTS = {2: 13, 4: 10, 1: 6, 6: 5, 7: 4, 23: 1, 18: 20, 3: 30, 5: 60, 15: 100, 16: None, 17: None, 11: 6}
INCOMPLETE = '-incomplete'
BACKUP_SIZE = 1070 * 1000 * 1000                                # about what "backup" reads, for the progress
READ_ONLY = {b'TEST', b'PULL', b'BLDR', b'RMEM', b'BKRD', b'BKST', b'BKDA', b'EXIT'}


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


# ---------------------------------------------------------------- for the Halfpress app: progress and results as lines of JSON

app = False


def say(text):
    try:
        print(text, flush=True)
    except OSError:         # a full disk or a closed window must not stop the work on the camera
        pass


def tell(**facts):
    if app:
        say('@' + json.dumps(facts))


class Meter:
    """Reports how much was written to a file."""
    def __init__(self, f, step, total, before=0):
        self.f, self.step, self.total, self.done, self.last = f, step, total, before, 0
        tell(step=step, done=before, total=total)

    def write(self, data):
        self.done += len(data)
        if time.monotonic() > self.last + 0.25:
            self.last = time.monotonic()
            tell(step=self.step, done=self.done, total=self.total)
        return self.f.write(data)

    def __getattr__(self, name):
        return getattr(self.f, name)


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


def state_of(image):
    """Which firmware is in this image of nflasha15? Needs no backup."""
    if hashlib.sha256(image[:FW_SIZE]).hexdigest() == FW_SHA256:
        return 'original'
    undone = bytearray(image[:FW_SIZE])
    for offset, (old, new) in PATCH.items():
        if undone[offset] != new:
            return 'unknown'
        undone[offset] = old
    return 'patched' if hashlib.sha256(undone).hexdigest() == FW_SHA256 else 'unknown'


def backup(backend, props):
    read_only(backend)
    print('Reading the firmware ...', flush=True)
    f = io.BytesIO()
    backend.readFile(DEV, Meter(f, 'look', SIZE))
    state = state_of(f.getvalue())
    print('State: ' + state, flush=True)
    if state != 'original':         # such a backup could not bring the original back
        tell(result=state)
        print('STOPPED: %s No backup made.' % ('this camera already has the patch.' if state == 'patched' else
              'this camera does not have an unmodified firmware %s.' % FIRMWARE))
        return False
    final = os.path.join(BACKUPS, time.strftime('a6000-%Y%m%d-%H%M%S'))
    out = final + INCOMPLETE        # until everything is there
    os.makedirs(out, mode=0o700)
    failed, read = [], 0

    def step(name, fill, expected=None):
        nonlocal read
        try:
            save(out, name, lambda f: fill(Meter(f, 'backup', BACKUP_SIZE, read)), expected)
            read += os.path.getsize(os.path.join(out, name))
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
                os.chown(p, int(os.environ['SUDO_UID']), int(os.environ['SUDO_GID']), follow_symlinks=False)
    if failed:
        print('Not readable: %s' % ', '.join(failed))
    if 'nflasha15' in failed or app and any(name.startswith(('nflash', 'Backup')) for name in failed):
        print('Incomplete: %s' % out)
        return False
    load(out)
    os.rename(out, final)
    print('Saved in %s' % final)
    print('The backup is good enough to patch and restore. Keep a copy, do not share it (serial number, settings).')
    return True


# ---------------------------------------------------------------- patch

def patched(orig):
    new = bytearray(orig)
    for offset, (old, value) in PATCH.items():
        if new[offset] != old:
            raise ValueError('unexpected byte at %#x' % offset)
        new[offset] = value
    return bytes(new)


def backups(props=None):
    """All backups, or those of the camera with these properties; the newest first."""
    found = []
    for path in sorted(glob.glob(os.path.join(BACKUPS, '*')), reverse=True):
        if not path.endswith(INCOMPLETE) and os.path.exists(path + '/nflasha15') and os.path.exists(path + '/info.txt'):
            with open(path + '/info.txt') as f:
                if not props or 'Serial number: %s\n' % props.get('Serial number') in f.readlines():
                    found.append(path)
    return found


def load(path):
    """-> (original, patched) image, only for an undamaged backup of an unpatched 3.21."""
    with open(os.path.join(path, 'nflasha15'), 'rb') as f:
        orig = f.read()
    with open(os.path.join(path, 'SHA256SUMS')) as f:
        sums = {name: digest for digest, name in (line.split() for line in f)}
    if len(orig) != SIZE or hashlib.sha256(orig).hexdigest() != sums.get('nflasha15'):
        raise ValueError('The backup of nflasha15 is damaged.')
    if hashlib.sha256(orig[:FW_SIZE]).hexdigest() != FW_SHA256:
        raise ValueError('The backup is not an unmodified firmware %s. Nothing will be written.' % FIRMWARE)
    return orig, patched(orig)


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


def read_all(backend, step='read'):
    shell(backend, 'sync && echo 3 > /proc/sys/vm/drop_caches')     # read from flash, not from the cache
    f, size = io.BytesIO(), []
    backend.readFile(DEV, Meter(f, step, SIZE), size.append)
    if size != [SIZE] or len(f.getvalue()) != SIZE:
        raise IOError('incomplete read: %d bytes' % len(f.getvalue()))
    return f.getvalue()


def write_sector(backend, image):
    data, f = image[START:END], io.BytesIO()
    backend.writeFile(TMP, io.BytesIO(data))
    backend.readFile(TMP, f)
    if f.getvalue() != data:
        raise IOError('transfer error, nothing written')
    shell(backend, 'dd if=%s of=%s bs=512 seek=%d count=1 && sync' % (TMP, DEV, SECTOR))


def work(backend, mode, orig, new):
    say('Reading the camera (100 MB) ...')
    now = read_all(backend)
    state = 'original' if now == orig else 'patched' if now == new else 'unknown'
    say('State: ' + state)
    if mode == 'check':
        return state != 'unknown'
    if state == 'unknown' and (mode != 'restore' or now[:START] != orig[:START] or now[END:] != orig[END:]):
        # Only exception: "restore" may repair our own sector if everything else is intact
        tell(result='unknown')
        say('STOPPED: the camera does not match the backup. Nothing written.')
        return False
    want = new if mode == 'patch' else orig
    if now == want:
        say('Nothing to do.')
        return True
    for stop in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):     # nothing may stop it between writing and verifying
        signal.signal(stop, signal.SIG_IGN)
    for label, image in ((mode, want), ('undo', orig)):
        say('Writing 1 sector (%s). DO NOT TURN OFF THE CAMERA ...' % label)
        tell(step='write', done=0, total=0)
        try:
            write_sector(backend, image)
            if read_all(backend, 'verify') == image:
                say('VERIFIED: all 100 MB match (%s).' % label)
                if image is not want:
                    tell(result='undone')
                return image is want
            say('Read-back differs.')
        except Exception as e:
            say('Error: %s' % e)
    tell(result='halt')
    say('WARNING: the sector could not be verified. Do NOT turn off the camera, do NOT unplug USB.\n'
        'Save this output and ask for help first.')
    raise SystemExit(HALT)


# ---------------------------------------------------------------- main

def connect(action):
    """Start the updater shell and run action(backend, props) on an A6000 with firmware 3.21."""
    if not EMULATOR:
        if sys.platform == 'darwin' and os.geteuid() != 0:
            sys.exit('Please run with sudo (macOS does not release the camera otherwise).')
        try:
            import usb.backend.libusb1 as libusb
        except ImportError:
            sys.exit('pyusb is missing, see "Setup" in docs/terminal.md')
        paths = [os.path.join(ROOT, 'lib', 'libusb-1.0.dylib'), None, '/opt/homebrew/lib/libusb-1.0.dylib', '/usr/local/lib/libusb-1.0.dylib']
        if not any(libusb.get_backend(find_library=p and (lambda _, p=p: p)) for p in paths):
            sys.exit('libusb is missing, see "Setup" in docs/terminal.md')
    try:
        from pmca.commands import usb as pmca_usb
        from pmca.platform import PropertyInterface
        from pmca.platform.backend.usb import UsbPlatformBackend
    except ImportError as e:
        sys.exit('%s. See "Setup" in docs/terminal.md (git submodule update --init)' % e)
    result, waited, switched = [], [], []

    def patient(*args):
        """Sony-PMCA-RE gives you 30 seconds to press OK on the camera. That is too short to notice the question."""
        if args != (60,):           # another loop of that module
            return range(*args)
        waited.append(True)
        tell(step='confirm')
        return range(CONFIRM * 2)   # it looks twice a second
    pmca_usb.range = patient

    def complete(device):
        switched.append(True)
        backend = UsbPlatformBackend(device)
        backend.start()
        try:
            props = {name: value for _, name, value in PropertyInterface(backend).getProps()}
            if props.get('Model') != MODEL or props.get('Firmware version') != FIRMWARE:
                tell(result='model')
                print('STOPPED: this is %s with firmware %s, only %s with %s is supported. Nothing written.' % (
                    props.get('Model'), props.get('Firmware version'), MODEL, FIRMWARE))
            else:
                result.append(action(backend, props))
        except Exception as e:      # work() handles every error after the first write itself
            say('Error, nothing written: %s' % e)
        try:
            backend.stop()          # not reached after SystemExit: the camera stays in updater mode
        except Exception as e:
            say('The camera no longer responds (%s). Switch it off; if it does not react, remove the battery.' % e)
    try:
        pmca_usb.updaterShellCommand(driverName='socket' if EMULATOR else 'libusb', complete=complete)
    except Exception as e:
        if not result:              # otherwise the work is done, only saying goodbye to the camera failed
            if sys.platform == 'darwin' and not switched and getattr(e.__context__, 'backend_error_code', None) == NO_ACCESS:
                tell(result='access')
                say('macOS did not give access to the camera. Nothing written.')
                return False
            raise
    if waited and not switched:
        tell(result='timeout')
    return result == [True]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=('backup', 'check', 'patch', 'restore'))
    parser.add_argument('--backup', metavar='DIR', help='use this backup instead of the newest one of your camera')
    parser.add_argument('--backups', metavar='DIR', help='where the backups are kept (default: ./backup)')
    parser.add_argument('--app', action='store_true', help=argparse.SUPPRESS)       # Halfpress asks the questions itself
    args = parser.parse_args()
    global app, BACKUPS
    app, BACKUPS = args.app, args.backups or BACKUPS
    lock = os.open(BACKUPS if os.path.isdir(BACKUPS) else __file__, os.O_RDONLY)    # two at once would disturb each other
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit('This tool is already running.')
    tell(mode=args.mode)
    if args.mode == 'backup':
        action = backup
    else:
        if not args.backup and not backups():
            tell(result='nobackup')
            sys.exit('There is no backup yet. Run "backup" first.')
        if args.mode != 'check' and not app:
            print('This changes the firmware of your camera. If it goes wrong, the camera may not start again.\n'
                  'Battery full? USB cable firmly connected? HDMI unplugged?')
            if input('Type "%s" to continue: ' % args.mode).strip() != args.mode:
                sys.exit('Cancelled, nothing written.')

        def action(backend, props):
            for path in [args.backup] if args.backup else backups(props):
                try:
                    images = load(path)
                except (OSError, ValueError) as e:
                    say('Backup not usable: %s: %s' % (path, e))
                else:
                    return work(backend, args.mode, *images)
            tell(result='nobackup')
            raise ValueError('there is no usable backup of this camera. Run "backup" first.')
    ok = connect(action)
    if ok:
        tell(result='ok')
    say('\nRESULT: ' + ('OK' if ok else 'NOT SUCCESSFUL'))
    sys.exit(not ok)


if __name__ == '__main__':
    main()
