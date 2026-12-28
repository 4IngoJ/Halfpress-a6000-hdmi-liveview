#!/usr/bin/env python3
"""Sony A6000 (firmware 3.21): 65:24 and 2.39:1 as sizes L and M of the aspect ratio 16:9. See docs/crop-formats.md.

  check     read only: are the formats installed?
  install   write the image sizes to the settings. 16:9 then means L = 65:24, M = 2.39:1, S = 16:9
  restore   write the original settings back, also remove what the first version of this tool installed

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
LAYOUT = {'16:9': ((6000, 2208), (6000, 2512), (6000, 3376))}      # menu entry: L, M, S
FIRST = {                                           # first version, together with hdmi.MENU: no effect on a real camera
    '4:3': ((6000, 2208), (4240, 1568), (3008, 1112)),
    '1:1': ((6000, 2512), (4240, 1776), (3008, 1256)),
}
ORIGINAL = {'16:9': ((6000, 3376), (4240, 2400), (3008, 1688))}     # all other formats in LAYOUT and FIRST: empty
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
    new, ref = {}, SLOTS.index('3:2')
    full = [struct.unpack('<HHI', get(SIZE[z] + ref)) for z in range(3)]
    for slot, sizes in layout.items():
        i = SLOTS.index(slot)
        for z, (w, h) in enumerate(sizes):
            before = ORIGINAL.get(slot, ((0, 0),) * 3)[z]
            if get(SIZE[z] + i) != struct.pack('<HHI', *before, before[0] * before[1]):
                raise ValueError('The backup does not have the original size for %s. Nothing will be written.' % slot)
            new[SIZE[z] + i] = struct.pack('<HHI', w, h, w * h)
            if w != h:                              # the empty 1:1 entries already say 1:1
                new[ASPECT[z] + i] = struct.pack('<HH', w, h)
            like = max(n for n in range(3) if full[n][0] >= w)     # same bytes per pixel as 3:2 with this width
            for k in range(6):
                kb = struct.unpack('<I', get(TARGET[like][ref] + k))[0]
                if kb:
                    new[TARGET[z][i] + k] = struct.pack('<I', kb * w * h // full[like][2])
    return new


def parse(data):
    """-> {id: bytes} of a settings file; raises if its checksum is wrong."""
    from pmca.backup import BackupFile
    return {i: p.data for i, p in BackupFile(io.BytesIO(data)).listProperties()}


def load(path):
    """-> (original nflasha15, original settings, new settings, those of the first version) from an undamaged backup."""
    orig, path = hdmi.load(path), path or hdmi.find_backup()
    with open(os.path.join(path, 'Backup.bin'), 'rb') as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != hdmi.sums(path).get('Backup.bin'):
        raise ValueError('The backup of the settings is damaged.')
    props = parse(data)
    new, first = entries(props.__getitem__), entries(props.__getitem__, FIRST)
    return orig, {i: props[i] for i in new | first}, new, first


def read_settings(backend):
    """Both copies, read from flash."""
    hdmi.shell(backend, 'sync && echo 3 > /proc/sys/vm/drop_caches')
    copies = []
    for name in COPIES:
        f = io.BytesIO()
        backend.readFile(name, f)
        copies.append(parse(f.getvalue()))
    return copies


def state(copies, old, new, first):
    if any(c[i] not in (old[i], new.get(i), first.get(i)) for c in copies for i in old):
        return 'unknown'
    found = {c[i] == new[i] for c in copies for i in new if old[i] != new[i]}
    return 'incomplete' if len(found) > 1 else 'installed' if True in found else 'original'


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


def work(backend, mode, orig, old, new, first):
    copies = read_settings(backend)
    now = state(copies, old, new, first)
    print('Settings: ' + now, flush=True)
    if now == 'unknown':
        print('STOPPED: the settings do not match the backup. Nothing written.')
        return False
    if any(c[i] == first[i] != old[i] for c in copies for i in first):
        print('The first version of this tool is still there. It has no effect, "restore" removes it.', flush=True)

    def menu(step):
        print('Menu:', flush=True)
        return hdmi.work(backend, step, orig, hdmi.MENU, hdmi.PATCH)
    if mode == 'check':
        memory = parse(backend.getBackupData())
        print('Only in memory: ' + (', '.join(hex(i) for i in memory if memory[i] not in [c.get(i) for c in copies]) or '-'))
        return menu('check') and now != 'incomplete'
    if mode == 'install':
        return now == 'installed' or write_settings(backend, mode, new, {i: old[i] for i in new})
    if any(c[FORMAT] not in ORIGINAL_FORMATS for c in copies):
        # Without its size, the chosen format would lose photos, and the original menu cannot show it
        print('STOPPED: the camera is set to 4:3 or 1:1. Nothing written.\n'
              'Choose 3:2 on the camera, switch it off and on, and run "restore" again.')
        return False
    # Menu entries without their sizes lose photos without an error, so the menu goes first
    if not menu('restore'):
        return False
    return all(c[i] == old[i] for c in copies for i in old) or write_settings(backend, mode, old, old)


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
