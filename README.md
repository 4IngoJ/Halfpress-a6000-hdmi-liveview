# a6000-hdmi-liveview

Use a Sony A6000 as a webcam with the HDMI cable always plugged in.

With original firmware, the A6000 opens **playback** when it detects an HDMI device. A capture card then shows your last photo or the message "No memory card" instead of the live picture. This patch changes two bytes in the firmware so the camera stays in **live view**. The playback button and the menu keep working.

| Original | Patched |
| --- | --- |
| ![HDMI output with the message "Keine Speicherkarte. Wiedergabe nicht möglich."](docs/before.png) | ![HDMI output with the shooting display](docs/after.png) |

Both pictures come from an emulator without an image sensor, so the live view is black there. The menu language is German.

## Read this first

- **This can brick your camera.** If it no longer starts, `restore` may not be able to reach it, and the only way back may be soldering. You do this at your own risk.
- **Only for the ILCE-6000 with firmware 3.21.** The tool stops on any other model or version. The A5000, A5100 and A6300 are not supported.
- Tested on one real camera, from a Mac with Apple silicon. Linux may work but is untested. Windows is not supported.
- The backup cannot read every bootloader part on every camera. The patch does not touch the bootloader.
- This project is not affiliated with Sony. It contains no Sony firmware; the tool works on your own camera.

## Setup (macOS)

You need [Homebrew](https://brew.sh), Python 3.11 or newer, and about 1.5 GB of free space.

```bash
brew install libusb python
git clone https://github.com/4IngoJ/a6000-hdmi-liveview.git
cd a6000-hdmi-liveview
git submodule update --init
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Check the version on the camera under **MENU → Setup → Version**. If it is older than 3.21, install Sony's official update first.

## Patch the camera

Charge the battery fully and unplug HDMI. Set **MENU → Setup → USB Connection** to **Mass Storage** and connect the camera to the computer by USB.

Every command switches the camera to updater mode. Confirm with OK on the camera when it asks. If the camera is no longer connected afterwards, turn it off and on again before the next command. `sudo` is needed because macOS does not release the camera otherwise.

1. Back up the camera:

   ```bash
   sudo .venv/bin/python a6000_hdmi.py backup
   ```

   Continue only if it ends with `RESULT: OK`. Copy the `backup` folder to a second place. Do not share it: it contains the serial number and settings of your camera.

2. Check that the camera matches the backup. This only reads:

   ```bash
   sudo .venv/bin/python a6000_hdmi.py check
   ```

   It must say `State: original`.

3. Write the patch:

   ```bash
   sudo .venv/bin/python a6000_hdmi.py patch
   ```

   Leave the camera and the cable alone until `RESULT:` appears.

4. Unplug USB, turn the camera off and take the battery out for 10 seconds. Start it once without HDMI, then with HDMI.

| Output | What to do |
| --- | --- |
| `RESULT: OK` | Finished. |
| `RESULT: NOT SUCCESSFUL` | Do not repeat it blindly. The lines above say what happened and whether anything was written. |
| `WARNING: the sector could not be verified` | Leave the camera on and USB connected. Save the output and open an issue. |

For a clean picture on the capture card, set **HDMI Info. Display** to **Off** in the camera menu.

## Go back to the original

```bash
sudo .venv/bin/python a6000_hdmi.py restore
```

This needs your backup and a camera that still starts and connects by USB.

## How it works

The tool writes one 512-byte sector, in which two bytes differ. Before that it checks model, version and a checksum of the firmware, and compares the whole 100 MB partition with your backup. Afterwards it reads the partition back. If anything differs, it writes the original sector again.

Details, addresses and the test method are in [docs/how-it-works.md](docs/how-it-works.md). `a6000_crop.py` adds the aspect ratios 65:24 and 2.39:1. It works in an emulator, but so far probably not on a real camera, so read [docs/crop-formats.md](docs/crop-formats.md) first.

Run the tests without a camera:

```bash
python3 test_a6000_hdmi.py
python3 test_a6000_crop.py
```

## Credits

- [Sony-PMCA-RE](https://github.com/ma1co/Sony-PMCA-RE) by ma1co provides the USB access and the updater shell. It is included as a submodule.
- [fwtool.py](https://github.com/ma1co/fwtool.py) by ma1co was used to unpack the firmware.
- [a6k-emulator](https://github.com/Kagander/a6k-emulator) made it possible to test everything before touching a real camera.

The code in this repository is under the [MIT License](LICENSE).
