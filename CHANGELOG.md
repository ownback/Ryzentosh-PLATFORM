# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/). Release stages: research → alpha → beta → stable.

## [Unreleased]
- USB desk evidence (`re/usb-desk-evidence.md`, `tools/research/fw_usb_decode.py`): the firmware's own port descriptions, ASUS connector counts and a sibling board's public map agree with every mapped row; the six SS nodes (existence, USB 3 speed, pairing) remain physically untested (broader than the rc1 note). USB-PCHECKS gained "Desk evidence" and "USB 3 speed" columns.
- USB P-checks and TESTPLAN: sleep/wake is out of the 0.1 checks (GPU-neutral setup cannot sleep). E-1 result posted in #4 (kept; first observation of the 30 s wait).
- 0.1.0-alpha prep: bench tooling (`usbmap.py bench`/`pchecks`, `tools/bench/e1-sse.sh` + verdict logic, NVMe `built-in` hand-off), `release/manifest.json` + rc1 notes, cross-host reproducible `tools/build.sh` (same zip hash on macOS and Linux).
- Research: NVMe power (`docs/LLMs/re/RE-nvme-power.md` + findings, #13): Apple's driver never sets APST on x86_64; config-only parity is `built-in` on the SSD; APST is the one NVMeFix feature with no Mac equivalent (decision by A/B measurement); ASPM is closed by the root port.
- Research: what RestrictEvents does on this machine and what replaces it (`docs/LLMs/re/RE-restrictevents-jobs.md` + RE findings, #11): its three active jobs all depend on the MacPro7,1 SMBIOS model (J1/J2) or on fixed Intel name tables (J3); no OpenCore memory/PCI data replaces them honestly.
- Build: `tools/build.sh` is reproducible (normalised modes and mtimes, sorted file list, `zip -X`); CI builds twice and compares. Writes zip and Info.plist sha256s to `build/RyzentoshPlatform.kext.sha256`.
- USB port map as `AppleUSBHostMergeProperties` personalities in `RyzentoshPlatform.kext` (replaces USBToolBox + UTBMap): data file, generator, checker against the live UTBMap and IORegistry, host tests, RE of Apple's xHCI port-description path in 25G241 (#8).
- Research: RB-0003e (T2/SEP presence signals, consumers, the libAppleSSE wait) and RB-0003f (Secure Enclave features) in `docs/LLMs/re/` (PR #5).
- Docs: scope realigned to the owner's layout decisions of 2026-11-27: this repo ships `RyzentoshPlatform.kext` (NVMe power, USB map, RestrictEvents' jobs, non-CPU sensors, sleep/wake); ACPI moved to Ryzentosh-ACPI; audio and Ethernet are parity rows without kext work; no SSE code.
- Repository created from the Ryzentosh skeleton (2026-11-27).
