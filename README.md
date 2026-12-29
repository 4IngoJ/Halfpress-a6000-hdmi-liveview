<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="ui/logo.svg">
    <img src="docs/logo-black.svg" alt="Halfpress" width="260">
  </picture>
</h1>

<p align="center"><b>Your Sony A6000 as a webcam, live when you switch it on.</b><br>
No old photo at the start of a call, and you control the camera from your Mac.</p>

<p align="center"><a href="https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview/releases"><b>Download free for Mac</b></a> &nbsp;|&nbsp; <a href="https://didact.digital/halfpress/">Website</a> &nbsp;|&nbsp; <a href="docs/mac-app.md">Guide</a> &nbsp;|&nbsp; <a href="https://buymeacoffee.com/ingoj">Buy me a coffee</a></p>

![Halfpress showing the live picture of a man at his desk, with the aperture dial open](docs/halfpress.jpg)

## I joined the meeting. My camera showed an old photo.

My Sony A6000 is my webcam, connected by HDMI and a capture card. Every time I switched it on, it opened playback first, and I had to press the shutter button halfway to get the live picture. When I forgot that before a meeting, everyone looked at some old photo I had taken.

So I changed the camera to start with the live picture, and then built Halfpress around it to control the rest from the Mac. The name comes from that half press. The A6000 is still an excellent camera, and this is for everyone who wants to keep using theirs.

| Before | After |
| --- | --- |
| ![The camera plays an old photo of a mountain lake](docs/before.jpg) | ![The camera shows the man in front of it, with its settings around the edge](docs/after.jpg) |
| An old photo, until you press the shutter halfway | You, as soon as the camera is on |

## What you can do with it

- **Start live.** Halfpress changes two bytes in the camera's firmware, once. The HDMI cable can stay in.
- **Fix the picture while you talk.** Shutter, aperture, ISO, white balance and focus are on your Mac. Save them as looks for day and evening.
- **Take photos straight to the Mac**, RAW included, and finish them with LUTs, frames and text.
- **Read your notes and look into the lens**, with a prompter on a second screen or an Android tablet.

| Photo editor | Prompter |
| --- | --- |
| ![The photo editor with a portrait in a white frame](docs/editor.jpg) | ![The prompter with a script and its speed](docs/prompter.jpg) |

## Get started

You need a Sony A6000, an HDMI capture card, a micro HDMI and a micro USB cable, and a Mac with Apple silicon and macOS 15 or newer.

1. [Download Halfpress](https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview/releases) and drag it into Applications.
2. Switch the camera on with HDMI plugged in. If it starts with an old photo, click **Fix my camera** in the app and follow the list. If not, skip this.
3. Set **USB Connection** to **PC Remote** in the camera menu under Setup, and plug in both cables. **HDMI Info. Display: Off**, in the same menu, keeps the camera's symbols out of the picture. For calls, turn the mode dial to **Movie**: the live picture is sharper there.
4. Choose the capture card as the camera in Zoom, Teams or OBS.

## Before you change your camera

**Changing the firmware can break the camera for good.** If it no longer starts, Halfpress may not be able to put the backup back, and the only way out may be soldering. You do this at your own risk.

- **Only the ILCE-6000 with firmware 3.21.** Halfpress stops on any other model or version, such as the A5000, A5100 or A6300.
- **Tested on one real camera.** Backup, change and restore all ran from the app on it, with version 2.7.
- **A full backup comes first.** It can bring the original back, as long as the camera still starts and connects by USB.
- **You may not need it.** If your A6000 already starts live, leave the firmware alone. The app works without the change.
- **There is a way without writing to the camera's flash.** [SuperOpenMemories](https://github.com/RegenJacob/SuperOpenMemories) solves the same problem with an app on the camera.

## Read more

| | |
| --- | --- |
| [The Mac app](docs/mac-app.md) | All pages and settings, the tablet as a teleprompter, updates |
| [In the terminal](docs/terminal.md) | Backup, patch, restore and remote control without the app |
| [How it works](docs/how-it-works.md) | The two bytes, their addresses and how it was tested |
| [Build and contribute](CONTRIBUTING.md) | Build the app, run the tests, report a problem |
| [Credits](docs/credits.md) | The projects Halfpress is built on |

## Free to use

If you want to, you can [buy me a coffee](https://buymeacoffee.com/ingoj). The code is under the [MIT License](LICENSE): use it, change it and share your own version, also commercially, as long as you keep the license text.

<sub>Halfpress is not affiliated with Sony and contains no Sony firmware. The camera screens above are an illustration: the symbols come from an emulator of the camera software, the photos were added. The man and the lake, here and in the app, were made with AI. The pictures of the camera in the introduction and the connection guide were made with AI from real photos. The markings on a real camera can look slightly different.</sub>
