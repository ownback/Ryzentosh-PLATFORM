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
- **v0.1.0-rc1 tagged** (annotated, git tag only, no GitHub Release; pushed by the Orchestrator on 40be0e7). A clean `tools/build.sh` at the tag gives zip 0a370fc7be4cba5f64c141cf155fb2db0de8d95b1b4ceb330a54386b43458deb, Info.plist 5fb24f41...; tag and hashes sent to the EFI Lead for the USB candidate (order on the bench: CPU, then USB).
- **E-1 kept** (bench boot 2026-12-07 01:08:30Z): first observation of the 30 s wait: passd 60 retry lines over 29.6 s, cold PassKit probe 20.7 s, warm 0.002 s, result false both (as the baseline), 0 crashes, 0 panics. Posted in #4; #4 stays open for the RC-soak UI check (`e1-sse.sh --ui-ok`, desktop stall) and the matrix row.
- **NVMe built-in** live and kept (bench: diskutil Internal, IOPolledInterface). **Sleep** is N/A for 0.1: the GPU-neutral setup cannot sleep (`.Display_boot` preventer); removed from the USB P-checks (this small docs PR).
- USB boot test pending (Orchestrator's bench): `usbmap.py verify-live` + per-row `bench`; then close #8 with the results. Linux ground truth (bridge 0007) will be forwarded: compare with the P-check table.
- Bench boots are the Orchestrator's. Usage is limited; pace.

## Next step
1. USB bench result -> compare with `USB-PCHECKS.md`, fix `src/usb/b650e-i.json` only with evidence, close #8.
2. RC soak: rerun `e1-sse.sh` with the human inputs; then the matrix row (Apple Pay / NFC / Secure Element: not available) and close #4.
3. Open decisions elsewhere: SMBIOS model (RB-0003c; MacPro7,1 for 0.1), J3 CPU name, APST (A/B after 0.1), BIOS ASPM option for GPP1.

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
