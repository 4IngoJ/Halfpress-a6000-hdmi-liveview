#!/usr/bin/env python3
"""Sony A6000 (firmware 3.21): 65:24 and 2.39:1 as extra aspect ratios. Tested in an emulator only, see docs/crop-formats.md.

  check     read only: are the formats installed?
  install   write the image sizes to the settings, then show the entries "4:3" (65:24) and "1:1" (2.39:1) in the menu
  restore   hide the entries again, then write the original settings back

Needs a backup made with a6000_hdmi.py. The HDMI patch may be installed or not, it stays as it is.
"""
import argparse
import hashlib
import io
import os
import signal
import struct
import sys

import a6000_hdmi as hdmi                           # also finds Sony-PMCA-RE

SLOTS = ['1:1', '16:9', '17:9', '3:2', '4:3']       # order of the formats in all tables
LAYOUT = {                                          # menu entry: L, M, S. Other layouts: docs/crop-formats.md
    '4:3': ((6000, 2208), (4240, 1568), (3008, 1112)),      # 65:24
    '1:1': ((6000, 2512), (4240, 1776), (3008, 1256)),      # 2.39:1
}
SIZE, ASPECT = (0x502b9, 0x502be, 0x502c3), (0x502d8, 0x502ce, 0x502d3)     # first entry for L, M, S
TARGET = (                                          # largest JPEG in KB: 6 entries per format, for L, M, S
    (0x50217, 0x5000c, 0x5021d, 0x50012, 0x50018),
    (0x50223, 0x5001e, 0x50229, 0x50024, 0x5002a),
    (0x5022f, 0x50030, 0x50235, 0x50036, 0x5003c),
)
FORMAT = 0x1070012                                  # the chosen aspect ratio
ORIGINAL_FORMATS = (b'\1', b'\2')                   # 3:2, 16:9 (0 = 4:3, 3 = 1:1)
STATUS = 0x51                                       # id >> 16 of clock and status values, the camera changes them itself
COPIES = ('/setting/Backup.bin', '/setting/Backup.bak')


