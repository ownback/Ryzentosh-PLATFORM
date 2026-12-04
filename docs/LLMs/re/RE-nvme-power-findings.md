<!-- SPDX-License-Identifier: BSD-3-Clause -->
# RE: NVMe power management on 25G241 (IONVMeFamily, IOPCIFamily) vs NVMeFix

Status: research, read-only. Build 25G241 (macOS 26.7.1). No commands were sent to the SSD; live facts come from the IORegistry only.

Legend: **[V]** verified (address, file or live registry), **[I]** inferred.

## Targets

| Binary (KDK, thin x86_64) | UUID | Notes |
|---|---|---|
| `/System/Library/Extensions/IONVMeFamily.kext/Contents/MacOS/IONVMeFamily` | 87288800-247A-3424-B6D0-C2C2F3B0EB5E | KDK Info.plist byte-identical to installed one [V] |
| `/System/Library/Extensions/IOPCIFamily.kext/Contents/MacOS/IOPCIFamily` | 0D91F1AF-7411-3A0F-9A7E-72D59A2DA75F | |
| `/usr/libexec/diskarbitrationd` (installed, x86_64 slice) | see Q2 | |

Addresses are file-relative (kext `__TEXT` vmaddr 0). Evidence: REA batch_decompile ev_7c61078e, ev_2a3c0f2a, ev_f3ad59a8, ev_2bcc3c88 (IONVMeFamily); `otool -tV` listings; vtable slots resolved from external/local relocations of `__ZTV16IONVMeController` (0x2e010) and `__ZTV11IOPCIDevice` (IOPCIFamily 0x57c60).

Device under test (live, read-only): Corsair MP700 PRO, Phison E26, PCI 1987:5026, fw EQFM22.3, NVMe 2.00, Gen5 x4, behind AMD root port GPP1 (1022:14db) and an IOPCI2PCIBridge nub.

## Q1. What IONVMeFamily does on its own for a generic NVMe controller

### Matching selects the class, not a runtime vendor check
- x86_64 personalities (`IOKitPersonalities_x86_64`) [V Info.plist]:
  - `GenericNVMeSSD`: IOClass `IONVMeController`, `IOPCIClassMatch 0x01080200&0xffffff00`, score 100, `IOPCITunnelCompatible`, `Physical Interconnect`=`PCI-Express`, `Physical Interconnect Location`=`Internal`, `Vendor Name`=`Generic`. This is what binds the MP700 PRO (live `IOPCITunnelCompatible`=Yes, `Vendor Name`=Generic) [V live].
  - `GenericInternalNVMeSSD`: same class, `IOPCIMatch 0xa804144d 0xa806144d` (Samsung SSDs Apple shipped), score 200, `Vendor Name`=`Apple`, Location `Internal`.
  - `AppleANS2Controller`: `IONameMatch "ANS2"` (T2 Macs; name comes from ACPI/device tree).
  - `AppleS3ELabController`: `IOPCIMatch 0x2002106b`, class 0x018002.
- So the Apple-only path (ANS2/ANS3/S3E, `AppleNVMeController` subclasses) is selected purely by IOKit matching on device name `ANS2` or Apple PCI IDs (106b:2002). A third-party SSD always gets plain `IONVMeController` [V].

### Power states registered
- `InitializePowerManagement` @0x85e0: `PMinit()`; `provider->joinPMtree(this)`; `registerPowerDriver(this, ReturnPowerStatesArray(), GetNumPowerStates())`; `makeUsable()`; then `ClampLowPowerState()`. If the IOPCIDevice reports `hasPCIPowerManagement(kPCIPMCD3Support=1)`, it first calls `EnablePCIPowerManagement` @0x5cc0 = `IOPCIDevice::enablePCIPowerManagement(kPCIPMCSPowerStateD3)` [V; vtable slots 0x948/0x950 of IOPCIDevice].
- `GetNumPowerStates` @0x5202 returns 3; `GetActivePowerState` @0x51c2 returns 2; `initialPowerStateForDomainState` @0x4618 returns 2 [V].
- `sPowerStates` @0x31200 (IONVMeController) and @0x31320 (AppleNVMeController) are identical [V]:

