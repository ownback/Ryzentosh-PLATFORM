# SPDX-License-Identifier: BSD-3-Clause
"""Evaluate the ASUS ROG STRIX B650E-I firmware's own USB port descriptions (BIOS 4005 DSDT) without ACPI hardware.

The DSDT's per-controller RHUB has port devices (_ADR = xHCI root-hub port number) whose _UPC and _PLD call small methods
(GUPC, GPLD). This module is a hand transcription of those methods for the chipset xHCI (XH00) and the three CPU xHCIs,
so the firmware's connector type, connectable flag and physical group (which USB 2 and USB 3 port share a connector) can be
tabulated per port. The source DSDT is a private dump and is not in this repo; the transcription is checked by tests
(tests/test_fw_usb_decode.py) against values read from the disassembly.

    python3 -I tools/research/fw_usb_decode.py          # print the tables
"""
import sys

# --- chipset xHCI (XH00): \\_SB.PCI0.GPP7.UP00.DP60.XH00.RHUB ---
XH00_PTGN = [0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A]
# port device _ADR (root-hub port number) -> argument the device passes to GUPC/GPLD (read from POT1..POTI)
XH00_ARG = {1: 1, 2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 7: 9, 8: 10, 9: 11, 10: 12, 11: 13, 12: 14, 13: 15, 14: 16, 15: 17, 16: 8, 17: 18}
MASK = 0x00072C2C


def _popcount(x):
    return bin(x).count("1")


def xh00_gupc(a):
    """(connectable, connector type) as XH00.RHUB.GUPC(a) returns them (PCKG[0], PCKG[1])."""
    p0, p1 = 0, 0xFF
    l0 = (a - 6) + 7 if a > 6 else a - 1
    if MASK & (1 << l0):
        if a <= 6:
            p0, p1 = 0xFF, 3
        else:
            l1 = a - 7
            p0, p1 = 0xFF, (3 if MASK & (1 << l1) else 0)
    for sel in (0x03, 0x10):                      # the two "Type C" selector words
        if a > 6:
            l2 = a - 7
            hit = (1 if sel == 0x03 else 0x10) & (1 << l2)
        else:
            l2 = a - 1
            hit = sel & (1 << l2)
        if hit:
            p0, p1 = 0xFF, (0x0A if _popcount(sel) > 1 else 0x09)
    return p0, p1


def xh00_gpld(a, arg1=1):
    """(visible, group token) as GPLD(a, arg1) returns them (VISI, GPOS)."""
    l0 = (a - 6) + 7 if a > 6 else a - 1
    visible = bool((MASK | 0x1113) & (1 << l0))
    l3 = 0
    if 0x1113 & (1 << l0):
        l2 = 0x03
        if arg1 == 1:
            l2 &= ~2
        low = lambda v: (v & -v).bit_length() - 1
        if l2 & (1 << l0) or 0x0100 & (1 << l0):
            l3 = low(l2)
        l2 = 0x10
        if arg1 == 1:
            l2 &= ~2
        if l2 & (1 << l0) or 0x1000 & (1 << l0):
            l3 = low(l2)
    else:
        l3 = a - 1
    return visible, XH00_PTGN[l3]


# --- CPU xHCIs: the methods are tiny, so the values are read off the disassembly and kept as constants, not transcribed code;
# connectable is always yes and visible always true for the existing ports. Ports 1-2 are USB 2, 3-4 are USB 3. ---
def cpu_type(ctrl, port):
    """Connector type for XHC0/XHC1/XHC2 ports (GUPC of each RHUB)."""
    if ctrl == "XHC0":
        t = 0 if port <= 2 else 3                 # Local1 = Local2 = 3 (both lanes of both USB 2 ports/USB 3 ports present)
        if port in (1, 3):
            t = 9                                 # Local3 = Local4 = 1: bit 0 is the Type-C-with-DP connector
        return t
    if ctrl == "XHC1":
        return 0 if port <= 2 else 3
    if ctrl == "XHC2":
        return 0
    raise ValueError(ctrl)


CPU_PTGN = {"XHC0": [1, 2, 1, 2, 3, 4], "XHC1": [5, 6, 5, 6, 7, 8], "XHC2": [9, 0xA, 0xB, 0xC]}


def table():
    rows = []
    for adr in sorted(XH00_ARG):
        con, typ = xh00_gupc(XH00_ARG[adr])
        vis, grp = xh00_gpld(XH00_ARG[adr])
        rows.append(("XH00", adr, con, typ, vis, grp))
    for ctrl, n in (("XHC0", 4), ("XHC1", 4), ("XHC2", 1)):
        for p in range(1, n + 1):
            rows.append((ctrl, p, 0xFF, cpu_type(ctrl, p), True, CPU_PTGN[ctrl][p - 1]))
    return rows


def main():
    print("ctrl  port  connectable  type  visible  group")
    for c, p, con, typ, vis, grp in table():
        print("%-5s %4d  %-11s  %4s  %-7s  0x%02X" % (c, p, "yes" if con == 0xFF else "NO (0)", typ if con == 0xFF else "-", vis, grp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
