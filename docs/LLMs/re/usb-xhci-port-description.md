<!-- SPDX-License-Identifier: BSD-3-Clause -->

# xHCI port description and companion pairing (Apple USB host stack, x86_64)

Date: 2026-12-04. Build: macOS 26.7.1 **25G241**, x86_64. Author: reverse-engineer worker (claude-opus-5-5). Method: read-only. REA (Ghidra 12.2) decompile,
`otool -tV`, `nm`, `objdump -r` on thin x86_64 slices lipo'd from KDK_26.7.1_25G241, plus `ioreg` on this boot. No Apple code or listing is kept here;
pseudocode below is paraphrased. Offsets are vmaddr in the thin slice; for these slices `__text` vmaddr == file offset.

Labels: **[V]** read in the 25G241 binary at the given offset or observed live; **[I]** inferred from what was read.

| Binary (KDK) | sha256 (thin x86_64) | LC_UUID |
|---|---|---|
| AppleUSBXHCIPCI | 5998823f…0a78d6d6 | AB6A228E-531D-3ABD-9BFB-FE56B0C68C4C |
| AppleUSBXHCI | c65f129f…2dd9c12c | 4F5E24C5-4FEA-32DA-A8AD-D2FEFEF3ABF2 |
| IOUSBHostFamily | 9d79d7f1…50828d5f | AB1CBC87-FCA9-34C1-8F95-30E490B92D2D |

## 1. Where a port's description comes from

`AppleUSBXHCIPCI::createPort(cap, n, ordinal)` @0x5d2c. `n` is the xHCI root-hub port number (1-based, PORTSC at op base + 0x400 + 0x10*(n-1)) taken
from the Supported Protocol capability ranges; `ordinal` is the running count of created ports + 1. [V]

Order of sources [V 0x5d4c, 0x5624, 0x5712, 0x5880]:
1. If the controller itself has an OSDictionary property `ports` (plain `getProperty`, not recursive): table = `getPortPropertyTable(n)`.
2. Else, if the controller's ACPI device has any ACPI-plane child: table = `createPortPropertyTable(getAcpiPort(n), n)`.
3. Else `AppleUSBXHCI::createPort` @0xeb08 (no description; `portDictionary(n, type, 0)`).
In 1 and 2, `getAcpiPort(n)` is also called; when it returns a device, ACPI extras are added (section 2).
If table is NULL, createPort returns NULL: the port is **not created** and `createPorts` clears PORTSC.PP (powers it off). [V 0x5d2c; AppleUSBXHCI 0xde52/0xe1d0]

- `getPortPropertyTable(n)` @0x5712: iterates the `ports` dictionary; for each entry that is an OSDictionary, casts `usb-port-number` to **OSData** and compares its
  first 4 bytes (LE uint32) with `n`. First match wins (iteration order of OSDictionary, no duplicate check). Returns a deep copy (`copyCollection`) and sets
  `name` = the entry's key. The key is used for nothing else. [V]
- `getAcpiPort(n)` @0x5624: recursive walk of the controller's ACPI node; match = `strtoul(getLocation(), 16) == n` (the _ADR) **and** `_UPC` exists. [V]
- `createPortPropertyTable(dev, n)` @0x5880: evaluates `_UPC`; element 0 = connectable, element 1 = connector type. Missing _UPC or element 0 → connectable 1;
  missing element 1 → `UsbConnector` = **0xFE** (0x5a1d). Connectable 0 → table rejected (port not created) unless NVRAM `usb-options` bit 1 (0x2) is set
  (`AppleUSBHostController::getNvramOptions` @0x169f4 reads `/options:usb-options`); then `UsbConnectable` = 0 is stored. Keys: `UsbConnector` (OSNumber),
  `usb-port-number` (OSData 4), `name` (ACPI node name), optional `UsbConnectable`. [V]

## 2. What ends up on the port node

