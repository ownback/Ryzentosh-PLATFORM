# SPDX-License-Identifier: BSD-3-Clause
"""USB port map for RyzentoshPlatform.kext: generate personalities and check them.

The map is data (src/usb/b650e-i.json). It becomes IOKit personalities of class
AppleUSBHostMergeProperties, the same mechanism Apple's own AppleUSBHostPlatformProperties
uses for the iMac20,1 / iMacPro1,1 xHCI controllers. There is no code in the kext for it.

    usbmap.py generate [--out PATH]     write Info.plist (default src/RyzentoshPlatform/Info.plist)
    usbmap.py check                     the generated plist is in sync, the data is sane, and the
                                        map agrees with the recorded live UTBMap and live IORegistry
    usbmap.py report                    print the map as a table
    usbmap.py verify-live [SNAP.json]   device test: compare the map with the running system
                                        (a snapshot from usbmap_ioreg.py, or ioreg itself when omitted):
                                        ports, UsbConnector, speed and companion pairing

Run with `python3 -I` so nothing is imported from the working directory.
"""
import json
import os
import plistlib
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "src", "usb", "b650e-i.json")
PLIST = os.path.join(ROOT, "src", "RyzentoshPlatform", "Info.plist")
FIX_UTB = os.path.join(ROOT, "tests", "fixtures", "utbmap-live.json")
FIX_IOREG = os.path.join(ROOT, "tests", "fixtures", "ioreg-usb-live.json")

# Apple's per-controller ceiling on created ports in 25G241 (AppleUSBXHCI::createPorts).
PORT_LIMIT = 15
# UsbConnector values (ACPI _UPC types) that the stack accepts and the map uses.
CONNECTORS = {0: "Type A (USB 2)", 3: "Type A (USB 3)", 8: "Type C (USB 2 only)",
              9: "Type C with switch", 10: "Type C without switch", 255: "internal"}

BUNDLE_ID = "org.ryzentosh.platform"
MERGE_ID = "com.apple.driver.AppleUSBHostMergeProperties"


def load(path=DATA):
    with open(path) as f:
        return json.load(f)


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def u32(n):
    return struct.pack("<I", n)


def personalities(data):
    """IOKitPersonalities dict: one per (model, controller).

    Apple's AppleUSBHostController::matchPropertyTable (25G241 @0x108ac) refuses a merge personality
    unless it carries `model` equal to the platform model name (or a matching `board-id`)."""
    out = {}
    for model in data["models"]:
        for c in data["controllers"]:
            ports = {}
            for p in c["ports"]:
                entry = {"usb-port-number": u32(p["number"]), "UsbConnector": p["connector"]}
                if "companion_index" in p:
                    entry["kUSBCompanionIndex"] = p["companion_index"]
                ports[p["name"]] = entry
            out["%s-%s" % (model, c["name"])] = {
                "CFBundleIdentifier": MERGE_ID,
                "IOClass": "AppleUSBHostMergeProperties",
                "IONameMatch": c["name"],
                "IOProviderClass": "AppleUSBXHCIPCI",
                "IOProviderMergeProperties": {"port-count": u32(c["port_count"]), "ports": ports},
                "model": model,
            }
    return out


def info_plist(data):
    return {
        "CFBundleDevelopmentRegion": "English",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "RyzentoshPlatform",
        "CFBundlePackageType": "KEXT",
        "CFBundleShortVersionString": data["version"],
        "CFBundleSignature": "????",
        "CFBundleVersion": data["version"],
        "IOKitPersonalities": personalities(data),
        "OSBundleLibraries": {MERGE_ID: "1.2", "com.apple.kpi.iokit": "23.0.0"},
        "OSBundleRequired": "Root",
    }


def render(data):
    return plistlib.dumps(info_plist(data), fmt=plistlib.FMT_XML, sort_keys=True)


# ---- Apple's companion rule (AppleUSBXHCI::getCompanionPortGated, 25G241 @0x888c) ----

def predict_companions(ctrl):
    """Companion port number (or None) for every port, as Apple's stack derives it.

    ctrl["protocols"] lists the xHCI Supported Protocol capabilities in order as
    [major, first_port, count]. The scan stops once it has seen a USB 2 and a USB 3
    capability, so with several USB 3 capabilities ahead of the USB 2 one the last
    USB 3 capability is the one used. A kUSBCompanionIndex on a USB 2 port (0-based port index)
    replaces the positional result; an index at or beyond port-count finds no port.
    Back-links from registerCompanionPort are added the way Apple's code adds them.
    """
    o2 = c2 = o3 = c3 = 0
    for major, first, count in ctrl["protocols"]:
        if major == 3:
            o3, c3 = first, count
        elif major == 2:
            o2, c2 = first, count
        if c2 and c3:
            break
    created = {p["number"]: p for p in ctrl["ports"]}
    max_ports = ctrl["port_count"]
    result = {}

    def link(port, idx):
        n = idx + 1
        if idx < max_ports and n in created:
            result.setdefault(port, set()).add(n)
            # a USB 2 target links back to the asker, and so does a USB 3 -> USB 2 pairing
            result.setdefault(n, set()).add(port)

    for p in ctrl["ports"]:
        # only USB 2 ports ask (AppleUSBHostPort::setPowerStateGated, AppleUSB20XHCIPort::portsCreatedMessage);
        # USB 3 ports are linked by registerCompanionPort's back-link
        n = p["number"]
        if o2 <= n < o2 + c2:
            override = p.get("companion_index")
            link(n, override if override is not None else (o3 - 1) + (n - o2))
    return {n: (sorted(v)[0] if len(v) == 1 else (sorted(v) or None)) for n, v in result.items()}


