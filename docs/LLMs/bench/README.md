<!-- SPDX-License-Identifier: BSD-3-Clause -->
# PLATFORM bench checks for 0.1.0-alpha

| Candidate step | Check | Where |
|---|---|---|
| E-1: RyzentoshSSE removed | [E1-SSE.md](E1-SSE.md) | `tools/bench/e1-sse.sh` (Mac) |
| USB: RyzentoshPlatform.kext in, USBToolBox + UTBMap out | [USB-PCHECKS.md](USB-PCHECKS.md) (generated) | `tools/usbmap.py verify-live`, `tools/usbmap.py bench` (Mac) |
| NVMe `built-in` | [NVME-BUILTIN.md](NVME-BUILTIN.md) | `diskutil info`, `ioreg` (Mac) |

All of it is read-only on the system. Bench boots are run by the PR thread's staging session under `tools/efi-lock` (see the shared skill's `efi-and-boot.md`).
