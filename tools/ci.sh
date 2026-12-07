#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
# CI entry point (called by .github/workflows/ci.yml): host tests and the USB map checker.
set -eu
cd "$(dirname "$0")/.."
python3 -I -B -W error -m unittest discover -s tests -v
python3 -I -B tools/usbmap.py check
tools/build.sh >/dev/null
h1=$(python3 -I -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' build/RyzentoshPlatform.kext.zip)
sleep 2; touch src/RyzentoshPlatform/Info.plist
tools/build.sh >/dev/null
h2=$(python3 -I -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' build/RyzentoshPlatform.kext.zip)
[ "$h1" = "$h2" ] || { echo "build is not reproducible: $h1 vs $h2"; exit 1; }
echo "reproducible build: $h2"
python3 -I -B tools/release.py check
