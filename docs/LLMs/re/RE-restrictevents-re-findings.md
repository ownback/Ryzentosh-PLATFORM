<!-- SPDX-License-Identifier: BSD-3-Clause -->
# RestrictEvents jobs J1-J3: reverse-engineering findings (25G241)

Date: 2026-12-04. Build: macOS 26.7.1 **25G241** (installed system; the KDK is the same build). Author: reverse-engineer worker for the PLATFORM Project Lead.
Method: read-only. Thin x86_64 slices, dyld-shared-cache images extracted with `ipsw dyld extract`, decompiled with REA (Ghidra 12.2), cross-checked with
`otool`/`llvm-objdump`/`strings`, live state with `ioreg`. No listings are reproduced; pseudocode is paraphrased. **[V]** = verified in the named 25G241 binary or
live; **[I]** = inferred. Status: **complete** for questions A-E (summary and open questions at the end).

## Binaries (x86_64 slice UUIDs)

| Binary | Where | UUID |
|---|---|---|
| MemorySlotNotification | /System/Library/CoreServices | AE211F4A-75DD-3489-9E27-A35CDAE4601F |
| ExpansionSlotNotification | /System/Library/CoreServices | 8DA2EBDE-82C4-3BC8-9838-98CC1DF663B4 |
| ExpansionSlotSupport (private framework) | dyld shared cache | ED3E89BD-F7E2-31D6-A634-C6D1BA942EE7 |
| AppleSystemInfo (private framework) | dyld shared cache | B6A28260-4A84-3531-94F4-196102DBD753 |
| SPMemoryReporter | /System/Library/SystemProfiler/SPMemoryReporter.spreporter | 80252DEE-7AC6-360F-9D8B-F7857C6EE134 |
| SPPCIReporter | /System/Library/SystemProfiler/SPPCIReporter.spreporter | DCB1D5E2-5F5B-33CE-9444-AA3C58909ED0 |
| AboutExtension | /System/Library/ExtensionKit/Extensions/AboutExtension.appex | 838F73B6-36B4-3008-A608-63D3C7066686 |
| System Information | /System/Applications/Utilities/System Information.app | 65693673-5A9A-3941-84C1-8A2CC09E4FAF |

Tooling note: in the x86_64 cache, calls go through `__stubs` whose GOT slots live in a shared region outside each image, and the image's indirect-symbol
table is zeroed, so Ghidra and otool name every stub wrongly. The slots are rebased with slide info v2 (delta mask 0x00FFFF0000000000, value add
0x7FF800000000); decoding them and resolving the target with `ipsw dyld a2s` restores the import names [V].

## A. MemorySlotNotification (J1, memory half)

**Who decides.** The daemon does not ask `system_profiler` to decide anything. It links the private framework **ExpansionSlotSupport** and calls its
exported `GetMemoryConfigs` [V `dyld_info -imports`]. The XPC message to `com.apple.systemprofiler` (key `messagestring` = `showMemory`, `origin`) only
opens System Information on the memory pane when the user clicks "Learn More" [V: sent only from the
`didReceiveNotificationResponse` handler, which also stores `SavedConfig` and `MemorySlotNotificationShown` and bumps `memoryBadgeCount`; the
`com.apple.systemprofiler` Mach service is System Information.app itself, per `/System/Library/LaunchAgents/com.apple.systemprofiler.plist`].

**Platform gate inside the framework.** `MatchPlatformName(name)` builds `{IOPropertyMatch: {model: name}}` and calls `IOServiceGetMatchingService`, i.e.
"is there a service whose `model` property equals this string" (the platform expert `/` carries `model` = `MacPro7,1` here) [V ExpansionSlotSupport
`_MatchPlatformName` 0x7ffc0b5bbcf6]. `FetchPlatformInfo` returns false unless the model is `MacPro7,1` or `Mac14,8` and then fills a per-model feature
record (Mac Pro 7,1 gets the memory-slot-utility flag and a 12-slot layout) [V `_FetchPlatformInfo` 0x7ffc0b5bbdf3].