1. Whole table (every key of the `ports` entry, e.g. `#comment`). [V code + live]
2. `table->merge(AppleUSBHostPort::portDictionary(n, 6, ordinal))` @IOUSBHostFamily 0x186d2: sets `usb-port-number` = n and `usb-port-location` = ordinal,
   **overwriting** entry values. Type 6 writes **no** `usb-port-type`. portDictionary returns NULL if n == 0, type > 6, location > 15, or (n > 15 and location == 0). [V]
3. If an ACPI port device exists: from its `device-properties` (only keys not already present) `UsbCPortNumber`, `UsbPowerSource`, `kUSBWakePortCurrentLimit`,
   `kUSBSleepPortCurrentLimit`, `kUSBCompanionIndex`; `UsbCompanionLS/FS/HS/SS/SSP` dictionaries {`UsbCompanionControllerName`, `UsbCompanionPortNumber`} built from ACPI
   objects `LS/FS/HS/SS/SSP` (or `_LS/_FS/_HS/_SS/_SSP`); card-reader (`kUSBHostPortPropertyCardReader` + SPWR/SRST/U3SD) and Type-C (`UsbConnector` == 9, 0x6368,
   + MODU) controller links; `port-timing` from `TMG`. Type-C and card-reader port classes are only chosen in this branch. [V 0x5d2c]
4. `AppleUSBHostPort::init(OSDictionary*)` @0x18a3a: requires `usb-port-number` as OSData of exactly 4 bytes, non-zero; sets `port` = `usb-port-number`. [V]
5. `UsbProtocolCompanion (1.x|2.0|3.x)` = IOService path of the companion, set by `registerCompanionPort` (section 4). [V]
- `usb-port-location` = creation ordinal (1..15); live locationID nibble follows it (XH00: SS02 number 5, location 2, locationID 0x01200000). [V live]
- `usb-port-type` is read only by `getPortTypeFromDictionary` @0x18978 and only as **OSData** (1..5 → enum via table @0x726a8 = {1,3,2,5,2}); otherwise the
  internal type comes from `UsbConnector` (OSNumber): 0xFF → 2 (internal), 9 → 5, 2 → 4, anything else → 0; no UsbConnector → 6. [V]

## 3. Port count and the 15-port limit

- `AppleUSBXHCI::createPorts` @0xd9e2 sets maxPorts = HCSPARAMS1[31:24], then `AppleUSBHostController::createPorts` @0x165e4 replaces it with `port-count`
  (OSData uint32, `getProperty(..., kIORegistryIterateRecursively|Parents)` so a parent may supply it) and sizes the port array. [V]
- Ports in a protocol range above maxPorts: "extended capability defines >maxPorts", powered off. [V]
- **Hard limit still present in 25G241:** before each `createPort`, `cmpl $0xf, created; jae limit` @0xdef8 → "ports limit reached. Not creating the remaining %d
  ports" (panic in `createPorts.cold.1` if debug flag bit 31). Only successfully created ports count. portDictionary also rejects location > 15 (0x18709). [V]
- Apple's iMac20,1/20,2-XHC1 personalities (AppleUSBHostPlatformProperties) use `port-count` 22 with 11 entries; iMacPro1,1 uses 22 with **15** entries. Entry keys
  in Apple personalities: `usb-port-number`, `UsbConnector`, `kUSBHostPortPropertyCardReader*`, `kUSBDeviceDescriptorOverride` only (no `port`, `usb-port-type`,
  `kUSBCompanionIndex`). [V disk]

## 4. Companion pairing

`AppleUSBHostPort::getCompanionPort(speed, wait)` @0x2216c: if the port has `UsbCompanion{LS,FS,HS,SS,SSP}[speed]` (OSDictionary) it name-matches a controller and
a port by `usb-port-number`; otherwise it calls the controller's `getCompanionPort` (vtable 0xa78 = `AppleUSBXHCI::getCompanionPort` @0x881c → gated) and passes the
result to `registerCompanionPort`. The base `AppleUSBHostController::getCompanionPort` @0x16062 returns 0. [V]

