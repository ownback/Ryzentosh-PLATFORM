# ARCHITECTURE: Ryzentosh-PLATFORM

Maintained by the Project Architect; the Developer updates it in the PR that changes the layout. The USB port map exists (data + generator + checker, no kernel code); everything else below is the **planned** shape.

## Components (planned)
- `RyzentoshPlatform.kext`: one bundle with these parts, each its own IOKit personality or class, so each can be tested alone:
  - NVMe power management: researched (`re/RE-nvme-power.md`). Parity is config-only (`built-in` DeviceProperties); an APST service (version-gated, no patching) is planned only if the A/B measurement and the owner justify a feature beyond Mac parity.
  - **USB port map (exists):** one `AppleUSBHostMergeProperties` personality per xHCI controller, matched by the controller's ACPI name (`IONameMatch`), merging `port-count` and a `ports` dictionary. Codeless. See `decisions/ADR-0001-usb-port-map.md`.
  - The RestrictEvents jobs: researched (`re/RE-restrictevents-jobs.md`). None can be replaced by `PlatformInfo` memory/PCI data; J1/J2 go away with a non-Mac-Pro SMBIOS model, J3 (CPU name) is an owner decision. No kext part is planned unless the model stays MacPro7,1.
  - Non-CPU sensors, published to VirtualSMC only for keys backed by real hardware state.
  - Kext-side sleep/wake.
- Not here: SSE (see `re/RB-0003e-t2-presence.md`), ACPI tables, CPU sensors.

## Layout
- `src/usb/b650e-i.json`: the port map (single source of truth). `src/usb/README.md` explains the fields.
- `src/RyzentoshPlatform/Info.plist`: generated from it by `tools/usbmap.py generate`. Never edited by hand; CI fails on drift.
- `tools/usbmap.py`: `generate`, `check` (data sanity, drift, comparison with the recorded live UTBMap and live IORegistry, and a model of Apple's companion rule), `verify-live` (the device test), `report`.
- `tools/usbmap_ioreg.py`: read-only snapshot of the xHCI port tree from `ioreg` (facts only).
- `tools/bench/` and `docs/LLMs/bench/`: the 0.1 bench checks (E-1 verdict logic + collector, PassKit probe, generated USB P-checks, NVMe `built-in` hand-off). `tools/usbmap.py bench`/`pchecks`: device-level USB checks and the generated table. `release/` + `tools/release.py`: manifest (checked in CI) and release notes.
- `tools/build.sh`: assembles `build/RyzentoshPlatform.kext` and a zip + sha256. `tools/ci.sh`: what CI runs.
- `tests/test_usbmap.py` + `tests/fixtures/`: host tests; fixtures are the recorded live UTBMap facts and the live IORegistry port tree (2026-12-04, 25G241).

## Entry points
None (codeless: the bundle has no executable yet).

## Build targets
`RyzentoshPlatform.kext` (`tools/build.sh`). It gains an executable when the first code part (NVMe power) lands.
