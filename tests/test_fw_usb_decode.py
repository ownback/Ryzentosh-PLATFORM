# SPDX-License-Identifier: BSD-3-Clause
"""The firmware's own port descriptions (transcribed in tools/research/fw_usb_decode.py) against our map."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "research"))
import fw_usb_decode as fw  # noqa: E402
import usbmap  # noqa: E402

# Where the firmware's connector type differs from ours on purpose (docs/LLMs/re/usb-desk-evidence.md):
# the USB 2 half of a USB 3 Type-A port is type 0 in the firmware (Windows view) but 3 like Apple's own personalities;
# chipset port 15 is declared 3 by the firmware but is a USB 2-only rear port (ASUS spec: 2 rear USB 2.0; owner's test).
DOCUMENTED_DIFFS = {("XHC0", 2): (0, 3), ("XHC1", 1): (0, 3), ("XHC1", 2): (0, 3), ("XH00", 15): (3, 0)}


class FirmwareDecodeTests(unittest.TestCase):
    def setUp(self):
        self.fw = {(c, p): (con, typ, vis, grp) for c, p, con, typ, vis, grp in fw.table()}
        self.data = usbmap.load()

    def test_chipset_pairs_are_1_6_2_7_3_8_4_9_5_10(self):
        for ss in range(1, 6):
            self.assertEqual(self.fw[("XH00", ss)][3], self.fw[("XH00", ss + 5)][3])
        groups = [self.fw[("XH00", p)][3] for p in range(1, 18)]
        self.assertEqual(len(set(groups[:10])), 5)           # five distinct connectors for ports 1-10

    def test_every_mapped_connector_type_matches_the_firmware_except_documented_differences(self):
        for c in self.data["controllers"]:
            for p in c["ports"]:
                con, typ, vis, grp = self.fw[(c["name"], p["number"])]
                if p["connector"] == 255:
                    self.assertEqual(con, 0, "%s %d: internal in the map, connectable in the firmware" % (c["name"], p["number"]))
                    continue
                want = DOCUMENTED_DIFFS.get((c["name"], p["number"]), (typ, typ))
                self.assertEqual(con, 0xFF)
                self.assertEqual((typ, p["connector"]), want if (c["name"], p["number"]) in DOCUMENTED_DIFFS else (typ, typ),
                                 "%s %d" % (c["name"], p["number"]))

    def test_our_companion_pairs_are_the_firmwares_physical_connectors(self):
        for c in self.data["controllers"]:
            for p in c["ports"]:
                if p["companion"] is not None:
                    self.assertEqual(self.fw[(c["name"], p["number"])][3], self.fw[(c["name"], p["companion"])][3],
                                     "%s %d <-> %d" % (c["name"], p["number"], p["companion"]))

    def test_internal_ports_are_not_connectable_in_the_firmware(self):
        for port in (11, 12, 16, 17):
            self.assertEqual(self.fw[("XH00", port)][0], 0)

    def test_every_mapped_port_has_desk_evidence(self):
        for c in self.data["controllers"]:
            for p in c["ports"]:
                self.assertTrue(p.get("evidence"), "%s %d" % (c["name"], p["number"]))
                if "fw" in p["evidence"]:
                    self.assertIn((c["name"], p["number"]), self.fw)

    def test_rear_connector_counts_match_asus_spec(self):
        """ASUS spec (rear I/O, total 8): 1 Gen2x2 Type-C, 4 Gen2 Type-A + 1 Gen2 Type-C (DP), 2 USB 2.0 Type-A."""
        rear = [(c["name"], p) for c in self.data["controllers"] for p in c["ports"] if p["connector"] != 255]
        connectors = set()
        for cname, p in rear:
            key = (cname, min(p["number"], p["companion"]) if p["companion"] else p["number"])
            connectors.add(key)
        self.assertEqual(len(connectors), 8)


if __name__ == "__main__":
    unittest.main()
