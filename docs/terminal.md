# Everything in the terminal

The [Mac app](mac-app.md) does all of this with buttons. These steps are for people who prefer the command line. Read [what can go wrong](../README.md#before-you-change-your-camera) first.

- The tools were tested from a Mac with Apple silicon. Linux may work but is untested. Windows is not supported.
- The backup cannot read every bootloader part on every camera. The patch does not touch the bootloader.

## Setup

You need [Homebrew](https://brew.sh), Python 3.11 or newer, and about 1.5 GB of free space.

```bash
brew install libusb python
git clone https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview.git
cd Halfpress-a6000-hdmi-liveview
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

## Remote control

`a6000_remote.py` shows the HDMI picture and controls the camera over USB, with both cables connected at the same time. The script itself does not change the firmware.

Tested on one real A6000 with a Mac with Apple silicon.

1. Do the [setup](#setup) above. You also need an HDMI capture card.
2. On the camera, set **MENU → Setup → USB Connection** to **PC Remote**. Set it back to **Mass Storage** before you use `a6000_hdmi.py`.
3. Connect HDMI (through the capture card) and USB, close the menu on the camera, then run (without `sudo`):

   ```bash
   .venv/bin/python a6000_remote.py
   ```

4. The page opens in your browser. Allow it to use the camera; this is how it shows the capture card.

You can take photos (button or space bar), hold the focus, record movies, and change shutter speed, aperture, ISO, exposure compensation, quality, image size, aspect ratio, focus mode, drive mode, white balance and metering. The exposure mode (P/A/S/M) stays on the camera's dial.

- **Photos are saved on the Mac**, in full resolution, including RAW: `Pictures/A6000`, or `--folder DIR`. In PC Remote mode the A6000 sends photos to the computer, and it offers no setting for the memory card.
- **Movies are recorded on the memory card** and are not copied to the Mac.
- **Photos need the mode dial on a photo mode.** With the dial on Movie, the camera ignores the shutter button. Movies start in both positions.
- The program does not read a live picture over USB. Without a capture card the controls still work, but there is no preview.
- While the program runs, macOS cannot use the camera for anything else. It may stop the system's photo import service (`ptpcamerad`), which macOS starts again by itself.
- The page is only reachable from your own computer.
