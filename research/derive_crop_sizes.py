"""Shows the settings that more aspect ratios need. Reads only, writes nothing.
Usage: derive_crop_sizes.py <Backup.bin from your backup>

Tested in an emulator only, see docs/crop-formats.md.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vendor', 'Sony-PMCA-RE'))

SLOTS = ['1:1', '16:9', '17:9', '3:2', '4:3']       # order of the formats in all tables
LAYOUT = {                                          # slot: L, M, S. Two formats share a slot
    '1:1': ((4000, 4000), (3200, 4000), (2000, 2000)),      # 1:1, 4:5, 1:1 small
    '4:3': ((6000, 2208), (6000, 2512), (3008, 1112)),      # 65:24, 2.39:1, 65:24 small
}
SIZE, ASPECT = (0x502b9, 0x502be, 0x502c3), (0x502d8, 0x502ce, 0x502d3)     # first entry for L, M, S
TARGET = (                                          # largest JPEG in KB: 6 entries per format, for L, M, S
    (0x50217, 0x5000c, 0x5021d, 0x50012, 0x50018),
    (0x50223, 0x5001e, 0x50229, 0x50024, 0x5002a),
    (0x5022f, 0x50030, 0x50235, 0x50036, 0x5003c),
)


def entries(get, layout=LAYOUT):
    """get(id) -> bytes. Returns {id: new bytes}."""
    new = {}
    for slot, sizes in layout.items():
        i, ref = SLOTS.index(slot), SLOTS.index('3:2')
        for z, (w, h) in enumerate(sizes):
            assert get(SIZE[z] + i) == bytes(8), 'slot %s is already in use' % slot
            new[SIZE[z] + i] = struct.pack('<HHI', w, h, w * h)
            if w != h:                              # the empty 1:1 entries already say 1:1
                new[ASPECT[z] + i] = struct.pack('<HH', w, h)
            pixels = struct.unpack('<HHI', get(SIZE[z] + ref))[2]
            for k in range(6):                      # same bytes per pixel as 3:2
                kb = struct.unpack('<I', get(TARGET[z][ref] + k))[0]
                if kb:
                    new[TARGET[z][i] + k] = struct.pack('<I', kb * w * h // pixels)
    return new


def main():
    from pmca.backup import BackupFile
    with open(sys.argv[1], 'rb') as f:
        backup = BackupFile(f)                      # checks the checksum
        get = lambda i: backup.getProperty(i).data
        for i, data in sorted(entries(get).items()):
            print('%#x: %s -> %s' % (i, get(i).hex(), data.hex()))


if __name__ == '__main__':
    main()
