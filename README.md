# Halfpress for the Sony A6000

Use a Sony A6000 as a webcam on your Mac. It starts with the live picture instead of an old photo, and you control it from the Mac.

![Halfpress showing the live picture of a man at his desk, with the aperture dial open](docs/halfpress.jpg)

**[Download Halfpress for Mac](https://github.com/4IngoJ/a6000-hdmi-liveview/releases)** (Apple silicon, macOS 15 or newer) or see the [project page](https://didact.digital/halfpress/).

Free to use. If you want to, you can [buy me a coffee](https://buymeacoffee.com/ingoj).

## Why it exists

My Sony A6000 is my webcam, connected by HDMI and a capture card. Every time I switched it on, it opened playback first, and I had to press the shutter button halfway to get the live picture. When I forgot that before a meeting, everyone looked at some old photo I had taken.

So I changed the camera to start with the live picture, and then built Halfpress around it to control the rest from the Mac. The name comes from that half press. The A6000 is still an excellent camera, and this is for everyone who wants to keep using theirs.

## What the patch does

With original firmware, the A6000 opens **playback** when it detects an HDMI device. A capture card then shows your last photo or the message "No memory card" until you press the shutter button halfway. This patch changes two bytes in the firmware so the camera stays in **live view**. The playback button and the menu keep working.

| Original | Patched |
| --- | --- |
| ![Playback on the HDMI output: an old photo of a mountain lake](docs/before.jpg) | ![Live view on the HDMI output: a man in front of the camera, with the exposure settings around the edge](docs/after.jpg) |

This is an illustration: the symbols on the right come from an emulator of the camera software, the photos were added.

**On a Mac, the easiest way is [Halfpress](#mac-app).** The app guides you through the backup and the patch, then controls the camera. The steps under Setup do the same in the terminal.

## Read this first

- **This can brick your camera.** If it no longer starts, `restore` may not be able to reach it, and the only way back may be soldering. You do this at your own risk.
- **Only for the ILCE-6000 with firmware 3.21.** The tool stops on any other model or version. The A5000, A5100 and A6300 are not supported.
- Tested on one real camera, from a Mac with Apple silicon. Linux may work but is untested. Windows is not supported.
- Patching from inside the Halfpress app has been tested on a simulated camera only. It runs the same `a6000_hdmi.py` that was tested in the terminal on the real one.
- If your A6000 already shows the live picture over HDMI, you do not need the patch. The app works without it.
- [SuperOpenMemories](https://github.com/RegenJacob/SuperOpenMemories) solves the same HDMI problem without writing to flash: an app on the camera changes the running program after every power-on.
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

## Remote control from the Mac

`a6000_remote.py` shows the HDMI picture and controls the camera over USB, with both cables connected at the same time. The script itself does not change the firmware.

Tested on one real A6000 with a Mac with Apple silicon.

1. Do the [setup](#setup-macos) above. You also need an HDMI capture card.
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

## Mac app

Halfpress is the same remote control as an app, with a menu bar icon, a photo editor and a teleprompter. It needs a Mac with Apple silicon and macOS 15 or newer. Python and libusb are inside, so there is nothing else to install.

1. Open `Halfpress-<version>.dmg` from the [releases](https://github.com/4IngoJ/a6000-hdmi-liveview/releases) and drag Halfpress into Applications.
2. On the first start, the app asks whether the camera starts with an old photo. **Fix my camera** begins the patch.
3. Tick off the list: firmware 3.21, battery full, HDMI unplugged, USB Connection on Mass Storage.
4. The app backs up the camera. macOS asks for your password, because it does not release the camera otherwise.
5. Click **Change the camera** and leave the camera alone until the app says it is done. Then follow the last list, which ends with both cables plugged in.

The [risks](#read-this-first) are the same as in the terminal, and the app runs the same `a6000_hdmi.py`. If your camera already has the patch, the app recognizes it and writes nothing. Backups are kept in `~/Library/Application Support/Halfpress/backup`. Under **Settings**, **Bring the original back** restores the camera from there.

The menu bar icon is an outline without a camera, filled with one, and has a dot in the middle during a recording.

Allow camera access when macOS asks; that is the capture card.

- **Home** opens first. It says whether the camera is ready and shows the live picture, your script and your latest photos.
- **Live** fills the window with the picture. Click shutter, aperture, ISO or exposure compensation and turn the dial by dragging, scrolling or with the arrow keys. Looks save all camera settings under a name. The icons on the right add a grid, crop guides, a histogram, focus peaking, zebra stripes, a mirrored view, a magnifier and a floating self-view.
- **Library** shows photos and recordings. Open a photo and click **Edit** to add a LUT (built in or your own `.cube` files), a frame, a social media format and text. Save all of it as a style and use it on the next photo with one click. Under Frame, **Standard frame** makes the current type, width and colour the start of every new edit. **Save picture** writes a new JPEG and leaves the original alone.
- **Prompter** scrolls your script on a tablet or a second screen, alone or over the camera picture.
- **Settings** has the capture card, the folder for photos and the version. Click a keyboard shortcut there to change it.

Recordings go to the Mac with sound from a microphone, or to the memory card. The view tools show in the app only: a video call reads the capture card directly and gets the clean picture.

Settings, looks, styles, edits and LUTs are kept in `~/Library/Application Support/Halfpress`. The app starts `a6000_remote.py` itself and stops it when you quit, so do not run the script at the same time.

While no camera is found, the app shows which cable goes into which port and the camera setting to use. An introduction explains the setup and the functions on the first start; Settings show it again. **Feedback** in Settings fills in an issue on GitHub for you to check and send.

The app looks for a new version once a day and installs it when you say so. For that it reads [appcast.xml](appcast.xml) from GitHub and sends nothing about you or your camera. Settings can turn this off. It only accepts updates signed with the same Apple certificate. An app you build yourself does not look for updates.

The man and the lake, here and in the app, were made with AI. The pictures of the camera in the introduction and the connection guide were made with AI from real photos. The markings on a real camera can look slightly different.

### Tablet under the teleprompter glass

1. Install adb: `brew install android-platform-tools`.
2. On the tablet, turn on [USB debugging](https://developer.android.com/studio/debug/dev-options), connect it by USB and tap **Allow**.
3. In the app, open **Prompter** and switch **Tablet** on. The picture opens in the tablet's browser; tap it for full screen.
4. Use the **Flip** and **Turn** buttons until the reflection in the glass is the right way round. The app remembers both.

The picture travels over the USB cable only. The app's picture server listens on `127.0.0.1`, and `adb reverse` lets the tablet reach it.

### Build it yourself

You need Xcode and [uv](https://docs.astral.sh/uv/), which fetches the Python that goes into the app.

```bash
git submodule update --init
macapp/build.sh && open macapp/build/Halfpress.app
```

macOS asks for camera access again after every build, unless you sign with your own certificate: `SIGN="Apple Development" macapp/build.sh`. The first lines of `build.sh` explain how to pack a disk image and have Apple check it.

## How it works

The tool writes one 512-byte sector, in which two bytes differ. Before that it checks model, version and a checksum of the firmware, and compares the whole 100 MB partition with your backup. Afterwards it reads the partition back. If anything differs, it writes the original sector again.

Details, addresses and the test method are in [docs/how-it-works.md](docs/how-it-works.md).

Run the tests without a camera:

```bash
python3 test_a6000_hdmi.py
python3 test_setup.py
python3 test_a6000_remote.py
node test_compose.js
```

## Use it, fork it, change it

The code is under the [MIT License](LICENSE). You may use it, change it and share your own version, also commercially, as long as you keep the license text.

- **Your own version:** [fork the repository](https://github.com/4IngoJ/a6000-hdmi-liveview/fork) and change it there. [Build it yourself](#build-it-yourself) explains how to make the app. Please give a changed app its own name and bundle identifier.
- **This repository:** only the maintainer can change it. Bug reports are welcome as [issues](https://github.com/4IngoJ/a6000-hdmi-liveview/issues). Pull requests may be accepted or declined.
- **Bug reports:** never attach your `backup` folder. It contains Sony firmware and the serial number of your camera.

## Credits

- [Sparkle](https://sparkle-project.org) installs the updates of the Mac app.
- [Sony-PMCA-RE](https://github.com/ma1co/Sony-PMCA-RE) by ma1co provides the USB access and the updater shell. It is included as a submodule.
- [fwtool.py](https://github.com/ma1co/fwtool.py) by ma1co was used to unpack the firmware.
- [libgphoto2](https://github.com/gphoto/libgphoto2) documents Sony's USB remote protocol, which `a6000_remote.py` uses.
- [libusb](https://github.com/libusb/libusb) 1.0.29 (LGPL 2.1) is inside the Mac app as a separate, replaceable library, next to [Python](https://www.python.org) and the packages from `requirements.txt`. Their licenses are in the app under `Contents/Resources`.
- [Lexend](https://github.com/googlefonts/lexend) is the typeface of the app, under the [SIL Open Font License](ui/Lexend-OFL.txt).
- [a6k-emulator](https://github.com/Kagander/a6k-emulator) made it possible to test everything before touching a real camera.