# ---- checks ----

def check_data(data):
    errs = []
    seen_names = set()
    for c in data["controllers"]:
        nums = [p["number"] for p in c["ports"]]
        if len(set(nums)) != len(nums):
            errs.append("%s: duplicate usb-port-number" % c["name"])
        if len(c["ports"]) > PORT_LIMIT:
            errs.append("%s: %d ports exceed Apple's limit of %d" % (c["name"], len(c["ports"]), PORT_LIMIT))
        if nums and c["port_count"] < max(nums):
            errs.append("%s: port_count %d is below the highest port %d" % (c["name"], c["port_count"], max(nums)))
        if any(n < 1 for n in nums):
            errs.append("%s: port numbers start at 1" % c["name"])
        for p in c["ports"]:
            if p["connector"] not in CONNECTORS:
                errs.append("%s %s: unknown UsbConnector %r" % (c["name"], p["name"], p["connector"]))
            key = (c["name"], p["name"])
            if key in seen_names:
                errs.append("%s: duplicate entry name %s" % key)
            seen_names.add(key)
            if "companion_index" in p and p["companion_index"] < 0:
                errs.append("%s %s: companion_index must be >= 0" % (c["name"], p["name"]))
            if "companion_index" in p and p["speed"] != "hs":
                errs.append("%s %s: only USB 2 ports ask for a companion; companion_index is unused on a USB 3 port"
                            % (c["name"], p["name"]))
    if not data.get("models"):
        errs.append("data: no models (Apple's matching needs a model filter)")
    return errs


def check_companions(data):
    """The intended pairing in the data file equals what Apple's rule derives from it."""
    errs = []
    for c in data["controllers"]:
        pred = predict_companions(c)
        for p in c["ports"]:
            want = p.get("companion")
            got = pred.get(p["number"])
            if want != got:
                errs.append("%s %s (port %d): companion wanted %r, Apple's rule gives %r"
                            % (c["name"], p["name"], p["number"], want, got))
    return errs


def utb_facts(plist):
    """Controller -> {port-count, ports: {number: connector}} from a UTBMap Info.plist dict."""
    out = {}
    for pers in plist["IOKitPersonalities"].values():
        merge = pers["IOProviderMergeProperties"]
        ports = {}
        for e in merge["ports"].values():
            ports[struct.unpack("<I", bytes(e["port"]))[0]] = e["UsbConnector"]
        out[pers["IONameMatch"]] = {"port-count": struct.unpack("<I", bytes(merge["port-count"]))[0],
                                    "ports": ports}
    return out


def map_facts(data):
    return {c["name"]: {"port-count": c["port_count"],
                        "ports": {p["number"]: p["connector"] for p in c["ports"]}}
            for c in data["controllers"]}


def compare_utbmap(data, utb):
    """Differences between the generated map and the live UTBMap (should be none)."""
    errs = []
    mine = map_facts(data)
    for name in sorted(set(mine) | set(utb)):
        a, b = mine.get(name), utb.get(name)
        if a is None or b is None:
            errs.append("controller %s only in %s" % (name, "UTBMap" if a is None else "the new map"))
            continue
        if a["port-count"] != b["port-count"]:
            errs.append("%s: port-count %d (new) vs %d (UTBMap)" % (name, a["port-count"], b["port-count"]))
        for n in sorted(set(a["ports"]) | set(b["ports"])):
            if a["ports"].get(n) != b["ports"].get(n):
                errs.append("%s port %d: UsbConnector %r (new) vs %r (UTBMap)"
                            % (name, n, a["ports"].get(n), b["ports"].get(n)))
    return errs


