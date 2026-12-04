<!-- SPDX-License-Identifier: BSD-3-Clause -->
# NVMe power: what NVMeFix does here, what Apple's driver does, and the smallest parity design

Date: 2026-12-05. Build: macOS 26.7.1 **25G241**. Issue: [PLATFORM#13](https://github.com/ownback/Ryzentosh-PLATFORM/issues/13). Author: PLATFORM Project Lead (claude-sonnet-5-5/high) with the reverse-engineer worker (claude-opus-5-5).
Method: read-only (no command was sent to the SSD). Evidence with addresses, UUIDs and [V]/[I] marks: [RE-nvme-power-findings.md](RE-nvme-power-findings.md). Labels: **[V]** verified in a 25G241 binary or live; **[I]** inferred.
Licence: NVMeFix 1.1.3 has a BSD-style `LICENSE.txt` (GitHub classifies it "Other") and per-file BSD headers, but `nvme.h` carries `SPDX-License-Identifier: GPL-2.0` (a Linux header) and the APST routine follows Linux, so it is study-only for us. It was read to understand behaviour only; its APST routine follows Linux's `nvme_configure_apst` (GPL-2.0), so any
code of ours is written from the NVMe specification and our own RE, never from either.

## 1. The drive and what runs today [V live]

Corsair MP700 PRO, Phison E26 (PCI `1987:5026`, firmware EQFM22.3, NVMe 2.0), PCIe 5.0 x4, on root port `GPP1` (`1022:14db`). Apple's `IONVMeController` (generic personality, **not** an Apple-controller class) drives it.
NVMeFix 1.1.3 is loaded (Lilu plugin). Live results of it: `apst` = Yes, `quirks` = 0, an `NVMePMProxy` object in the IOPower plane. "Physical Interconnect Location" reads **External**, and `diskutil` reports the boot volume as `Device Location: External`.

## 2. What NVMeFix changes for this drive

| NVMeFix feature | Effect on this drive |
|---|---|
| Identify-based quirks table (Linux-derived) | none: no entry matches, `quirks` = 0 |
| **APST** (Feature 0x0C): builds the Autonomous Power State Transition table from the drive's power-state descriptors (non-operational states with exit latency <= 100 ms) | **active** (`apst` = Yes): the drive may drop itself into low-power states while idle |
| Host-driven power (`NVMePMProxy`): Feature 0x02 from an idle timer and an `activityTickle` hook among operational states, **not initialised when APST was enabled** (the case here) [V source] | here the proxy registers interest in the controller and **re-applies APST after every return to a usable state, i.e. after each wake** [V source]; if APST is off or fails, NVMeFix falls back to the Feature 0x02 idle-timer path |
| ASPM L1 (`-nvmefaspm` or `pci-aspm-default`) | not enabled (neither set). Do not use `-nvmefaspm`: it writes L1 into both Link Control registers without checking capabilities, and `GPP1` advertises none |
| ANS2 MSI workaround, timeout-panic workaround | no effect: `FilterInterruptRequest` in 25G241 has no such flag test, so the workaround is skipped; the panic fix is unsupported on 26 |

## 3. What Apple's IONVMeFamily does on a real Mac for a non-Apple SSD [V, findings Q1-Q4]

- Class selection is by IOKit match entry: generic SSDs get plain `IONVMeController`; the Apple-only classes match only `ANS2` / Apple PCI IDs.
- **macOS never programs APST or Power Management (Feature 0x0C / 0x02) for any NVMe controller on x86_64.** `BuildCommandSetPowerManagement` exists but nothing calls it; the Identify power-state fields are never read. Apple's own ANS controllers manage NAND/link power inside their firmware [I].
- Power states: 0 off, 1 config-retained, 2 usable, held at 2 while awake (no idle timer). **Sleep:** delete queues, CC.SHN normal shutdown (25 s timeout), PCI function to D3hot. **Wake:** full re-initialisation. **Shutdown/restart:** CC.SHN.
- **Location:** `CheckProviderProperties` looks only at a `built-in` property on the SSD's own PCI node; absent -> `External`. With `built-in` present the personality stays `Internal`, and the driver then also panics instead of detaching on a fatal controller error, reserves a polled request and **publishes an `IOPolledInterface` on the controller** (a polled-I/O path this SSD does not have today; presumably for the hibernation image and kernel core dumps [I]), does not power the controller off on eject, and uses a **35 s default I/O timeout instead of 25 s** (`GetDefaultRequestTimeout` @0x8f0c via `IsExternalDriveTimeoutWorkAroundRequired` @0x5cb0): all Mac behaviour for a boot SSD. Live `hibernatemode` is 0 and OpenCore `HibernateMode` is `None`, so nothing changes immediately; check `pmset -g` after the change.
  Consumers of Internal/External: IOStorageFamily (icon, `validateNewMedia`), APFS (`container_is_external`), and diskarbitration policy [V/I, findings Q2].
- **ASPM/L1 substates/LTR:** IOPCIFamily takes `pci-aspm-default` (boot-arg or device property; bits 1:0 = ASPM control, 2 = L1) and applies only what **both** link ends advertise. Here the SSD advertises L1 and the L1 substates, but its root port `GPP1` advertises **no ASPM at all** (only PCI-PM L1.1), so any `pci-aspm-default` yields 0. Config data cannot turn ASPM on, and no kernel patch can make it spec-legal [V live + code, findings Q3].
- **What NVMeFix hooks** still exists in 25G241 in newer forms (`IssueIdentifyCommand(IOMemoryDescriptor*, unsigned, bool)`, `GetRequest(unsigned, unsigned char)`, `ProcessSyncNVMeRequest`, `ReturnRequest`, `FilterInterruptRequest`); request layout FID +0x150, CDW11 +0x154, status +0xa8, data +0xc0 [V].
  There is **no supported hook** (boot-arg, property, user client) that issues APST or Feature 0x02; the SMART user client's pass-through needs an entitlement and an Apple controller [V].
- The drive's power-state table and its current APST state cannot be read without sending an admin command [V]. (`ps-max-latency-us`, an 8-byte property on the SSD's PCI node, caps the exit latency NVMeFix accepts; 0 disables APST.)

