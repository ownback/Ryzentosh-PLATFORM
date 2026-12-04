#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
# Assemble build/RyzentoshPlatform.kext from src/ (codeless for now: USB personalities only),
# then zip it and write the sha256. Does not load or install anything.
set -eu
cd "$(dirname "$0")/.."
python3 -I tools/usbmap.py check
out=build/RyzentoshPlatform.kext
rm -rf build/RyzentoshPlatform.kext build/RyzentoshPlatform.kext.zip
mkdir -p "$out/Contents"
cp src/RyzentoshPlatform/Info.plist "$out/Contents/Info.plist"
plutil -lint "$out/Contents/Info.plist"
(cd build && /usr/bin/zip -q -X -r RyzentoshPlatform.kext.zip RyzentoshPlatform.kext)
shasum -a 256 build/RyzentoshPlatform.kext.zip | tee build/RyzentoshPlatform.kext.zip.sha256
