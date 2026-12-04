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
- PR #9 (USB map): review pending. Then the RestrictEvents research (docs PR) and the NVMe power research (docs PR); the owner asked to stop after those and report.
- E-1 (SSE removal) is the Orchestrator's EFI change; when its logs arrive: judge against the #4 criteria, update the matrix rows, close #4.

## Next step
1. PR #9: independent review (claude-fable-5-2) on the final head, CI green, undraft, message the Orchestrator with the EFI candidate (USBToolBox + UTBMap leave, RyzentoshPlatform.kext enters; `verify-live` after the boot).
2. RestrictEvents research -> docs PR. NVMe power research -> docs PR. No code for either yet.
3. After E-1: matrix rows, close #4. FileVault one-shot test waits for an owner decision (Orchestrator raises it).
4. For the Orchestrator: the control-plane `projects.yaml` entry for this repo still carries the old scope line (audio kext work, ACPI).

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
