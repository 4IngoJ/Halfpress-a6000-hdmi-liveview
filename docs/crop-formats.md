# More aspect ratios: what we know

All addresses are for the ILCE-6000 with firmware 3.21. Last updated on 28 December 2026.

**Status: works in an emulator that runs the real firmware. Nothing here has been written to a camera, and there is no install tool yet.**

## Start here next time

Chosen layout: 3:2, 16:9, 65:24 and 2.39:1, each picked directly in the aspect ratio menu.

| Menu entry | Photo | L | M | S |
| --- | --- | --- | --- | --- |
| 3:2 | 3:2 | 6000 x 4000 | 4240 x 2832 | 3008 x 2000 |
| 16:9 | 16:9 | 6000 x 3376 | 4240 x 2400 | 3008 x 1688 |
| 4:3 | 65:24 | 6000 x 2208 | 4240 x 1568 | 3008 x 1112 |
| 1:1 | 2.39:1 | 6000 x 2512 | 4240 x 1776 | 3008 x 1256 |

Three changes are needed, and all three are known:

1. Two bytes in `nflasha15` make the menu show 4:3 and 1:1.
2. The settings get image sizes, aspect values and JPEG target sizes for these two entries.
3. Both copies of the settings file get the same change.

Open work, in this order:

1. Find a safe way to write the settings on a camera, with restore.
2. Build the install tool and test it in the emulator, restore included.
3. Try it on the real camera and check the open questions at the end of this page.

## How the camera handles aspect ratios

Three parts have to agree: the menu, the imaging core and the settings.

**Menu.** `CautionConfig.so` has fixed entries for 3:2, 16:9, 4:3 and 1:1, with texts. There is none for 17:9. `CmnViewSettingNodeStlImageAspectRatio::_getSubNode` (`0x108d64`) picks one of three lists by model type (setting `0x01070316`, `0x1d` on the A6000):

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

**Imaging core.** `av-cam.bin` (load address `0x43541000`) knows five formats, in this order in every table: 1:1, 16:9, 17:9, 3:2, 4:3. It holds only the numbers of the settings entries. The values come from the settings, so they can be changed without touching code. The function at `0x435613b0` reads one entry (`r0` = number).

**Image size.** `GetImageSizeFromBackup_Still` (`0x437f6d80`) reads 8 bytes: width and height (16 bit), then pixels (32 bit).

| Size | 1:1 | 16:9 | 17:9 | 3:2 | 4:3 |
| --- | --- | --- | --- | --- | --- |
| L | `0x502b9` | `0x502ba` | `0x502bb` | `0x502bc` | `0x502bd` |
| M | `0x502be` | `0x502bf` | `0x502c0` | `0x502c1` | `0x502c2` |
| S | `0x502c3` | `0x502c4` | `0x502c5` | `0x502c6` | `0x502c7` |

**Aspect value.** `GetImageAspectFromBackup` reads 4 bytes: width and height. For 3:2 and 16:9 these hold the size in pixels, for the unused formats the plain ratio, such as 4 and 3. The L row starts at `0x502d8`, M at `0x502ce`, S at `0x502d3`.

**JPEG target size.** `ReadBackup_MainJpegTargetSize` (call at `0x437f84ec`) reads the largest JPEG size in KB. Each format and size has six entries. On this camera the first two are empty even for 3:2, and RAW & JPEG used the third.

| First entry | 1:1 | 16:9 | 17:9 | 3:2 | 4:3 |
| --- | --- | --- | --- | --- | --- |
| L | `0x50217` | `0x5000c` | `0x5021d` | `0x50012` | `0x50018` |
| M | `0x50223` | `0x5001e` | `0x50229` | `0x50024` | `0x5002a` |
| S | `0x5022f` | `0x50030` | `0x50235` | `0x50036` | `0x5003c` |

Sizes and targets are empty for 1:1, 17:9 and 4:3. The script scales the 3:2 targets by pixel count.

**Settings file.** `nflasha2` stores it twice, as `BACKUP.BIN` and `BACKUP.BAK`. On the examined camera both were identical, at `0x8800` and `0xec800` in the partition. The checksum is the sum of all bytes except its own four, at `0x20`; `BackupFile` in Sony-PMCA-RE reads and updates it.

**RAW.** The ARW keeps the full sensor picture in every format. Only its metadata names the cropped size, and it names size L even when M or S is selected.

## Blockers we ran into

- **The menu patch alone is not safe to use.** The new entries then select a size of 0 x 0. The camera counts the shot, shows no error and saves nothing.
- **Sizes alone are not enough.** Without JPEG target sizes the photo is lost in the same silent way. `av-cam` logs `MainJpegTargetSize == 0` and `SDF_INTRA_ERR_PARAM` and repeats the encoder call.
- **Changing only `BACKUP.BIN` has no effect.** The camera still reads the old values, although the checksum is right. With both copies changed it reads the new ones. The reason is not known.
- **No more than four entries.** A fifth needs new menu entries in code. A sixth format also needs support in the imaging core, because its tables have five columns.

## Good to know

