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

## Getting at the camera on macOS

Found on 29 December 2026 with a real A6000 and macOS 27.3.1. The simulated camera shows none of this, because it uses no USB.

In Mass Storage mode, macOS treats the camera as a removable volume and guards it like one, even against an administrator and with no memory card in the camera. libusb then fails in `libusb_claim_interface` with "Other error" (-99) and logs `IOCreatePlugInInterfaceForService: out of resources`. It depends on how the tool was started:

| Started with | Access |
| --- | --- |
| `sudo` in a terminal that may use removable volumes | yes |
| `osascript`, "with administrator privileges" | no, and macOS does not ask |
| the same, then `sudo` inside it | no |
| the same, then `launchctl asuser <user id>` inside it | yes, macOS asks once in the name of Halfpress |

`osascript` starts the tool outside your login session. The system log (`log show`, process `tccd`) shows that macOS denies the request there without asking. `launchctl asuser` puts the tool back into the session, still as administrator, and passes its exit status on. That is why `a6000_remote.py` uses it. The log also shows that macOS counts the Python inside the app as Halfpress, so the text in the dialog is `NSRemovableVolumesUsageDescription` from `Info.plist`.

What does not help:

- **Splitting the work**, with an administrator only to free the camera. After our USB tests as administrator, programs without those rights no longer found the camera until it was switched off and on.
- **MTP instead of Mass Storage.** In updater mode, Sony-PMCA-RE expects the camera as a mass storage device in any case.
- **A newer libusb.** 1.0.29 gets access as soon as the start is right.

The camera asks for an OK before it enters updater mode. Sony-PMCA-RE waits 30 seconds for that. In our test it took 31 and 47 seconds, so `a6000_hdmi.py` waits three minutes.

On our camera, the bootloader parts `boot2` to `boot4` come back empty. The backup is complete without them, and restore does not need them.

## Testing in the emulator

[a6k-emulator](https://github.com/Kagander/a6k-emulator) runs the real camera firmware and includes a virtual USB cable for Sony-PMCA-RE. Patch, restart with HDMI and restore were tested there first.

To repeat this, apply `tools/pmca-socket` from the emulator to a separate checkout of Sony-PMCA-RE and start the emulator with `-M usb-socket=127.0.0.1:7643`. Then run the tool with `A6K_PMCA=/path/to/that/checkout`. It will talk to the emulator instead of a USB device.

The emulator cannot show a live picture and did not produce a picture after a quick restart. Both were tested on the real camera.

## Live picture: Movie or photo mode

The A6000 sends a better live picture over HDMI when the mode dial is on Movie. Compared on 29 December 2026 with the same scene, f/1.4, 1/50 and ISO 400, photo mode had soft hair and glasses, coloured noise and doubled edges on a keyboard. In Movie mode those details were there and most of the coloured noise was gone. [EOSHD](https://www.eoshd.com/news/surprise-sony-alpha-a6000-video-mode-huge-improvement) saw the same on the camera's own screen in 2014.

- **Format.** Movie fills 1920 × 1080 even with Aspect Ratio on 3:2. In photo mode, 3:2 leaves about 150 black pixels on each side, and 16:9 leaves none.
- **Exposure.** Movie has its own exposure mode in the camera menu. On aperture priority the camera chose 1/200 under a lamp and the picture was dark; +2 EV brought it to 1/50.
- **Focus.** Movie accepts AF-C and MF only; AF-S, AF-A and DMF leave it on AF-C. On the tested camera with a Sigma 16mm F1.4 DC DN, AF-C sometimes lost a person who sat still, after 1 to 26 seconds, and then nothing in the picture was sharp. It happened with and without the glass of a teleprompter in front of the lens. It also happened with the USB cable unplugged. After Lock-on AF was turned off in the camera menu, the user reported that AF-C stayed on them. A half press over USB found the face within a second, but its lock ended about a second after letting go. Holding it kept the lock, and the camera then ignored ISO steps. So Halfpress locks by switching to MF during the half press, and a second click sets AF-C again.
- **Photos** need a photo mode. Halfpress says so when you press the shutter button.

## What the camera can do over USB

An A6000 with firmware 3.21 in PC Remote mode answered the question for its functions (`0x9202`) on 29 December 2026 like this:

- **Settings:** `5004 5005 5007 500a 500b 500c 500e 5010 5013 d200 d201 d203 d20d d20e d20f d210 d211 d212 d213 d214 d215 d217 d218 d219 d21b d21c d21d d21e d220`
- **Buttons:** `d2c1` (half press), `d2c2` (full press), `d2c3`, `d2c5`, `d2c7`, `d2c8` (movie)

Two wishes fail because of this list:

- **Focus where you click.** Newer Sony cameras take a focus position (`d2dc`) and a focus area (`d22c`). The [ILCE-6700 does](https://github.com/darkgrade/darkgrade/pull/8). The A6000 lists neither.
- **Switching the camera on and off.** The list has no power function that we know of, and a camera that is off does not answer over USB.

Setting a look takes time because shutter, aperture, ISO and exposure compensation only move one step at a time. With 0.2 s between steps, a look with 14 steps took 6 s and one with 4 steps took 1.7 s. The camera misses a step now and then at that pace, so Halfpress checks the value and sends the rest again.
