# SPDX-License-Identifier: BSD-3-Clause
"""Write or check release/manifest.json for RyzentoshPlatform.kext (deterministic: no timestamps, no host paths).

    python3 -I tools/release.py write     (after tools/build.sh)
    python3 -I tools/release.py check     (CI: the committed manifest equals what the build produces)
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "release", "manifest.json")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def build_manifest():
    with open(os.path.join(ROOT, "src", "usb", "b650e-i.json")) as f:
        data = json.load(f)
    zipf = os.path.join(ROOT, "build", "RyzentoshPlatform.kext.zip")
    plist = os.path.join(ROOT, "build", "RyzentoshPlatform.kext", "Contents", "Info.plist")
    return {
        "component": "RyzentoshPlatform.kext",
        "bundle_id": "org.ryzentosh.platform",
        "version": data["version"],
        "license": "BSD-3-Clause",
        "executable": None,
        "contents": "codeless: USB port map personalities (class AppleUSBHostMergeProperties) for the ASUS ROG STRIX B650E-I, BIOS " + data["bios"],
        "supported_models": data["models"],
        "controllers": [{"name": c["name"], "pci": c["pci"], "ports": len(c["ports"]), "port_count": c["port_count"]} for c in data["controllers"]],
        "target_macos_build": data["macos"],
        "hardware_test": "pending (release candidate)",
        "artifacts": {
            "RyzentoshPlatform.kext.zip": {"sha256": sha(zipf)},
            "RyzentoshPlatform.kext/Contents/Info.plist": {"sha256": sha(plist)},
        },
        "reproducible": "tools/build.sh gives the same zip sha256 on macOS and Linux (CI builds twice)",
        "config_plist_changes": {
            "Kernel -> Add": {
                "remove": ["USBToolBox.kext", "UTBMap.kext"],
                "add": {"BundlePath": "RyzentoshPlatform.kext", "ExecutablePath": "", "PlistPath": "Contents/Info.plist", "Arch": "x86_64",
                        "Enabled": True, "MinKernel": "", "MaxKernel": "", "Comment": "USB port map (Ryzentosh-PLATFORM)"},
                "order": "free: no dependency on any other injected kext",
            },
            "PlatformInfo -> Generic -> SystemProductName": "must equal an entry of supported_models (Apple's matching requires it)",
        },
        "security_changes": "none (no executable; Apple's own merge class applies the data)",
        "known_issues": [
            "the six SS nodes (chipset 1 and 5, XHC0 3 and 4, XHC1 3 and 4) and the HS<->SS pairing were never observed with a USB 3 device (firmware descriptions and ASUS counts agree with the map: docs/LLMs/re/usb-desk-evidence.md)",
            "a SMBIOS model that is not in supported_models makes the personalities not match: the internal USB audio and Bluetooth ports are then lost",
            "never enable together with USBToolBox + UTBMap",
            "sleep/wake is not checked in 0.1: the GPU-neutral setup cannot sleep (firmware framebuffer holds the .Display_boot sleep preventer)",
        ],
    }


def main(argv):
    m = json.dumps(build_manifest(), indent=1, sort_keys=True) + "\n"
    if len(argv) > 1 and argv[1] == "write":
        with open(MANIFEST, "w") as f:
            f.write(m)
        print("wrote", os.path.relpath(MANIFEST, ROOT))
        return 0
    if len(argv) > 1 and argv[1] == "check":
        with open(MANIFEST) as f:
            if f.read() != m:
                print("FAIL release/manifest.json differs from the build; run tools/release.py write")
                return 1
        print("release manifest: ok")
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
