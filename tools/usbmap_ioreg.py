# SPDX-License-Identifier: BSD-3-Clause
"""Read-only snapshot of the xHCI controllers and their ports from `ioreg`.

Output is a small JSON document with facts only: controller name, port-count,
and per port the name, usb-port-number, UsbConnector, protocol flags, locationID
and the companion port's name and number. Device names, serials and paths are
not recorded. Nothing is written to the system.

    python3 -I tools/usbmap_ioreg.py snapshot > snapshot.json
    python3 -I tools/usbmap_ioreg.py parse ioreg-output.txt > snapshot.json
"""
import json
import re
import struct
import subprocess
import sys

NODE = re.compile(r"^((?:[ |]*)\+-o )(\S.*?)@(\w*)\s+<class (\w+)")
PROP = re.compile(r'^[ |]*"([^"]+)" = (.*)$')
DATA = re.compile(r"^<([0-9a-fA-F]*)>$")


def _data_u32(text):
    m = DATA.match(text.strip())
    if not m or len(m.group(1)) != 8:
        return None
    return struct.unpack("<I", bytes.fromhex(m.group(1)))[0]


def _int(text):
    text = text.strip()
    return int(text) if re.fullmatch(r"-?\d+", text) else None


def parse_ioreg(text):
    """Parse `ioreg -rc AppleUSBXHCIPCI -l -w0` output into controller dicts."""
    controllers = []
    ctrl = None
    node = None
    port_depth = 0
    for line in text.splitlines():
        m = NODE.match(line)
        if m:
            name, loc, cls = m.group(2), m.group(3), m.group(4)
            depth = len(m.group(1))
            node = None
            if cls == "AppleUSBXHCIPCI":
                ctrl = {"name": name, "port-count": None, "ports": []}
                controllers.append(ctrl)
                node = ("ctrl", ctrl)
            elif ctrl is not None and cls.endswith("XHCIPort") and "USB" in cls:
                port = {"name": name, "class": cls, "protocols": [], "companions": {}, "devices": []}
                ctrl["ports"].append(port)
                node = ("port", port)
                port_depth = depth
            elif (ctrl is not None and ctrl["ports"] and cls == "IOUSBHostDevice"
                  and depth == port_depth + 2):
                # a device directly on the last port (devices behind a hub are deeper and ignored)
                dev = {}
                ctrl["ports"][-1]["devices"].append(dev)
                node = ("dev", dev)
            continue
        if node is None:
            continue
        p = PROP.match(line)
        if not p:
            continue
        key, val = p.group(1), p.group(2)
        kind, obj = node
        if kind == "ctrl":
            if key == "port-count":
                obj["port-count"] = _data_u32(val)
            continue
        if kind == "dev":
            n = _int(val)
            if key == "idVendor" and n is not None:
                obj["vid"] = "%04x" % n
            elif key == "idProduct" and n is not None:
                obj["pid"] = "%04x" % n
            elif key == "Device Speed" and n is not None:
                obj["speed"] = n
            continue
        if key == "usb-port-number":
            obj["number"] = _data_u32(val)
        elif key == "usb-port-location":
            obj["location"] = _data_u32(val)
        elif key == "UsbConnector":
            obj["connector"] = _int(val)
        elif key == "locationID":
            n = _int(val)
            obj["locationID"] = None if n is None else n & 0xFFFFFFFF
        elif key.startswith("UsbProtocol (") and val.strip() == "Yes":
            obj["protocols"].append(key[len("UsbProtocol ("):-1])
        elif key.startswith("UsbProtocolCompanion ("):
            # value ends in .../<NAME>@<locationID hex>"
            tail = val.strip().strip('"').rsplit("/", 1)[-1]
            obj["companions"][key[len("UsbProtocolCompanion ("):-1]] = tail.split("@")[1]
    for c in controllers:
        # companions are recorded by the target's registry location (hex), which
        # is resolved to its usb-port-number so names do not matter
        by_loc = {}
        for p in c["ports"]:
            if p.get("locationID") is not None:
                by_loc[p["locationID"]] = p.get("number")
        for p in c["ports"]:
            p["protocols"] = sorted(set(p["protocols"]))
            nums = sorted({by_loc.get(int(v, 16) & 0xFFFFFFFF) for v in p["companions"].values()},
                          key=lambda x: (x is None, x))
            p["companion"] = nums[0] if len(nums) == 1 else (nums or None)
            del p["companions"]
        c["ports"].sort(key=lambda p: p.get("number", 0))
    controllers.sort(key=lambda c: c["name"])
    return controllers


def snapshot_live():
    out = subprocess.run(
        ["/usr/sbin/ioreg", "-rc", "AppleUSBXHCIPCI", "-l", "-w0"],
        check=True, capture_output=True, text=True).stdout
    return parse_ioreg(out)


def hw_model():
    return subprocess.run(["/usr/sbin/sysctl", "-n", "hw.model"], check=True, capture_output=True, text=True).stdout.strip()


def main(argv):
    if len(argv) >= 2 and argv[1] == "snapshot":
        data = snapshot_live()
    elif len(argv) == 3 and argv[1] == "parse":
        with open(argv[2]) as f:
            data = parse_ioreg(f.read())
    else:
        sys.stderr.write(__doc__)
        return 2
    doc = {"controllers": data}
    if argv[1] == "snapshot":
        doc["hw_model"] = hw_model()
    json.dump(doc, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
