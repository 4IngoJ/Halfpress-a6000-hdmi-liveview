# How it works

The tool writes one 512-byte sector, in which two bytes differ. Before that it checks model, version and a checksum of the firmware, and compares the whole 100 MB partition with your backup. Afterwards it reads the partition back. If anything differs, it writes the original sector again.

All addresses are for the ILCE-6000 with firmware 3.21.

## Cause

When the camera detects an HDMI device, `ActionOneTouchPlay::exec` in `viewUnified2.so` (function at `0x179120`) sends the event `0x15070132` once. The shooting view reacts by opening playback.

The function already has a branch that skips the event. The patch makes that branch unconditional:

| Address in `viewUnified2.so` | Original | Patched |
| --- | --- | --- |
| `0x17912e` | `73 b9` (`cbnz r3, 0x17914e`) | `0e e0` (`b 0x17914e`) |

## Position in flash

The library is on `/dev/nflasha15`, an ext2 file system in Sony's compressed LZPT container. Repacking the container would move its blocks. The warm-start image in `nflasha5` holds a copy of the block table, so a moved block could stop the camera from starting.

Repacking is not needed here. Both bytes are stored as literals in the compressed stream, and no later back-reference copies them. They can be changed in place, and all block sizes and the table stay the same:

| Offset in `nflasha15` | Original | Patched |
| --- | --- | --- |
| `0x22b720c` | `73` | `0e` |
| `0x22b720d` | `b9` | `e0` |

[research/derive_patch.py](../research/derive_patch.py) finds these offsets from a backup. It unpacks the affected block before and after the change and confirms that only the two intended bytes differ. The warm-start image does not contain the patched code, so it needs no change.

## Checks before and after writing

- The first 84,042,977 bytes of `nflasha15` are identical to the partition image in Sony's 3.21 updater. The tool checks their SHA-256. The rest of the partition is unused by the updater and can differ between cameras, so it is compared with your own backup.
- The new sector is sent to RAM on the camera and read back before `dd` writes it to flash.
- The camera's cache is dropped before each read, so the comparison uses the data in flash.
- During `backup`, every command that could change the camera is blocked in the code. Entering updater mode itself sets a flag on the camera, which the updater removes again.

## Testing in the emulator

[a6k-emulator](https://github.com/Kagander/a6k-emulator) runs the real camera firmware and includes a virtual USB cable for Sony-PMCA-RE. Patch, restart with HDMI and restore were tested there first.

To repeat this, apply `tools/pmca-socket` from the emulator to a separate checkout of Sony-PMCA-RE and start the emulator with `-M usb-socket=127.0.0.1:7643`. Then run the tool with `A6K_PMCA=/path/to/that/checkout`. It will talk to the emulator instead of a USB device.

The emulator cannot show a live picture and did not produce a picture after a quick restart. Both were tested on the real camera.
