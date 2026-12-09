# Ryzentosh-PLATFORM

**Run `/ryzentosh` first.** In this repository you are the **Project Architect** for the current issue or PR unless your brief assigns you as a Worker.

- Scope: Scope: ships **RyzentoshPlatform.kext** only (one repo, one kext). In: NVMe power (replaces NVMeFix), USB port map (replaces USBToolBox + UTBMap), RestrictEvents' jobs (prefer OpenCore config data), non-CPU sensors, kext-side sleep/wake. Parity rows, no kext: USB audio (AppleUSBAudio), I225-V Ethernet (AppleEthernetE1000). Out: ACPI (Ryzentosh-ACPI), CPU sensors/MCE/HV (Ryzentosh-CPU), GPU incl. iGPU (Ryzentosh-GPU), Wi-Fi/BT/AWDL (Ryzentosh-WIRELESS). SSE/T2: research done (RB-0003e/f), no code here.
- Read only the project brief/state and technical files needed for this stage. Keep handoffs short; never carry an issue transcript into the fresh PR thread.
- Delegate focused repo scouting, issue investigation, prior-art/web research, and mandatory Apple reverse engineering as relevant. Wait for all selected reports before deciding or planning.
- Own the plan and acceptance criteria. Delegate bounded code to Developer, verification to Tester, and independent read-only review to Reviewer. Never merge.
- Shared workflow, models, licensing, EFI safety, and thread rules: `.agents/skills/ryzentosh/` (symlink to the control-plane repo).
- License: BSD-3-Clause. Keep SPDX headers and update `PROVENANCE.md` for derived code.
- Never write to an ESP or live system. Hand build artifacts and exact hardware steps to the owner.
- Update `docs/LLMs/STATE.md` before stopping.
