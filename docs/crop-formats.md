# More aspect ratios: research notes

Goal: choose 1:1, 4:5, 65:24 and a letterbox format in the camera menu, shown in the display and viewfinder like 3:2 and 16:9, while RAW keeps the full picture.

**Status: works in an emulator that runs the real 3.21 firmware. Nothing here has been written to a camera, and there is no patch to install yet.**

The offsets come from Sony's 3.21 updater. Its `nflasha15` has the SHA-256 that `a6000_hdmi.py` checks, so the offsets apply to every A6000 with 3.21.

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

**JPEG target sizes.** A third table holds the largest JPEG size in KB, with six entries per format and image size (`ReadBackup_MainJpegTargetSize`, called at `0x437f84ec`). It is empty for 1:1, 17:9 and 4:3 too. With an empty entry the camera counts the shot but never saves it: `av-cam` logs `MainJpegTargetSize == 0` and repeats the encoder call without end.

| First entry | 1:1 | 16:9 | 17:9 | 3:2 | 4:3 |
| --- | --- | --- | --- | --- | --- |
| L | `0x50217` | `0x5000c` | `0x5021d` | `0x50012` | `0x50018` |
| M | `0x50223` | `0x5001e` | `0x50229` | `0x50024` | `0x5002a` |
| S | `0x5022f` | `0x50030` | `0x50235` | `0x50036` | `0x5003c` |

So the menu patch alone is **not safe to use**: the new entries would select an image size of 0 x 0 and photos would be lost.

**Two copies.** The settings are stored twice in `nflasha2`, as `BACKUP.BIN` and `BACKUP.BAK`. When only `BACKUP.BIN` was changed, with a correct checksum, the emulated camera still read the old values. With both copies changed it read the new ones. Why it prefers the second copy is not known.

[research/derive_crop_sizes.py](../research/derive_crop_sizes.py) lists the entries to change for a given `Backup.bin`. The target sizes are the 3:2 values scaled by pixel count.

## Tested in the emulator

Each photo was taken with RAW & JPEG at size L, and the files were read back from the virtual memory card.

| Format | Slot | JPEG | RAW |
| --- | --- | --- | --- |
| 1:1 | 1:1 | 4000 x 4000 | full picture |
| 65:24 (2.7:1) | 4:3 | 6000 x 2208 | full picture |
| 4:5, camera level | 1:1 | 3200 x 4000 | full picture |
| Letterbox 2.39:1 | 4:3 | 6000 x 2512 | full picture |

1:1 at size M gave 2832 x 2832 and 65:24 at size S gave 3008 x 1112. Playback shows all four with the right shape.

Known flaws:

- The menu shows the name of the slot, so 65:24 appears as "4:3".
- "Image Size" is blank in the new formats and cannot be opened. The size chosen in 3:2 carries over.
- Playback treats 65:24 and 2.39:1 as panoramas and offers to scroll.
- The preview image stored in the file keeps the shape of the slot (1440 x 1080 for 65:24 in the 4:3 slot).

## Slots

Only 1:1 and 4:3 are unused and accepted by both the menu and the imaging core. The menu has no entry for 17:9, so a fifth slot needs new code. Each slot has its own entries for L, M and S, though, and these do not have to share a shape. All four formats fit that way, and 3:2 and 16:9 stay as they are:

| Aspect ratio in the menu | L | M | S |
| --- | --- | --- | --- |
| 1:1 | 1:1, 4000 x 4000 | 4:5, 3200 x 4000 | 1:1, 2000 x 2000 |
| 4:3 | 65:24, 6000 x 2208 | 2.39:1, 6000 x 2512 | 65:24, 3008 x 1112 |

All L and M formats saved correct JPEGs from this one image in the emulator, and RAW kept the full picture. The size has to be chosen in 3:2 first, because "Image Size" cannot be opened in the new formats. The RAW metadata names the L size of the slot even when M is selected.

## Not known yet

- How the display and viewfinder are framed. The emulator does not crop its live picture, not even for 16:9, and the grid lines in the 4:3 slot follow 4:3.
- Whether the real image processor accepts these sizes. The emulator replaces it with a model that takes any size.
- Whether lens correction, exposure metering and focus areas accept sizes that differ from the slot's ratio.
- How to write both copies of the settings on a camera safely. The running camera also writes them.

Next step: a tool that changes the settings and can restore them.
