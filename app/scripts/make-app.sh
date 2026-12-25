#!/bin/bash
# Builds "TBN Cut.app" into your own Applications folder. It remembers this folder, so run it again if you move TBN Cut.
set -euo pipefail
cd "$(dirname "$0")/.."
APP="$HOME/Applications/TBN Cut.app"
mkdir -p build
swift build -c release --product TBNCut
BIN="$(swift build -c release --show-bin-path)/TBNCut"
if [ ! -f Resources/AppIcon.icns ]; then
  swift scripts/make-icon.swift
  iconutil -c icns build/AppIcon.iconset -o Resources/AppIcon.icns
fi
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/TBNCut"
cp Resources/AppIcon.icns "$APP/Contents/Resources/AppIcon.icns"
cp Resources/Info.plist "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :TBNCutProject string $(cd .. && pwd)" "$APP/Contents/Info.plist"
codesign --force --options runtime --sign - "$APP"
echo "Built $APP"
