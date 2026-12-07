<!-- SPDX-License-Identifier: BSD-3-Clause -->
# RyzentoshPlatform.kext v0.1.0-rc1 (release candidate, hardware test pending)

Part of the Ryzentosh 0.1.0-alpha non-GPU EFI. Not a release of its own: the EFI Lead drops it into the candidate EFI in place of USBToolBox + UTBMap.

## What it is
A **codeless** kext: IOKit personalities of Apple's own `AppleUSBHostMergeProperties` class (the mechanism Apple uses for the x86 iMacs), one per xHCI controller of the ASUS ROG STRIX B650E-I (BIOS 4005): `XH00` (chipset, 8 of 17 ports), `XHC0`, `XHC1`, `XHC2`. They describe each port's number and `UsbConnector` and fix the HS/SS companion pairing on the chipset controller. No executable, no Lilu, no boot-args. Design: `docs/LLMs/decisions/ADR-0001-usb-port-map.md`; RE: `docs/LLMs/re/usb-xhci-port-description.md`.

## Artifacts (reproducible; `tools/build.sh` gives the same bytes on macOS and Linux)
| File | sha256 |
|---|---|
| `RyzentoshPlatform.kext.zip` | `0a370fc7be4cba5f64c141cf155fb2db0de8d95b1b4ceb330a54386b43458deb` |
| `RyzentoshPlatform.kext/Contents/Info.plist` (the identity; there is no binary) | `5fb24f41a0940c54e022417c067da061063169f3ce857d6081733f97683aa67d` |

`release/manifest.json` carries the same hashes; CI rebuilds twice and checks both.

## Install (EFI Lead; nothing here writes to a disk)
In `config.plist` `Kernel -> Add`: **remove** `USBToolBox.kext` and `UTBMap.kext`; **add** `RyzentoshPlatform.kext` (`ExecutablePath` empty, `PlistPath` `Contents/Info.plist`, `Arch` x86_64, `Enabled` true, `MinKernel`/`MaxKernel` empty). Order does not matter. Never enable the old and new maps together.
**`PlatformInfo -> Generic -> SystemProductName` must equal an entry of `supported_models` (`MacPro7,1`).** Apple's matching rejects a personality whose `model` differs, and the internal USB audio and Bluetooth ports would be lost.

## Checks (bench)
`docs/LLMs/bench/USB-PCHECKS.md` (generated per port) with `python3 -I tools/usbmap.py verify-live` and `bench`. Sleep/wake is not part of the 0.1 checks (the GPU-neutral setup cannot sleep).

## Known issues
- Hardware test pending: this is a candidate. **None of the six SS nodes** (chipset 1 and 5, XHC0 3 and 4, XHC1 3 and 4) and the HS<->SS pairing was ever observed with a USB 3 device; the firmware's own descriptions and ASUS's connector counts agree with the map (`docs/LLMs/re/usb-desk-evidence.md`).
- Matching is by the controller's ACPI name (`XH00` exists because of the EFI's chipset-PCIe-tree DSDT patch, which must stay).
- Apple creates at most 15 ports per controller (25G241); 8 of the chipset's 17 are mapped (front-panel headers and the AURA controller are not).

Licence: BSD-3-Clause. Provenance: `PROVENANCE.md` (UTBMap facts only; USBToolBox's source was not read).
