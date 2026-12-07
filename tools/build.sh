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
python3 -I -c 'import plistlib,sys; plistlib.load(open(sys.argv[1],"rb"))' "$out/Contents/Info.plist"
find "$out" -type d -exec chmod 755 {} +
find "$out" -type f -exec chmod 644 {} +
find "$out" -exec touch -t 202601010000.00 {} +
(cd build && find RyzentoshPlatform.kext | sort | zip -q -X -@ RyzentoshPlatform.kext.zip)
python3 -I - build/RyzentoshPlatform.kext.zip "$out/Contents/Info.plist" <<'PY' | tee build/RyzentoshPlatform.kext.sha256
import hashlib, sys
for p in sys.argv[1:]:
    print("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest(), p))
PY
