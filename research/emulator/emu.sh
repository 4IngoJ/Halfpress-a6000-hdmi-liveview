#!/bin/bash
# Runs the A6000 firmware in a6k-emulator, without a window and without network.
#   emu.sh install NAME.flash        -> NAME.nand (about 10 s)
#   emu.sh boot NAME.nand RUN [log] [QEMU options]
#                                    -> runs until "drive.py RUN quit"; "log" also writes RUN.av (slower)
# Needs: A6K_EMU = built emulator, A6K_FW = unpacked nflasha3 of firmware 3.21 (vmlinux.bin, av-cam.bin).
# All files are in the current folder. See docs/crop-formats.md.
set -e
: "${A6K_EMU:?}" "${A6K_FW:?}"
Q=$A6K_EMU/qemu/build/qemu-system-arm
COMMON=(-m 1G -kernel "$A6K_FW/vmlinux.bin" -audiodev none,id=snd0 -nic none -display none -serial null -serial null)
case $1 in
install)
    n=${2%.flash}
    [ ! -e "$n.nand" ] || { echo "$n.nand exists. The emulator must create it itself, move it away first."; exit 1; }
    : > "$n.log"
    "$Q" -M "sony-a6000,debug-console=on,nand=$n.nand,provision=$2,audiodev=snd0" "${COMMON[@]}" \
        -initrd "$A6K_EMU/provision/prov.cpio" -serial "file:$n.log" -monitor none > /dev/null 2>&1 & p=$!
    for _ in $(seq 60); do grep -aq 'a6k-provision: OK' "$n.log" && break; sleep 1; done
    kill $p
    grep -a 'a6k-provision: OK' "$n.log" ;;
boot)
    r=$3
    cp "$2" "$r.nand"
    [ -f "$r.sd" ] || python3 "$A6K_EMU/tools/mksd.py" "$r.sd" 2 > /dev/null
    extra=()
    [ ! -f live.pgm ] || extra+=(-global cxd90014-aif.lv-source=file:live.pgm)
    [ ! -f still.ppm ] || extra+=(-global cxd90014-sa.still-source=file:still.ppm)
    # the two addresses are the ends of av-cam's printf functions (3.21)
    shift 3
    [ "$1" != log ] || { shift; extra+=(-plugin "./avlog.dylib,log=0x435ab89a:4,log=0x4390273c:13" -d plugin -D "$r.av"); }
    exec "$Q" -M "sony-a6000,audiodev=snd0,submicro=on,submicro-frames=$A6K_EMU/data/submicro_frames.bin,nand=$r.nand,loader=$A6K_EMU/provision/loader.cpio,warm-resume=off,preload=$A6K_EMU/data/handoff_80021000.bin@0x80021000" \
        "${COMMON[@]}" -serial null -drive "if=sd,file=$r.sd,format=raw" "${extra[@]}" "$@" \
        -qmp "unix:$r.q,server=on,wait=off" > "$r.log" 2>&1 ;;
*) sed -n 2,7p "$0"; exit 1 ;;
esac
