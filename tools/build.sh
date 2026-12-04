#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
# Assemble build/RyzentoshPlatform.kext from src/ (codeless for now: USB personalities only),
# then zip it and write the sha256s. Does not load or install anything.
#
# Reproducible: the plist is generated deterministically (sorted keys), file modes and mtimes are
# normalised, and the zip is written from a sorted file list with -X (no extra attributes), so the
# same source tree gives the same zip bytes on any macOS host.
set -eu
cd "$(dirname "$0")/.."
export LC_ALL=C TZ=UTC
python3 -I tools/usbmap.py check
out=build/RyzentoshPlatform.kext
rm -rf build/RyzentoshPlatform.kext build/RyzentoshPlatform.kext.zip build/RyzentoshPlatform.kext.zip.sha256
mkdir -p "$out/Contents"
cp src/RyzentoshPlatform/Info.plist "$out/Contents/Info.plist"
plutil -lint "$out/Contents/Info.plist"
find "$out" -type d -exec chmod 755 {} +
find "$out" -type f -exec chmod 644 {} +
find "$out" -exec touch -t 202601010000.00 {} +
(cd build && find RyzentoshPlatform.kext | sort | /usr/bin/zip -q -X -@ RyzentoshPlatform.kext.zip)
{
  shasum -a 256 build/RyzentoshPlatform.kext.zip
  shasum -a 256 "$out/Contents/Info.plist"
} | tee build/RyzentoshPlatform.kext.sha256
