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
SS01(1) and SS02(5) get no companion of their own: USB 3 ports never ask (follow-up D), so they only get a link when a USB 2 port names them (here none does). On the Ryzen CPU xHCIs (USB2 cap 1-2, USB3 cap 3-4) the rule gives HS0k↔SS0k. [V live]

Description that pairs right: put `kUSBCompanionIndex` (integer) on the USB2 entry = SS port number − 1 (HS01: 0, HS02: 4); USB3 ports never ask (Follow-up D),
the back-link covers them. A USB2-only connector whose position lands on another created port (HS03) needs an index that
yields no port (e.g. ≥ port-count). Alternative: `UsbCompanionSS`/`UsbCompanionHS` dictionaries (cross-controller form; success path [I]).

## 5. Validation

- `UsbConnector`: no range check anywhere; must be OSNumber. Special values only: 9 (Type-C class + MODU, ACPI branch), 0xFF (internal), 2 (ExpressCard). 8 and 10
  are treated as standard. [V xrefs: 0x5ab2, 0x6334 in XHCIPCI; 0x189d0 in IOUSBHostFamily; none in AppleUSBXHCI]
- Duplicate `usb-port-number`: first match in dictionary iteration order, the other entry is silently unused. [V 0x5712]
- Protocol: USB3 with minor > 2 or USB2 with minor ≠ 0 → "unsupported protocol", not created, unless `usb-options` bit 1. [V 0x5d2c, 0xeb08]

## Open
- Exact protocol-capability layout of the chipset xHCI (read PCI MMIO or enable AppleUSBXHCI debug logging to see "port %d USB 3.%x").
- Why XHC0 HS01 (UsbConnector 9) is an AppleUSB20XHCIPort, not TypeCPort: answered in Follow-up B (ACPI children removed, and the class also needs `MODU`).
- Success path of the `UsbCompanionXX` matching wait (Ghidra removed blocks around `waitForMatchingService`).

## Follow-up (2026-12-04): firmware RHUB/PRTn kept, codeless AppleUSBHostMergeProperties personality

Extra target: AppleUSBHostMergeProperties (KDK, thin x86_64) sha256 12e55527…0783fe, UUID A67144BE-4CEB-3509-83D1-11DD39A31969.
Live: every IOACPIPlatformDevice in the ACPI plane (95 nodes, registered or not) carries `device-properties` = {`acpi-device` = itself, `acpi-path`, plus _DSM keys
where present}; set outside these binaries. [V live] The xHCI ACPI children are currently absent ("ACPI removed by USBToolBox"). [V live]

### A. Route 1 (`ports` present) when `getAcpiPort(n)` also finds PRTn
- The walk descends into RHUB: `IORegistryIterator::iterateOver(acpiCtl, gIOACPIPlane, kIORegistryIterateRecursively)` @0x5624; first node in depth-first order with
  `strtoul(location,16) == n` and `_UPC` present wins. RHUB (_ADR 0) never matches; PRTn (_ADR n, _UPC) does. [V code; I that firmware PRTn nubs have location = _ADR hex,
  as all live _ADR nodes do] Edge: a deeper node (child of a PRT) with _ADR == n and _UPC would be found before a later RHUB.PRTn. [I]
- `acpiCtl` = `IORegistryEntry::fromPath(provider "acpi-path")` @0x4008, stored at +0xf68; the controller is also `setName(acpiCtl->getName())` and gets `name` data @0x404c-0x4079. [V]
- Port set unchanged: in route 1 the table is always the `ports` entry; `_UPC` is only checked for presence (connectable/type are never read), so the entry's
  `UsbConnector` wins and no port is rejected. [V 0x5d2c; createPortPropertyTable is not called]
- Added when PRTn is found [V 0x5df0-0x66a5]:
  1. Only if PRTn has an OSDictionary `device-properties` (live nubs do): copy `UsbCPortNumber`, `UsbPowerSource`, `kUSBWakePortCurrentLimit`, `kUSBSleepPortCurrentLimit`,
     `kUSBCompanionIndex` **only for keys absent from the entry**; evaluate ACPI objects `LS/FS/HS/SS/SSP` (else `_LS/_FS/_HS/_SS/_SSP`) on PRTn, each package of
     {controller name, port number} pairs → `UsbCompanionXX` dictionary; set `device-properties` (shallow copy: `acpi-device` = PRTn object, `acpi-path`) on the port.
     No `device-properties` → this whole step is skipped (jump 0x5e23 → 0x6194).
  2. Card-reader setup only if the entry has `kUSBHostPortPropertyCardReader` = true (SPWR/SRST on the controller node, U3SD+SRST on PRTn).
  3. Entry `UsbConnector` (OSNumber) == 9 (0x6368): `kUSBHostPortExternalDevicePowerController` = controller ACPI node, always; Type-C class only if the controller node has `MODU` (see B).
  4. `TMG` on PRTn → `port-timing` = package element 0. `AppleUSBHostPort::start` uses it only if OSData ≥ 0x1c bytes (copies 28 bytes of port timings, 0x19436-0x194ac).
- Consumers: `device-properties`/`acpi-device` are read only by the Type-C classes; `kUSBHostPortExternalDevicePowerController` only by Type-C and card-reader ports;
  `UsbPowerSource` by `AppleUSBHostPort::start` (0x18fbc, bus-current pool). For a plain port these keys are inert. [V string-ref enumeration over the 3 binaries]
- Hang/break risk: `createPort` has no waits; missing ACPI objects only fail validate/evaluate. [V; I for ACPI eval latency] The one wait is the `UsbCompanionXX` path in
  `getCompanionPort` (30 s deadline, 0x2216c), reached only if PRTn defines `LS/FS/HS/SS/SSP` objects (Apple-specific, not standard ACPI). [V code; I firmware content]

