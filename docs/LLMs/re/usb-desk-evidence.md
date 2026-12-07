<!-- SPDX-License-Identifier: BSD-3-Clause -->
# USB map: desk evidence for every row (release 0.1.0-alpha)

Date: 2026-12-07. Board: ASUS ROG STRIX B650E-I GAMING WIFI, BIOS 4005. Map under test: `src/usb/b650e-i.json` (RyzentoshPlatform.kext v0.1.0-rc1).
Why this note exists: the owner will not repeat the per-port plug test (the map reproduces the UTBMap that came from their earlier physical mapping), so each row is closed by independent desk evidence.
Labels: **fw** = the firmware's own USB descriptions, evaluated; **spec** = ASUS's published connector counts; **owner** = the earlier physical mapping (the device named in UTBMap's comments); **live** = a device seen on that port in the running IORegistry; **ext** = another person's published map (data only).

## 1. Sources

- **fw.** The BIOS 4005 DSDT has, under each xHCI, an `RHUB` with one port device per root-hub port (`_ADR` = the xHCI port number), each with `_UPC` (connector type) and `_PLD` (visible flag and a *group token*: ports with the same token are the two halves of one physical connector). The methods are small; `tools/research/fw_usb_decode.py` is a transcription of them, tested in `tests/test_fw_usb_decode.py` against our map. The DSDT dump is private (not in the repo): BIOS 4005, `DSDT.aml` sha256 `04b1c5ede7d8c74078b17183850bab5d7550aee6629c3f45a665f93dfde1bfd0`, disassembled with ACPICA iasl 20260930. The chipset table below is the transcription's output.
- **spec.** ASUS spec page (accessed 2026-12-07): <https://rog.asus.com/us/motherboards/rog-strix/rog-strix-b650e-i-gaming-wifi-model/spec/> (the DE page agrees). Rear I/O "Total 8": 1 x USB 3.2 Gen 2x2 Type-C; 4 x Gen 2 Type-A + 1 x Gen 2 Type-C (DP alt mode); 2 x USB 2.0 Type-A. Internal "Total 5": 1 x USB 3.2 Gen 2 connector (front USB-C), 1 x Gen 1 header (2 ports), 1 x USB 2.0 header (2 ports). ASUS does not say which controller serves which port, and the manual/block diagram was not reachable (a regional page that lists 12 rear / 7 front conflicts with the spec pages and is treated as unverified).
- **ext.** `ryanilano/hackintosh-asus-b650ef-amd` (MIT; a UTBMap for the **B650E-F**, a different board with the same chipset family; read as data only, nothing copied): <https://github.com/ryanilano/hackintosh-asus-b650ef-amd>. No map for the -I was found. A linux-hardware.org probe and a Windows device-tree dump for the -I were not found either.
- **owner / live.** UTBMap's per-port comments (devices used in the 2026-11-22 mapping; they name a device only for HS halves); `ioreg` of the running system on 2026-12-04 (devices seen: the USB audio and Bluetooth devices on chipset ports 11 and 16, a keyboard on XHC0 port 2, a mouse on XHC1 port 1). That ioreg output is not committed (the registry fixture records ports, not devices); `usbmap.py bench` records devices on the next bench run.

## 2. Which controller serves which connector (fw + spec)

Counting the firmware's connectable ports against ASUS's totals closes exactly:

| Physical connector (ASUS) | Count | Controller | Ports (USB 3 / USB 2) |
|---|---|---|---|
| rear USB 3.2 Gen 2x2 Type-C | 1 | chipset XH00 | 1 / 6 (fw type 10, group 0x0B) |
| rear USB 3.2 Gen 2 Type-A | 1 | chipset XH00 | 5 / 10 (fw type 3, group 0x10) |
| rear USB 2.0 Type-A | 1 | chipset XH00 | - / 15 (fw says type 3; USB 2-only per spec and owner) |
| rear USB 3.2 Gen 2 Type-C (DP) | 1 | CPU XHC0 | 3 / 1 (fw type 9, group 1) |
| rear USB 3.2 Gen 2 Type-A | 1 | CPU XHC0 | 4 / 2 (fw type 3 / 0, group 2) |
| rear USB 3.2 Gen 2 Type-A | 2 | CPU XHC1 | 3 / 1 and 4 / 2 (fw type 3 / 0, groups 5, 6) |
| rear USB 2.0 Type-A | 1 | CPU XHC2 | - / 1 (fw type 0) |
| **rear total** | **8** | | = ASUS "Total 8" |
| front USB 3.2 Gen 2 connector (USB-C) | 1 | chipset | 4 / 9 (fw type 9, group 0x0F) |
| front USB 3.2 Gen 1 header | 2 ports | chipset | 2 / 7 and 3 / 8 (fw type 3, groups 0x0D, 0x0E) |
| front USB 2.0 header | 2 ports | chipset | - / 13 and - / 14 (fw type 0) |
| internal, not connectable in the fw | | chipset | 11 (USB audio, seen live), 12 (not mapped; the ASUS Aura/ARGB controller is the likely user, [I]), 16 (MediaTek Bluetooth, seen live), 17 (nothing identified) |

Chipset firmware table (all 17 root-hub ports; `fw_usb_decode.py` output): connectable 1-10 (pairs 1-6, 2-7, 3-8, 4-9, 5-10 share a group token, which is the physical pairing and equals our companions), 13-15 connectable, **11, 12, 16, 17 not connectable** (the firmware calls them internal). This is consistent with the capability layout inferred in the ADR (USB 3 ports 1-5, USB 2 ports 6-17); it says nothing about the order of the xHCI capabilities, which the ADR's pairing model relies on and the explicit `kUSBCompanionIndex` values make irrelevant.
The CPU controllers' firmware pairs 1-3 and 2-4 on XHC0 and XHC1 (groups 1/2 and 5/6), again equal to our companions.

Deliberate differences between the firmware and our map (all in `tests/test_fw_usb_decode.py`):
- the USB 2 half of a USB 3 Type-A port is type 0 in the firmware (the Windows view) but 3 in our map, like Apple's own personalities (XHC0 port 2, XHC1 ports 1 and 2);
- chipset port 15: the firmware says type 3, ASUS lists 2 rear USB 2.0 ports and the owner found it USB 2-only: ours is 0;
- chipset USB-C is type 10 (Gen 2x2, no switch) in both; the CPU USB-C is type 9 in both.

## 3. Public map of a sibling board (ext, data only)

B650E-F UTBMap (its author's labels): XH00 port-count 17; port 1 rear USB-C (type 9), 2 and 3 front USB-A, 4 front USB-C, 5 rear USB-A 3.2 Gen 2, with USB 2 halves 6, 7, 8, 9 (the rear C and the three front ports) and an internal header at 11 and 13; rear USB 2.0 Type-A at 15 and 17; port 16 internal; CPU controllers differ (different board).
Agreements with our -I map: chipset port-count 17; ports 1 and 5 are the rear USB 3 ports and 6 the USB 2 half of port 1; 2-4 and 7-9 are the front-panel ports; port 15 is a rear USB 2 port; 16 is internal. This is the same family of firmware tables as the -I's, which is why the structure matches the decode above.
Differences, all explained by the boards differing: the -F has a second rear USB 2 port at 17 where the -I has XHC2's port; the -F has no rear USB-A at 10 (the -I does: ASUS Gen 2 Type-A, fw type 3, group 0x10); 11 and 16 are USB-header/internal on the -F, but on the -I they are the USB audio codec (seen live) and the Bluetooth module (seen live); CPU-controller port numbers differ. Treat it as structural support only.
Licence: MIT per the repository's LICENSE file (GitHub's detector says "Other"); nothing was copied.

## 4. Verdict per mapped row

Status vocabulary. **CONFIRMED** = a physical observation (owner or live) agrees with the firmware and the spec: used for the **HS halves and the internal ports**. **fw + spec only** = the firmware and ASUS's counts agree but nothing was ever plugged into that node: used for **every SS node and for the pairing HS <-> SS**. The pairing rests on the firmware's group tokens (1-6 is also supported by the sibling board's map); no USB 3 device has been plugged on this board, so the SS node's existence on its connector, not only its speed, is physically unobserved. UTBMap's own comments say "unverified" for all six SS nodes. The practical worst case is bounded: every rear HS and SS node is mapped, so a wrong pairing would show as a USB 3 device running at USB 2 speed on one connector.

| Row | Connector (ASUS) | Evidence | Verdict |
|---|---|---|---|
| XH00 #6 HS | rear USB-C Gen 2x2 | fw type 10, spec, owner (iPad), ext (port 6 = USB 2 half of 1) | CONFIRMED |
| XH00 #1 SS | same connector | fw type 10 + group pair with 6, spec, ext | fw + spec only (untested) |
| XH00 #10 HS | rear USB-A Gen 2 | fw type 3, spec, owner (USB stick); ext: absent in the -F | CONFIRMED |
| XH00 #5 SS | same connector | fw type 3 + group pair with 10, spec, ext (SS05 rear A) | fw + spec only (untested) |
| XH00 #15 HS | rear USB-A USB 2.0 | spec, owner (stick + mouse, USB 2 only), ext (rear USB 2 at 15); fw says type 3 (declared difference) | CONFIRMED |
| XH00 #11 HS | internal USB audio (ALC4080 class) | live (the audio device `0b05:1a5c` sits on this port), fw not connectable | CONFIRMED |
| XH00 #16 HS | internal Bluetooth (MT7922) | live (the Bluetooth device `0489:e0e2` sits on this port), fw not connectable | CONFIRMED |
| XH00 #17 HS | internal, nothing identified | fw not connectable; no device seen on Linux or macOS | OPEN, harmless: kept so no device is lost (ASUS lists no 17th rear port) |
| XHC0 #1 HS | rear USB-C Gen 2 with DP | fw type 9, spec, owner (iPad) | CONFIRMED |
| XHC0 #3 SS | same connector | fw type 9 + group pair with 1, spec | fw + spec only (untested) |
| XHC0 #2 HS | rear USB-A Gen 2 | fw type 0 (ours 3), spec, live (a USB 2 keyboard) | CONFIRMED |
| XHC0 #4 SS | same connector | fw type 3 + group pair with 2, spec | fw + spec only (untested) |
| XHC1 #1 HS | rear USB-A Gen 2 | fw type 0 (ours 3), spec, live (a USB 2 mouse) | CONFIRMED |
| XHC1 #3 SS | same connector | fw type 3 + group pair with 1, spec | fw + spec only (untested) |
| XHC1 #2 HS | rear USB-A Gen 2 | fw type 0 (ours 3), spec, owner | CONFIRMED |
| XHC1 #4 SS | same connector | fw type 3 + group pair with 2, spec | fw + spec only (untested) |
| XHC2 #1 HS | rear USB-A USB 2.0 | fw type 0, spec, owner | CONFIRMED |

Summary for the release matrix: 11 of 17 rows CONFIRMED physically (all HS and internal ports with a device), 1 OPEN and harmless (chipset 17), **6 SS nodes fw + spec only**: their existence on the connector, their USB 3 speed and the HS<->SS pairing have never been observed with a USB 3 device. One USB 3 stick per rear connector settles it.

Not mapped on purpose (case without a front panel): chipset 2, 3, 4 and 7, 8, 9 (front USB 3 header and USB-C connector), 13 and 14 (USB 2 header), 12 (not connectable; likely Aura). **15-port budget:** Apple creates at most 15 ports per controller; the chipset has 8 mapped. Connecting the front panel adds 2, 3, 4, 7, 8, 9 (14 total, fits); adding the USB 2 header as well (13, 14) would make 16, so drop port 17 (nothing on it) first.

## 5. What stays a listed limitation
- **The six SS nodes** (chipset 1 and 5, XHC0 #3 and #4, XHC1 #3 and #4) and the HS <-> SS pairing are physically untested: the desk evidence (firmware + spec) makes them very likely correct but does not observe them, and says nothing about link speed. A source that settles speed was not found (no -I report, no Windows or Linux device dump). One USB 3 stick on each rear connector settles it; the P-checks already say how.
- Port 17's purpose is unknown.
- Everything above about the -F map is structural support, not proof for the -I.
- Linux ground truth (bridge task 0007: `lsusb -t`, sysfs `connect_type`) and the bench's plug log (`usbwatch`) were not available for this note; either would upgrade the SS rows only if a USB 3 device was plugged.
