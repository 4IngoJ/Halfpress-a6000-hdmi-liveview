# The Mac app

Halfpress needs a Mac with Apple silicon and macOS 15 or newer. Python and libusb are inside, so there is nothing else to install.

## Install it and fix the camera

1. Open `Halfpress-<version>.dmg` from the [releases](https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview/releases) and drag Halfpress into Applications.
2. On the first start, the app asks whether the camera starts with an old photo. **Fix my camera** begins the patch.
3. Tick off the list: firmware 3.21, battery full, HDMI unplugged, USB Connection on Mass Storage.
4. The app backs up the camera. Press OK on the camera when it asks; the app waits three minutes for that. macOS asks for your password, because it does not release the camera otherwise. It also asks whether Halfpress may use a removable volume; that is your camera, so allow it.
5. Click **Change the camera** and leave the camera alone until the app says it is done. Then follow the last list, which ends with both cables plugged in.

The [risks](../README.md#before-you-change-your-camera) are the same as in the terminal, and the app runs the same `a6000_hdmi.py`. If your camera already has the patch, the app recognizes it and writes nothing. Backups are kept in `~/Library/Application Support/Halfpress/backup`. Under **Settings**, **Bring the original back** restores the camera from there.

## The pages

- **Home** opens first. It says whether the camera is ready for a call and lists what to check: battery, brightness, shutter speeds that flicker under lamps or blur movement, manual focus and symbols in the picture. Below are the live picture, your script and your latest photos.
- **Live** fills the window with the picture. Click shutter, aperture, ISO or exposure compensation and turn the dial by dragging, scrolling or with the arrow keys. Looks save all camera settings under a name; Control-Option-L switches to the next one from any app. The icons on the right add a grid, crop guides, a histogram, focus peaking, zebra stripes, a mirrored view, a magnifier and a floating self-view.
- **Library** shows photos and recordings. Open a photo and click **Edit** to add a LUT (built in or your own `.cube` files), a frame, a social media format and text. Save all of it as a style and use it on the next photo with one click. Under Frame, **Standard frame** makes the current type, width and colour the start of every new edit. **Save picture** writes a new JPEG and leaves the original alone.
- **Prompter** scrolls your script on a tablet or a second screen, alone or over the camera picture.
- **Settings** has the capture card, the folder for photos and the version. Click a keyboard shortcut there to change it.

macOS warns you when the camera battery is down to 15 %, if you allow notifications.

The menu bar icon is an outline without a camera, filled with one, and has a dot in the middle during a recording.

Allow camera access when macOS asks; that is the capture card.

Recordings go to the Mac with sound from a microphone, or to the memory card. The view tools show in the app only: a video call reads the capture card directly and gets the clean picture.

Settings, looks, styles, edits and LUTs are kept in `~/Library/Application Support/Halfpress`. The app starts `a6000_remote.py` itself and stops it when you quit, so do not run the script at the same time.

While no camera is found, the app shows which cable goes into which port and the camera setting to use. An introduction explains the setup and the functions on the first start; Settings show it again. **Feedback** in Settings fills in an issue on GitHub for you to check and send.

The app looks for a new version once a day and installs it when you say so. For that it reads [appcast.xml](../appcast.xml) from GitHub and sends nothing about you or your camera. Settings can turn this off. It only accepts updates signed with the same Apple certificate. An app you build yourself does not look for updates.

## Tablet under the teleprompter glass

1. Install adb: `brew install android-platform-tools`.
2. On the tablet, turn on [USB debugging](https://developer.android.com/studio/debug/dev-options), connect it by USB and tap **Allow**.
3. In the app, open **Prompter** and switch **Tablet** on. The picture opens in the tablet's browser; tap it for full screen.
4. Use the **Flip** and **Turn** buttons until the reflection in the glass is the right way round. The app remembers both.

The picture travels over the USB cable only. The app's picture server listens on `127.0.0.1`, and `adb reverse` lets the tablet reach it.