- L, M and S of one entry do not have to share a shape. All of 1:1, 4:5, 65:24 and 2.39:1 fit next to 3:2 and 16:9 that way: "1:1" with L = 4000 x 4000 and M = 3200 x 4000, "4:3" with L = 6000 x 2208 and M = 6000 x 2512. This was tested too, but it is easy to pick the wrong format.
- "Image Size" is blank in the new formats and cannot be opened. The size chosen in 3:2 carries over.
- The menu, the display and playback show the name of the entry, not the real format.
- Playback shows the right shape. It treats 65:24 and 2.39:1 as panoramas and offers to scroll.
- The preview image in the file keeps the shape of the entry: 1440 x 1080 for "4:3", 1088 x 1080 for "1:1".
- The remaining-shots counter is a quick check. It changes with the format once the new sizes are read.
- 65:24 is 2.708:1. A height of 2216 would be closer, but 2208 is divisible by 16 like Sony's own L heights. Sony's S height for 16:9 (1688) is divisible by 8 only.

## Tested in the emulator

Every photo was taken with RAW & JPEG, and the files were read back from the virtual memory card. RAW kept the full picture each time.

| Format | Menu entry | JPEG |
| --- | --- | --- |
| 3:2 and 16:9 (reference) | own | 6000 x 4000, 6000 x 3376 |
| 65:24 | 4:3 | L 6000 x 2208, M 4240 x 1568, S 3008 x 1112 |
| 2.39:1 | 1:1 and 4:3 | L 6000 x 2512 |
| 1:1 | 1:1 | L 4000 x 4000, M 2832 x 2832 |
| 4:5, camera level | 1:1 | L 3200 x 4000 |

Not tested: 2.39:1 in M and S, other JPEG qualities, burst, bracketing, movies after a format change, and starting the camera again with a new format selected. After one restart the emulated camera was back in 3:2, but it had been quit without switching it off first.

## Still open

- Whether the real image processor accepts these sizes. The emulator replaces it with a model that takes any size.
- How the display and viewfinder are framed. The emulator does not crop its live picture, not even for 16:9. In the "4:3" entry the grid lines follow 4:3. `viewUnified4.so` names the ratios 2/3, 1/1, 3/4 and 9/16, so the frame is probably fixed per entry.
- Whether lens correction, exposure metering and focus areas accept sizes that differ from the entry's ratio.
- Whether other programs reject the sizes. `libBizFw.so`, `libmprctrl.so` and `libScalarDaemon.so` also refer to the size entries.
- How to write both copies of the settings safely. The running camera also writes them, so a change can be overwritten or mixed with an old state.
- Whether the texts "4:3" and "1:1" can be renamed. Nobody has looked yet.

## Repeat the tests

The scripts only build and run images for the emulator. They need your own backup from `a6000_hdmi.py`. The backup, the images and the memory card files contain Sony firmware and your serial number: never publish them.

| Script | Use |
| --- | --- |
| [derive_crop_menu.py](../research/derive_crop_menu.py) | checks the two menu bytes in a backup |
| [derive_crop_sizes.py](../research/derive_crop_sizes.py) | lists the settings to change; `LAYOUT` holds the formats |
| [build_test_flash.py](../research/emulator/build_test_flash.py) | builds a flash image with all three changes |
| [emu.sh](../research/emulator/emu.sh) | installs and starts the image in the emulator |
| [drive.py](../research/emulator/drive.py) | presses keys, takes photos and screenshots |
| [card.py](../research/emulator/card.py) | reads the photos from the virtual card and prints their sizes |

1. Build [a6k-emulator](https://github.com/Kagander/a6k-emulator) and prepare its data as its README describes. Set `A6K_EMU` to the emulator folder and `A6K_FW` to the unpacked `nflasha3` of firmware 3.21.
2. Work in an empty folder outside the repository. The emulator can use your own pictures as the scene: `still.ppm` (P6, 1536 x 1024) for photos and `live.pgm` (P5, 1024 x 516) for the live view.
3. Build and start. `boot` keeps running, so use a second terminal for the next step.

   ```bash
   python research/emulator/build_test_flash.py BACKUP crop.flash
   research/emulator/emu.sh install crop.flash
   research/emulator/emu.sh boot crop.nand run
   ```

4. After about 50 seconds, choose "4:3" and take a photo. `down*3` chooses "1:1".

   ```bash
   python research/emulator/drive.py run key:m wait:2 'key:right*8' key:down key:ret wait:1 'key:down*2' key:ret wait:1 shot:menu key:m wait:2 shoot
   python research/emulator/card.py run
   ```

Traps in the emulator:

- A new virtual card first asks to create an image database. Confirm with `ret`, wait about 14 seconds and confirm again. Keep a copy of the finished `run.sd` for later runs.
- Without a lens, the camera only takes photos with "Release w/o Lens" on and "AF w/ shutter" off.
- The camera goes to sleep after about a minute without a key press and then ignores keys. It also ignored keys that came too early. Check a screenshot before you trust a missing photo: one of our failed tests had simply stayed in 3:2.
- `install` needs a NAND file that does not exist yet. An existing one fails with `/dev/nflasha missing`.
- To read the messages of the imaging core, compile `tools/avlog.c` from the emulator to `avlog.dylib` in the work folder and add `log` to the `boot` command. This is how both causes of lost photos were found.
