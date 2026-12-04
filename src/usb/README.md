# USB port map (data)

`b650e-i.json` is the single source of truth for RyzentoshPlatform.kext's USB personalities. Do not edit
`src/RyzentoshPlatform/Info.plist` by hand: run `python3 -I tools/usbmap.py generate` and commit both.

Per controller: `name` (the ACPI name of the xHCI node, which is what `IONameMatch` compares), `pci`, `port_count`
(highest root-hub port number the controller may use; Apple replaces the hardware value with it), `protocols`
(the xHCI Supported Protocol capabilities as `[major, first port, count]`, in capability order; used only by the
checker's model of Apple's pairing rule), and `ports`.

Per port: `number` (xHCI root-hub port number, 1-based, counted across USB 2 and USB 3 ports), `name` (registry node
name; Apple's convention `HSnn`/`SSnn` by position inside the protocol's port range; cosmetic), `connector`
(`UsbConnector`, the ACPI `_UPC` type: 0 Type A, 3 USB 3 Type A, 8/9/10 Type C, 255 internal), `speed` (`hs`/`ss`),
`role`, `companion` (the port number it must pair with, or null), and `companion_index` (only when Apple's
positional pairing would be wrong: the 0-based port index written as `kUSBCompanionIndex`).

Apple creates at most 15 ports per controller (`AppleUSBXHCI::createPorts`, 25G241); `usbmap.py check` fails above that.
Ports without an entry are not created and are powered off, so list every port that has, or may later have, a device.

Checks: `python3 -I tools/usbmap.py check` (CI), device test: `python3 -I tools/usbmap.py verify-live`.
