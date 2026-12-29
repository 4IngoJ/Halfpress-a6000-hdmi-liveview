#!/bin/sh
# Builds macapp/build/Halfpress.app. SIGN="Apple Development" signs with your certificate, so macOS keeps the camera
# permission when you build again. Needs the .venv from the README's setup (or PYTHON=... with pyusb installed).
set -eu
cd "$(dirname "$0")"
python=${PYTHON:-../.venv/bin/python}
usb=$("$python" -c 'import os, usb; print(os.path.dirname(usb.__file__))') ||
    { echo "pyusb not found. Do the setup in README.md first, or set PYTHON."; exit 1; }

app=build/Halfpress.app
rm -rf build
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/lib" build/AppIcon.iconset
cp Info.plist "$app/Contents/"
cp ../a6000_remote.py tablet.html "$app/Contents/Resources/"
cp -R "$usb" "$app/Contents/Resources/lib/"
cp -R ../ui icons/*Template.svg "$app/Contents/Resources/"
[ -d ../guide ] && cp -R ../guide "$app/Contents/Resources/"   # your own camera pictures, if any
find "$app" -name __pycache__ -exec rm -rf {} +

swift icon.swift ../ui/mark.svg build/icon.png
for s in 16 32 128 256 512; do
    sips -z $s $s build/icon.png --out build/AppIcon.iconset/icon_${s}x$s.png >/dev/null
    sips -z $((s * 2)) $((s * 2)) build/icon.png --out build/AppIcon.iconset/icon_${s}x$s@2x.png >/dev/null
done
iconutil -c icns build/AppIcon.iconset -o "$app/Contents/Resources/AppIcon.icns"

swiftc -O -swift-version 6 -default-isolation MainActor -enable-upcoming-feature NonisolatedNonsendingByDefault \
    -parse-as-library -target "$(uname -m)-apple-macos15.0" Sources/*.swift -o "$app/Contents/MacOS/Halfpress"
codesign --force --sign "${SIGN:--}" "$app"
echo "Built $(pwd)/$app"
