#!/usr/bin/env bash
# Taskuary.app and its disk image, on a Mac: pip install '.[mssql,desktop,build,bundle]' first. Output: dist/Taskuary-Mac-Apple.dmg or -Intel.dmg
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(uname -m)" = arm64 ] && chip=Apple || chip=Intel
set=build/taskuary.iconset; mkdir -p "$set"
for s in 16 32 128 256; do
  sips -z $s $s assets/taskuary-512.png --out "$set/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) assets/taskuary-512.png --out "$set/icon_${s}x${s}@2x.png" >/dev/null
done
cp assets/taskuary-512.png "$set/icon_512x512.png"
iconutil -c icns "$set" -o build/taskuary.icns
TASKUARY_ICNS="$PWD/build/taskuary.icns" pyinstaller --noconfirm taskuary.spec
codesign --verify --deep --strict dist/Taskuary.app
# the window a person sees when they open the download: the app, and the Applications folder to drag it to
box=build/dmg; rm -rf "$box"; mkdir -p "$box"
ditto dist/Taskuary.app "$box/Taskuary.app"; ln -s /Applications "$box/Applications"
for try in 1 2 3; do hdiutil create -volname Taskuary -srcfolder "$box" -ov -format UDZO "dist/Taskuary-Mac-$chip.dmg" && break; [ $try = 3 ] && exit 1; sleep 5; done