### B. Type-C class
- Class: `AppleUSB20XHCITypeCPort` / `AppleUSB30XHCITypeCPort` (AppleUSBXHCI 0x802 / 0x25ca8). Chosen iff ACPI port device found **and** entry `UsbConnector` == 9
  **and** `validateObject(acpiCtl, "MODU")` succeeds (flag -0x50 set @0x6522, tested @0x6a28 / 0x6ad1). Otherwise plain `AppleUSB20XHCIPort` / `AppleUSB30XHCIPort`. [V]
- `AppleUSB20XHCITypeCPort::start` @0x888: base start; boot-arg `usb-no-rtpc`; port `device-properties` → `acpi-device` → `evaluateInteger("GPOC")` → over-current
  interrupt source. Missing dictionary, device or GPOC → returns true (no OC interrupt). Fails only if the event source cannot be created. [V]
- `portsCreatedMessage` @0xb66: takes `kUSBHostPortExternalDevicePowerController` (from the 3.x companion or itself); if it has `RTPC` (and not `usb-no-rtpc`),
  registers general interest for cable notifications; failure only logs. `cableChangeOccurred` evaluates `MODU`. No use of `UsbCPortNumber`, `_DSM`, or a Type-C
  port controller in these classes. [V 0xb66; 30-variant has the same string refs at 0x25d93/0x25dc4/0x26040/0x26405]
- So a CPU-xHCI port with UsbConnector 9 becomes Type-C class only if XHC0/XHC1 define `MODU` (an Apple method); without it, the port stays a plain port and only gains the
  inert `kUSBHostPortExternalDevicePowerController`. Firmware: the BIOS 4005 DSDT and SSDTs (dump of 2026-11) contain none of MODU, RTPC, GPOC, TMG, SPWR, SRST, U3SD, LS/FS/HS/SS/SSP (checked later by the PLATFORM Lead and the reviewer), so every port is a plain port. [V code, V dump]

### C. Visibility of PRT nodes to the walk
- `getAcpiPort` checks only `safeMetaCast<IOACPIPlatformDevice>`, location and `_UPC`; no registered/matched state, no `_STA`, no `isInactive`. `fromPath` and the
  registry iterator see unregistered entries. [V 0x5624, 0x4008] Live: unregistered ACPI nodes (e.g. under PCI0) are in the plane with `device-properties`. [V live]
- Whether AppleACPIPlatform creates nubs for devices whose `_STA` is 0 is outside these binaries. [open]

### D. `kUSBCompanionIndex`
- Source on route 1: the `ports` entry key, copied with the entry (deep copy) into the port's property table; ACPI `device-properties` supplies it only if the entry lacks it. [V 0x5712, 0x5e29 pattern]
- Read by `getCompanionPortGated` from the asking port: `port->getProperty("kUSBCompanionIndex")` → OSNumber → `unsigned32BitValue` (0x8df2 / 0x8ed2); any other type → default. [V]
- Bound: `cmpl maxPorts, idx; jae none` (unsigned, 0x8f18 / 0x9043); maxPorts = `port-count`. idx is the 0-based array slot, so companion = port number idx+1.
  "No companion" = any idx ≥ port-count (e.g. the port-count value, or 0xFFFFFFFF); an idx whose slot holds no created port also yields none (kIOReturnNotFound). [V]
- Who asks: only USB2 ports. `AppleUSBHostPort::setPowerStateGated` (0x1d04b: speed 3 if `UsbProtocol (2.0)`, else speed 2 if `UsbProtocol (1.x)`, no wait) and
  `AppleUSB20XHCIPort::portsCreatedMessage` (0x24ef3: speed 3, wait). USB3 ports never ask a lower speed (`AppleUSB30XHCITypeCPort` asks speed 3 = its own protocol,
  which resolves locally). The USB3 side is linked by `registerCompanionPort`'s back-link. So the key is needed on USB2 entries only; on SS entries it is unused. [V]
- Without the key the default position rule runs unchanged (idx = (o3-1)+k, 0x8f10). The key is read only when the asking port lies inside the recorded USB2 range. [V]

### E. Matching of the merge personality
- `model`/`board-id` are **required filters**: `AppleUSBHostController::matchPropertyTable` @0x108ac returns false unless the personality has `model` (OSString equal to
  `PEGetModelName()`), or `board-id` (OSString compared with `board-id` found from the controller up the **IOService** plane), or both Thunderbolt tunnel IDs (0x10a5a: none
  present → 0). Live: model = "MacPro7,1"; `board-id` exists only in IODeviceTree, not in the IOService plane, so a `board-id` key would not match here; use `model`. [V code + live]
- `IONameMatch` is compared by `IORegistryEntry::compareName` (no override, vtable 0x3a0) with the registry name, which `AppleUSBXHCIPCI::start` sets to the ACPI node name
  (XHC0, XHC1, XH00). [V setName @0x404c; I xnu compareName semantics]
- `AppleUSBHostMergeProperties::probe` @0x6dc merges `IOProviderParentMergeProperties` into the provider's parent and `IOProviderMergeProperties` into the provider, then returns
  NULL (never attaches). `MergeDictionaryIntoProvider` @0x7a8: an existing OSDictionary property (e.g. `ports`) is merged key by key, other values are replaced. [V]
- Ports are created from a block in `AppleUSBHostController::powerStateDidChangeTo` (tail call to createPorts @0x11569), not in start; that the merge lands first is by design (review, [V] @0xdd96, @0x1051c, @0x1066a: `start` registers a first-match notification on itself; the handler changes the power state, which leads to `createPorts`);
  what is inferred is xnu delivering that notification after all catalogue candidates are probed. Apple's iMac20,1 personality relies on the same order. [V call sites; I xnu]
