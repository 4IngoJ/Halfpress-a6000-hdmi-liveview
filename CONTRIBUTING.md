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
```

## Your own version

[Fork the repository](https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview/fork) and change it there. Please give a changed app its own name and bundle identifier.

Only the maintainer can change this repository. Pull requests may be accepted or declined.
