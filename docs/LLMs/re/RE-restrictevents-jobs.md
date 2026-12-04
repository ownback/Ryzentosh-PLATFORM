<!-- SPDX-License-Identifier: BSD-3-Clause -->
# RestrictEvents: what it does on this machine, and what replaces it

Date: 2026-12-04. Build: macOS 26.7.1 **25G241**. Author: PLATFORM Project Lead (claude-sonnet-5-5/high) with the reverse-engineer worker.
Method: read-only. Live state from `kmutil showloaded`, `nvram -p`, `sysctl`, the unified log and `system_profiler`; behaviour from the upstream source at tag 1.1.6
(read to understand, nothing copied) and from the 25G241 binaries. Labels: **[V]** verified live or in a binary at the given place; **[I]** inferred.

Licence: `acidanthera/RestrictEvents` is BSD-3-Clause (GitHub licence field and `LICENSE.txt` at tag 1.1.6; it is not yet listed in the control plane's `upstreams.yaml`/`PROJECT_RESEARCH.md`: the Orchestrator is asked to record it). Our repo is BSD-3-Clause too, but the rule here is "understand, then reimplement": no code is taken.

## 1. What is loaded and how it is configured [V]

- `as.vit9696.RestrictEvents` **1.1.6**, loaded after Lilu 1.7.2 (`kmutil showloaded`). Injected by OpenCore (`Kernel -> Add`, comment "MacPro7,1 memory and PCI warnings off").
- No `-revoff`, `-revbeta`, `revpatch`, `revblock`, `revcpu`, `revcpuname` in `boot-args` (`kern.bootargs`) and none of the `4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102:rev*` NVRAM variables exists
  (queried by name: `nvram 4D1FDA02-...:revpatch` etc. each report no such variable; `nvram -p` lists only the default namespace; the staged `config.plist` `NVRAM -> Add` has only `rtc-blacklist` under that GUID). The plugin runs on its **defaults** (`revpatch=auto`, `revblock=auto`).
- The plugin range ends at Darwin 25 ("Tahoe"), so 25G241 needs no `-revbeta` [I from source].
- SMBIOS: `MacPro7,1` (`hw.model`), `firmwareVendor` is not Apple, CPU vendor AMD (`machdep.cpu.brand_string` = the Ryzen string).

## 2. Which jobs are active with those defaults

| # | Job (RestrictEvents option) | What it does | Active here | Evidence |
|---|---|---|---|---|
| J1 | `revblock=auto` -> `pci` | A TrustedBSD `mpo_vnode_check_exec` policy returns `EPERM` for `/System/Library/CoreServices/ExpansionSlotNotification` and `.../MemorySlotNotification` (only when the model is `MacPro7,1`) | **yes** | launchd logs at login: `posix_spawn(...MemorySlotNotification), error 0x1 - Operation not permitted`, same for ExpansionSlotNotification [V live] |
| J2 | `revpatch=auto` -> `pci` (+ `memtab`) [I: from source and the conditions, not observed: the pages are patched only when the About pane is opened] | In the `cs_validate_page` path, rewrites the string `MacPro7,` to `HacPro7,` in the pages of the two apps (`AboutExtension.appex`, `System Information.app`; not the dyld cache), so their Mac Pro-only PCI-slot and memory views are not built | **yes** (non-Apple firmware vendor, model MacPro7,1) | source `RestrictEvents.cpp` `processEnableUIPatch`, `performReplacements`; `MacPro7,` string present in AboutExtension [V strings] |
| J3 | `revpatch=auto` -> `cpuname` | In the pages of the dyld shared cache (AppleSystemInfo), replaces the generated "12-Core Intel Xeon W" with the CPU's real brand string | **yes** (non-Intel CPU, 12 cores) | source `calculatePatchedBrandString`; live `machdep.cpu.brand_string` is the AMD string [V] |
| - | `diskread`, `asset`, `sbvmm`, `f16c`, `gmux`, `media` | Not part of `auto` | no | source |

Two more facts about the mechanism: the userspace patches (J2, J3) are applied by routing the kernel's `_cs_validate_page` and editing each code page as it is validated, so they depend on page contents
and on the dyld shared cache layout of every macOS build; J1 is a kernel policy keyed on a path.

## 3. Job by job: needed? replaceable by config? needs code?

Detailed evidence (addresses, UUIDs, [V]/[I]) is in [RE-restrictevents-re-findings.md](RE-restrictevents-re-findings.md). All of J1 and J2 hang on one private framework, `ExpansionSlotSupport`, whose model
check (`MatchPlatformName`) asks IOKit "is there a service whose `model` property equals `MacPro7,1` (or `Mac14,8`)". That is the SMBIOS model, so the answer for J1 and J2 is the same.

### J1a: MemorySlotNotification: needed only because the model is MacPro7,1; no honest data fixes it

- The daemon computes `population` from `IODeviceTree:/memory`, which AppleSMBIOS builds from SMBIOS type 17: `valid` needs **at least 4 populated DIMMs**, and silence also needs them in Apple's 12-slot
  placement. With 2 x 24 GiB it reports `underpopulated` and **posts at every login** (no acknowledgement suppresses it). ECC, speed, type and part number are not inputs [V code; the end result is [I] because the daemon is blocked].
- `PlatformInfo -> Memory` / `CustomMemory` controls these inputs, but passing means describing DIMMs that do not exist (4+ devices, a fake 12-slot layout), which also misreports memory in System Information and About This Mac. That is false data, not parity.
- With any other model the LaunchAgent never loads (`LimitLoadToHardware` = `MacPro7,1` only). **Config data that replaces it = the SMBIOS model** (OpenCore `PlatformInfo -> Generic -> SystemProductName`).
- Code that replaces it (if the model stays MacPro7,1): a TrustedBSD exec policy that denies the two paths, as RestrictEvents does. It is a workaround for choosing a Mac Pro model.
- Data-only routes that exist and are rejected: `launchctl disable gui/<uid>/com.apple.MemorySlotNotification` or the per-app Notifications setting. Both are per-user state on the data volume (a post-install step, not part of the machine's description, and not what a real Mac does); they would belong in Ryzentosh-POST if ever wanted.

### J1b: ExpansionSlotNotification: not needed on this board

It posts card-move advice only for "slots" it finds through hard-coded Mac Pro bridge paths (`PC01/BR1A`, `PC03/BR3A`) or an `AAPL,slot-name` of exactly `Slot-<digit>` / a `PCI-Thunderbolt` property. This board has `PCI0` and no such names, so it finds no slots, has
no advice and posts nothing [V code + live registry]. Blocking it is a no-op. **Nothing to replace.** (RestrictEvents' single `revblock` option blocks both daemons, so this only matters if the block is ever reimplemented.) (Supplying `Slot-N` names would opt the board into Mac Pro advice computed from Mac Pro slot widths: wrong.)

### J2: the Mac Pro memory and PCI views in About This Mac / System Information: a model gate

- AboutExtension (System Settings -> General -> About) builds, when the gate passes, a 12-slot Mac Pro memory diagram (with the "underpopulated" warning and slot-move advice) and an 8-slot PCI section; System Information's About window adds a fixed "PCI: 8 slots" row [V].
  The report panes themselves are not model-gated.
- Without the patch on MacPro7,1 everything shown describes a Mac Pro, not this board; no data makes it true (slot counts are fixed by the model). Nothing crashes that we can see [I].
- The gate compares literals compiled into AboutExtension, which is why RestrictEvents patches **the apps' own code pages at validation time** (J3 patches the dyld cache): a userspace patch, tied to every build's page layout.
- Config data that replaces it: the SMBIOS model again (other models: no Mac Pro views; memory section becomes the generic module list or none, no PCI section) [V code].
- Code that replaces it: only the same page patch. We would not ship that.

### J3: the processor name: no data or kernel input exists

- About This Mac, System Information and System Report take the name from `AppleSystemInfo`'s table `gMajorMinorTypesTable` (65 rows, **all Intel names**), keyed by `IODeviceTree:/cpus` `cpu-type` (from SMBIOS type 131, `ProcessorType` in OpenCore) and `machdep.cpu.core_count`. No row -> "Unknown". `machdep.cpu.brand_string` is never read [V].
  Here (0x0F01, 12 cores) lands on the "12-Core Intel Xeon W" row.
- No property, plist, NVRAM variable or defaults key supplies a name; a kernel or IORegistry provider has nothing to publish that `CopyCPUKind` reads [V code path, I that nothing else feeds it].
- RestrictEvents rewrites that row in the cache pages. Side effect observed live: the replacement string is longer than the original and **overwrites the neighbouring 16-core and 24-core Xeon W names** in the same table [V].
- Independent of the model.
- Options: (0) keep RestrictEvents with `revpatch=cpuname`, its existing form, and set `revcpuname` to 20 characters or fewer (upstream's recommendation), which also avoids the neighbour overwrite; (1) accept an Intel name; (2) config data: choose a `ProcessorType` with no row for 12 cores so it reads "Unknown" (honest, but `cpu-type` is also read by other consumers and RestrictEvents' own README says 8+ cores want 0x0F01; test first); (3) a flagged userspace patch workaround in
  RyzentoshCPU or here. There is no Mac parity target: no real Mac shows an AMD name.

### Not active and not needed

`diskread`, `asset`, `sbvmm`, `f16c`, `gmux`, `media` are not part of `auto` and not enabled here. The `cs_validate_page` routing is installed for any Monterey+ run and is only used by J2/J3.

## 4. Summary and recommendation

| Job | Needed here? | Config data | Code | Recommendation |
|---|---|---|---|---|
| J1a memory notification | only with MacPro7,1 | SMBIOS model (no honest memory data works) | exec policy (workaround) | gone with a non-Mac-Pro model |
| J1b expansion notification | no (no-op) | n/a | n/a | nothing to replace |
| J2 Mac Pro views | only with MacPro7,1 | SMBIOS model | page patch (userspace) | gone with a non-Mac-Pro model; do not port |
| J3 CPU name | cosmetic | `ProcessorType` -> "Unknown" at best | page patch | owner decision (options above); do not port into RyzentoshPlatform as a patch |

1. **RestrictEvents' jobs are one decision, not three: the SMBIOS model (RB-0003c / ADR-0003).** If the model stops being `MacPro7,1`, J1 and J2 disappear by themselves and RestrictEvents is needed only for J3. No `PlatformInfo` memory data can replace them.
2. **RyzentoshPlatform.kext takes over none of RestrictEvents' userspace patching.** Until the model decision, RestrictEvents stays in the EFI unchanged. If the model stays `MacPro7,1` for good, the honest options are: an exec-policy kext part for J1a flagged as a workaround with a removal issue, and accepting the Mac Pro views (J2) as wrong-but-harmless or revisiting the model.
3. **J3** needs an owner choice among the three options; it belongs with the CPU work (RyzentoshCPU owns the CPU) or stays cosmetic.
4. When the model changes: re-run the checks here (the USB map also needs a `models` entry, see ADR-0001).
5. A live test (RestrictEvents off for one boot, or another model) would turn the [I] end results into [V]; it is an EFI change for the Orchestrator and not needed for the decision.
