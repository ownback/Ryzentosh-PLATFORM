# STATE: Ryzentosh-PLATFORM

Updated: 2026-12-07 by the Project Lead (claude-sonnet-5-5 / high; RE worker claude-opus-5-5).

## Phase
Release 0.1.0-alpha prep (non-GPU EFI; plan: control plane `docs/LLMs/RELEASE-0.1.md`). PLATFORM's part: the USB map artifact (RyzentoshPlatform.kext v0.1.0-rc1), the bench P-checks, the E-1 criteria, the NVMe `built-in` hand-off.

## Done
- RB-0003e/f merged (PR #5); verdict for #4: remove RyzentoshSSE, no SSE code here.
- USB port map merged (PR #9, 5eae85d), reproducible build (PR #10), RestrictEvents research (PR #12, issue #11), NVMe power research (PR #14, issue #13). Issue #8 stays open until the boot test passes.
- **PR #15 (0.1 prep):** `docs/LLMs/bench/` (USB P-checks generated from the map; E-1 criteria + scripted verdict `tools/bench/e1-sse.sh`/`e1_analyze.py`; NVMe `built-in` hand-off with the exact DeviceProperties path/value), `tools/usbmap.py bench` (device placement per row, `VID:PID@CTRL:PORT`), `release/manifest.json` + `release/NOTES-v0.1.0-rc1.md`, `tools/build.sh` portable (zip sha256 0a370fc7... identical on macOS and Linux, Info.plist 5fb24f41...). Fable first pass CHANGES REQUESTED (committed .pyc, boot-time bug, E-1 PASS without evidence, row binding): fixed.
- Hand-offs sent to the EFI Lead (thread bb5969...): NVMe `built-in` path/value, USB candidate (kext replaces USBToolBox + UTBMap; SystemProductName must equal MacPro7,1), E-1 (RyzentoshSSE leaves).

## Scope (owner decisions 2026-11-27)
This repo ships one kext, **RyzentoshPlatform.kext**: NVMe power (replaces NVMeFix), USB port map (replaces USBToolBox + UTBMap), RestrictEvents' jobs, non-CPU sensors, kext-side sleep/wake. ACPI is Ryzentosh-ACPI's. USB audio and I225-V Ethernet are parity rows with no kext work. No SSE code.

## In flight
- PR #15: Fable READY on c078625 (after CHANGES REQUESTED passes; fixes from the EFI Lead's bench run folded in; a doc wording fix after it). Undrafted. Then tag **v0.1.0-rc1** (pre-release with the zip, sha256 and notes) on the merged commit and tell the Orchestrator.
- Linux ground truth for the USB map comes from bridge task 0007 (Orchestrator forwards the outbox); compare it with `docs/LLMs/bench/USB-PCHECKS.md` and `src/usb/b650e-i.json`; do not block on it.
- E-1 logs (Orchestrator's bench): run the criteria via `tools/bench/e1-sse.sh`, update the compatibility matrix rows, close #4.
- Bench boots are the Orchestrator's; no bench time for the Lead.

## Next step
1. Merge of #15 (owner/Orchestrator) -> tag v0.1.0-rc1 -> report to the Orchestrator.
2. After the USB boot test: close #8 with the results; update TESTPLAN. After E-1: matrix rows, close #4.
3. Open decisions elsewhere: SMBIOS model (RB-0003c; MacPro7,1 for 0.1), J3 CPU name, APST yes/no (A/B after 0.1), BIOS ASPM option for GPP1.

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
