"""Builds a flash image with more aspect ratios. FOR THE EMULATOR ONLY, never write it to a camera.
Usage: build_test_flash.py <backup folder of a6000_hdmi.py> <out.flash>
"""
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from derive_crop_sizes import entries       # also adds vendor/Sony-PMCA-RE to the path
from pmca.backup import BackupFile

MENU = {0x3274543: (0x23, 0x00), 0x3274544: (0xb9, 0xbf)}       # nflasha15, see derive_crop_menu.py


def positions(data, part):
    """All places where part is stored in one piece."""
    found, at = [], data.find(part[:4096])
    while at >= 0:
        if data[at:at + len(part)] == part:
            found.append(at)
        at = data.find(part[:4096], at + 1)
    return found


def main():
    def read(name):
        with open(os.path.join(sys.argv[1], name), 'rb') as f:
            return f.read()
    flash, settings = bytearray(read('nflasha')), read('Backup.bin')
    (menu,), (part,) = positions(flash, read('nflasha15')), positions(flash, read('nflasha2'))
    copies = positions(read('nflasha2'), settings)
    assert len(copies) == 2, 'expected BACKUP.BIN and BACKUP.BAK'       # changing only the first has no effect

    f = io.BytesIO(settings)
    backup = BackupFile(f)
    new = entries(lambda i: backup.getProperty(i).data)
    for i, data in new.items():
        prop = backup._readProperty(i)
        assert prop.size == len(data)
        f.seek(prop.ptr)
        f.write(data)
    backup.updateChecksum()
    check = BackupFile(io.BytesIO(f.getvalue()))
    assert all(check.getProperty(i).data == data for i, data in new.items())

    for at in copies:
        flash[part + at:part + at + len(settings)] = f.getvalue()
    for at, (old, patched) in MENU.items():
        assert flash[menu + at] == old, 'other firmware or already patched'
        flash[menu + at] = patched
    with open(sys.argv[2], 'wb') as out:
        out.write(flash)


if __name__ == '__main__':
    main()
