# More aspect ratios: research notes

Goal: choose 1:1, 4:5 and a letterbox format in the camera menu, shown in the display and viewfinder like 3:2 and 16:9, while RAW keeps the full picture.

**Status: research only. Nothing here has been written to a camera, and there is no patch to install yet.**

Everything below comes from reading Sony's 3.21 updater. Its `nflasha15` has the SHA-256 that `a6000_hdmi.py` checks, so the offsets apply to every A6000 with 3.21.

## What the firmware already has

**Menu.** `CautionConfig.so` contains entries for 3:2, 16:9, 4:3 and 1:1, with texts. `CmnViewSettingNodeStlImageAspectRatio::_getSubNode` (`0x108d64`) picks one of three lists by model type (setting `0x01070316`, `0x1d` on the A6000):

| List | Formats |
| --- | --- |
| `Type01` (used by the A6000) | 3:2, 16:9 |
| `TypeDSCEntry` | 3:2, 4:3, 16:9, 1:1 |
| `Default` | 3:2, 16:9, 4:3, 1:1 |

Replacing `cbnz` with `nop` at `0x108d96` selects `Default`. As with the HDMI patch, both bytes are literals in the compressed image, they share one sector, and the warm-start image does not contain this code:

| Offset in `nflasha15` | Original | Patched |
| --- | --- | --- |
| `0x3274543` | `23` | `00` |
| `0x3274544` | `b9` | `bf` |

[research/derive_crop_menu.py](../research/derive_crop_menu.py) checks this.

**Image sizes.** The imaging core (`av-cam.bin`, `GetImageSizeFromBackup_Still` at `0x437f6d80`) does not contain the still image sizes. It reads them from the camera's settings, one entry of 8 bytes per format and size (width, height, pixels):

| Format | L | M | S | Value for L |
| --- | --- | --- | --- | --- |
| 1:1 | `0x502b9` | `0x502be` | `0x502c3` | empty |
| 16:9 | `0x502ba` | `0x502bf` | `0x502c4` | 6000 x 3376 |
| 17:9 | `0x502bb` | `0x502c0` | `0x502c5` | empty |
| 3:2 | `0x502bc` | `0x502c1` | `0x502c6` | 6000 x 4000 |
| 4:3 | `0x502bd` | `0x502c2` | `0x502c7` | empty |

A second table, `0x502ce` to `0x502dc`, is read by `GetImageAspectFromBackup`. The order of the formats is derived from its placeholder values (1:1, 17:9, 4:3) for the empty entries.

So the menu patch alone is **not safe to use**: the new entries would select an image size of 0 x 0, which `av-cam` treats as an error.

## Plan

There are two unused formats that both the menu and the imaging core accept: 4:3 and 1:1. A third one has to replace 16:9 or needs new code.

| Format | Size | Slot |
| --- | --- | --- |
| 1:1 | 4000 x 4000 | 1:1 |
| 4:5, camera upright | 5000 x 4000 | 4:3 |
| 4:5, camera level | 3200 x 4000 | 4:3 |
| Letterbox 2.39:1 | 6000 x 2512 | open |

## Not known yet

- How the display and viewfinder are framed. The user interface seems to use fixed ratios per format (`viewUnified4.so` names 2/3, 1/1, 3/4 and 9/16), so a 4:3 slot holding 4:5 may still show a 4:3 frame.
- Whether lens correction, exposure metering and focus areas accept sizes that differ from the slot's ratio.
- Whether other programs reject the formats. `libBizFw.so`, `libmprctrl.so` and `libScalarDaemon.so` also refer to the size entries.
- Whether RAW files keep the full picture in the new formats. The A6000 does this for 16:9; it must be checked with real files.

Next step: 1:1 in the emulator, because it needs no replaced slot. Then 4:5 and letterbox.