`AppleUSBXHCI::getCompanionPortGated` @0x888c, paraphrased [V 0x8bef-0x9043]:
```
scan protocol caps in list order: "USB " major 3 -> (o3,c3) = this cap; "USB " major 2 -> (o2,c2) = this cap
  stop as soon as c2 != 0 and c3 != 0           // so o3 is the LAST USB3 cap seen before the first USB2 cap (if USB3 caps come first)
if port index i in [o2-1, o2-1+c2) and speed >= SS: idx = kUSBCompanionIndex ?: (o3-1) + (i-(o2-1))
if port index i in [o3-1, o3-1+c3) and speed <  SS: idx = kUSBCompanionIndex ?: (o2-1) + (i-(o3-1))
companion = (idx < maxPorts) ? ports[idx] : NULL   // NULL -> kIOReturnNotFound
```
No use of UsbConnector, usb-port-location, names, _PLD or _UPC. `kUSBCompanionIndex` is an OSNumber, a **0-based port index** (= companion usb-port-number − 1).

`registerCompanionPort(c)` @0x22708: for each `UsbProtocol (1.x|2.0|3.x)` that **c** has, sets `UsbProtocolCompanion (...)` = c's path; if c is 2.0 and self is 1.x,
or c is 3.x and self is 2.0, it calls `c->registerCompanionPort(self)` (back-link). xHCI USB2 ports carry both 1.x and 2.0. [V]

Live explanation (XH00, 600-series chipset xHCI, `UsbHostControllerProtocolRevision` 3.2) [I, consistent with all 8 created nodes]: the controller exposes two USB3
caps (port 1; ports 2-5) before the USB2 cap (ports 6-17). The scan keeps o3 = 2, c3 = 4, o2 = 6, c2 = 12. Then HS01(6)→port 2 (not created), HS02(10)→port 6 =
HS01 (a USB2 port, so HS02 and, by back-link, HS01 get 1.x/2.0 companions = each other), HS04(11)→port 7 (none), HS03(15)→port 11 = HS04, HS05/HS06→12/13 (none),
SS01(1) is outside [2,5] (no lookup), SS02(5)→port 9 (none). On the Ryzen CPU xHCIs (USB2 cap 1-2, USB3 cap 3-4) the rule gives HS0k↔SS0k. [V live]

Description that pairs right: put `kUSBCompanionIndex` (integer) on the USB2 entry = SS port number − 1 (HS01: 0, HS02: 4); optionally the reverse on SS entries
inside the recorded USB3 range (SS02: 9); back-links cover the rest. A USB2-only connector whose position lands on another created port (HS03) needs an index that
yields no port (e.g. ≥ port-count). Alternative: `UsbCompanionSS`/`UsbCompanionHS` dictionaries (cross-controller form; success path [I]).

## 5. Validation

- `UsbConnector`: no range check anywhere; must be OSNumber. Special values only: 9 (Type-C class + MODU, ACPI branch), 0xFF (internal), 2 (ExpressCard). 8 and 10
  are treated as standard. [V xrefs: 0x5ab2, 0x6334 in XHCIPCI; 0x189d0 in IOUSBHostFamily; none in AppleUSBXHCI]
- Duplicate `usb-port-number`: first match in dictionary iteration order, the other entry is silently unused. [V 0x5712]
- Protocol: USB3 with minor > 2 or USB2 with minor ≠ 0 → "unsupported protocol", not created, unless `usb-options` bit 1. [V 0x5d2c, 0xeb08]

## Open
- Exact protocol-capability layout of the chipset xHCI (read PCI MMIO or enable AppleUSBXHCI debug logging to see "port %d USB 3.%x").
- Why XHC0 HS01 (UsbConnector 9) is an AppleUSB20XHCIPort, not TypeCPort: implies `getAcpiPort(1)` found no ACPI child with `_ADR` 1 and `_UPC` (not checked).
- Success path of the `UsbCompanionXX` matching wait (Ghidra removed blocks around `waitForMatchingService`).
