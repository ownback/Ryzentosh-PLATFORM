# SPDX-License-Identifier: BSD-3-Clause
"""Host tests for the USB port map. Run: python3 -I -m unittest discover -s tests -v
(from the repo root; the tests add tools/ to sys.path themselves)."""
import copy
import json
import os
import plistlib
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import usbmap  # noqa: E402
import usbmap_ioreg  # noqa: E402

APPLE_PLATFORM_PROPS = ("/System/Library/Extensions/IOUSBHostFamily.kext/Contents/PlugIns/"
                        "AppleUSBHostPlatformProperties.kext/Contents/Info.plist")


def ctrl(data, name):
    return next(c for c in data["controllers"] if c["name"] == name)


class MapTests(unittest.TestCase):
    def setUp(self):
        self.data = usbmap.load()

    def test_full_check_passes(self):
        self.assertEqual(usbmap.run_check(), [])

    def test_generated_plist_is_in_sync(self):
        self.assertEqual(usbmap.read_bytes(usbmap.PLIST), usbmap.render(self.data))

    def test_one_personality_per_controller(self):
        pers = usbmap.personalities(self.data)
        self.assertEqual(sorted(p["IONameMatch"] for p in pers.values()), ["XH00", "XHC0", "XHC1", "XHC2"])

    def test_same_shape_as_apples_own_personalities(self):
        """Keys and classes equal those of Apple's iMac20,1-XHC1 personality (including the `model` filter)."""
        if not os.path.exists(APPLE_PLATFORM_PROPS):
            self.skipTest("Apple's AppleUSBHostPlatformProperties not on this host")
        try:
            apple = plistlib.loads(usbmap.read_bytes(APPLE_PLATFORM_PROPS))["IOKitPersonalities_x86_64"]["iMac20,1-XHC1"]
        except KeyError:
            self.skipTest("this macOS build has no iMac20,1 x86 personality")
        ours = next(iter(usbmap.personalities(self.data).values()))
        for key in ("CFBundleIdentifier", "IOClass", "IOProviderClass"):
            self.assertEqual(ours[key], apple[key])
        self.assertEqual(set(ours), set(apple))
        self.assertEqual(set(ours["IOProviderMergeProperties"]), set(apple["IOProviderMergeProperties"]))
        entry = next(iter(ours["IOProviderMergeProperties"]["ports"].values()))
        self.assertLessEqual(set(entry), {"usb-port-number", "UsbConnector", "kUSBCompanionIndex"})

    def test_every_personality_has_the_model_filter(self):
        """AppleUSBHostController::matchPropertyTable rejects a personality without model/board-id."""
        pers = usbmap.personalities(self.data)
        self.assertEqual(len(pers), len(self.data["models"]) * len(self.data["controllers"]))
        for name, p in pers.items():
            self.assertIn(p["model"], self.data["models"])
            self.assertTrue(name.startswith(p["model"] + "-"))

    def test_companion_index_only_on_usb2_entries_and_in_range_or_beyond(self):
        for c in self.data["controllers"]:
            for p in c["ports"]:
                if "companion_index" in p:
                    self.assertEqual(p["speed"], "hs", "USB 3 ports never ask for a companion")
                    if p["companion"] is None:
                        self.assertGreaterEqual(p["companion_index"], c["port_count"])
                    else:
                        self.assertEqual(p["companion_index"], p["companion"] - 1)

    def test_port_numbers_are_4_byte_le_data(self):
        for pers in usbmap.personalities(self.data).values():
            for e in pers["IOProviderMergeProperties"]["ports"].values():
                self.assertIsInstance(e["usb-port-number"], bytes)
                self.assertEqual(len(e["usb-port-number"]), 4)
                self.assertGreater(int.from_bytes(e["usb-port-number"], "little"), 0)

    def test_limit_of_15_ports_is_enforced(self):
        d = copy.deepcopy(self.data)
        x = ctrl(d, "XH00")
        x["port_count"] = 40
        x["ports"] = [{"number": n, "name": "P%02d" % n, "connector": 255, "speed": "hs", "role": "x", "companion": None}
                      for n in range(1, 17)]
        self.assertTrue(any("exceed Apple's limit" in e for e in usbmap.check_data(d)))

    def test_duplicate_numbers_and_low_port_count_are_caught(self):
        d = copy.deepcopy(self.data)
        x = ctrl(d, "XHC0")
        x["ports"][1]["number"] = x["ports"][0]["number"]
        x["port_count"] = 1
        errs = usbmap.check_data(d)
        self.assertTrue(any("duplicate usb-port-number" in e for e in errs))
        self.assertTrue(any("below the highest port" in e for e in errs))

    def test_unknown_connector_is_caught(self):
        d = copy.deepcopy(self.data)
        ctrl(d, "XHC2")["ports"][0]["connector"] = 7
        self.assertTrue(any("unknown UsbConnector" in e for e in usbmap.check_data(d)))

    def test_every_usb3_port_has_a_usb2_companion_and_back(self):
        for c in self.data["controllers"]:
            by = {p["number"]: p for p in c["ports"]}
            for p in c["ports"]:
                if p["speed"] == "ss":
                    self.assertIn(p["companion"], by, "%s %s" % (c["name"], p["name"]))
                    self.assertEqual(by[p["companion"]]["companion"], p["number"])
                    self.assertEqual(by[p["companion"]]["speed"], "hs")

    def test_connector_is_shared_by_both_halves_of_a_connector(self):
        for c in self.data["controllers"]:
            by = {p["number"]: p for p in c["ports"]}
            for p in c["ports"]:
                if p["companion"] is not None:
                    self.assertEqual(p["connector"], by[p["companion"]]["connector"])

    def test_internal_ports_have_no_companion(self):
        for c in self.data["controllers"]:
            for p in c["ports"]:
                if p["connector"] == 255:
                    self.assertIsNone(p["companion"])


