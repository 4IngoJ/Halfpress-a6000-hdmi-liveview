# More aspect ratios: what we know

All addresses are for the ILCE-6000 with firmware 3.21. Last updated on 28 December 2026.

**Status: paused on 28 December 2026. The formats work in an emulator that runs the real firmware, but probably not on a real camera.** Both versions were installed on our A6000 and verified in flash:

| Version | Result on the camera |
| --- | --- |
| 1: menu entries 4:3 and 1:1, with the menu patch | no effect, the menu still shows two entries. Cause found, see the first item under "Blockers" |
| 2: sizes L, M and S of 16:9 | first impression: no effect. The photos have not been measured yet, and the cause is not confirmed |

Both versions are still installed on that camera. It starts normally. `restore` removes both.

## Start here next time

The original menu offers L, M and S for 16:9. Each size has its own settings, so each can have its own shape. This needs 18 settings and no firmware change:

| Menu | Photo | Size |
| --- | --- | --- |
| 3:2, L / M / S | 3:2 | 6000 x 4000, 4240 x 2832, 3008 x 2000 |
| 16:9, L | 65:24 | 6000 x 2208 |
| 16:9, M | 2.39:1 | 6000 x 2512 |
| 16:9, S | 16:9 | 6000 x 3376 |

The menu still says 20M, 10M and 5.1M. The original sizes M and S of 16:9 are gone while this is installed.

The memory image that the camera loads at startup also holds the original sizes, at `0x8220fd20` and `0x8a0e38e0`. Whether the camera replaces both from the settings file is not known. If it does not, 16:9 photos should keep their normal shape.

Next steps:

1. Measure the test photos: take one JPEG each in L, M and S of 16:9 and read the pixel size. With the original settings it is 6000 x 3376, 4240 x 2400 and 3008 x 1688.
2. Run `check`. It must still say `Settings: installed`. If not, the camera has replaced the values itself.
3. If the values are still there but the photos have the original sizes, find out who fills the two copies in the memory image and when. That is the most likely cause so far, not a proven one.
4. Test with a start that does not use the memory image. The emulator always starts that way. Setting `0x51000f` seems to choose the start mode (2 on our camera), but changing it on a real camera is untested and may be risky.

## The tool

It needs a backup from `a6000_hdmi.py`. The HDMI patch may be installed or not; each tool leaves the other one's change alone.

```bash
sudo .venv/bin/python a6000_crop.py check
sudo .venv/bin/python a6000_crop.py install
sudo .venv/bin/python a6000_crop.py restore
```

`restore` also removes what the first version of the tool installed: 36 settings and the menu patch. If the camera is set to 4:3 or 1:1, it stops and asks you to choose 3:2 first.

How it stays safe:

- `install` writes settings only, never the firmware. `restore` writes the firmware only if the old menu patch is still there.
- The settings are written with the camera's own commands in updater mode (`BKWR` for each value, then `BKSY`). They update both copies and the checksums. The normal camera software does not run in this mode, so nothing else writes the settings.
- Afterwards the tool reads both copies from flash. The written values must be right, and every other setting must have its old value from the files or from memory. Clock and status values (`0x51....`) are left out. If something is wrong, the tool writes the old values back.
- If a value matches neither the backup nor the new formats, the tool writes nothing.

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

**Chosen format.** Setting `0x1070012` holds it: 0 = 4:3, 1 = 3:2, 2 = 16:9, 3 = 1:1. The camera saves it when it switches off. Four more settings follow it (`0x10708d2`, `0x1070910`, `0x1070af9`, `0x1070b75`), so the tool only reads it.

**RAW.** The ARW keeps the full sensor picture in every format. Only its metadata names the cropped size, and it names size L even when M or S is selected.

## Blockers we ran into