def entries(get, layout=LAYOUT):
    """get(id) -> bytes of an original camera. Returns {id: new bytes}."""
    new = {}
    for slot, sizes in layout.items():
        i, ref = SLOTS.index(slot), SLOTS.index('3:2')
        for z, (w, h) in enumerate(sizes):
            if get(SIZE[z] + i) != bytes(8):
                raise ValueError('The backup already has a size for %s. Nothing will be written.' % slot)
            new[SIZE[z] + i] = struct.pack('<HHI', w, h, w * h)
            if w != h:                              # the empty 1:1 entries already say 1:1
                new[ASPECT[z] + i] = struct.pack('<HH', w, h)
            pixels = struct.unpack('<HHI', get(SIZE[z] + ref))[2]
            for k in range(6):                      # same bytes per pixel as 3:2
                kb = struct.unpack('<I', get(TARGET[z][ref] + k))[0]
                if kb:
                    new[TARGET[z][i] + k] = struct.pack('<I', kb * w * h // pixels)
    return new


def parse(data):
    """-> {id: bytes} of a settings file; raises if its checksum is wrong."""
    from pmca.backup import BackupFile
    return {i: p.data for i, p in BackupFile(io.BytesIO(data)).listProperties()}


def load(path):
    """-> (original nflasha15, original settings, new settings) from an undamaged backup."""
    orig, path = hdmi.load(path), path or hdmi.find_backup()
    with open(os.path.join(path, 'Backup.bin'), 'rb') as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != hdmi.sums(path).get('Backup.bin'):
        raise ValueError('The backup of the settings is damaged.')
    props = parse(data)
    new = entries(props.__getitem__)
    return orig, {i: props[i] for i in new}, new


def read_settings(backend):
    """Both copies, read from flash."""
    hdmi.shell(backend, 'sync && echo 3 > /proc/sys/vm/drop_caches')
    copies = []
    for name in COPIES:
        f = io.BytesIO()
        backend.readFile(name, f)
        copies.append(parse(f.getvalue()))
    return copies


def state(copies, old, new):
    def is_(*wanted):
        return all(c[i] in [w[i] for w in wanted] for c in copies for i in new)
    return 'original' if is_(old) else 'installed' if is_(new) else 'incomplete' if is_(old, new) else 'unknown'


def write_settings(backend, mode, want, undo):
    """Sony's own write command: it updates both copies and their checksums."""
    # In updater mode the memory differs from the files in a few internal values. Saving writes those as well.
    before = read_settings(backend) + [parse(backend.getBackupData())]
    signal.signal(signal.SIGINT, signal.SIG_IGN)    # Ctrl-C must not stop between writing and verifying
    for label, values in ((mode, want), ('undo', undo)):
        print('Writing %d settings (%s). DO NOT TURN OFF THE CAMERA ...' % (len(values), label), flush=True)
        try:
            for i, data in values.items():
                backend.writeBackup(i, data)
            backend.syncBackup()
            # ours have the wanted value, all others are unchanged
            wrong = {i for copy in read_settings(backend) for i, data in copy.items() if i >> 16 != STATUS
                     and data not in ([values[i]] if i in values else [c.get(i) for c in before])}
            if label == 'undo' and not wrong & set(undo):
                print('UNDONE: both copies are valid and have the old values again.', flush=True)
                return want is undo                 # for "restore" these are the wanted values
            if not wrong:
                print('VERIFIED: both copies of the settings match (%s).' % label, flush=True)
                return True
            print('Read-back differs: ' + ', '.join(map(hex, sorted(wrong))), flush=True)
        except Exception as e:
            print('Error: %s' % e, flush=True)
    raise SystemExit('WARNING: the settings could not be verified. Do NOT turn off the camera, do NOT unplug USB.\n'
                     'Save this output and ask for help first.')


def work(backend, mode, orig, old, new):
    copies = read_settings(backend)
    now = state(copies, old, new)
    print('Settings: ' + now, flush=True)
    if now == 'unknown':
        print('STOPPED: the settings do not match the backup. Nothing written.')
        return False

    def menu(step):
        print('Menu:', flush=True)
        return hdmi.work(backend, step, orig, hdmi.MENU, hdmi.PATCH)

    def settings(want):
        return write_settings(backend, mode, want, old)
    if mode == 'check':
        memory = parse(backend.getBackupData())
        print('Only in memory: ' + (', '.join(hex(i) for i in memory if memory[i] not in [c.get(i) for c in copies]) or '-'))
        return menu('check') and now != 'incomplete'
    # The menu entries without the settings lose photos without an error. So the settings come first and go last.
    if mode == 'install':
        if not menu('check') or not (now == 'installed' or settings(new)):
            return False
        try:
            return menu('patch')
        except Exception as e:
            print('Error: %s\nThe settings are written, the menu is unchanged. This is safe: '
                  'run "install" again or undo it with "restore".' % e)
            return False
    if any(c[FORMAT] not in ORIGINAL_FORMATS for c in copies):
        # Without its size, the chosen format would lose photos, and the original menu cannot show it
        print('STOPPED: the camera is set to one of the new formats. Nothing written.\n'
              'Choose 3:2 on the camera, switch it off and on, and run "restore" again.')
        return False
    if not menu('restore'):
        return False
    return now == 'original' or settings(old)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=('check', 'install', 'restore'))
    parser.add_argument('--backup', metavar='DIR', help='backup folder, if there is more than one')
    args = parser.parse_args()
    try:
        images = load(args.backup)
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    if args.mode != 'check':
        hdmi.confirm(args.mode)
    ok = hdmi.connect(lambda backend, _props: work(backend, args.mode, *images))
    print('\nRESULT: ' + ('OK' if ok else 'NOT SUCCESSFUL'))
    sys.exit(not ok)


if __name__ == '__main__':
    main()
