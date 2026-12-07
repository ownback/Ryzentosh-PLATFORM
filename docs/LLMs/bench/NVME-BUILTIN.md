<!-- SPDX-License-Identifier: BSD-3-Clause -->
# NVMe `built-in` (0.1: config data only, no APST change)

Evidence: `docs/LLMs/re/RE-nvme-power.md` (PR #14): Apple's IONVMeFamily decides "Physical Interconnect Location" from a `built-in` property on the SSD's own PCI node; absent -> `External`.

## The exact OpenCore property (`config.plist`)
`DeviceProperties -> Add`:

| Key (device path) | Property | Type | Value |
|---|---|---|---|
| `PciRoot(0x0)/Pci(0x1,0x2)/Pci(0x0,0x0)` | `built-in` | Data | `<00>` (one byte, 0x00) |

How the path was derived: root port `GPP1` has `_ADR` 0x00010002 in the BIOS 4005 DSDT (device 1, function 2: `Pci(0x1,0x2)`); IORegistry shows the SSD (PCI `1987:5026`, `pcidebug` 4:0:0) as its only child (`Pci(0x0,0x0)`). The EFI Lead confirms it with the EFI tooling (`gfxutil -f` or the `acpi-path` of the SSD node) before staging.
Values: `<00>` means the device is built in (a Mac's internal SSD has it); any other value is not needed. It must be on the **SSD's node**, not on the root port.

## What changes and what to check after the boot
- `diskutil info /` (boot volume's disk): `Device Location: Internal` (today External); `ioreg -c IONVMeController`: `"Physical Interconnect Location" = "Internal"`.
- Side effects that follow `built-in` (RE-nvme-power section 3): a fatal controller error panics instead of detaching, an `IOPolledInterface` appears on the controller, the default I/O timeout is 35 s, eject does not power the controller off. `pmset -g` unchanged (hibernatemode 0).
- Sleep/wake x3 with no I/O timeouts; no new NVMe errors: `/usr/bin/log show --last 30m --predicate 'eventMessage CONTAINS "NVMe"'`.
- NVMeFix stays in 0.1 (APST untouched). Do **not** add `-nvmefaspm` (GPP1 advertises no ASPM).
