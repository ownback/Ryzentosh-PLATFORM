# STATE: Ryzentosh-PLATFORM

Updated: 2026-12-04 by the Project Lead (claude-sonnet-5-5 / high; RE worker claude-opus-5-5).

## Phase
First code part of RyzentoshPlatform.kext: the USB port map (PR #9, draft until review and CI are green). Then RestrictEvents research, then NVMe power research (docs PRs).

## Done
- RB-0003e (#1) and RB-0003f (#2) merged (PR #5, e4d9cd1). Verdict for #4: remove RyzentoshSSE (F4); no SSE code here. The E-1 plan is the #4 comment.
- **USB port map (PR #9, issue #8):** codeless `AppleUSBHostMergeProperties` personalities (Apple's mechanism for x86 iMacs), data `src/usb/b650e-i.json`, generator + checker `tools/usbmap.py`, host tests, device test `verify-live`, RE `docs/LLMs/re/usb-xhci-port-description.md`, `decisions/ADR-0001-usb-port-map.md`. Findings: Apple creates at most 15 ports per controller (25G241); merge personalities need a `model` filter; the old map leaves the chipset xHCI's companions wrong (USB 3 nodes unpaired, USB 2 ports paired with each other), fixed with `kUSBCompanionIndex` on USB 2 entries.

## Scope (owner decisions 2026-11-27)
This repo ships one kext, **RyzentoshPlatform.kext**: NVMe power (replaces NVMeFix), USB port map (replaces USBToolBox + UTBMap), RestrictEvents' jobs (preferably OpenCore config data), non-CPU sensors, kext-side sleep/wake. ACPI moved to Ryzentosh-ACPI. USB audio and I225-V Ethernet are parity rows with no kext work. No SSE code. Docs realigned in README, BRIEF, CLAUDE.md, ARCHITECTURE, INTERFACES, TESTPLAN and CHANGELOG (this PR).

## In flight
- **PR #9 (USB map), head e26d982, CI green, still draft.** Fable (claude-fable-5-2/high) first pass: CHANGES REQUESTED, all folded in (model guard, strict schema, docs/provenance). **Delta pass running** (reviewer agent ac0c1f954b4a82f0b, resumed after a 5-hour rate limit). If READY: undraft, then one `t3_thread_send` to the Root Orchestrator (PR, head, verdict, CI, open points, models; EFI candidate: USBToolBox.kext + UTBMap.kext leave, RyzentoshPlatform.kext enters, `verify-live` after the boot, USB 3 stick on chipset ports 1 and 5, SMBIOS cross-check vs `models`).
- **RestrictEvents research (not started as a PR):** draft in a second worktree `../restrictevents-research` (branch `research/restrictevents-jobs`, file `docs/LLMs/re/RE-restrictevents-jobs.md`, sections 1-2 done: live state, active jobs J1 slot-notification block, J2 `MacPro7,`->`HacPro7,` in AboutExtension/System Information, J3 CPU-name patch; LaunchAgents carry `LimitLoadToHardware` MacPro7,1/Mac14,8). Sections 3-4 wait for an RE worker: brief at the session scratchpad `brief-restrictevents.md` (memory slot/PCI slot notification triggers, AboutExtension gate, AppleSystemInfo CPU-name inputs, model dependency).
- **NVMe power research (not started):** brief `brief-nvme.md` in the scratchpad. Facts so far: live `apst=Yes`, `quirks=0`, NVMePMProxy present, link Gen5 x4 with ASPM L1 only, "Physical Interconnect Location"="External"; IONVMeFamily already has `SetPcieASPMState`, `EnterLowPowerState`, `BuildCommandSetPowerManagement`, a `built-in` property read. NVMeFix source license: per-file BSD header, no LICENSE file (study only); its APST code follows Linux's nvme core (GPL) so reimplement from the NVMe spec and Apple RE.
- Order from the owner: USB PR -> RestrictEvents docs PR -> NVMe docs PR, then **stop and report**. One subagent at a time (foreground), one Fable review per PR.
- E-1 (SSE removal) is the Orchestrator's EFI change; when its logs arrive: judge against the #4 criteria, update the matrix rows, close #4.

## Next step
1. PR #9: delta verdict -> undraft -> message the Orchestrator.
2. Run the RE worker (opus) with `brief-restrictevents.md`, finish the doc, docs PR, Fable review, undraft, message. Then the same for NVMe (new branch from main, doc `docs/LLMs/re/RE-nvme-power.md`).
3. Final report to the Orchestrator. After E-1: matrix rows, close #4.
4. For the Orchestrator: the control-plane `projects.yaml` entry for this repo still carries the old scope line.

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
