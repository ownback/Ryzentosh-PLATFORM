#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
# CI entry point (called by .github/workflows/ci.yml): host tests and the USB map checker.
set -eu
cd "$(dirname "$0")/.."
python3 -I -W error -m unittest discover -s tests -v
python3 -I tools/usbmap.py check
tools/build.sh >/dev/null
h1=$(shasum -a 256 build/RyzentoshPlatform.kext.zip)
sleep 2; touch src/RyzentoshPlatform/Info.plist
tools/build.sh >/dev/null
h2=$(shasum -a 256 build/RyzentoshPlatform.kext.zip)
[ "$h1" = "$h2" ] || { echo "build is not reproducible: $h1 vs $h2"; exit 1; }
echo "reproducible build: $h2"