def compare_ioreg(data, snap, protocols=True):
    """Differences between the generated map and the live IORegistry port tree.

    Ports and UsbConnector must agree exactly. The live companion links are those of the
    old map's controller defaults; they are compared separately by the report."""
    errs = []
    live = {c["name"]: c for c in snap["controllers"]}
    mine = {c["name"]: c for c in data["controllers"]}
    for name in sorted(set(live) | set(mine)):
        if name not in live or name not in mine:
            errs.append("controller %s only in %s" % (name, "IORegistry" if name not in mine else "the map"))
            continue
        lc, mc = live[name], mine[name]
        if lc["port-count"] != mc["port_count"]:
            errs.append("%s: port-count %r live vs %r map" % (name, lc["port-count"], mc["port_count"]))
        lp = {p["number"]: p for p in lc["ports"]}
        mp = {p["number"]: p for p in mc["ports"]}
        for n in sorted(set(lp) | set(mp)):
            if n not in lp or n not in mp:
                errs.append("%s port %d only in %s" % (name, n, "IORegistry" if n not in mp else "the map"))
                continue
            if lp[n]["connector"] != mp[n]["connector"]:
                errs.append("%s port %d: UsbConnector %r live vs %r map" % (name, n, lp[n]["connector"], mp[n]["connector"]))
            if protocols:
                live_usb3 = "3.x" in lp[n]["protocols"]
                if live_usb3 != (mp[n]["speed"] == "ss"):
                    errs.append("%s port %d: speed %s live vs %s map" % (name, n, "ss" if live_usb3 else "hs", mp[n]["speed"]))
    return errs


def check_model_against_live(data, snap):
    """The inferred protocol layout reproduces the live (old-map) companion links when the
    port entries carry no kUSBCompanionIndex. This validates our reading of Apple's rule."""
    errs = []
    live = {c["name"]: c for c in snap["controllers"]}
    for c in data["controllers"]:
        bare = json.loads(json.dumps(c))
        for p in bare["ports"]:
            p.pop("companion_index", None)
        pred = predict_companions(bare)
        for lp in live[c["name"]]["ports"]:
            got = pred.get(lp["number"])
            if got != lp["companion"]:
                errs.append("%s port %d: model predicts companion %r, live shows %r"
                            % (c["name"], lp["number"], got, lp["companion"]))
    return errs


def verify_live(data, snap):
    """Device test. The running IORegistry must show exactly the map: same ports, UsbConnector,
    speed, and the intended companion for every port."""
    errs = compare_ioreg(data, snap)
    live = {c["name"]: {p["number"]: p for p in c["ports"]} for c in snap["controllers"]}
    for c in data["controllers"]:
        for p in c["ports"]:
            lp = live.get(c["name"], {}).get(p["number"])
            if lp is None:
                continue
            if lp["companion"] != p["companion"]:
                errs.append("%s port %d (%s): companion %r live vs %r intended"
                            % (c["name"], p["number"], p["name"], lp["companion"], p["companion"]))
            if lp["name"] != p["name"]:
                errs.append("%s port %d: registry name %s live vs %s in the map (cosmetic)"
                            % (c["name"], p["number"], lp["name"], p["name"]))
    return errs


def run_check():
    data = load()
    errs = []
    errs += ["data: " + e for e in check_data(data)]
    errs += ["companions: " + e for e in check_companions(data)]
    try:
        if read_bytes(PLIST) != render(data):
            errs.append("plist: %s is not what `usbmap.py generate` produces" % os.path.relpath(PLIST, ROOT))
    except OSError as e:
        errs.append("plist: %s" % e)
    utb = load(FIX_UTB)
    utb_map = {k: {"port-count": v["port-count"], "ports": {int(n): c for n, c in v["ports"].items()}}
               for k, v in utb["controllers"].items()}
    errs += ["utbmap: " + e for e in compare_utbmap(data, utb_map)]
    snap = load(FIX_IOREG)
    errs += ["ioreg: " + e for e in compare_ioreg(data, snap)]
    errs += ["model: " + e for e in check_model_against_live(data, snap)]
    return errs


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "generate":
        out = PLIST
        if "--out" in argv:
            out = argv[argv.index("--out") + 1]
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(render(load()))
        print("wrote", out)
        return 0
    if cmd == "check":
        errs = run_check()
        for e in errs:
            print("FAIL", e)
        print("usbmap check:", "FAILED (%d)" % len(errs) if errs else "ok")
        return 1 if errs else 0
    if cmd == "verify-live":
        if len(argv) > 2:
            snap = load(argv[2])
        else:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import usbmap_ioreg
            snap = {"controllers": usbmap_ioreg.snapshot_live()}
        errs = verify_live(load(), snap)
        for e in errs:
            print("FAIL", e)
        print("usbmap verify-live:", "FAILED (%d)" % len(errs) if errs else "ok")
        return 1 if errs else 0
    if cmd == "report":
        data = load()
        for c in data["controllers"]:
            print("%s  port-count %d  (%s)" % (c["name"], c["port_count"], c["pci"]))
            pred = predict_companions(c)
            for p in c["ports"]:
                print("   %-5s #%-2d %-3d %-22s %-3s companion %-5s index %s  %s" % (
                    p["name"], p["number"], p["connector"], CONNECTORS[p["connector"]], p["speed"],
                    p.get("companion"), p.get("companion_index", "-"), p["role"]))
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
