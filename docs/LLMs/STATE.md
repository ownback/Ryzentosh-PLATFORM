# STATE: Ryzentosh-PLATFORM

Updated: 2026-12-05 by the Project Lead (claude-sonnet-5-5 / high; RE worker claude-opus-5-5).

## Phase
RyzentoshPlatform.kext, first parts. USB map merged (PR #9, 5eae85d) and its build made reproducible (PR #10, 7c3cdcd). RestrictEvents research: issue #11, docs PR #12 (this branch). NVMe power research next (docs PR). Then stop and report.

## Done
- RB-0003e (#1) and RB-0003f (#2) merged (PR #5). Verdict for #4: remove RyzentoshSSE (F4); no SSE code here; the E-1 plan is the #4 comment.
- **USB port map (PR #9, issue #8, merged):** codeless `AppleUSBHostMergeProperties` personalities with the required `model` filter, data `src/usb/b650e-i.json`, generator + checker `tools/usbmap.py`, `verify-live` device test, RE `re/usb-xhci-port-description.md`, ADR-0001. Reproducible build: PR #10 (kext zip sha256 0a370fc7..., Info.plist sha256 5fb24f41..., codeless). **Issue #8 stays open until the boot test passes** (verify-live ok, USB 3 stick on chipset ports 1 and 5, sleep/wake x3); then I close it with the results. The EFI candidate (USBToolBox + UTBMap leave, RyzentoshPlatform.kext enters; SMBIOS model must equal an entry of `models`) is queued by the Orchestrator behind the GPU rung-1 boot and the test-install window.
- **RestrictEvents research (issue #11, PR #12):** `re/RE-restrictevents-jobs.md` + `re/RE-restrictevents-re-findings.md`. Result: J1a (memory notification) and J2 (Mac Pro views) exist only because of the MacPro7,1 model; J1b (expansion notification) is a no-op here; J3 (CPU name) has no data or kernel-side input. RestrictEvents stays until the SMBIOS model decision (RB-0003c); RyzentoshPlatform takes none of its userspace patching.

## Scope (owner decisions 2026-11-27)
This repo ships one kext, **RyzentoshPlatform.kext**: NVMe power (replaces NVMeFix), USB port map (replaces USBToolBox + UTBMap), RestrictEvents' jobs (preferably OpenCore config data), non-CPU sensors, kext-side sleep/wake. ACPI moved to Ryzentosh-ACPI. USB audio and I225-V Ethernet are parity rows with no kext work. No SSE code. Docs realigned in README, BRIEF, CLAUDE.md, ARCHITECTURE, INTERFACES, TESTPLAN and CHANGELOG (this PR).

## In flight
- PR #12 (RestrictEvents research, docs only): Fable READY on b3a4d69 (after one CHANGES REQUESTED pass; one wording fix after it). Undrafted; message sent to the Orchestrator. The owner merges.
- NVMe power research (not started): brief in the session scratchpad (`brief-nvme.md`; if lost, rebuild from this list). Live facts: `apst=Yes`, `quirks=0`, NVMePMProxy present (NVMeFix host power management), link Gen5 x4 with ASPM L1 only, "Physical Interconnect Location" = "External"; IONVMeFamily has `SetPcieASPMState`, `EnterLowPowerState`, `BuildCommandSetPowerManagement` and reads a `built-in` property. NVMeFix has per-file BSD headers, no LICENSE file (study only); its APST code follows Linux's nvme core (GPL), so reimplement from the NVMe spec and Apple RE.
- Order from the owner: USB PR -> RestrictEvents docs PR -> NVMe docs PR, then **stop and report**. One subagent at a time (foreground), one Fable review per PR (claude-fable-5-2/high) on its final head plus a delta pass only if it finds something.
- E-1 (SSE removal) is the Orchestrator's EFI change; when its logs arrive: judge against the #4 criteria, update the matrix rows, close #4.

## Next step
1. PR #12 is with the owner.
2. NVMe power research -> RE worker -> `docs/LLMs/re/RE-nvme-power.md` -> docs PR -> Fable -> message. Then the final report.
3. After the USB boot test: close #8 with the results and update the TESTPLAN. After E-1: matrix rows, close #4.
4. For the Orchestrator: the control-plane `projects.yaml` entry for this repo still carries the old scope line.

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
