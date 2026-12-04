# Provenance

Every file derived from third-party code gets one row. Study-only sources (Vermilion, NullMoth, nullarc, GPL amdgpu logic in non-GPL repos) are never copied.

| File | Source repo @ commit | Source path | License | What changed |
|---|---|---|---|---|
| `tests/fixtures/utbmap-live.json` | ownback/Ryzentosh-EFI `EFI/OC/Kexts/UTBMap.kext` (board-config file with a per-file SPDX MIT header, imported from Vermilion per the owner's board-config exception) @ tree of 2026-12-01 | `Contents/Info.plist` | MIT | Facts only: controller name, `port-count`, port number and `UsbConnector` per port. No file content is copied. Used as the baseline the new map is checked against. |
| `src/usb/b650e-i.json` | Same UTBMap facts, then rechecked against the live IORegistry and the firmware ACPI (BIOS 4005) | n/a | n/a (our data) | Port numbers and connector types are board facts. Names, companion hints and roles are ours. USBToolBox's source was not read. |
