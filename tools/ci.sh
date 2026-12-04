#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
# CI entry point (called by .github/workflows/ci.yml): host tests and the USB map checker.
set -eu
cd "$(dirname "$0")/.."
python3 -I -W error -m unittest discover -s tests -v
python3 -I tools/usbmap.py check
tools/build.sh >/dev/null
