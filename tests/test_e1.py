# SPDX-License-Identifier: BSD-3-Clause
"""Host tests for the E-1 verdict logic (tools/bench/e1_analyze.py), on synthetic log data."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "bench"))
import e1_analyze as e1  # noqa: E402


def line(proc, pid, sec):
    return json.dumps({"processImagePath": "/usr/libexec/" + proc, "processID": pid,
                       "timestamp": "2026-12-07 10:00:%06.3f+0100" % sec, "eventMessage": "AppleSSE service not found"})


def run(lines, **kw):
    args = dict(runs={"passd": 1, "nfcd": 1}, reports=0, panics=0, probe=[1.0, 0.5], desktop_stall=2.0, ui_ok=True, ui_stall=[], sse=10)
    args.update(kw)
    return e1.verdict(e1.retries_by_process(lines), args["runs"], args["reports"], args["panics"], args["probe"],
                      args["desktop_stall"], args["ui_ok"], args["ui_stall"], args["sse"])[0]


class E1Tests(unittest.TestCase):
    def test_no_retries_and_fast_actions_pass(self):
        self.assertEqual(run([]), "PASS")

    def test_missing_manual_inputs_are_inconclusive_not_pass(self):
        self.assertEqual(run([], probe=[]), "INCONCLUSIVE")
        self.assertEqual(run([], ui_ok=False), "INCONCLUSIVE")
        self.assertEqual(run([], desktop_stall=None), "INCONCLUSIVE")

    def test_background_retries_with_fast_foreground_pass(self):
        lines = [line("nfcd", 77, i * 0.5) for i in range(60)]
        self.assertEqual(run(lines), "PASS")

    def test_slow_probe_is_pass_with_cost(self):
        self.assertEqual(run([line("passd", 5, 0)], probe=[31.0, 0.4]), "PASS-WITH-COST")

    def test_ui_stall_is_pass_with_cost(self):
        self.assertEqual(run([], ui_ok=False, ui_stall=[12.0]), "PASS-WITH-COST")

    def test_retries_in_a_foreground_process_are_cost_not_abort_unless_the_desktop_stalls(self):
        self.assertEqual(run([line("Safari", 90, 0)]), "PASS-WITH-COST")
        self.assertEqual(run([line("loginwindow", 90, 0)], desktop_stall=75.0), "ABORT")

    def test_the_log_tool_matching_its_own_predicate_is_ignored(self):
        self_hit = json.dumps({"processImagePath": "/usr/bin/log", "processID": 9, "subsystem": "com.apple.log",
                               "timestamp": "2026-12-07 10:00:00.000+0100", "eventMessage": "args: 'log' 'show' 'AppleSSE service not found'"})
        self.assertEqual(len(e1.retries_by_process([self_hit])), 0)
        self.assertEqual(run([self_hit]), "PASS")
        with open(os.path.join(ROOT, "tools", "bench", "e1-sse.sh")) as f:
            self.assertIn('process != \"log\" AND eventMessage CONTAINS \"AppleSSE service not found\"', f.read())

    def test_missing_evidence_never_passes(self):
        self.assertEqual(run([], runs={"nfcd": 1}), "INCONCLUSIVE")              # passd did not run / launchctl failed
        self.assertEqual(run([], runs={"passd": 0, "nfcd": 1}), "INCONCLUSIVE")
        self.assertEqual(run([], runs={}), "INCONCLUSIVE")
        self.assertEqual(run([], sse=None), "INCONCLUSIVE")
        self.assertEqual(run([], sse=0), "INCONCLUSIVE")                          # passd ran, libAppleSSE logged nothing
        self.assertEqual(run([], probe=[0.2]), "INCONCLUSIVE")                    # cold and warm are both required
        self.assertEqual(run([], ui_stall=[8.0], probe=[]), "INCONCLUSIVE")       # cost never hides missing inputs

    def test_on_demand_launch_counts_are_not_a_crash_loop(self):
        self.assertEqual(run([], runs={"passd": 5, "nfcd": 1}), "PASS")

    def test_stall_over_one_wait_aborts(self):
        self.assertEqual(run([], probe=[1.0, 300.0]), "ABORT")
        self.assertEqual(run([], ui_ok=False, ui_stall=[300.0]), "ABORT")

    def test_ndjson_trailer_and_blank_lines_are_ignored(self):
        lines = [line("passd", 5, 0), "", json.dumps({"count": 1, "finished": 1})]
        self.assertEqual(len(e1.retries_by_process(lines)), 1)

    def test_crash_loop_panic_and_long_stall_abort(self):
        self.assertEqual(run([], reports=3), "ABORT")
        self.assertEqual(run([], panics=1), "ABORT")
        self.assertEqual(run([], desktop_stall=75.0), "ABORT")

    def test_abort_beats_cost(self):
        self.assertEqual(run([], panics=1, probe=[40.0]), "ABORT")

    def test_header_only_log_output_counts_as_zero_records(self):
        """e1-sse.sh counts compact-style records with this pattern; the header line must not count."""
        import re
        pat = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2} ")
        header = "Timestamp                       Thread     Type        Activity             PID    TTL  "
        rec = "2026-12-07 10:00:01.123456+0100 0x1b2 Default 0x0 1234 0 passd: [libAppleSSE] open failed"
        self.assertEqual(sum(bool(pat.match(l)) for l in [header, ""]), 0)
        self.assertEqual(sum(bool(pat.match(l)) for l in [header, rec]), 1)
        with open(os.path.join(ROOT, "tools", "bench", "e1-sse.sh")) as f:
            self.assertIn("[0-9]{4}-[0-9]{2}-[0-9]{2} ", f.read())     # the collector uses the same pattern

    def test_cli_exit_codes(self):
        with tempfile.NamedTemporaryFile("w", suffix=".ndjson", delete=False) as f:
            f.write(line("nfcd", 1, 0) + "\n")
            name = f.name
        try:
            ok = ["x", "--retries", name, "--sse-lines", "5", "--runs", "passd=1", "nfcd=1", "seld=NA",
                  "--probe-seconds", "1", "1", "--desktop-stall-seconds", "1", "--ui-ok"]
            self.assertEqual(e1.main(ok), 0)
            self.assertEqual(e1.main(ok + ["--panics", "1"]), 30)
            self.assertEqual(e1.main(["x", "--retries", name]), 20)
        finally:
            os.unlink(name)


if __name__ == "__main__":
    unittest.main()
