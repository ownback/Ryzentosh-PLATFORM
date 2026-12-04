<!-- SPDX-License-Identifier: BSD-3-Clause -->
# ADR-0001: USB port map as Apple-style personalities (replaces USBToolBox + UTBMap)

Status: **proposed** (Project Lead, claude-sonnet-5-5/high; reviewed by claude-fable-5-2/high, first pass CHANGES REQUESTED, folded in). Issue: [PLATFORM#8](https://github.com/ownback/Ryzentosh-PLATFORM/issues/8).
Evidence: [usb-xhci-port-description.md](../re/usb-xhci-port-description.md) (RE of 25G241), the live IORegistry of 2026-12-04 and the recorded UTBMap (`tests/fixtures/`).

## Context

- Today two kexts describe the ports: `USBToolBox.kext` (engine, 1.2.0; it links Apple's `AppleUSBHostMergeProperties`, not Lilu) and `UTBMap.kext` (codeless map).
  The engine merges `port-count`/`ports` into the controllers **and removes the firmware's ACPI port children** (`ACPI removed by USBToolBox` is set on
  all four controllers' ACPI nodes).
- A real Mac describes its ports in one of two ways: ACPI children of the controller with `_UPC`/`_PLD` (every Mac whose firmware Apple writes), or
  `AppleUSBHostMergeProperties` personalities keyed by controller name and model in `AppleUSBHostPlatformProperties.kext` (25G241 ships `iMac20,1`,
  `iMac20,2` and `iMacPro1,1`). Both end in `AppleUSBXHCIPCI::createPort` (RE §1).
- The board's firmware (ASUS ROG STRIX B650E-I, BIOS 4005) puts an `RHUB` with one port device per port under each controller (`PRT<n>` on the CPU xHCIs, `POT<x>` on the chipset xHCI; `_ADR` = the root-hub port number, which is not the ordinal in the name). Apple's lookup (`getAcpiPort`) matches children by `_ADR`
  and `_UPC`; its types are imperfect (a USB 2-only Type-A port is declared type 3).
- Apple stops after **15 created ports per controller** in 25G241 (RE §3). The chipset xHCI (`1022:43f7`) has 17 ports; today 8 are mapped.
- Live defect found by the comparison: on the chipset controller the USB 3 nodes have **no companion** and USB 2 ports pair with **each other** (RE §4), because
  Apple pairs by position inside the xHCI protocol ranges and this controller's USB 3 ports precede its USB 2 ports in two capabilities.

## Decision

Describe the ports as **codeless personalities of class `AppleUSBHostMergeProperties`**, one per xHCI controller, exactly the interface Apple's own
`AppleUSBHostPlatformProperties` uses, inside `RyzentoshPlatform.kext`. USBToolBox.kext and UTBMap.kext leave the EFI.

- Per entry only what Apple's personalities carry: `usb-port-number` (4-byte data) and `UsbConnector`. Plus `kUSBCompanionIndex` (the key Apple reads for the
  companion, RE §4 and follow-up D) on the **USB 2 entries** of the chipset controller, where Apple's positional rule pairs wrongly: the real partner's index, or an
  index at or beyond `port-count` for USB 2-only and internal ports (so they do not pair with a neighbouring USB 2 port). USB 3 entries never need it (USB 3 ports do not ask;
  the USB 2 side links them back).
- Each personality carries **`model`** (follow-up E): `AppleUSBHostController::matchPropertyTable` rejects a merge personality without `model` equal to the platform model name
  (or a `board-id` found in the IOService plane, which does not exist here). One personality per (model, controller), named `<model>-<controller>` like Apple's. The model list
  is data (`models` in `b650e-i.json`; today `MacPro7,1`). **A SMBIOS model change (ADR-0003 / RB-0003c) needs a matching `models` entry in the same PR.** A model for which Apple already ships
  an x86 personality (`iMac20,1`, `iMac20,2`, `iMacPro1,1`: they name `XHC1`, which is one of our CPU controllers) would merge Apple's ports into ours key by key: avoid those models
  or revisit this ADR.
- No `port`, `usb-port-type`, `#comment` (USBToolBox-isms; RE §2: ignored or overwritten by Apple's code).
- Port names follow Apple's convention (`HSnn`/`SSnn` by position in the protocol's port range). They are cosmetic: matching uses `usb-port-number` only.
- The map is data (`src/usb/b650e-i.json`); the plist is generated; a checker proves the generated map equals the live UTBMap and the live IORegistry
  (ports, `UsbConnector`, speed), that Apple's pairing rule yields the intended companions, and that the 15-port limit holds.

### Port types

`UsbConnector` is the ACPI `_UPC` type Apple's code reads: 0 Type A (USB 2), 3 USB 3 Type A, 8/9/10 Type C, 255 internal. Both halves of one connector carry the
same value (as on Apple's iMac personalities). Apple special-cases only 9 (Type-C port class when an ACPI port device exists), 255 and 2; the map uses 10 for the chipset controller's USB-C port (no Type-C controller, as the firmware says) and 9 for the CPU xHCI's USB-C port with DisplayPort (also as the firmware says; the Type-C class additionally needs a `MODU` method the firmware does not have, so it is a plain port).
Internal devices (USB audio, MediaTek Bluetooth) are 255. Unwired ports are not listed (Apple powers them off). The chipset controller has 17 ports and 8 are mapped; the old map left out the front-panel header ports and the
AURA controller (the case has no front panel). Adding every header would be 8 + 9 = 17 > 15, so using a header later needs a choice, not just entries.

## Options considered

| | Option | Verdict |
|---|---|---|
| A | **Personalities of `AppleUSBHostMergeProperties` (Apple's own mechanism for x86 iMacs)** | **Chosen.** No code, no kext ordering, nothing of ours in the USB path at runtime. |
| B | Keep USBToolBox + UTBMap | Rejected: a third-party engine that deletes ACPI nodes and sets keys Apple ignores; wrong companions on the chipset xHCI; not in the end-state tree. |
| C | Our own USB map engine in code | Rejected: Apple's code already does the job from data; code adds risk for no parity gain. |
| D | Use the firmware's ACPI `_UPC`/`_PLD` alone (the way a non-iMac Mac does) | Not chosen: its types are wrong in places (USB 2-only Type-A declared 3), the XHC0 `HS02` is type 0 while its `SS02` is 3, and 17 ports exceed the 15-port limit. An SSDT correction belongs in Ryzentosh-ACPI if ever needed. |

## EFI candidate (for the Root Orchestrator / EFI Lead; nothing is staged by this PR)

- **Leaves** (`config.plist` `Kernel -> Add` and the files): `USBToolBox.kext`, `UTBMap.kext`.
- **Enters**: `RyzentoshPlatform.kext` (release artifact of this repo, `tools/build.sh`; bundle `org.ryzentosh.platform`, codeless: `ExecutablePath` empty, `PlistPath`
  `Contents/Info.plist`, `Arch` `x86_64`, `MinKernel`/`MaxKernel` empty, `Enabled` true). It needs nothing loaded before it (Apple's `AppleUSBHostMergeProperties` is in the system
  collection), so its position in the list is free.
- **Unchanged**: `Lilu`, `VirtualSMC`, `NVMeFix`, `RestrictEvents` stay until their own parts land in the same kext.
- Boot-args, NVRAM, SSDTs, `XhciPortLimit` (stays `false`): unchanged. `SSDT-EC-USBX` (USB port power) stays.
- Expected after the boot: `python3 -I tools/usbmap.py verify-live` prints `ok`; XHC controllers show no `ACPI removed by USBToolBox`.

## Risks and open points

- **A personality that does not match fails open, and badly.** If `model` differs from the running SMBIOS model, Apple falls back to the firmware's `_UPC`. In BIOS 4005 the chipset
  `GUPC` returns connectable = 0 for ports 11, 12, 16 and 17 and Apple rejects such ports: the USB audio device (11) and the MediaTek Bluetooth (16) would disappear while the rear ports still work.
  Guards: `check` rejects Apple's three x86 models and an empty list; `verify-live` fails when `hw.model` is not in `models`; the EFI side should cross-check `SystemProductName` against `models`
  when a model change is staged. The chipset controller only has the ACPI name `XH00` because the EFI's ACPI patch that makes the chipset PCIe tree unconditional (BIOS 4005 DSDT, `Device (XH00)` inside the `If` at line 12901) is in place;
  the map depends on that patch. (The separate patch at line 13497 only wraps `RHUB` and the `POT` port devices, which the map does not need: with a `ports` table Apple never reads them.)
- **Old and new map must never be enabled together:** `ports` merges key by key, and two name sets covering the same port numbers would create duplicates (first match wins, the other entry is unused).
- **Firmware ACPI children stay.** Without USBToolBox the `RHUB` port devices remain in the ACPI plane. Follow-up A-C: Apple's `getAcpiPort` finds `PRT<n>` (the walk descends into RHUB), but with a
  `ports` table the entry always wins (connectable and type are never read, no port is rejected), the extra keys are inert for plain ports, and `UsbConnector` 9 selects the Type-C class only if the
  controller node defines `MODU`. The firmware's DSDT/SSDTs define none of `MODU`, `RTPC`, `GPOC`, `TMG`, `SPWR`, `SRST` (strings checked in the BIOS 4005 dump), so every port is a plain port. [V code, V dump]
  Unproven: whether a `_STA` = 0 device gets a node at all (irrelevant to the result), and that xnu delivers the first-match notification only after all candidates are probed. By design the merge lands first: `AppleUSBHostController::start` registers a first-match notification on itself and `createPorts` runs only from `powerStateDidChangeTo` (RE follow-up E, confirmed in review); Apple's iMac personalities rely on the same order. The device test settles the remainder.
- Companion pairing on the chipset controller relies on `kUSBCompanionIndex` being honoured as RE reads it (follow-up D). The device test (`verify-live`) checks every companion.
- The chipset controller's protocol-capability layout (USB 3 ports 1-5, USB 2 ports 6-17, two USB 3 capabilities) is **inferred** from the live nodes and Apple's code; it reproduces
  all eight live companion links (checker, `model` section). The device test settles it.
- Matching is by the controller's ACPI name. A BIOS update that renames the nodes needs a recheck (same as today).
- Rollback: restore `USBToolBox.kext` + `UTBMap.kext` in `config.plist` and remove `RyzentoshPlatform.kext` (the EFI Lead keeps `EFI/OC.prev`).

## Consequences

`RyzentoshPlatform.kext` exists as a codeless bundle with a generator and checker; later parts (NVMe power, sensors) add an executable to the same bundle without touching the USB data.