- **The camera never runs the patched menu code.** A normal start loads a memory image from `nflasha5`. It does not contain the patched code, but it does contain its result: the object `cmnViewSettingNodeRootStlImageAspectRatio` (address `0x88eac800`) already points to the list `Type01` with 2 entries. The entries for 4:3 and 1:1 exist there, but have no parent and status 0. The emulator starts without this image, builds the list itself and shows four entries. **A patch to code that only runs during startup must therefore be checked against the objects in the image, not only against the code.**
- **The menu patch alone is not safe to use.** The new entries then select a size of 0 x 0. The camera counts the shot, shows no error and saves nothing.
- **Sizes alone are not enough.** Without JPEG target sizes the photo is lost in the same silent way. `av-cam` logs `MainJpegTargetSize == 0` and `SDF_INTRA_ERR_PARAM` and repeats the encoder call.
- **Changing only `BACKUP.BIN` has no effect.** The camera still reads the old values, although the checksum is right. With both copies changed it reads the new ones. The reason is not known. The camera's own write command always updates both.
- **No more than four entries.** A fifth needs new menu entries in code. A sixth format also needs support in the imaging core, because its tables have five columns.

- **Saving also writes values that so far exist only in memory.** On our real camera, `0x51000f`, `0x510013`, `0x510014` and `0x510036` differ from the files in updater mode. In the emulator they do not. They look like clock and status values. The first install attempt on a real camera, on 28 December 2026, therefore stopped with "Read-back differs": the check took any other change for an error. The menu was not patched, the old settings were back afterwards and the camera started normally. `check` now lists these values, and `install` accepts them.
- **After a stop with a warning, the tool cannot connect again.** The shell in the camera counts its messages and ends at a wrong number. The same stop followed by a power cut was harmless in the emulator.

## Good to know

- L, M and S of one entry do not have to share a shape. All of 1:1, 4:5, 65:24 and 2.39:1 fit next to 3:2 and 16:9 that way: "1:1" with L = 4000 x 4000 and M = 3200 x 4000, "4:3" with L = 6000 x 2208 and M = 6000 x 2512. This was tested too, but it is easy to pick the wrong format.
- "Image Size" is blank in the new formats and cannot be opened. The size chosen in 3:2 carries over.
- The menu, the display and playback show the name of the entry, not the real format.
- Playback shows the right shape. It treats 65:24 and 2.39:1 as panoramas and offers to scroll.
- The preview image in the file keeps the shape of the entry: 1440 x 1080 for "4:3", 1088 x 1080 for "1:1".
- The remaining-shots counter is a quick check. It changes with the format once the new sizes are read.
- A factory reset ("Initialize") keeps the new sizes and the menu entries and goes back to 3:2.
- 65:24 is 2.708:1. A height of 2216 would be closer, but 2208 is divisible by 16 like Sony's own L heights. Sony's S height for 16:9 (1688) is divisible by 8 only.

## Tested in the emulator

Every photo was taken with RAW & JPEG, and the files were read back from the virtual memory card. RAW kept the full picture each time.

| Format | Menu entry | JPEG |
| --- | --- | --- |
| 3:2 and 16:9 (reference) | own | 6000 x 4000, 6000 x 3376 |
| 65:24, 2.39:1 and 16:9 (current layout) | 16:9 | L 6000 x 2208, M 6000 x 2512, S 6000 x 3376 |
| 65:24 | 4:3 | L 6000 x 2208, M 4240 x 1568, S 3008 x 1112 |
| 2.39:1 | 1:1 and 4:3 | L 6000 x 2512 |
| 1:1 | 1:1 | L 4000 x 4000, M 2832 x 2832 |
| 4:5, camera level | 1:1 | L 3200 x 4000 |

Not tested: 2.39:1 in M and S, other JPEG qualities, burst, bracketing and movies after a format change.

With the current `a6000_crop.py`, over the emulator's virtual USB cable:

| Test | Result |
| --- | --- |
| `install` on an original camera, then one photo each in L, M and S of 16:9 | all three saved in the right size |
| `install` on a camera with the first version, like ours | 18 settings written and verified |
| `restore` after that | menu patch and all 54 settings back to the original, 16:9 photo is 6000 x 3376 again |