**Where the memory data comes from.** Only the IORegistry node **`IODeviceTree:/memory`**, read as raw `OSData` properties [V `_BG_DI_GetMemoryProperty`
0x7ffc0b5bdcb1]:

| Property | How it is used [V] |
|---|---|
| `dimm-info` | 128 bytes per slot; slot count = length / 128 (`_BG_DI_GetNumberOfDIMMs`); byte 3 of the first record is the DIMM type (`_BG_DI_GetDIMMType`) |
| `dimm-manufacturer` | NUL-separated strings; populated count = entries not equal to `NO DIMM` (`_BG_DI_GetNumberOfDIMMsPopulated`) |
| `reg` | per-slot size; 8-byte entries read as (high 32, low 32) or 16-byte entries (`_BG_DI_GetSizeOfDIMMs`) |
| `ram-layout-architecture` | if present, sizes are not read from `reg` (`_BG_DI_GetSizeOfDIMMs`) |

`InitializeDIMMS` (0x7ffc0b5bc319): slot count 4..8 selects a layout from a table; **any other count (including 2) falls back to the Mac Pro layout: 12 slots,
system type 3**. Sizes are reduced to GB per slot. The buffer of per-slot sizes is allocated for the real count (2) but later loops walk 12 slots [V], so on
this machine the framework reads 10 bytes past a 2-byte heap allocation, and on the MacPro7,1 path `GetMemoryConfigs` also **writes 12 bytes back** into that buffer (0x7ffc0b5bcff6-0x7ffc0b5bcffd) [V code, review]. N = 2 therefore assumes bytes 2..11 of the buffer are zero [I, likely].

**Live data on this machine [V `ioreg -p IODeviceTree -r -n memory`]:** `dimm-info` = 256 zero bytes (2 slots), `reg` = two entries of 24 GiB,
`dimm-manufacturer` = 2 x Corsair, `slot-names`, `dimm-types` = RAM, `dimm-speeds` = 6000 MHz, `ecc-enabled` = No, no `ram-layout-architecture`.

**Who builds `/memory`: AppleSMBIOS, from SMBIOS type 17 (+ Apple OEM type 130)** [V KDK AppleSMBIOS.kext x86_64 UUID
02889736-9C3D-3756-AC8A-2018409A30B4: `processSMBIOSStructureType17` 0x1ed6, `processSMBIOSStructureType130` 0x2518, `updateDeviceTree` 0xdf8]. Per type-17
record: `slot-names` = BankLocator "/" DeviceLocator, `dimm-types` = Memory Type (table), `reg` = Size (MB, or Extended Size when 0x7FFF) as two 32-bit
words high then low, `dimm-speeds` = "%u MHz" of Configured/Speed, `dimm-manufacturer`/`dimm-serial-number`/`dimm-part-number` = the type-17 strings.
`dimm-info` is the type-130 SPD blob padded to 128 bytes per device (OpenCore emits no type 130, hence zeros). So every input that
ExpansionSlotSupport uses is under OpenCore `PlatformInfo -> Memory` control (device count, sizes, manufacturer strings) [V].

**What `GetMemoryConfigs` returns** (0x7ffc0b5bcd47) [V]: a dictionary with
- `current`: per-slot sizes (GB) for 12 slots (from `reg`, in the Mac Pro physical order via `j160SwapMap`);
- `slotNames`: "1".."12";
- `optimal`: Apple's recommended placement for this many DIMMs (`j160ComputeOptimalConfig` 0x7ffc0b5bcbf2 sorts the sizes and places them by the
  `j160oneDimm`..`j160twelveDimm` tables), **added only when it differs from `current`**;
- `population`: N = number of slots with non-zero size; on MacPro7,1 N is rounded down to even when N >= 2 and odd. `overpopulated` if N differs from the
  count of `dimm-manufacturer` entries that are not `NO DIMM`; else `underpopulated` if N < 4; else `valid`.

**Fire condition in the daemon** (main logic at 0x1000013ed) [V MemorySlotNotification]:
1. If the dictionary has 4 keys (i.e. `optimal` is present) and the user has not yet acknowledged this exact `current` (pref `MemorySlotNotificationShown`
   unset, or `current` differs from `SavedConfig`, domain `com.apple.SlotNotificationsPref`, current user + current host): post.
