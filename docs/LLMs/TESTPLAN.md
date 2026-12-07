# TESTPLAN: Ryzentosh-PLATFORM

| Parity target | Test | Host or device | Status |
|---|---|---|---|
| NVMe power management (Phison E26) | `docs/LLMs/bench/NVME-BUILTIN.md`: after `built-in`: `diskutil info` shows Device Location Internal, `pmset -g` unchanged (hibernatemode 0; the 35 s I/O timeout is from code, not observable); sleep/wake x3 with no timeouts; A/B idle wall power and SSD temperature, NVMeFix on vs `-nvmefoff` (research: `re/RE-nvme-power.md`) | device | research done, EFI test pending |
| USB port map (host) | `tools/ci.sh`: data sanity, plist in sync, equal to the live UTBMap and the live IORegistry (ports, `UsbConnector`, speed), at most 15 ports per controller, Apple's pairing rule predicts the intended companions | host (CI) | done (PR for #8) |
| USB port map (device, 0.1 bench) | `docs/LLMs/bench/USB-PCHECKS.md` (generated per port, run with `usbmap.py verify-live` and `bench`). After the candidate boot: `python3 -I tools/usbmap.py verify-live` prints `ok` (ports, connectors, speeds, HS<->SS companions, registry names). Then: every rear port enumerates at its speed (a USB 3 stick in each USB-A and the USB-C ports, **in particular chipset ports 1 and 5, never tested at USB 3 speed**, a USB 2 device in each USB 2 port), keyboard, mouse, Bluetooth (`0489:e0e2`) and the USB audio device present, USB audio plays; `ioreg` shows no `ACPI removed by USBToolBox`; sleep/wake x3 keeps devices (watch the XHC0 USB-C port: with the firmware ACPI node kept it gains one inert property) | device | not started (candidate in the PR) |
| RestrictEvents' jobs | no wrong "Mac Pro" slot/memory notifications and no Mac Pro memory/PCI views; CPU name per the owner's J3 choice; no process or page patches left. Research done: `re/RE-restrictevents-jobs.md`; waits for the SMBIOS model decision (RB-0003c) | device | research done, decision pending |
| Non-CPU sensors | each published SMC key reads from real hardware; absent keys are absent | device | not started |
| Sleep/wake | sleep and wake from keyboard/mouse; no lost devices | device | not started |
| USB audio (no kext) | the USB audio device appears and plays through AppleUSBAudio | device | parity row only |
| Intel I225-V Ethernet (no kext) | link at 2.5 Gb, AppleEthernetE1000 attached | device | parity row only |
| SSE removal (#4) | E-1 plan in ownback/Ryzentosh-PLATFORM#4; scripted verdict `tools/bench/e1-sse.sh` + `docs/LLMs/bench/E1-SSE.md` (Safari/passd, nfcd, seserviced; log queries; abort criteria) | device | planned (Orchestrator schedules) |
