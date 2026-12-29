#!/bin/sh
# Builds macapp/build/Halfpress.app with everything it needs inside: Python, its packages, libusb and Sony-PMCA-RE.
# Needs Xcode, uv (brew install uv) and the submodule: git submodule update --init
# SIGN="Apple Development" signs with your certificate, so macOS keeps the camera permission when you build again.
# DMG=1 also packs a disk image to share. For that, sign with a "Developer ID Application" certificate.
# NOTARY=<keychain profile> has Apple check the image, so it opens on other Macs without a warning.
set -eu
cd "$(dirname "$0")"
[ -z "${DMG:-}" ] || [ -n "${SIGN:-}" ] || { echo "Set SIGN: other Macs do not open an unsigned app."; exit 1; }
[ -d ../vendor/Sony-PMCA-RE/pmca ] || { echo "Run first: git submodule update --init"; exit 1; }

# libusb, built for the oldest macOS the app supports. Homebrew's copy only runs on the macOS it was built for.
# Without pipe2, which configure finds on macOS 27 and older ones do not have.
usb=1.0.29
dylib=deps/libusb-$usb/libusb/.libs/libusb-1.0.0.dylib
if [ ! -f $dylib ]; then
    mkdir -p deps
    [ -f deps/libusb-$usb.tar.bz2 ] || curl -fL -o deps/libusb-$usb.tar.bz2 \
        https://github.com/libusb/libusb/releases/download/v$usb/libusb-$usb.tar.bz2
    echo "5977fc950f8d1395ccea9bd48c06b3f808fd3c2c961b44b0c2e6e29fc3a70a85  deps/libusb-$usb.tar.bz2" | shasum -a 256 -c -
    tar xjf deps/libusb-$usb.tar.bz2 -C deps
    (cd deps/libusb-$usb && export MACOSX_DEPLOYMENT_TARGET=15.0 ac_cv_func_pipe2=no && ./configure --disable-static >/dev/null && make -s -j4)
fi
uv python install --quiet 3.13
python=$(uv python find --managed-python 3.13)
home=$("$python" -c 'import sys; print(sys.base_prefix)')

app=build/Halfpress.app
res=$app/Contents/Resources
rm -rf build
mkdir -p "$app/Contents/MacOS" "$res/python/bin" "$res/python/lib" "$res/vendor" "$res/docs" "$res/licenses" build/AppIcon.iconset
cp Info.plist "$app/Contents/"
cp ../a6000_remote.py ../a6000_hdmi.py tablet.html "$res/"
cp ../docs/before.png ../docs/after.png "$res/docs/"
cp -R ../ui icons/*Template.svg "$res/"
if [ -z "${DMG:-}" ] && [ -d ../guide ]; then cp -R ../guide "$res/"; fi     # your own camera pictures, not for sharing

rsync -a --exclude .git --exclude __pycache__ ../vendor/Sony-PMCA-RE "$res/vendor/"
cp "$home/bin/python3.13" "$res/python/bin/"
rsync -a --exclude __pycache__ --exclude site-packages --exclude ensurepip --exclude idlelib --exclude tkinter --exclude turtledemo \
    --exclude pydoc_data --exclude 'config-*' --exclude '_tkinter*' --exclude test "$home/lib/python3.13" "$res/python/lib/"
sed -i '' "s#$home#/python#g" "$res"/python/lib/python3.13/_sysconfigdata*.py     # not the paths of this Mac, with your user name
uv pip install --quiet --python "$python" --python-platform aarch64-apple-darwin --target "$res/lib" -r ../requirements.txt
rm -rf "$res/lib/bin" "$res/lib/.lock"
cp $dylib "$res/lib/libusb-1.0.dylib"
cp ../LICENSE "$res/licenses/Halfpress.txt"
cp ../vendor/Sony-PMCA-RE/LICENSE* "$res/licenses/Sony-PMCA-RE.txt"
cp deps/libusb-$usb/COPYING "$res/licenses/libusb-$usb.txt"
cp "$home/lib/python3.13/LICENSE.txt" "$res/licenses/Python.txt"      # those of the packages are in lib/*.dist-info
find "$app" -name __pycache__ -exec rm -rf {} +

swift icon.swift ../ui/mark.svg build/icon.png
for s in 16 32 128 256 512; do
    sips -z $s $s build/icon.png --out build/AppIcon.iconset/icon_${s}x$s.png >/dev/null
    sips -z $((s * 2)) $((s * 2)) build/icon.png --out build/AppIcon.iconset/icon_${s}x$s@2x.png >/dev/null
done
iconutil -c icns build/AppIcon.iconset -o "$res/AppIcon.icns"

swiftc -O -swift-version 6 -default-isolation MainActor -enable-upcoming-feature NonisolatedNonsendingByDefault \
    -parse-as-library -target arm64-apple-macos15.0 Sources/*.swift -o "$app/Contents/MacOS/Halfpress"

sign() { codesign --force --sign "${SIGN:--}" ${SIGN:+--options runtime} ${NOTARY:+--timestamp} "$@"; }
find "$res" -type f \( -name '*.so' -o -name '*.dylib' \) -print0 | while IFS= read -r -d '' f; do sign "$f" 2>/dev/null; done
sign "$res/python/bin/python3.13"
sign --entitlements Halfpress.entitlements "$app"
codesign --verify --deep --strict "$app"
# Can this Python load everything that patching a camera needs?
env -i PYTHONPATH="$res/lib:$res/vendor/Sony-PMCA-RE" PYTHONDONTWRITEBYTECODE=1 "$res/python/bin/python3.13" -W ignore -c '
import sys, usb.backend.libusb1 as libusb, pmca.commands.usb, pmca.platform, pmca.platform.backend.usb, pmca.usb.driver.generic.libusb
assert libusb.get_backend(find_library=lambda _: sys.argv[1])' "$PWD/$res/lib/libusb-1.0.dylib"
echo "Built $(pwd)/$app"

[ -n "${DMG:-}" ] || exit 0
dmg=build/Halfpress-$(plutil -extract CFBundleShortVersionString raw Info.plist).dmg
mkdir build/image
cp -R "$app" build/image/
ln -s /Applications build/image/Applications
hdiutil create -quiet -volname Halfpress -srcfolder build/image -format ULFO "$dmg"
sign "$dmg"
if [ -n "${NOTARY:-}" ]; then
    xcrun notarytool submit "$dmg" --keychain-profile "$NOTARY" --wait
    xcrun stapler staple "$dmg"
fi
echo "Packed $(pwd)/$dmg"