## 4. Parity reading

The parity rule is "if a real Mac can't do it, Ryzentosh doesn't": a Mac never sets APST for a third-party SSD, so APST is **not** a parity requirement and NVMeFix's other features are no-ops or replaced by Apple's own paths here.
What a Mac does that this machine does not do today is the **Internal location** (and the behaviours that follow `built-in`).

## 5. Smallest parity design

| Behaviour | How | Code? |
|---|---|---|
| Internal location + the matching panic/eject/polled-I/O policy | OpenCore `DeviceProperties` on the SSD endpoint: `built-in` = `<00>` (DeviceProperties on the SSD node; `built-in` is read on the SSD's own PCI node only; the Lead for EFI confirms the path: IORegistry shows root port `GPP1@1,2`, SSD at bus 4 device 0 function 0, so `PciRoot(0x0)/Pci(0x1,0x2)/Pci(0x0,0x0)`) | **no** |
| Sleep (CC.SHN + D3hot), wake (re-init), shutdown | Apple, unchanged | no |
| ASPM L1 / L1 substates | closed on this board: the root port advertises no ASPM. If a BIOS option exists that makes `GPP1` advertise L1, then `pci-aspm-default` = `0x0002` (+ L1SS keys) as DeviceProperties | no |
| LTR | optional `pci-max-latency` DeviceProperties | no |
| Quirks, ANS2 MSI, timeout panic, host-driven FID 0x02 | not needed | no |
| **Idle power while awake (APST)** | **no macOS equivalent.** Only if the owner decides Mac-like idle power on this drive is worth a feature beyond parity: a RyzentoshPlatform service that, once `IONVMeController` is in state 2 (start and every wake), reads Identify, builds the APST table from the spec and sets Feature 0x0C through IONVMeFamily's exported request API, gated on the exact IONVMeFamily version and fail-closed (no routing/patching of Apple's code, no Lilu) | **yes (ADR)** |

**Recommendation.**
1. Do the config-only part first: `built-in` on the SSD, and take NVMeFix out of the EFI **only after** step 2's measurement, because NVMeFix is what turns APST on today [I: `apst` = Yes proves its Set Features succeeded, not that the drive's own default is off].
2. Decide APST with a measurement, not an argument: one A/B on idle (10 min, nothing running): wall power and SSD temperature with NVMeFix as now versus `-nvmefoff` (boot-arg, one EFI change for the Orchestrator; `-nvmefoff` is the cleaner A/B because it also stops NVMeFix's Feature 0x02 idle-timer fallback, which `ps-max-latency-us` = 0 on the SSD node would start; temperature and the drive's power-state table from `smartctl -a` / `smartctl -c`, which send Identify and read the SMART log, no setting is changed). The same run bounds the possible saving without a wall meter: the table shows the idle power of the low-power states. If the difference is negligible, NVMeFix leaves and RyzentoshPlatform has no NVMe code at all. If it is meaningful (the machine is an always-on desktop, so a few watts matter), build the version-gated APST service as a separately flagged feature: it is an addition beyond Mac parity, not a workaround of a Mac behaviour, and needs its own ADR and owner approval.
3. Owner question (hardware locked, firmware settings only): is there a BIOS option for PCIe ASPM on `GPP1`? Without it OS-side ASPM is impossible whatever we ship.

## 6. Open points

- Real-Mac reference values (`built-in`, ASPM, L1 substates, "Protocol Characteristics") were not read on real hardware.
- Whether the E26 firmware enables APST by itself after reset needs Get Features 0x0C (a command): the A/B above answers it indirectly.
- The disk ioctl that reports External and APFS's exact external-container policy were not traced.
- The exact DeviceProperties path must be confirmed with the EFI tooling.
