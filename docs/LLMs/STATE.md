# STATE: Ryzentosh-PLATFORM

Updated: 2026-12-05 by the Project Lead (claude-sonnet-5-5 / high; RE worker claude-opus-5-5).

## Phase
RyzentoshPlatform.kext, first parts done: USB map merged (PR #9) and reproducible build (PR #10); RestrictEvents research merged (PR #12, 9ca19b8); NVMe power research in review (issue #13, this PR). Then the final report to the Orchestrator.

## Done
- RB-0003e (#1) and RB-0003f (#2) merged (PR #5). Verdict for #4: remove RyzentoshSSE (F4); no SSE code here; the E-1 plan is the #4 comment.
- **USB port map (PR #9, issue #8, merged 5eae85d):** codeless `AppleUSBHostMergeProperties` personalities with the required `model` filter, data `src/usb/b650e-i.json`, generator + checker `tools/usbmap.py`, `verify-live` device test, ADR-0001, RE `re/usb-xhci-port-description.md`. Reproducible build (PR #10, 7c3cdcd): kext zip sha256 0a370fc7..., Info.plist sha256 5fb24f41... (codeless). **Issue #8 stays open until the boot test passes** (verify-live ok, USB 3 stick on chipset ports 1 and 5, sleep/wake x3); then close it with the results. The EFI candidate is queued by the Orchestrator (SMBIOS model must equal an entry of `models`).
- **RestrictEvents research (issue #11, PR #12, merged):** J1a memory notification and J2 Mac Pro views exist only because of the MacPro7,1 model; J1b is a no-op; J3 (CPU name) has no data or kernel input (owner decision, put to the owner by the Orchestrator). RestrictEvents stays until the SMBIOS model decision (RB-0003c).
- **NVMe power research (issue #13):** `re/RE-nvme-power.md` + findings. Apple never sets APST/PM features on x86_64; the SSD reads External only because `built-in` is missing; ASPM is impossible (root port advertises none); APST is the one NVMeFix feature with no Mac equivalent.

## Scope (owner decisions 2026-11-27)
This repo ships one kext, **RyzentoshPlatform.kext**: NVMe power (replaces NVMeFix), USB port map (replaces USBToolBox + UTBMap), RestrictEvents' jobs (preferably OpenCore config data), non-CPU sensors, kext-side sleep/wake. ACPI moved to Ryzentosh-ACPI. USB audio and I225-V Ethernet are parity rows with no kext work. No SSE code. Docs realigned in README, BRIEF, CLAUDE.md, ARCHITECTURE, INTERFACES, TESTPLAN and CHANGELOG (this PR).

## In flight
- NVMe docs PR #14: Fable READY on bdc9f0c (after one CHANGES REQUESTED pass; three small leftovers fixed after it). Undrafted; message sent to the Orchestrator; final report sent. The owner's brief is complete: stop.
- E-1 (SSE removal) is the Orchestrator's EFI change; when its logs arrive: judge against the #4 criteria, update the matrix rows, close #4.

## Next step
1. NVMe PR #14 is with the owner.
2. After the USB boot test: close #8 with the results, update the TESTPLAN. After E-1: matrix rows, close #4.
3. Open decisions for the owner/Orchestrator: SMBIOS model (RB-0003c; changes `models` here), J3 CPU name, APST yes/no after the NVMe A/B, BIOS PCIe ASPM option for GPP1.
4. For the Orchestrator: the control-plane `projects.yaml` entry for this repo still carries the old scope line.

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
