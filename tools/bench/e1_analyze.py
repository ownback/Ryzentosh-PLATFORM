# SPDX-License-Identifier: BSD-3-Clause
"""E-1 (RyzentoshSSE removal) verdict from the facts the bench collects. Criteria: ownback/Ryzentosh-PLATFORM#4.

Read-only: reads a file of `log show --style ndjson` lines for "AppleSSE service not found" and a few
numbers, prints the facts and a verdict. The collection side is tools/bench/e1-sse.sh (runs on the Mac).

    e1_analyze.py --retries retries.ndjson [--runs passd=N nfcd=N seserviced=N seld=N]
                  [--sse-lines N] [--reports N] [--panics N] [--probe-seconds COLD WARM] [--desktop-stall-seconds S]
                  [--ui-ok | --ui-stall-seconds S]
"""
import argparse
import datetime
import json
import os
import sys

BACKGROUND_OK = {"passd", "nfcd", "seserviced"}
WAIT_SECONDS = 30          # libAppleSSE polls every 0.5 s for 30 s per call (RB-0003e)
PASS_MAX = 5               # a foreground action may take up to 5 s
COST_MAX = 35              # PASS-WITH-COST band is 5..35 s (one libAppleSSE wait); longer means something else is wrong
STALL_ABORT = 60           # desktop stall: this script aborts on it alone (stricter than #4, which also needs retries elsewhere)
CRASH_LOOP_REPORTS = 3     # crash reports for passd/nfcd/seserviced/seld since boot
MUST_HAVE_RUN = ("passd", "nfcd")