class SchemaTests(unittest.TestCase):
    """Values Apple would read differently from the checker's model must fail loudly, not pass or crash."""

    def mutate(self, fn):
        d = copy.deepcopy(usbmap.load())
        fn(d)
        return usbmap.check_data(d)

    def test_bool_float_string_and_huge_values_are_rejected(self):
        bad = [
            lambda d: ctrl(d, "XH00")["ports"][2].__setitem__("companion_index", False),
            lambda d: ctrl(d, "XH00")["ports"][2].__setitem__("companion_index", 0.0),
            lambda d: ctrl(d, "XH00")["ports"][2].__setitem__("companion_index", "0"),
            lambda d: ctrl(d, "XH00")["ports"][4].__setitem__("companion_index", 2 ** 40),
            lambda d: ctrl(d, "XHC2")["ports"][0].__setitem__("connector", False),
            lambda d: ctrl(d, "XHC2")["ports"][0].__setitem__("number", "1"),
            lambda d: ctrl(d, "XHC2").__setitem__("port_count", 1.0),
            lambda d: ctrl(d, "XHC2")["ports"][0].__setitem__("speed", "fast"),
        ]
        for i, fn in enumerate(bad):
            self.assertTrue(self.mutate(fn), "mutation %d was accepted" % i)

    def test_a_renamed_controller_does_not_crash_the_checker(self):
        d = copy.deepcopy(usbmap.load())
        ctrl(d, "XHC2")["name"] = "XHC9"
        # run_check reads the repo files, so exercise the pieces it uses on mutated data
        self.assertEqual(usbmap.check_data(d), [])
        self.assertTrue(usbmap.compare_utbmap(d, {k: {"port-count": 1, "ports": {}} for k in ("XH00", "XHC0", "XHC1", "XHC2")}))
        snap = usbmap.load(usbmap.FIX_IOREG)
        self.assertTrue(usbmap.compare_ioreg(d, snap))
        usbmap.check_model_against_live(d, snap)  # must not raise
        self.assertTrue(usbmap.verify_live(d, snap))

    def test_structural_damage_gives_errors_not_tracebacks(self):
        bad = [
            lambda d: d.pop("controllers"),
            lambda d: ctrl(d, "XHC0").pop("ports"),
            lambda d: ctrl(d, "XHC0").pop("protocols"),
            lambda d: ctrl(d, "XHC0").__setitem__("protocols", [[2, "1", 2]]),
            lambda d: d["controllers"].__setitem__(0, "XH00"),
            lambda d: ctrl(d, "XHC0")["ports"].__setitem__(0, 5),
            lambda d: d.__setitem__("version", 1),
        ]
        for i, fn in enumerate(bad):
            self.assertTrue(self.mutate(fn), "mutation %d was accepted" % i)

    def test_parse_snapshot_without_model_is_reported(self):
        data = usbmap.load()
        snap = usbmap.load(usbmap.FIX_IOREG)
        snap.pop("hw_model")
        self.assertTrue(any("no hw_model" in e for e in usbmap.verify_live(data, snap)))

    def test_apple_x86_models_are_rejected(self):
        for m in ("iMac20,1", "iMac20,2", "iMacPro1,1"):
            self.assertTrue(self.mutate(lambda d, m=m: d.__setitem__("models", ["MacPro7,1", m])))

    def test_missing_or_empty_models_are_rejected(self):
        self.assertTrue(self.mutate(lambda d: d.__setitem__("models", [])))
        self.assertTrue(self.mutate(lambda d: d.pop("models")))

    def test_hs_to_hs_companion_is_rejected(self):
        def fn(d):
            x = ctrl(d, "XH00")
            by = {p["number"]: p for p in x["ports"]}
            by[11]["companion"], by[15]["companion"] = 15, 11
        self.assertTrue(any("other speed" in e for e in self.mutate(fn)))