With the first version:

| Test | Result |
| --- | --- |
| `install` on an original camera, then one photo each | 65:24 and 2.39:1 saved in the right size |
| HDMI patch on top, then `restore` | formats gone, HDMI patch still there, 3:2 photo saved |
| `restore` while 1:1 is selected | refused, nothing written |
| Emulator killed 0.12, 0.26 and 0.31 seconds into the save command, which takes about 0.3 s | both copies readable each time: old values after the first two, new values after the third |

After the third kill, one start hung with a black screen, and two more starts of the same image worked. The emulator hangs like this now and then without a kill too. The test does not prove that a real power cut is harmless, so use a full battery.

## Still open

- Whether the real image processor accepts these sizes. The emulator replaces it with a model that takes any size.
- How the display and viewfinder are framed. The emulator does not crop its live picture, not even for 16:9. In the "4:3" entry the grid lines follow 4:3. `viewUnified4.so` names the ratios 2/3, 1/1, 3/4 and 9/16, so the frame is probably fixed per entry.
- Whether lens correction, exposure metering and focus areas accept sizes that differ from the entry's ratio.
- Whether other programs reject the sizes. `libBizFw.so`, `libmprctrl.so` and `libScalarDaemon.so` also refer to the size entries.
- Whether the texts "4:3" and "1:1" can be renamed. Nobody has looked yet.

## Repeat the tests

The scripts only build and run images for the emulator. They need your own backup from `a6000_hdmi.py`. The backup, the images and the memory card files contain Sony firmware and your serial number: never publish them.

| Script | Use |
| --- | --- |
| [derive_crop_menu.py](../research/derive_crop_menu.py) | checks the two menu bytes in a backup |
| [a6000_crop.py](../a6000_crop.py) | the tool; `LAYOUT` holds the formats |
| [test_a6000_crop.py](../test_a6000_crop.py) | its error cases, without a camera |
| [build_test_flash.py](../research/emulator/build_test_flash.py) | builds a flash image with the 18 settings |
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

4. After about 50 seconds, choose 16:9 and take a photo in size L.

   ```bash
   python research/emulator/drive.py run key:m wait:2 'key:right*8' key:down key:ret wait:1 key:down key:ret wait:1 shot:menu key:m wait:2 shoot
   python research/emulator/card.py run
   ```

To test the tool itself, install your unchanged `nflasha` (copied to `orig.flash`) and add `-M usb-socket=127.0.0.1:7643` to the `boot` command. Set `A6K_PMCA` as described in [how-it-works.md](how-it-works.md) and start the tool after about 50 seconds, before the camera goes to sleep. When it says "follow the instructions on the camera screen", send `key:ret` every few seconds until it continues. A run takes about two minutes. If the emulator is slow, raise the limit `range(60)` in `pmca/commands/usb.py` of that checkout.

Traps in the emulator:

- A new virtual card first asks to create an image database. Confirm with `ret`, wait about 14 seconds and confirm again. Keep a copy of the finished `run.sd` for later runs.
- Without a lens, the camera only takes photos with "Release w/o Lens" on and "AF w/ shutter" off.
- The camera goes to sleep after about a minute without a key press and then ignores keys. It also ignored keys that came too early. Check a screenshot before you trust a missing photo: one of our failed tests had simply stayed in 3:2.
- The power switch (`o`) often hangs. For a clean switch-off, wait until `RUN.log` says `sub-micro power off` (about a minute without a key press). Only then is the chosen format saved.
- Run at most two emulators at once. With four, keys and USB came too late.
- `emu.sh install` needs a NAND file that does not exist yet. An existing one fails with `/dev/nflasha missing`.
- To read the messages of the imaging core, compile `tools/avlog.c` from the emulator to `avlog.dylib` in the work folder and add `log` to the `boot` command. This is how both causes of lost photos were found.
