# STATE: Ryzentosh-PLATFORM

## 2026-12-09 — Workflow policy sync

- Instruction files now follow the central ADR-0007 workflow: this component thread is led by a Project Architect; implementation, testing, and independent review are delegated as scoped roles.
- Human issues stay in this component repository. AI-discovered cross-project issues are tracked in `ownback/Ryzentosh` and target this component.
- Driver plans requiring Apple behavior/interface knowledge need a reverse-engineering report before planning; fresh PR threads use concise handoffs.
- No product code, issue, PR, or hardware state was changed in this policy sync. Earlier state below is preserved as the component status snapshot.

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
- **USB desk evidence (this PR, for the release matrix):** `re/usb-desk-evidence.md` + `tools/research/fw_usb_decode.py`: 10 of 17 rows CONFIRMED physically (HS halves, internal ports with a device), chipset 17 OPEN and harmless, the 6 SS nodes + pairing fw + spec only; evidence: the firmware's own `_UPC`/`_PLD` (BIOS 4005), ASUS's connector counts (rear 8 closes exactly), the owner's earlier mapping and live devices, with a sibling board's public map as structural support. **USB 3 speed of the six SS nodes stays untested** (broader than the rc1 note, which named only chipset ports 1 and 5). Port 17 unidentified (harmless).
- v0.1.0-rc1 tag, E-1 kept, NVMe built-in kept, sleep N/A (GPU-neutral setup): see Done and PR #16.
- The EFI Lead's USB candidate is EFI#35 (on the CPU candidate #34); bench order CPU then USB; I do not hold bench time. #8 closes with the bench output (`verify-live`, per-row `bench`) or, for 0.1, with the desk evidence plus the limitation if the Orchestrator so decides.
- E-1: RC-soak UI check passed per the Orchestrator (owner checklist 07:1xZ); post the final PASS-WITH-COST line and the matrix row, then close #4 after the Orchestrator confirms.

## Next step
1. This PR merged (Orchestrator, --squash) -> report the verdict lines to the Orchestrator.
2. Bench result for the USB candidate -> close #8 with results; update the TESTPLAN.
3. Open decisions elsewhere: SMBIOS model (RB-0003c), J3 CPU name, APST (A/B after 0.1), BIOS ASPM option for GPP1.

## Blockers
None. Open (RB-0003e section 7): the PassKitCore static call site, and the unobserved 30 s wait (E-1 observes it).
