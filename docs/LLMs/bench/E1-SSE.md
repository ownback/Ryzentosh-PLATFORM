<!-- SPDX-License-Identifier: BSD-3-Clause -->
# E-1 bench: RyzentoshSSE removed (criteria are final, mechanically checkable)

Source: PLATFORM#4 (the E-1 plan comment) and `re/RB-0003e-t2-presence.md`. Verdict logic: `tools/bench/e1_analyze.py` (host-tested in `tests/test_e1.py`); collector: `tools/bench/e1-sse.sh` (runs on the Mac, read-only).
Changes since the #4 comment (mostly stricter or more explicit; one sentence of #4 is **superseded**: "a retry line in any other process is an abort" now follows #4's own ABORT bullet, i.e. retries in any process outside passd/nfcd/seserviced are PASS-WITH-COST and become ABORT only together with a desktop stall >= 60 s):
- thresholds are numbers in code: `PASS_MAX` 5 s, `COST_MAX` 35 s (above it: ABORT, more than one libAppleSSE wait means something else is wrong), `STALL_ABORT` 60 s, `CRASH_LOOP_REPORTS` 3;
- a **desktop stall >= 60 s aborts on its own** (#4 required it together with retries in another process); "time to desktop" means login to a usable desktop, not boot;
- crash loop = >= 3 **crash reports** for passd/nfcd/seserviced/seld since boot; `launchctl` `runs` is informational (it counts on-demand launches; the EFI Lead's checker additionally flags a respawn count against a baseline run);
- retries in a **foreground** process (Safari, Music, the probe) are PASS-WITH-COST (the 30 s wait reaching the UI), ABORT only together with a desktop stall >= 60 s, as in #4; `/usr/bin/log` matching its own predicate text is excluded (`process != "log"`; found on the bench 2026-12-07);
- **PASS needs positive evidence**: passd and nfcd ran this boot, libAppleSSE logged something, a cold and a warm probe, the desktop stall and the UI result. A failing query, or `launchctl` answering nothing, is an error or INCONCLUSIVE, never "zero";
- steps 2-4 stay with the operator because they need the GUI session.

## Procedure (the Orchestrator, after the candidate boot, once at the desktop; wait >= 40 s before reading)
1. Boot, log in. Note the time to the desktop (`--desktop-stall-seconds`).
2. Launch Safari cold (spawns passd). Note any beachball.
3. Build the probe once (`swiftc tools/bench/passkit-probe.swift -o "$TMPDIR/passkit-probe"`), run it twice in the GUI session: cold passd, then warm. Record both seconds (`--probe-seconds COLD WARM`). Baseline with the stand-in: `true`, instant.
4. Open System Settings -> Wallet & Apple Pay, then Music. Note UI stalls (`--ui-ok`, or `--ui-stall-seconds S...`).
5. Idle 2 minutes, then on the Mac: `tools/bench/e1-sse.sh --probe-seconds C W --desktop-stall-seconds D --ui-ok` (or `--ui-stall-seconds S...`). The raw logs stay in the printed `e1-evidence.*` directory for the PR.

## What the script reports
- Retry lines ("AppleSSE service not found") per process and pid: count and first-to-last span (60 lines ~ one 30 s wait).
- `launchctl print` `runs` for passd, nfcd, seserviced, seld; crash reports for them since boot; kernel panic reports since boot.
- spawn lines and nfcd readiness for the record.

## Verdict (exit code)
| Verdict | Condition | Exit |
|---|---|---|
| **ABORT** | >= 3 crash reports; a kernel panic; a desktop stall >= 60 s; a probe or UI stall > 35 s; (a hang needing a power cycle is the operator's call) | 30 |
| INCONCLUSIVE | any required input missing or contradictory (see above) | 20 |
| **PASS-WITH-COST** | no abort, inputs complete, a PassKit probe or UI action of 5-35 s, or retries in a foreground process | 10 |
| **PASS** | no abort, inputs complete, probes and UI actions <= 5 s, retries (if any) on background workers only | 0 |

On ABORT: revert to the known-good tree (still has the stand-in). On PASS-WITH-COST: do **not** re-add the stand-in; report action, duration and process to the Orchestrator (the owner decides). On PASS: the matrix row becomes "Apple Pay / NFC / Secure Element: not available: needs a Secure Enclave".
Open from RB-0003e section 7: the unobserved 30 s wait is observed here for the first time; the PassKitCore static call site stays open.