| State | capabilityFlags | outputPowerCharacter | inputPowerRequirement | Meaning |
|---|---|---|---|---|
| 0 | 0 | 0 | 0 | off: controller shut down, PCI goes to D3 |
| 1 | 0x1000 `kIOPMConfigRetained` | 0x1000 | 0x1000 | "config retained": never requested by the driver itself; treated as awake by ThreadEntry |
| 2 | 0x8000 `kIOPMDeviceUsable` | 2 `kIOPMPowerOn` | 2 | on, usable |

- `ClampLowPowerState` @0x86c2 = `changePowerStateTo(GetActivePowerState())` = desire state 2. No idle timer, no `activityTickle`, no `setIdleTimerPeriod` anywhere in the kext [V: no call sites in the full listing]. The controller therefore sits in state 2 whenever the system is awake; it only leaves 2 when its power domain (system sleep, shutdown) drops, or on eject.
- `EnterLowPowerState` @0x51ce = `changePowerStateToPriv(0)` + `powerOverrideOnPriv()`. Its only caller is `IONVMeBlockStorageDevice::doEjectMedia` @0x12dfb, and only when `IsBuiltIn()` is false (see Q2) [V].

### setPowerState / ThreadEntry (sleep and wake)
- `setPowerState` @0x4784: records `IOPMSystemSleepType` from the root domain (`DetermineSystemSleepType`, stored at +0x1d4 and never read again in this slice [V]); if the target differs from the current state (+0x1c0), stores it in +0x1c4, freezes the I/O queue when leaving state 2, schedules a thread call and returns 100000000 us (acknowledged later) [V].
- `ThreadEntry` @0x4976 [V], paraphrased:
  ```
  if target != 2: WaitForOutstandingCommands()
  if (target == 1 or 2) and current == 0:      // wake
      powerOverrideOffPriv if set; EnableRequestTimer
      InitializeNVMe(false)   // full controller re-init; FatalHandling on error
  current = target; unfreeze queue if target == 2
  if target == 0: HandleControllerPowerOff(); DisableRequestTimer   // sleep
  ReportPowerState(); acknowledgeSetPowerState()
  ```
- `HandleControllerPowerOff` @0x796a -> `ShutdownNVMe(false,false)` @0x4e52: delete/disable I/O submission and completion queues, then `SendShutdownNotification(false)` [V].
- `SendShutdownNotification` @0x73be: read CC (BAR+0x14); clear CC.SHN; write SHN=01b (normal, `| 0x4000`) for `inSuspend=false`, or `| 0xC000` for `inSuspend=true`; poll CSTS.SHST (mask 0xC) until 10b (shutdown complete) with timeout +0x1a4 (normal) or +0x1a8 (suspend) [V]. Timeouts come from `SetNVMeProperties`: `GetDefaultSHNTimeout` = 25000 ms (0x61a8) unless `gNVMeShutdownTimeoutMS` is non-zero; `GetDefaultSuspendTimeout` = 5000 ms [V @0x5e1f..0x5e57, 0x8f98, 0x8fa4].
- Only `AppleS3ELabController::InitializeNVMe` and `AppleNVMeController::InitializeNVMe` call `ShutdownNVMe` from an init path; for `IONVMeController` the shutdown notification is always the normal SHN=01b one [V call sites].
- Shutdown/restart: `systemWillShutdown` @0x4f3e handles `kIOMessageSystemWillPowerOff` (0xe0000250) and `kIOMessageSystemWillRestart` (0xe0000310): `DisableHousekeepingServices`, then `performNVMeShutdownTasks` @0x4dbc = `ShutdownNVMe(false,false)` if the controller is not already in state 0 [V].

So for a generic SSD, Apple does: CC.SHN normal shutdown + D3hot on every system sleep, full re-init (CC.EN, admin queue, Identify, I/O queues) on wake, CC.SHN on shutdown/restart. That is the same sequence a Mac uses for its own non-ANS NVMe [V].