class VerifyLiveTests(unittest.TestCase):
    def test_wrong_hw_model_fails_verify_live(self):
        data = usbmap.load()
        snap = usbmap.load(usbmap.FIX_IOREG)
        snap["hw_model"] = "iMac20,1"
        self.assertTrue(any("hw.model" in e for e in usbmap.verify_live(data, snap)))

    def test_old_map_fails_exactly_where_the_new_map_differs(self):
        """The recorded live tree is the OLD map: only the chipset controller's companions and
        the cosmetic registry names differ. CPU controllers and every connector already agree."""
        data = usbmap.load()
        snap = usbmap.load(usbmap.FIX_IOREG)
        errs = usbmap.verify_live(data, snap)
        self.assertTrue(errs)
        self.assertTrue(all(e.startswith("XH00") for e in errs), errs)

    def test_a_tree_equal_to_the_map_passes(self):
        data = usbmap.load()
        snap = {"hw_model": data["models"][0], "controllers": []}
        pred = {c["name"]: usbmap.predict_companions(c) for c in data["controllers"]}
        for c in data["controllers"]:
            snap["controllers"].append({
                "name": c["name"], "port-count": c["port_count"],
                "ports": [{"name": p["name"], "number": p["number"], "connector": p["connector"],
                           "protocols": ["3.x"] if p["speed"] == "ss" else ["1.x", "2.0"],
                           "companion": pred[c["name"]].get(p["number"])} for p in c["ports"]]})
        self.assertEqual(usbmap.verify_live(data, snap), [])


class DependencyTests(unittest.TestCase):
    def test_required_libraries_exist_on_this_host(self):
        base = "/System/Library/Extensions/IOUSBHostFamily.kext/Contents/PlugIns/AppleUSBHostMergeProperties.kext/Contents/Info.plist"
        if not os.path.exists(base):
            self.skipTest("not a macOS host")
        info = plistlib.loads(usbmap.read_bytes(base))
        libs = usbmap.info_plist(usbmap.load())["OSBundleLibraries"]
        self.assertEqual(info["CFBundleIdentifier"], usbmap.MERGE_ID)
        self.assertGreaterEqual(tuple(map(int, info["CFBundleVersion"].split("."))),
                                tuple(map(int, libs[usbmap.MERGE_ID].split("."))))
        self.assertLessEqual(tuple(map(int, info["OSBundleCompatibleVersion"].split("."))),
                             tuple(map(int, libs[usbmap.MERGE_ID].split("."))))


