"""Shows how the aspect ratio menu can offer 3:2, 16:9, 4:3 and 1:1. Reads only, writes nothing.
Usage: derive_crop_menu.py <nflasha15 from your backup or the 3.21 updater>

Not a finished patch: 4:3 and 1:1 also need image sizes in the settings, see docs/crop-formats.md.
"""
import sys

from derive_patch import block

FS = 0x641d596                           # position in the unpacked ext2 image (CautionConfig.so, 0x108d96)
CTX = bytes.fromhex('0f4b02ea030323b90e4b02ea')     # the instructions around it
NEW = {FS: 0x00, FS + 1: 0xbf}           # cbnz r3 -> nop: use the list "Default" instead of "Type01"


def main():
    with open(sys.argv[1], 'rb') as f:
        image = f.read()
    assert image[:4] == b'TPZL'
    k, base = FS >> 16, FS >> 16 << 16
    old, literals = block(image, k)
    assert old[FS - base - 6:][:len(CTX)] == CTX, 'other firmware or already patched'
    want, patched = bytearray(old), bytearray(image)
    for a, v in NEW.items():
        want[a - base] = v
        patched[literals[a - base]] = v  # KeyError: byte is not a literal
    assert block(patched, k)[0] == bytes(want), 'side effects'
    places = [literals[a - base] for a in NEW]
    for p in places:
        print('nflasha15 %#x (sector %d): %02x -> %02x' % (p, p // 512, image[p], patched[p]))


if __name__ == '__main__':
    main()