def parse_ts(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S.%f%z", "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise ValueError("unparsable timestamp %r" % s)


def retries_by_process(lines):
    """{(process, pid): (count, first, last)} from ndjson log lines."""
    out = {}
    for line in lines:
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        if "timestamp" not in rec:      # the trailer line of `log show --style ndjson` ({"count":N,...})
            continue
        proc = os.path.basename(rec.get("processImagePath", "?"))
        if proc == "log" or rec.get("subsystem") == "com.apple.log":
            continue            # /usr/bin/log logs its own command line, which contains the predicate text
        key = (proc, rec.get("processID"))
        ts = parse_ts(rec["timestamp"])
        cnt, first, last = out.get(key, (0, ts, ts))
        out[key] = (cnt + 1, min(first, ts), max(last, ts))
    return out


def verdict(retries, runs, reports, panics, probe, desktop_stall, ui_ok, ui_stall, sse_lines=None):
    """Returns (verdict, facts, reasons). PASS needs positive evidence for every input: nothing is assumed."""
    facts, abort, cost, missing = [], [], [], []
    for (proc, pid), (cnt, first, last) in sorted(retries.items(), key=lambda kv: str(kv[0])):
        span = (last - first).total_seconds()
        facts.append("retries: %s pid %s: %d lines over %.1f s (%.1f x the %d s wait)" % (proc, pid, cnt, span, span / WAIT_SECONDS, WAIT_SECONDS))
        if proc not in BACKGROUND_OK:
            # #4: ABORT needs a login/desktop stall >= 60 s (handled below); a foreground process that waited
            # without that is the "wait reaches the UI" case: PASS-WITH-COST, to be reported with action and duration
            cost.append("libAppleSSE retries in %s (not passd/nfcd/seserviced): the wait reached a foreground process; report the action and duration" % proc)
    if not retries:
        facts.append("retries: none")
    # evidence that the question was actually asked this boot
    for name in MUST_HAVE_RUN:
        n = runs.get(name)
        facts.append("launchd runs: %s = %s" % (name, "unknown" if n is None else n))
        if not n:
            missing.append("%s has no run this boot (or launchctl failed): the check says nothing about it" % name)
    for name, n in sorted(runs.items()):
        if name not in MUST_HAVE_RUN:
            facts.append("launchd runs: %s = %s (informational: runs also count on-demand launches)" % (name, n))
    if sse_lines is None:
        missing.append("--sse-lines (all libAppleSSE log lines this boot) not supplied")
    else:
        facts.append("libAppleSSE log lines this boot: %d" % sse_lines)
        if sse_lines == 0 and runs.get("passd"):
            missing.append("passd ran but libAppleSSE logged nothing: the log capture or predicate is probably broken")
    facts.append("crash reports for passd/nfcd/seserviced/seld since boot: %d" % reports)
    if reports >= CRASH_LOOP_REPORTS:
        abort.append("%d crash reports for the SE-related daemons (crash loop)" % reports)
    facts.append("kernel panic reports since boot: %d" % panics)
    if panics:
        abort.append("kernel panic")
    if desktop_stall is None:
        missing.append("--desktop-stall-seconds not supplied")
    else:
        facts.append("desktop stall at login: %.0f s" % desktop_stall)
        if desktop_stall >= STALL_ABORT:
            abort.append("desktop stall of %.0f s (>= %d s)%s" % (desktop_stall, STALL_ABORT,
                         " with libAppleSSE retries in another process" if any(p not in BACKGROUND_OK for p, _ in retries) else ""))
    if len(probe) < 2:
        missing.append("--probe-seconds needs two values (cold, then warm)")
    for i, sec in enumerate(probe):
        facts.append("PassKit canMakePayments probe %d: %.2f s" % (i + 1, sec))
        if sec > COST_MAX:
            abort.append("PassKit probe %d took %.1f s (> %d s: more than one libAppleSSE wait)" % (i + 1, sec, COST_MAX))
        elif sec > PASS_MAX:
            cost.append("PassKit probe %d took %.1f s (> %d s)" % (i + 1, sec, PASS_MAX))
    if ui_stall:
        facts.append("UI actions stalled (operator): %s" % ", ".join("%.0f s" % x for x in ui_stall))
        for x in ui_stall:
            if x > COST_MAX:
                abort.append("UI stall of %.0f s (> %d s)" % (x, COST_MAX))
            elif x > PASS_MAX:
                cost.append("UI stall of %.0f s" % x)
    elif not ui_ok:
        missing.append("steps 2-4 UI result not supplied (--ui-ok or --ui-stall-seconds)")
    if abort:
        return "ABORT", facts, abort
    if missing:
        return "INCONCLUSIVE", facts, missing
    if cost:
        return "PASS-WITH-COST", facts, cost
    return "PASS", facts, ["no abort; every measured action <= %d s; retries (if any) on background workers only" % PASS_MAX]


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--retries", required=True, help="ndjson from `log show --style ndjson` (empty file = none)")
    ap.add_argument("--runs", nargs="*", default=[], metavar="NAME=N")
    ap.add_argument("--sse-lines", type=int, help="count of all libAppleSSE log lines this boot")
    ap.add_argument("--reports", type=int, default=0)
    ap.add_argument("--panics", type=int, default=0)
    ap.add_argument("--probe-seconds", type=float, nargs="*", default=[])
    ap.add_argument("--desktop-stall-seconds", type=float)
    ap.add_argument("--ui-ok", action="store_true")
    ap.add_argument("--ui-stall-seconds", type=float, nargs="*", default=[])
    a = ap.parse_args(argv[1:])
    with open(a.retries) as f:
        retries = retries_by_process(f.read().splitlines())
    runs = {}
    for kv in a.runs:
        k, v = kv.split("=")
        if v.isdigit():        # "NA" = launchctl print failed: unknown, not zero
            runs[k] = int(v)
    v, facts, reasons = verdict(retries, runs, a.reports, a.panics, a.probe_seconds, a.desktop_stall_seconds, a.ui_ok, a.ui_stall_seconds, a.sse_lines)
    for f in facts:
        print(f)
    for r in reasons:
        print("  -", r)
    print("E-1 VERDICT:", v)
    return {"PASS": 0, "PASS-WITH-COST": 10, "INCONCLUSIVE": 20, "ABORT": 30}[v]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