### APST (FID 0x0C) and Power Management (FID 0x02)
- No code path in IONVMeFamily ever issues Set Features FID 0x0C [V]: every `movl $imm, 0x150(%reg)` (the request's CDW10/FID field) in the kext uses FIDs 0x0,0x1,0x2,0x4..0xb,0x80,0xc3,0xc7,0xd0; there is no 0x0C. `BuildCommandSetFeaturesCommon` @0x10e8a (the generic, FID-in-register builder) has no caller inside the kext.
- `AppleNVMeRequest::BuildCommandSetPowerManagement(uint8 ps)` @0x10f34 builds Set Features (opcode 0x09), FID 0x02, CDW11 = PS (rejects PS >= 32) [V]. It has no caller in the kext and no other KDK kext references it [V: no call/reference in listing; `grep` over KDK Extensions finds the name only in IONVMeFamily]. It is dead code on x86_64.
- `BuildCommandGetFeatures` is only used by `AppleANS2Controller::GetNANDInfo` and `AppleNVMeController::GetNANDFragmentationInfo` (Apple controllers) [V].
- Identify data: IONVMeFamily does not parse or publish NPSS/power state descriptors, APSTA, or RTD3 latencies into the registry [V: no such strings or properties; live IONVMeController shows none]. The live `apst`=Yes and `quirks`=0 properties are not IONVMeFamily strings [V: absent from `strings`], so they are set by NVMeFix [I].
- Result: on a non-Apple controller the SSD stays in whatever NVMe power state the firmware chooses after reset (PS0 unless the firmware enables APST by default; feature defaults are vendor-specific and an unsaved feature reverts to its default; NVMeFix itself handles "already enabled" drives) [I: not checked against the spec text here, so "NVMeFix is what turns APST on today" is inferred; `apst`=Yes only proves NVMeFix's Set Features succeeded]. IONVMeFamily never moves it to a non-operational state while awake. Idle power is therefore the firmware default; PCIe ASPM is not touched for it either (see Q3).

### Apple-controller-only paths
- `AppleANS2Controller::EnablePCIPowerManagement` @0x1002 is empty: T2 ANS2 never asks IOPCIFamily for D3 [V].
- `AppleNVMeController` overrides `SendShutdownNotification` to call the base one [V @0xe1b8], reuses the same 3-state table, and adds `setAggressiveness`, housekeeping, NAND logging. The `inSuspend` (SHN 0xC000, "Entering suspend") variant is only reachable from Apple controllers' InitializeNVMe [V].
- Fatal-error policy depends on built-in, not on vendor (Q2).

### Where a generic SSD can stay at full power or fail to resume
- Awake idle: no APST, no host-driven PS changes, no ASPM -> PS0 + L0 indefinitely [V for driver behaviour; actual PS is firmware-dependent, not readable without a command].
- Sleep: SHN normal shutdown must complete within 25 s; failure -> `FatalHandling` [V]. With D3hot on the PCI function the SSD power is cut only if the platform removes power (S3) [I].
- Wake: `InitializeNVMe(false)` failure -> `FatalHandling` -> for a non-built-in controller `AbortAllRequests(0xe00002e9)` + `TerminateBlockStorageDevice` (disk disappears) unless boot-arg `nvme` bit 0x400 is set (then panic); for a built-in controller -> `panic("nvme: ...")` [V FatalHandling @0x4cc5..0x4d69].
- Any Set Features the host made before sleep (APST, FID 0x02) is lost on the CC.EN re-init on wake; whoever sets them must re-apply after every wake and after every controller reset [I spec + V that wake does a full InitializeNVMe].
- Wake re-init is `InitializeNVMe(false)` @0x6ebe: `ResetAllQueues`, `EnableController` (CC.EN), `IdentifyController`, `SetNumQueues`, enable CQs/SQs [V call list]. Identify is re-issued on every wake.

## Q2. "Physical Interconnect Location": how it is decided, who consumes it

### Producer (IONVMeFamily) [V]
- `IONVMeController::start` @0x5256.. calls `CheckProviderProperties` (vtable 0xaf8) @0x5b6c, then `SetPcieASPMState` (0x52da).
- `CheckProviderProperties`:
  - `provider->getProperty("built-in")` (provider = the IOPCIDevice nub). **Presence alone** (any type, any value) sets flag bit 0x10 in `+0x190` (`IsBuiltIn()` @0x5fbe returns this bit).
  - `device-id`==0x2200 and `vendor-id`==0x1b96 (searched with parents) sets a vendor workaround byte +0x2b8.
  - `provider->getProperty("CLx Enabled")` (OSBoolean) is stored in +0x2b9 (used by `SetPcieASPMState`, Q3).
- `IONVMeController::SetNVMeProperties` @0x5ef5: if **not** built-in, it overwrites `Physical Interconnect Location` with the string `External`. If built-in it writes nothing, so the personality value stays. The x86_64 `GenericNVMeSSD` personality already carries `Physical Interconnect Location`=`Internal`. There is no `Internal` string anywhere in IONVMeFamily; "Internal" only ever comes from the personality [V strings, Info.plist].
- `IONVMeBlockStorageDevice::SetNVMeProperties` @0x13bf8..0x13c7a copies `Physical Interconnect` and `Physical Interconnect Location` (looked up with parents, options 3) into `Protocol Characteristics` on the block device [V].
- Live today: IONVMeController `Physical Interconnect Location`=`External`; block device `Protocol Characteristics`={`PCI-Express`,`External`}; SSD nub has no `built-in`; the root port GPP1 nub does have `built-in`=<00> (set by IOPCIFamily for bridges, not inherited by the controller check, which looks only at its direct provider) [V live].

### Everything else the built-in bit changes in IONVMeFamily [V]
| Site | built-in = 0 (today) | built-in = 1 |
|---|---|---|
| `SetNVMeProperties` @0x5ef5 | Location forced `External` | personality `Internal` kept |
| `FatalHandling` @0x4cc5 | AbortAllRequests + terminate block device (disk vanishes); panic only with boot-arg `nvme` bit 0x400 | `panic("nvme: ...")` (same policy as a Mac's boot SSD) |
| `GetPolledRequest` @0x79be | no polled request reserved | reserves a polled request and publishes an `IOPolledInterface` on the controller (0x7a05; today none exists) (polled I/O path used by kernel core dump / hibernation image I/O) [I purpose] |
| `GetSaturationByteCountKey` @0x8fcd | 0 | derived from PCIe link status |
| `SetFatalErrorString` @0x9eac | sends ABC (Auto Bug Capture) message | skipped |
| `SetPcieASPMState` @0x1a819 | may request L1 if `CLx Enabled` | never touches ASPM |
| `GetDefaultRequestTimeout` @0x8f0c via `IsExternalDriveTimeoutWorkAroundRequired` @0x5cb0 (vtable 0xa48) | default I/O timeout 25 s | 35 s [V code, review] |
| `doEjectMedia` @0x12ddb | eject powers the controller off (`EnterLowPowerState`) | eject does not power off |

### Consumers outside IONVMeFamily
- `IOStorageFamily` (UUID 42A6D7C8-EAF6-3F8F-88EE-31C0AE9F16C2) [V]:
  - `IOBlockStorageDriver::instantiateMediaObject` @0x6866: Location == `External` -> IOMedia `IOMediaIcon` = `External.icns`, else `Internal.icns`. Live disk0 IOMedia shows `External.icns` [V live].
  - `IOBlockStorageDriver::validateNewMedia` @0x6f23 returns `!(Location == External)` [V]; its effect on media acceptance not traced [I].
  - `_dkioctl` @0x10534: one disk ioctl returns 1 when Location == `External` [V]; which DKIOC selector is not traced [I].
- `apfs.kext` (UUID DB9C281D-CFB2-3F13-B823-874C5ECB514B) [V]: `container_is_external` @0x3ac5e treats the container as internal only when Location == `Internal` (or the key is absent); `AppleAPFSContainerScheme::start` and `AppleAPFSVolume::setVolumeProperties` also read it. External containers get APFS's external-media policy [I: exact policy not traced].
- `diskarbitrationd` contains `Protocol Characteristics`, `Physical Interconnect Location`, `Internal`, `External`, `DADeviceInternal`, and the `DAMountTrust/Defer{Internal,External}` keys [V strings]. It derives `DADeviceInternal` from Location (Internal -> true, External -> false) [I: matches the open-source DiskArbitration; not decompiled here]. Live: `diskutil info /` for the boot volume reports `Device Location: External`, `Removable Media: Fixed`; IOMedia `Ejectable`=No, `Removable`=No [V live].
- User-visible effects of External on the boot SSD [I unless marked]: Finder/Disk Utility list it under External with the external icon [V icon]; DiskArbitration mount policy keys differ for internal/external; Time Machine and Spotlight treat external volumes differently (Time Machine offers external disks as destinations and excludes them from backup by default; Spotlight indexing of external volumes follows the external-volume policy); APFS container external policy [I].

### Can config data make it Internal? Yes [V code path]
- Add `built-in` (any value; conventionally `<00>`) to the SSD's PCI device in OpenCore `DeviceProperties` (path to the 1987:5026 endpoint under GPP1). `CheckProviderProperties` only tests presence on the direct provider. Then `External` is never written, the `GenericNVMeSSD` personality's `Internal` stays, and `Protocol Characteristics` gets `Internal`.
- No ACPI or parent property is consulted: the check is `provider->getProperty("built-in")` without parent iteration [V @0x5b84..0x5b96]. An ACPI `_DSM` returning `built-in` on the SSD device would work the same way [I: _DSM properties land on the same nub].
- Side effects to accept with it (Mac parity, see table): fatal controller error panics instead of detaching; polled request reserved; eject no longer powers off; no ABC message.
- Real Mac: Apple's own NVMe devices match personalities that hard-code `Internal` (`AppleANS2Controller`, `AppleEmbeddedNVMeController`, `GenericInternalNVMeSSD` for 144d:a804/a806) [V Info.plist]; a third-party SSD in a Mac's internal slot gets `GenericNVMeSSD` and is Internal only if its nub carries `built-in` (from the Mac's ACPI/device tree) [I: no real Mac available here to read].

## Q3. ASPM, L1 substates, LTR: who reads what

### IONVMeFamily [V]
- Imports only `IOPCIDevice::setASPMState`, `setBusLeadEnable`, `extendedConfigRead16/32` from the PCI ASPM/config API; no LTR, no L1SS calls.
- `SetPcieASPMState` @0x1a7ec: `if (CLx Enabled) && provider is IOPCIDevice && !built-in: provider->setASPMState(this, 2 /*L1*/)`. `CLx Enabled` is published by IOPCIFamily's `publishNub` (Thunderbolt/USB4 tunnel adapters) [V strings in publishNub]. For this SSD: no `CLx Enabled`, so Apple's NVMe driver never asks for ASPM [V live + code].

### IOPCIFamily (UUID 0D91F1AF-...) [V unless marked]
- Global and per-device ASPM inputs, read in `IOPCIBridge::probeBusGated` @0xb86d..0xb955 for every device with a PCIe capability:
  1. boot-arg `pci-dev-aspm-default=<vid:did>,<value>[;...]` (`parseDevASPMDefaultBootArg` @0xa529), else
  2. boot-arg `pci-aspm-default=<n>` (`IOPCIHostBridgeData::init` @0x9ef, stored +0x100; also written back to each nub as property), else
  3. the nub's own property `pci-aspm-default` (OSData, low 16 bits; from ACPI `_DSM` or OpenCore DeviceProperties). If none: nothing is done.
  Then, for non-downstream-facing devices (endpoints), `parentBridge->setDeviceASPMState(dev, bridge, value)` (vtable 0x9a0).
- Value encoding (`pci-aspm-default`): bits 1:0 = Link Control ASPM Control (1 = L0s, 2 = L1, 3 = both); bit 8 = Enable Clock Power Management (CLKREQ#). It is compared against a cached capability word built at @0xb716..0xb730: `(LnkCap >> 10) & 3` (ASPM Support) | `(LnkCap >> 10) & 0x100` (Clock PM capable).
- `IOPCI2PCIBridge::setDeviceASPMState` @0x4a46 (the SSD's parent is an IOPCI2PCIBridge on GPP1): clears L1 on both ends, programs L1SS on both ends with `dev.L1PMcaps & rootport.L1PMcaps`, then writes ASPM = `value & dev.ASPMSupport & rootport.ASPMSupport` into both Link Control registers, sets CLKREQ, and republishes the effective value as `pci-aspm-default` on both nubs. So ASPM is enabled only if **both** link partners advertise it.
- `setDeviceL1PMBits` @0x47ba: L1 substates are enabled only if the nub has `pci-l1pm-control` (>= 8 bytes: Control1/Control2 values) or `pci-l1ss-enable` (4 bytes); otherwise it writes 0 to L1SS Control 1/2 (L1SS off). Boot-arg `pci-l1ss-override` (low 4 bits) replaces the enable bits.
- LTR: in `probeBusGated` @0xb7c1..0xb857, if the device has the LTR extended capability and a `pci-max-latency` property (searched with parents), it writes that value to the LTR Max Snoop/No-Snoop register and calls `enableLTR(dev, true)` (vtable 0x9b0). No property, no LTR.
- `IOPCIDevice::setASPMState(client, state)` @0x1e3da works only when the parent is an IOPCI2PCIBridge (else `kIOReturnUnsupported`) and goes to the same `setDeviceASPMState`.
- `pci-wake-l1pm-disable` is read in `saveDeviceState` @0x5d83 (L1PM handling across sleep).

### This link, live [V]
| | SSD 1987:5026 | Root port GPP1 1022:14db |
|---|---|---|
| LnkCap | 0x436845: Gen5 x4, ASPM Support = L1 only, L1 exit 32-64 us, Clock PM 0 | 0x737045: Gen5 x4, **ASPM Support = none**, Clock PM 0 |
| L1PM Cap (`IOPCIL1PMCapabilities`) | 0x42001F: PCI-PM L1.1/L1.2, ASPM L1.1/L1.2, T_POWER_ON 800 us | 0x12: PCI-PM L1.1 only |
| LTR (DevCap2 bit 11) | yes | yes |
| `pci-aspm-default` | absent | absent |
| LnkSta | Gen5 x4 | Gen5 x4, DLL active |

Consequence: any `pci-aspm-default` on the SSD (DeviceProperties or boot-arg) yields effective ASPM = `2 & 2 & 0 = 0`; IOPCIFamily will leave ASPM off and republish `pci-aspm-default`=0 [V code + live]. ASPM L1.1/L1.2 are also impossible (root port lacks them). The root port's ASPM Support field is set by platform firmware; it has to change in BIOS before any OS-side ASPM is legal [I]. Writing L1 into the SSD's Link Control alone (one side) is not spec-compliant and cannot put the link into L1 [I spec].
- Real Mac internal NVMe/ANS link: Apple's ACPI supplies `pci-aspm-default` (typically L1 + Clock PM, 0x0102) and L1SS keys on the endpoint, and its root ports advertise ASPM [I: from public Mac DSDTs; no real Mac here].

### DeviceProperties-only answer for ASPM/LTR
| Key on SSD nub | Effect here |
|---|---|
| `pci-aspm-default` = 0x0002 or 0x0102 | ignored in effect (root port ASPM Support = 0) [V] |
| `pci-l1ss-enable` / `pci-l1pm-control` | only PCI-PM L1.1 could be granted (common subset 0x12); ASPM L1.x impossible [V math] |
| `pci-max-latency` | would enable LTR with that latency on the SSD (and is found via parents) [V]; benefit without L1.2 is small [I] |
No kernel patch is needed for any of this; no kernel patch can make ASPM legal on this link either.

## Q4. What NVMeFix relies on, and what is possible without patching

### Symbols in 25G241 (all exported, `T`) [V nm]
| Symbol | Address | Notes |
|---|---|---|
| `IONVMeController::IssueIdentifyCommand(IOMemoryDescriptor*, unsigned int, bool)` | 0x772e | the "New" form; the old `(IOMemoryDescriptor*, AppleNVMeRequest*, unsigned int)` form is absent |
| `IONVMeController::ProcessSyncNVMeRequest(AppleNVMeRequest*)` | 0x7862 | non-virtual |
| `IONVMeController::GetRequest(unsigned int, unsigned char)` | 0xad48 | "New" form, vtable slot 0x8a8; old `GetRequest(unsigned int)` absent |
| `IONVMeController::ReturnRequest(AppleNVMeRequest*)` | 0xaf22 | vtable slot 0x8b0 |
| `IONVMeController::FilterInterruptRequest(IOFilterInterruptEventSource*)` | 0x8c78 | |
| `AppleNVMeRequest::BuildCommandGetFeatures(uint8)` / `BuildCommandSetFeaturesCommon(uint8)` | 0x10e54 / 0x10e8a | |
| `AppleNVMeRequest::BuildCommandSetPowerManagement(uint8)` | 0x10f34 | FID 0x02, dead code in Apple's kext |
| `AppleNVMeRequest::GetStatus()` / `GetOpcode()` / `GetCommandID()` / `GenerateIOVMSegments(u64,u64)` | 0xfd24 / 0xfd0a / 0xfcee / exported | |

AppleNVMeRequest layout used by those (25G241) [V from builders and IssueIdentifyCommand @0x77b2..0x77fb]: CDW0 at +0x128 (opcode | CID<<16, CID from +0xb0), CDW10 (FID) at +0x150, CDW11 at +0x154, status at +0xa8, data `IOMemoryDescriptor*` at +0xc0, transfer descriptor field at +0xa0, then `GenerateIOVMSegments` builds PRPs. The live registry shows NVMeFix running against this build (`apst`=Yes, NVMePMProxy present), so its runtime solving is compatible with 25G241 [V live; which offsets NVMeFix hard-codes not re-checked here, it was read for understanding only].

### Apple-supported hooks: none issue APST or FID 0x02 [V]
- Boot-arg `nvme`: OR-ed into `gNVMeDebugFlags` (`NVMeGlobals` ctor @0x18340); its bits gate logging, polled I/O and panic-on-fatal (0x400); none touches power. `nand-io-timeoutms` and `enable-IO-log` are the only other NVMe boot-args.
- Properties: no IONVMeFamily property triggers a Set Features.
- `AppleNVMeSMARTUserClient` (28 selectors, `externalMethod` @0x26e6): read paths (SMART, Identify, Get Log Page, counters). The only pass-through, `ProductionTunnel` @0x3170, needs entitlement `com.apple.nvmetunnel.allow` (`IsTunnelPermitted` @0x3726) and fails unless the controller is an `AppleNVMeController` (safeMetaCast) -> unusable for a generic SSD. User-space workarounds are out of policy anyway.

### Possible without Lilu-style routing
1. A separate kext that declares `com.apple.iokit.IONVMeFamily` in `OSBundleLibraries` (the kext is a library: `OSBundleCompatibleVersion` 1.2.0 [V Info.plist]) can call the exported functions above directly to issue Get/Set Features on the controller's own admin queue: `GetRequest` -> `BuildCommandSetFeaturesCommon(0x0C)` + CDW11 + data descriptor (APST table, 256 bytes) -> `GenerateIOVMSegments` -> `ProcessSyncNVMeRequest` -> `GetStatus` -> `ReturnRequest`. No code is patched, but it hard-depends on private, unversioned layout (+0xa0, +0xc0, +0x154) and private C++ symbols, so it must be gated on the exact IONVMeFamily UUID/version and fail closed [I design; V that the symbols and fields exist].
2. Power timing can use only public IOKit: `registerInterestedDriver` on the IONVMeController (or a power child) gives `powerStateDidChangeTo` when it returns to state 2 after wake, which is when APST must be re-applied [I].
3. Location, ASPM, L1SS, LTR are IOPCIFamily/IONVMeFamily data inputs (Q2/Q3), no code.

### Not possible without changing Apple code
- Making IONVMeFamily itself issue FID 0x0C or FID 0x02 (no path) [V].
- Changing Identify processing (NVMeFix quirks) or the interrupt filter (ANS2 MSI workaround): those need routing. Neither applies here (live `quirks`=0; not an ANS2 device) [V live / I].
- Writing the admin queue directly from another driver: the controller owns SQ/CQ memory and doorbells; a second producer would corrupt it [I].

## Q5. Can the drive's power-state table / APST state be read read-only? No.
- IONVMeFamily never reads Identify NPSS (byte 263), APSTA (byte 265) or the power state descriptors (bytes 2048+): `ProcessIdentifyData` @0x7b74 reads only offsets 0x4, 0x18, 0x40, 0x148, 0x204, 0x208, 0x218, and no instruction in the kext uses displacement 0x107/0x109 [V]. Nothing about PS descriptors is published.
- Live registry has: model, firmware, `NVMe Revision Supported`=2.00, `apst`=Yes and `quirks`=0 (NVMeFix's flags, not drive state) [V live].
- The `NVMe Power States` IOReport channel (`CreateIOReporter`) is an IOStateReporter over the IOKit power state (+0x1c0: 0/1/2), not the NVMe PS [V `ReportPowerState` @0xc6ca].
- The NVMe SMART plugin path (`GetIdentifyData` @0x14c94) calls `IssueIdentifyCommand`, i.e. it sends an admin command; reading APST (Get Features 0x0C) is not exposed at all [V]. So the table and current APST configuration are not observable without a command.

## Q6. Smallest parity design (input for the Project Lead / ADR)

Facts that bound the design:
- Apple's x86_64 NVMe stack never programs APST or FID 0x02 for **any** controller, Apple's included; on a real Mac a third-party NVMe gets: CC.SHN normal shutdown + D3hot on sleep, full re-init on wake, CC.SHN on shutdown/restart, ASPM/L1SS/LTR only from platform data (ACPI `_DSM`), Location `Internal` only with `built-in` [V Q1-Q3].
- Apple's ANS controllers manage NAND/link power inside the ANS firmware, not through these NVMe features [I].
- On this board the root port advertises no ASPM, so OS-side ASPM is not available whatever is injected [V Q3].

| Behaviour | Mac reference | How to get it here | Code? |
|---|---|---|---|
| Internal location, internal icon, APFS/DA internal policy | `built-in` on the nub keeps personality `Internal` | OpenCore `DeviceProperties` on the SSD endpoint: `built-in` = `<00>` | No |
| Fatal error policy (panic on boot SSD failure), polled request, eject does not power off | follows `built-in` | same key | No |
| Sleep: CC.SHN + D3hot; wake: re-init; shutdown/restart: CC.SHN | Apple, unchanged | nothing (already happening) | No |
| ASPM L1 / L1SS | ACPI `pci-aspm-default` (+ L1SS keys) | not possible until firmware sets root-port ASPM Support; then `pci-aspm-default`=0x0002 and `pci-l1ss-enable` via DeviceProperties (Clock PM bit is masked off: neither side supports it) | No |
| LTR | ACPI `pci-max-latency` | optional DeviceProperties `pci-max-latency` | No |
| Idle power while awake (APST) | **none in macOS** | only if the Lead decides outcome parity (Mac-like idle power) justifies it: a RyzentoshPlatform service that, after IONVMeController reaches power state 2 (start and every wake), reads Identify PSDs and sets Feature 0x0C through IONVMeFamily's exported request API, gated on the exact IONVMeFamily version, fail-closed | Yes (ADR) |
| NVMePMProxy (FID 0x02 idle timer; re-applies APST after wake) | none in macOS | not needed: Apple's SHN + D3 on sleep is deeper than any PS; APST is the only part worth deciding (see the decision doc) | No |
| Identify quirks, ANS2 MSI, timeout-panic workaround | n/a | not needed: `quirks`=0 [V live], not ANS2, built-in panic is Mac behaviour | No |

Smallest set: config-only `built-in` gives full Mac parity for location, sleep/wake and shutdown on this SSD. APST is the only NVMeFix feature with no Mac equivalent; shipping it is a scope decision, and the only patch-free way is linking to IONVMeFamily's exported private C++ API (versioned, fail-closed).

## Open questions
1. BIOS: is there a "PCIe ASPM" setting that makes GPP1 advertise L1 (LnkCap bits 11:10)? Without it Q3 is closed. (Owner-only; hardware stays locked.)
2. Real-Mac reference values (`built-in`, `pci-aspm-default`, L1SS keys, `Protocol Characteristics`) for an internal NVMe have not been read on real hardware here.
3. Does the Phison E26 firmware enable APST by default after reset (APSTE)? Not observable read-only; needs Get Features 0x0C, which this task forbids.
4. `dkioctl` selector that reports External, and APFS's exact external-container policy, were not traced.
5. Exact `OpenCore` device path for the SSD endpoint (IORegistry shows GPP1@1,2 -> bus 4, dev 0, fn 0; ACPI path `_SB.PCI0.GPP1`) to be confirmed with the platform's device-path tooling.
