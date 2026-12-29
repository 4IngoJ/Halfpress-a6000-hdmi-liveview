# Credits

- [Sparkle](https://sparkle-project.org) installs the updates of the Mac app.
- [Sony-PMCA-RE](https://github.com/ma1co/Sony-PMCA-RE) by ma1co provides the USB access and the updater shell. It is included as a submodule.
- [fwtool.py](https://github.com/ma1co/fwtool.py) by ma1co was used to unpack the firmware.
- [libgphoto2](https://github.com/gphoto/libgphoto2) documents Sony's USB remote protocol, which `a6000_remote.py` uses.
- [libusb](https://github.com/libusb/libusb) 1.0.29 (LGPL 2.1) is inside the Mac app as a separate, replaceable library, next to [Python](https://www.python.org) and the packages from `requirements.txt`. Their licenses are in the app under `Contents/Resources`.
- [Lexend](https://github.com/googlefonts/lexend) is the typeface of the app, under the [SIL Open Font License](../ui/Lexend-OFL.txt).
- [a6k-emulator](https://github.com/Kagander/a6k-emulator) made it possible to test everything before touching a real camera.