2. Otherwise, if `population` is not `valid`: **post, every launch** (no acknowledgement suppresses it).
3. If `population` is `valid` and there is no `optimal`: no notification; the saved config is cleared.
Body text key (0x100000f78): `valid` -> MISCONFIGURED (slots not in Apple's layout), `underpopulated` -> UNDERPOPULATED, anything else -> OVERPOPULATED.
The notification's "Learn More" action sends XPC `{messagestring: showMemory, origin: ExpansionSlotAgent}` to `com.apple.systemprofiler` (0x100000c4a).

**On this machine:** 2 type-17 devices of 24 GiB each, both with a manufacturer -> N = 2 -> `population = underpopulated` -> rule 2 -> the notification
fires at every login [V code + live `ioreg`; the end result is I because the daemon is blocked today and never ran; N = 2 relies on the zero-fill assumption above, but `valid` is unreachable for any N != the populated count (2) and N >= 4, so the daemon posts either way and only the text, UNDER- or OVERPOPULATED, is uncertain].

**Can OpenCore data fix it legitimately? No.** `valid` needs at least 4 populated type-17 devices, and silence also needs them placed exactly where Apple's
Mac Pro table wants them among 12 slots. This board has 2 slots and 2 DIMMs; the only way to pass is to describe DIMMs that do not exist (4+ devices,
split sizes, fake slot layout), which then misreports memory in System Information and About This Mac. That is false data, not parity [I, from the
conditions above]. ECC, speed, type, part numbers and SPD (`dimm-info`) are **not** inputs to the condition [V]. The data-side fix is a model that is not a
Mac Pro (see E). Side note: on any machine with fewer than 4 or more than 8 type-17 records the framework assumes 12 slots but allocates the per-slot
array for the real count, then reads and writes 12 entries (a heap over-read and over-write of a few bytes) [V code, I effect].

## B. ExpansionSlotNotification (J1, PCI half)

**Who decides.** Again ExpansionSlotSupport, not SPPCIReporter: the daemon calls `GetSlotRecommendations`, `FetchCardInfoDict`,
`FetchCardInfo`, `FetchPlatformInfo` [V imports]. XPC `{messagestring: showPCICards}` to System Information is only the "Learn More" action [V strings, same
pattern as A].

**Fire condition** (main logic at 0x1000016b9) [V ExpansionSlotNotification]: `GetSlotRecommendations` returns an array of `{from-slot: to-slot}` card
moves. Empty array -> clear `expansionBadgeCount` and `PCIESlotDevices`, no notification. One or more moves -> body = one SINGLECARDMOVE line per move
(+ MULTICARDMOVE if more than one), posted unless the user already acknowledged it (`ExpanstionSlotNotificationShown` (sic) set and the per-slot
vendor-id/device-id list saved in `PCIESlotDevices` is unchanged; 0x100001220 / 0x100001047).

**How the framework finds "slots"** [V ExpansionSlotSupport]: for slot N = 1..8 (MacPro7,1; 7 on Mac14,8, from `FetchPlatformInfo`)
`getPathToSlotFromIOService` (0x7ffc0b5b5c83) uses the hard-coded Mac Pro bridge paths `IOService:/AppleACPIPlatformExpert/PC01@0/AppleACPIPCI/BR1A@...`
and `.../PC03@0/AppleACPIPCI/BR3A@...` (plus `UPSB`/`DSB*` paths of the Mac Pro PCIe switch), or walks the IOPCIDevice plane for an entry whose
`AAPL,slot-name` is exactly `Slot-<digit>` or that carries `PCI-Thunderbolt` (`isDeviceASlot` 0x7ffc0b5b4a8a, `doesStringMatchSlotDesignator`
0x7ffc0b5b4a21). Only slots with a bridge get a card record (`FetchCardInfoDict` 0x7ffc0b5b8977). Per card `getCardInfo` (0x7ffc0b5b57b4) reads
`vendor-id`, `device-id`, `IOPCIExpressLinkStatus`, `IOPCIExpressLinkCapabilities`, `IOPCIExpressMaxLinkWidthOverride` of the card and the slot bridge.
On MacPro7,1 the recommendation is a heuristic: move a card whose link is narrower than it could be into a free slot that is wider and not physically
blocked by a double-wide card (`GenerateSlotRecommendations` 0x7ffc0b5ba9c4, `underutilization`/`overutilization` heaps, `physicallyBlocked`). The Mac14,8
path instead uses the PCIe-switch pool map and NVRAM `5EDDA193-A070-416A-85EB-2A1181F45B18:PEXConf`.

**On this machine:** the PCI root is `PCI0`, not `PC01`/`PC03`, and no device has an `AAPL,slot-name` of the form `Slot-N` or a `PCI-Thunderbolt` property
[V live `ioreg`]. So no slot is found, the card dictionary is empty, the recommendation array is empty, and the daemon would post nothing and exit
[V code + live data; end result I, the daemon is blocked today]. **Blocking ExpansionSlotNotification is not needed on this hardware.**

**Could DeviceProperties or an SSDT supply it?** They could (an `AAPL,slot-name` of `Slot-N` on a root port makes it a "Mac Pro slot"), but that only
opts the machine into Mac Pro card-move advice computed from Mac Pro slot widths and blocking rules that do not describe this board. Nothing needs
supplying: with no data the feature is silent, which is what a non-Mac-Pro Mac does (it has no such agent at all, see E) [I].

## C. AboutExtension and System Information gating

**The gate is the same `MatchPlatformName` (ExpansionSlotSupport), i.e. the IORegistry `model` property, not a hard-coded table in the apps.**

AboutExtension (System Settings -> General -> About) [V AboutExtension x86_64]: `MacPro7,1` and `Mac14,8` are Swift small-string literals (8-byte
immediates in the code, which is why RestrictEvents must patch code pages) at 7 and 5 sites, inside functions 0x10000a870, 0x10000bb50, 0x10000f4b0,
0x100010d40, 0x1000223e0, 0x1000296f0, 0x10002a3f0; each site bridges the literal to NSString and calls `MatchPlatformName`. What the gate selects:
- **Memory section** (`FUN_100010d40` -> `FUN_10000f4b0`, source MemorySlotModel.swift): `MacPro7,1` -> mode 2, the Mac Pro slot view built from
  `-[SPInfoAbout memorySlotDictionary]` = `GetMemoryConfigs()` (A): 12 slots, population state (`underpopulated` -> 3, `overpopulated` -> 2) and,
  when `optimal` is present, "move the memory modules to the recommended slots" + Memory Upgrade Instructions (Apple KB HT210103). Otherwise mode =
  `platformInfo.hasUpgradableMemory` (from `ASI_PhysicalMemoryIsUpgradable`): 1 -> the generic module list from `platformInfo.memoryModules`, 0 -> no
  memory section.
- **PCI section** (`FUN_10000a870`, PCISlotModel.swift): `MacPro7,1` -> 8 slots, `Mac14,8` -> 7 slots, filled from `-[SPInfoAbout populateArrayForSlots:]`
  = `FetchCardInfo` and `-[SPInfoAbout slotRecommendationsArray]` = `GetSlotRecommendations` (B); text "N slots, M in use", "arranged / not arranged in an
  optimal configuration", a button for "Expansion Slot Utility" (the app exists at `/System/Library/CoreServices/Applications/Expansion Slot Utility.app`; the review found it, the first pass looked in the wrong folder) and Apple KB HT210104. Other models: no PCI section.
- The remaining sites gate SwiftUI elements of those sections (a Button in 0x1000223e0, a layout variant in 0x10002a3f0, help URLs in 0x10000bb50).

System Information.app [V SystemInformation x86_64]: `MacPro7,1`/`Mac14,8` are ordinary CFStrings used once, in `-[SPAboutViewController
detailsStackView]` (0x1000133ef; the Apple-menu "About This Mac" window is hosted by this app): if either matches, a "PCI" row is added whose text is
the localized `PCI_CARD_SLOTS` format with the constant 8 (MacPro7,1) or 7 (Mac14,8). It reads no card data. The System Information report panes are
not model-gated: SPMemoryReporter reads `IODeviceTree:/memory` (`slot-names`, `dimm-*`) plus `ASI_*`, SPPCIReporter reads `AAPL,slot-name` and
`IOPCIExpressLinkStatus`; neither imports `MatchPlatformName` [V imports/strings].

**If the gate passes on this machine (no patch)** [V inputs, I rendering]: the About pane shows a 12-slot Mac Pro memory diagram with 2 modules, an
"underpopulated" warning and slot-move advice; the slot builder (`FUN_10000f660`) compares the 2 SPMemory modules against 12 slots and logs
"module count (2) is less than slot count (12)" rather than crashing (one Swift bounds trap exists if the `current` array is shorter than the slot list;
both are 12 here). The PCI section shows 8 empty Mac Pro slots and "optimal configuration", and the About window shows "PCI: 8 slots". Nothing crashes
that we can see, but all of it describes a Mac Pro, not this board. **No data input makes these views correct on MacPro7,1**: the slot count (12 / 8) is
fixed by the model, and the memory/PCI content comes from the same framework logic as A and B.

## D. AppleSystemInfo processor name

**Consumers** [V imports]: AboutExtension, System Information (About window) and SPPlatformReporter (Hardware Overview, x86_64 UUID
FE0BB8CD-82B4-379F-8B6B-7CEB51C08D5F) all call `ASI_GetCurrentCPUDescriptionWithFormat`; none of them, nor AppleSystemInfo, references
`machdep.cpu.brand_string` (no such string in any of the four binaries) [V].

**Derivation** [V AppleSystemInfo `CopyCPUKind` 0x7ff81088c806, `ASI_GetCurrentCPUDescriptionWithFormat`, `ASI_CopyCPUDescription`]:
1. Read the 2-byte `cpu-type` property under `IODeviceTree:/cpus` (searched recursively): low byte = minor, high byte = major.
2. Read `machdep.cpu.core_count` (1 if the sysctl fails).
3. Walk the constant table `gMajorMinorTypesTable` (0x7ff84141cd90, 65 rows of {major, minor, cores, marketing name, technical name}). The first row
   with equal major and core count is taken, and a row that also matches the minor wins. No row -> NULL.
4. The name is localized through the framework's `Processors` strings table. NULL -> the localized `UnknownCPUKind` ("Unknown"). With a format
   flag the speed ("%@ GHz" from `hw.cpufrequency`) and package count ("2 x %@") are added around it.

So the "<N>-Core Intel Xeon W" text is a literal row of that table: major 0x0F (Xeon W) has rows for 8, 10, 12, 14, 16, 18, 24 and 28 cores [V
table, 12/16/24 inferred from the clobbered bytes described below]. **Every row is an Intel name** (Core Solo/Duo, Core 2, Xeon, Xeon E5, Xeon W,
Core i3/i5/i7/i9, Core M/m3/m5/m7); there is no branch that falls back to the CPU brand string [V].

**Inputs on this machine** [V live]: `cpu-type` = 0x0F01 on every `/cpus` child, `machdep.cpu.core_count` = 12. There is no (0x0F, 0x01, 12) row,
so the (0x0F, 0x02, 12) row is used: "12-Core Intel Xeon W". `cpu-type` is written by **AppleSMBIOS** from **SMBIOS type 131** (Apple OEM
processor type, word at offset 4) onto each `/cpus` child when non-zero [V AppleSMBIOS `updateDeviceTree`: `findSMBIOSStructure(..., 0x83, ...)`,
`setProperty("cpu-type", 2 bytes)`]. OpenCore sets type 131 from `PlatformInfo` `ProcessorType` (0 = automatic) [I, OpenCore docs, not RE'd here].

**Observed RestrictEvents side effect** [V]: reading the cache file at the table's string addresses on the running system returns the patched page
(the file is on the sealed volume, so this is the page cache): the 12-core Xeon W name reads "AMD Ryzen 9 7900X3D 12-Core Processor" padded with
spaces, and because the replacement is longer than the original, the neighbouring 16-core and 24-core Xeon W names are overwritten with the tail of
that string ("2-Core Processor ..." and spaces). Harmless on a 12-core CPU, but it shows the patch writes past the string it targets.

**Is there a data input that shows the real brand string? No** [V for the code path]. The only inputs are `cpu-type` (SMBIOS 131) and the core count;
the names are constants inside the framework. Choosing a `ProcessorType` only selects another Intel name, and choosing one with no row gives
"Unknown". No IORegistry property, plist, NVRAM variable or defaults key is read for the name (the only override AppleSystemInfo reads, under
`IODeviceTree:/options`, is the platform-feature override, not a name) [V strings/calls; I that nothing else in the framework feeds the name]. A kernel or
IORegistry provider cannot help either: there is nothing it could publish that `CopyCPUKind` would read as a name. Showing the AMD name needs a
change to userspace code or data in the shared cache (what RestrictEvents does) or Apple adding a brand-string fallback.

## E. Model dependency

| Item | If the SMBIOS model is not MacPro7,1 (e.g. an iMac or Mac mini model) |
|---|---|
| A MemorySlotNotification | launchd never loads it: `LimitLoadToHardware` model = MacPro7,1 only [V plist; that launchd keys it on `hw.model` is documented in launchd.plist(5)]. Nothing to block. |
| B ExpansionSlotNotification | never loads (model MacPro7,1 or Mac14,8 only) [V plist]; even if run, `FetchPlatformInfo` fails for other models and no slots are scanned [V]. |
| C AboutExtension | `MatchPlatformName` fails: no Mac Pro memory view (memory section = generic module list when `ASI_PhysicalMemoryIsUpgradable`, i.e. platform feature 2 not set, else none) and no PCI section [V]. |
| C System Information | no "PCI: N slots" row in the About window; the report panes are the same for every model [V]. |
| D processor name | not model-dependent at all: same table lookup on `cpu-type` + core count [V]. A different model only changes what OpenCore puts in SMBIOS 131 automatically [I]; with 12 cores the only rows are Xeon E5 (0x0A01) and Xeon W (0x0F02), otherwise "Unknown" [V table]. |

## Other Mac Pro-only surfaces (found in review)

`/System/Library/CoreServices/Applications/Expansion Slot Utility.app` and `/System/Library/CoreServices/Memory Slot Utility.app` exist on 25G241 and also link ExpansionSlotSupport. Expansion Slot Utility is opened from the About pane's button; what opens Memory Slot Utility was not found [open]. Neither is touched by RestrictEvents, and
what they show on another model was not reverse engineered here [open]. They are not launched automatically.

## Summary

- **J1 (memory half)** fires on MacPro7,1 at every login because 2 populated DIMMs < 4 (`underpopulated`). No honest OpenCore memory data can pass it;
  only a non-Mac-Pro model removes it (the agent then never loads).
- **J1 (PCI half)** is not needed on this board: with no `Slot-N` names and no Mac Pro bridge paths, it finds no slots and posts nothing.
- **J2** is a model gate (`MatchPlatformName` on the IORegistry `model`). On MacPro7,1 the views show Mac Pro layouts (12 DIMM slots, 8 PCI slots) that
  no data can make true for this board; on any other model they disappear on their own.
- **J3** cannot be solved with data or kernel code: AppleSystemInfo only maps (`cpu-type`, core count) to fixed Intel names. Options are a userspace
  patch (today's RestrictEvents behaviour, which also overwrites neighbouring table strings), an honest "Unknown" via a `ProcessorType` with no row,
  or accepting an Intel name.
- So J1 and J2 come only from the MacPro7,1 SMBIOS choice; the data-side fix is a different model, not more config data. J3 does not depend on the
  model.

## Open questions

- Which SMBIOS model to use instead of MacPro7,1 is a separate decision (it affects GPU, power management and update eligibility), not RE'd here.
- End-to-end behaviour (notification shown, views rendered) is inferred from code; the daemons are blocked and the views patched today, so a live
  test with RestrictEvents off (or a different model) would turn those [I] into [V].
- The original 12/16/24-core Xeon W strings could not be read pristine while RestrictEvents is loaded (only the patched page cache is visible).