class CompanionModelTests(unittest.TestCase):
    """Apple's positional pairing (AppleUSBXHCI::getCompanionPortGated)."""

    def test_cpu_controllers_pair_by_position_without_any_hint(self):
        c = {"port_count": 4, "protocols": [[2, 1, 2], [3, 3, 2]],
             "ports": [{"number": n} for n in (1, 2, 3, 4)]}
        self.assertEqual(usbmap.predict_companions(c), {1: 3, 3: 1, 2: 4, 4: 2})

    def test_chipset_layout_pairs_wrongly_without_a_hint(self):
        """USB3 caps {1},{2-5} ahead of USB2 {6-17}: the old map's live result."""
        c = {"port_count": 17, "protocols": [[3, 1, 1], [3, 2, 4], [2, 6, 12]],
             "ports": [{"number": n} for n in (1, 5, 6, 10, 11, 15, 16, 17)]}
        pred = usbmap.predict_companions(c)
        self.assertEqual(pred[6], 10)
        self.assertEqual(pred[10], 6)
        self.assertEqual(pred[11], 15)
        self.assertNotIn(1, pred)

    def test_index_override_pairs_correctly(self):
        c = {"port_count": 17, "protocols": [[3, 1, 1], [3, 2, 4], [2, 6, 12]],
             "ports": [{"number": 1}, {"number": 5}, {"number": 6, "companion_index": 0},
                       {"number": 10, "companion_index": 4}]}
        pred = usbmap.predict_companions(c)
        self.assertEqual((pred[6], pred[1], pred[10], pred[5]), (1, 6, 5, 10))


class IoregParserTests(unittest.TestCase):
    def test_companion_path_is_resolved_to_a_port_number(self):
        base = "IOService:/AppleACPIPlatformExpert/PCI0@0/AppleACPIPCI/GP17@8,1/IOPP/XHC0@0,3/XHC0@60000000/"
        text = "\n".join([
            "+-o XHC0@60000000  <class AppleUSBXHCIPCI, id 0x1, registered>",
            "  | {",
            '  |   "port-count" = <04000000>',
            "  | }",
            "  +-o HS01@60100000  <class AppleUSB20XHCIPort, id 0x2, registered>",
            "  |   {",
            '  |     "usb-port-number" = <01000000>',
            '  |     "UsbProtocol (2.0)" = Yes',
            '  |     "locationID" = 1611661312',
            '  |     "UsbProtocolCompanion (3.x)" = "%sSS01@60300000"' % base,
            "  |   }",
            "  +-o SS01@60300000  <class AppleUSB30XHCIPort, id 0x3, registered>",
            "  |   {",
            '  |     "usb-port-number" = <03000000>',
            '  |     "UsbProtocol (3.x)" = Yes',
            '  |     "locationID" = 1613758464',
            '  |     "UsbProtocolCompanion (2.0)" = "%sHS01@60100000"' % base,
            "  |   }",
        ])
        c = usbmap_ioreg.parse_ioreg(text)[0]
        self.assertEqual([(p["number"], p["companion"]) for p in c["ports"]], [(1, 3), (3, 1)])

    def test_live_fixture_matches_parser_shape(self):
        snap = usbmap.load(usbmap.FIX_IOREG)
        names = [c["name"] for c in snap["controllers"]]
        self.assertEqual(names, ["XH00", "XHC0", "XHC1", "XHC2"])
        self.assertEqual(sum(len(c["ports"]) for c in snap["controllers"]), 17)

    def test_parser_reads_a_minimal_tree(self):
        text = "\n".join([
            "+-o XH00@01000000  <class AppleUSBXHCIPCI, id 0x1, registered>",
            "  | {",
            '  |   "port-count" = <11000000>',
            "  | }",
            "  +-o SS01@01100000  <class AppleUSB30XHCIPort, id 0x2, registered>",
            "  |   {",
            '  |     "usb-port-number" = <01000000>',
            '  |     "UsbConnector" = 10',
            '  |     "UsbProtocol (3.x)" = Yes',
            '  |     "locationID" = 17825792',
            "  |   }",
        ])
        c = usbmap_ioreg.parse_ioreg(text)[0]
        self.assertEqual(c["port-count"], 17)
        self.assertEqual(c["ports"][0]["number"], 1)
        self.assertEqual(c["ports"][0]["connector"], 10)
        self.assertEqual(c["ports"][0]["protocols"], ["3.x"])


class PrivacyTests(unittest.TestCase):
    def test_no_identity_in_fixtures(self):
        for path in (usbmap.FIX_IOREG, usbmap.FIX_UTB, usbmap.DATA, usbmap.PLIST):
            text = usbmap.read_bytes(path).decode("utf-8", "replace")
            self.assertNotIn("/Users/", text)
            self.assertNotIn("serial", text.lower())


if __name__ == "__main__":
    unittest.main()
