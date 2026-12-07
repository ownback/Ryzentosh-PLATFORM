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


def passing_snapshot(data, devices):
    """A snapshot equal to the map, with `devices` = {(controller, port): (vid, pid)} attached."""
    snap = {"hw_model": data["models"][0], "controllers": []}
    for c in data["controllers"]:
        pred = usbmap.predict_companions(c)
        ports = []
        for p in c["ports"]:
            devs = []
            if (c["name"], p["number"]) in devices:
                vid, pid = devices[(c["name"], p["number"])]
                devs.append({"vid": vid, "pid": pid, "speed": 3 if p["speed"] == "ss" else 2})
            ports.append({"name": p["name"], "number": p["number"], "connector": p["connector"],
                          "protocols": ["3.x"] if p["speed"] == "ss" else ["1.x", "2.0"],
                          "companion": pred.get(p["number"]), "devices": devs})
        snap["controllers"].append({"name": c["name"], "port-count": c["port_count"], "ports": ports})
    return snap


class BenchTests(unittest.TestCase):
    INTERNAL = {("XH00", 11): ("0b05", "1a5c"), ("XH00", 16): ("0489", "e0e2")}

    def setUp(self):
        self.data = usbmap.load()

    def test_a_correct_system_passes(self):
        devs = dict(self.INTERNAL)
        devs[("XH00", 5)] = ("0781", "5572")      # USB 3 stick on the USB-A SS node
        devs[("XHC0", 2)] = ("1c4f", "0151")      # USB 2 keyboard on an HS node
        lines, errs = usbmap.bench(self.data, passing_snapshot(self.data, devs), usb3=["0781:5572"], usb2=["1c4f:0151"])
        self.assertEqual(errs, [])
        self.assertEqual(sum(l.startswith("PASS") for l in lines), 4)

    def test_usb3_stick_on_a_usb2_node_fails(self):
        devs = dict(self.INTERNAL)
        devs[("XH00", 10)] = ("0781", "5572")     # HS node of the same connector: pairing broken
        _, errs = usbmap.bench(self.data, passing_snapshot(self.data, devs), usb3=["0781:5572"])
        self.assertTrue(any("landed on XH00 port 10 (hs)" in e for e in errs))

    def test_expected_port_is_enforced(self):
        devs = dict(self.INTERNAL)
        devs[("XH00", 5)] = ("0781", "5572")
        snap = passing_snapshot(self.data, devs)
        self.assertEqual(usbmap.bench(self.data, snap, usb3=["0781:5572@XH00:5"])[1], [])
        _, errs = usbmap.bench(self.data, snap, usb3=["0781:5572@XH00:1"])   # other USB 3 port: wrong row
        self.assertTrue(any("expected a ss port at XH00 port 1" in e for e in errs))

    def test_bad_arguments_are_failures_not_tracebacks(self):
        snap = passing_snapshot(self.data, dict(self.INTERNAL))
        for bad in ("zz", "0781:55", "0781:5572@XH00", "0781:5572@XH00:x"):
            _, errs = usbmap.bench(self.data, snap, usb3=[bad])
            self.assertTrue(any("expected" in e for e in errs), bad)

    def test_bench_flag_without_a_value_is_a_usage_error(self):
        import subprocess
        r = subprocess.run([sys.executable, "-I", "-B", os.path.join(ROOT, "tools", "usbmap.py"), "bench", "--usb3"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("needs VID:PID", r.stderr)

    def test_missing_internal_device_and_missing_stick_fail(self):
        devs = {("XH00", 11): ("0b05", "1a5c")}   # Bluetooth missing
        _, errs = usbmap.bench(self.data, passing_snapshot(self.data, devs), usb3=["0781:5572"])
        self.assertTrue(any("0489:e0e2" in e for e in errs))
        self.assertTrue(any("not attached" in e for e in errs))

    def test_wrong_model_fails_the_bench(self):
        snap = passing_snapshot(self.data, dict(self.INTERNAL))
        snap["hw_model"] = "iMac20,1"
        _, errs = usbmap.bench(self.data, snap)
        self.assertTrue(any("hw.model" in e for e in errs))

    def test_pcheck_table_has_one_row_per_port_and_is_in_sync(self):
        md = usbmap.pchecks_markdown(self.data)
        self.assertEqual(md.count("| P-"), sum(len(c["ports"]) for c in self.data["controllers"]))
        self.assertEqual(usbmap.read_bytes(usbmap.PCHECKS).decode(), md)

    def test_internal_device_field_only_on_internal_ports(self):
        d = copy.deepcopy(self.data)
        ctrl(d, "XHC0")["ports"][0]["device"] = "dead:beef"
        self.assertTrue(usbmap.check_data(d))
        d = copy.deepcopy(self.data)
        ctrl(d, "XH00")["ports"][4]["device"] = "zzzz:1234"          # internal port, but not hex
        self.assertTrue(usbmap.check_data(d))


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

    def test_devices_directly_on_a_port_are_recorded_and_hub_children_are_not(self):
        text = "\n".join([
            "+-o XH00@01000000  <class AppleUSBXHCIPCI, id 0x1, registered>",
            "  | {", '  |   "port-count" = <11000000>', "  | }",
            "  +-o HS04@01500000  <class AppleUSB20XHCIPort, id 0x2, registered>",
            "  | | {", '  | |   "usb-port-number" = <0b000000>', "  | | }",
            "  | +-o USB Audio@01500000  <class IOUSBHostDevice, id 0x3, registered>",
            "  | | | {", '  | | |   "idVendor" = 2821', '  | | |   "idProduct" = 6748', '  | | |   "Device Speed" = 2', "  | | | }",
            "  | | +-o child@01510000  <class IOUSBHostDevice, id 0x4, registered>",
            "  | | | | {", '  | | | |   "idVendor" = 1', "  | | | | }",
        ])
        c = usbmap_ioreg.parse_ioreg(text)[0]
        self.assertEqual(c["ports"][0]["devices"], [{"vid": "0b05", "pid": "1a5c", "speed": 2}])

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
