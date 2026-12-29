# Build it, change it, report a problem

## Report a problem

Open an [issue](https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview/issues), or use **Feedback** in the settings of the app. Never attach your `backup` folder: it contains Sony firmware and the serial number of your camera.

It also helps to hear that the change worked on your A6000.

## Build the Mac app

You need Xcode and [uv](https://docs.astral.sh/uv/), which fetches the Python that goes into the app.

```bash
git submodule update --init
macapp/build.sh && open macapp/build/Halfpress.app
```

macOS asks for camera access again after every build, unless you sign with your own certificate: `SIGN="Apple Development" macapp/build.sh`. The first lines of `build.sh` explain how to pack a disk image and have Apple check it.

## Run the tests

They need no camera:

```bash
python3 test_a6000_hdmi.py
python3 test_setup.py
python3 test_a6000_remote.py
node test_compose.js
node test_keys.js
node test_ready.js
```

## Test on a real camera

The tests above cannot show problems with USB, macOS permissions or the time you need at the camera. Go through this before a release that changes the backup, the patch or how the app starts them. [How it works](docs/how-it-works.md#getting-at-the-camera-on-macos) explains what we ran into. This writes to the camera, so the [risks](README.md#before-you-change-your-camera) apply.

1. Keep a copy of the backup on another disk.
2. Quit every other Halfpress. The copy in Applications looks the same as your build; check the version in Settings.
3. If the camera has the patch, use **Bring the original back**. Then take the battery out for 10 seconds and start with HDMI and a memory card: the old photo must appear.
4. Start like a new user. With Halfpress closed, move `~/Library/Application Support/Halfpress` aside and run `tccutil reset SystemPolicyRemovableVolumes local.a6000remote`, so that macOS asks for permission again.
5. Go through the introduction and **Fix my camera**, doing only what the app says. Note where you have to guess.
6. Restart the camera with HDMI: the live picture must appear at once. Then try the controls, a photo, a recording and a video call.

After a failed attempt, switch the camera off and on before the next one. The full output of the last run is in `setup.log` in the same folder.

## Your own version

[Fork the repository](https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview/fork) and change it there. Please give a changed app its own name and bundle identifier.

Only the maintainer can change this repository. Pull requests may be accepted or declined.
