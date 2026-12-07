#!/bin/sh
# SPDX-License-Identifier: BSD-3-Clause
# E-1 bench collector (RyzentoshSSE removed). Runs on the Mac, READ-ONLY (log show, launchctl print, find).
# Criteria: ownback/Ryzentosh-PLATFORM#4 and docs/LLMs/bench/E1-SSE.md. Usage, after the candidate boot, once
# procedure steps 1-4 are done and the Mac has idled 2 minutes:
#   tools/bench/e1-sse.sh --probe-seconds COLD WARM --desktop-stall-seconds S (--ui-ok | --ui-stall-seconds S...)
# The probe/stall/UI numbers are measured by the operator (the Orchestrator) and passed through to the verdict.
# A failing query is an error here (never "zero lines"): the verdict needs positive evidence.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
uid=$(id -u)
boot_epoch=$(sysctl -n kern.boottime | awk -F'[ ,]+' '{print $4}')
case "$boot_epoch" in ''|*[!0-9]*) echo "cannot read the boot time from kern.boottime" >&2; exit 2;; esac
B=$(date -r "$boot_epoch" '+%Y-%m-%d %H:%M:%S')
evid=$(mktemp -d "${TMPDIR:-/tmp}/e1-evidence.XXXXXX")
echo "boot time: $B ($boot_epoch); raw evidence kept in $evid"
/usr/bin/log show --start "$B" --style ndjson --predicate 'process != "log" AND eventMessage CONTAINS "AppleSSE service not found"' > "$evid/retries.ndjson" || { echo "log show (retries) failed" >&2; exit 2; }
/usr/bin/log show --start "$B" --style compact --predicate 'senderImagePath ENDSWITH "libAppleSSE.dylib"' > "$evid/libAppleSSE.txt" || { echo "log show (libAppleSSE) failed" >&2; exit 2; }
# count log records only: `log show --style compact` prints a "Timestamp ... Process" header even when nothing matches
sse_lines=$(grep -cE '^[0-9]{4}-[0-9]{2}-[0-9]{2} ' "$evid/libAppleSSE.txt" || true)
/usr/bin/log show --start "$B" --style compact --predicate 'process == "launchd" AND eventMessage CONTAINS "Successfully spawned" AND (eventMessage CONTAINS "passd" OR eventMessage CONTAINS "nfcd" OR eventMessage CONTAINS "seld" OR eventMessage CONTAINS "seserviced")' > "$evid/spawns.txt" || { echo "log show (spawns) failed" >&2; exit 2; }
/usr/bin/log show --start "$B" --style compact --predicate 'process == "nfcd" AND eventMessage CONTAINS "Nfcd started"' > "$evid/nfcd-ready.txt" || { echo "log show (nfcd) failed" >&2; exit 2; }
echo "spawn lines: $(grep -c 'Successfully spawned' "$evid/spawns.txt" || true); nfcd readiness lines: $(grep -c 'Nfcd started' "$evid/nfcd-ready.txt" || true)"
runs=""
for spec in "passd:gui/$uid/com.apple.passd" "nfcd:system/com.apple.nfcd" "seserviced:gui/$uid/com.apple.seserviced" "seld:system/com.apple.seld"; do
  if out=$(launchctl print "${spec#*:}" 2>/dev/null); then
    n=$(printf '%s\n' "$out" | sed -n 's/^[[:space:]]*runs = \([0-9]*\).*/\1/p' | head -1)
    runs="$runs ${spec%%:*}=${n:-NA}"
  else
    runs="$runs ${spec%%:*}=NA"
  fi
done
for d in /Library/Logs/DiagnosticReports "$HOME/Library/Logs/DiagnosticReports"; do
  [ -r "$d" ] && [ -x "$d" ] || { echo "cannot read $d (crash/panic reports would count as zero)" >&2; exit 2; }
done
reports=$(find /Library/Logs/DiagnosticReports "$HOME/Library/Logs/DiagnosticReports" \( -name 'passd*' -o -name 'nfcd*' -o -name 'seserviced*' -o -name 'seld*' \) -newermt "$B" | wc -l | tr -d ' ')
panics=$(find /Library/Logs/DiagnosticReports -name '*.panic' -newermt "$B" | wc -l | tr -d ' ')
# shellcheck disable=SC2086
python3 -I "$here/e1_analyze.py" --retries "$evid/retries.ndjson" --sse-lines "$sse_lines" --runs $runs --reports "$reports" --panics "$panics" "$@"
