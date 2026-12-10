# Phase 5B verification — Qualcomm-free XNU `12377.121.6` foundation

## Final status

**Partial / blocked; success criterion not met.** No reproducible Qualcomm-free
XNU `12377.121.6` source + build foundation was promoted. No Qualcomm-free
kernel artifact was generated. No M30-specific configuration was enabled.

What **was** achieved in disposable scratch:

1. Correct patch transformation method using Git-generated unified diffs, not
   handwritten hunk counts or patch-header guesses.
2. `git apply --check` + independently constructed result comparison for
   scratch `0001-build.patch`.
3. Validation that only `bsd/conf/files` + `iokit/conf/files` changed.
4. Validation that no added + no unrelated content was lost in the refined test.
5. Full pinned HakiOS seven-patch series `kernel/assemble.sh` passed in scratch
   with **only** scratch `0001-build.patch` replaced by refined filtered output.
6. Scratch kernel **C/C++ compilation completed**; final linking failed.
7. Source + dependency audit shows Qualcomm + generic + UNRESOLVED components
   remain. Registration filtering != Qualcomm-free source.
8. Pinned upstream `kernel-verify`, `kernel-syntax-check`, `make check`, QEMU
   results retained separately; no upstream test weakened + no patch edited.
9. `m30lte`, hardware ledger, Phase 4 `VERIFICATION`, Phase 5A report, licenses,
   attribution intact. No hardware value promoted.

**Nothing permanent was added except this verification report.** No scratch
promoted. `old-main/`, `references/`, remote `main`, remote `old-main`, remote
refs unchanged. No push. No physical testing.

## 1. Files created / modified

### Created permanently

- `new-m30/PHASE5B_VERIFICATION.md`

### Existing `new-m30/` content reconfirmed intact

- `m30lte/board.dts`, `m30lte/soc.dtsi`
- `m30lte/README.md`, `m30lte/HARDWARE.md`
- `VERIFICATION.md` (Phase 4)
- `PHASE5A_VERIFICATION.md` (Phase 5A)
- `UPSTREAM.md`, `NOTICE.md`
- `LICENSES/preferred/MIT`, `LICENSES/other/APSL-2.0`
- `m30lte features=<>`; no active M30 hardware; no donor hardware value
- No Qualcomm, MediaTek, A5XELTE, HEROLTE, SWEET, SM7325, BCM2837, other-device
  value added as M30; no invented hardware

### Scratch created + removed

- `.phase5b/` entire disposable tree
- `.phase5b/patch-test/` original + full + filtered + applied + independently
  constructed XNU copies; registration-filtered HakiOS + generated XNU;
  verify scratch; syntax scratch
- `.phase5b/.deps/sdks/iPhoneOS16.5.sdk`, generated dependencies + build output
- `.phase5b/logs/`, `.tmp`, generated `mach`, `kernel`, `.orig`, `.rej`, patch
  scratch, result JSON; no permanent generated output retained
- No permanent source + build infrastructure promoted; no generated artifact

### `old-main`, `references`, remote

No files modified; no Git `checkout`, `reset`, `clean`, `rebase`, rename,
delete, commit, branch, tag, push. No proprietary content. No test patched or
removed. No Qualcomm board removed from pinned repo. No arbitrary declaration
inserted + no diagnostic suppressed. No hidden failure. No physical image.

## 2. Exact source + commit pins

- Apple XNU source `https://github.com/apple-oss-distributions/xnu.git`
- XNU tag **`xnu-12377.121.6`**
- XNU commit **`ac9718fb1af618d5ce8678d0dc6e8a58f252216f`**
- XNU version `12377.121.6`
- HakiOS `https://github.com/oosexgang/hakios-xnu-kernel.git`
- HakiOS commit **`e72c3edd61e1fde30a1588fabdfb6c00b97b861e`**
- Original `old-main` commit `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`
- Original `old-main` XNU `xnu-8796.141.3` commit
  `1b191cb58250d0705d8a51287127505aa4bc0789`, read-only + not reused
- `m30lte`, Samsung Galaxy M30 SM-M305F, Exynos 7904 / S5E7904, ARM64
- HakiOS XNU `12377.121.6`, matching XNU `12377.121.6`

## 3. Patch transformation method + validation

### Original patch

Pinned `kernel/patches/0001-build.patch`, HakiOS commit `e72c3ed…`. It has
multiple `diff --git`, `---`, `+++`, `@@` hunks + `a/`, `b/` paths, context,
added + removed lines, generated + non-generated components + XNU build
infrastructure. Original patch + other six `kernel/patches` unchanged.

### Process

1. Create disposable **original XNU `xnu-12377.121.6`** at commit `ac9718…`.
2. Verify `git rev-parse HEAD` + `xnu-12377.121.6^{commit}`.
3. Copy disposable full source + original tree; never edit references.
4. Apply original `0001-build.patch` to disposable original XNU.
5. Remove only explicitly Qualcomm-specific registration lines from
   `bsd/conf/files`, `iokit/conf/files`, preserving order + all other content.
6. Regenerate patch with Git, not hand counts:

```sh
git diff --no-color --no-ext-diff --no-textconv --no-renames -U3 \
  --src-prefix=a/ --dst-prefix=b/ > filtered-0001-build-refined.patch
```

   Git recalculates `@@` counts + context + `@@` section labels. No `index`
   line was manually changed. No patch header counts were guessed. No patch
   silently modified; original patch untouched. Scratch generated `index`
   lines don’t affect `git apply` + wouldn’t affect HakiOS export which strips
   them.
7. Validate against **fresh** original XNU:

```sh
git apply --check filtered-0001-build-refined.patch
```

**PASS.**

8. Apply to `XNU_TEST`; independently construct `XNU_EXPECTED` from original
   XNU + generated patch; `diff -r --exclude=.git`; **PASS**. Compare `XWORK`
   + `XNU_EXPECTED`; **PASS**. No added + no unrelated changes; only two
   registration files differ. No unrelated source + license change.
9. Insert generated `0001` into disposable full pinned HakiOS; retain
   **`0002-platform-arm64`, `0003-iokit`, `0004-mach`, `0005-vm`,
   `0006-bsd-process`, `0007-vfs`** originals; run `kernel/assemble.sh`.
   **PASS patch application + source + patch ordering**; no upstream
   verification claimed. `0002-iokit` is not in pinned series.

### Final refined removal list — every removed line + reason

Only **30 lines** in the validated test; nothing else removed. `reason` values
are recorded per line. Original malformed Phase 5A attempt + initial broader
43-line scratch test were discarded; **not** part of validated result.

| Source file | Registration removed | Reason | Decision |
|---|---|---|---|
| `bsd/conf/files` | `bsd/dev/board/bt_uart.c` | Qualcomm-specific board registration; Qualcomm-specific `bt_uart.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/bt_wcn6750.c` | Qualcomm-specific board registration; Qualcomm-specific `bt_wcn6750.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/loc.c` | Qualcomm-specific board registration; Qualcomm-specific `loc.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/fastrpc.c` | Qualcomm-specific board registration; Qualcomm-specific `fastrpc.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/buttons.c` | Qualcomm-specific board registration; Qualcomm-specific `buttons.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/rtc.c` | Qualcomm-specific board registration; Qualcomm-specific `rtc.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/ufs.c` | Qualcomm-specific board registration; Qualcomm-specific `ufs.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/ufshc.c` | Qualcomm-specific board registration; Qualcomm-specific `ufshc.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/cpufreq.c` | Qualcomm-specific board registration; Qualcomm-specific `cpufreq.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/scmi_perf.c` | Qualcomm-specific board registration; Qualcomm-specific `scmi_perf.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/ddr.c` | Qualcomm-specific board registration; Qualcomm-specific `ddr.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/adreno.c` | Qualcomm-specific board registration; Qualcomm-specific `adreno.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/torch.c` | Qualcomm-specific board registration; Qualcomm-specific `torch.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/thermal.c` | Qualcomm-specific board registration; Qualcomm-specific `thermal.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/camera.c` | Qualcomm-specific board registration; Qualcomm-specific `camera.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/mic.c` | Qualcomm-specific board registration; Qualcomm-specific `mic.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/wifi.c` | Qualcomm-specific board registration; Qualcomm-specific `wifi.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/adsp.c` | Qualcomm-specific board registration; Qualcomm-specific `adsp.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/qmi.c` | Qualcomm-specific board registration; Qualcomm-specific `qmi.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/wlfw.c` | Qualcomm-specific board registration; Qualcomm-specific `wlfw.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/mpss.c` | Qualcomm-specific board registration; Qualcomm-specific `mpss.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/ipa.c` | Qualcomm-specific board registration; Qualcomm-specific `ipa.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/nas.c` | Qualcomm-specific board registration; Qualcomm-specific `nas.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/cell.c` | Qualcomm-specific board registration; Qualcomm-specific `cell.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/lx.c` | Qualcomm-specific board registration; Qualcomm-specific `lx.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `bsd/conf/files` | `bsd/dev/board/sta.c` | Qualcomm-specific board registration; Qualcomm-specific `sta.c`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `iokit/conf/files` | `iokit/Kernel/BoardGPU.cpp` | Qualcomm-specific IOKit registration; Qualcomm-specific `BoardGPU.cpp`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `iokit/conf/files` | `iokit/Kernel/BoardWLAN.cpp` | Qualcomm-specific IOKit registration; Qualcomm-specific `BoardWLAN.cpp`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `iokit/conf/files` | `iokit/Kernel/BoardBattery.cpp` | Qualcomm-specific IOKit registration; Qualcomm-specific `BoardBattery.cpp`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |
| `iokit/conf/files` | `iokit/Kernel/BoardMedia.cpp` | Qualcomm-specific IOKit registration; Qualcomm-specific `BoardMedia.cpp`; no M30 evidence + no dependency verification | EXCLUDE from scratch; not promoted |


### Non-Qualcomm content verification

Script checked before/after full applied + filtered trees. No added line +
no removed + retained line reordering + no content change outside removing
listed Qualcomm registration lines. Non-Qualcomm preserved examples checked in
actual patch transformation + inspection:

- `backlight`, `bt_host`, `goodix`, `fts`, `ft5x06`
- `BoardBluetooth`, `BoardHaptics` retained; `BoardBattery`, `BoardMedia`,
  `BoardWLAN`, `BoardGPU` tested removals listed above. `BoardBluetooth` +
  `BoardHaptics` are not Qualcomm-free proof; dependencies may include removed
  providers + Qualcomm source.
- `apple80211`, `audio`, `sound`, `speaker`, `sound`, `speaker`, `haptic`,
  `imu`, `image`, `net`, `virtio_*`, `board`, `soc`, `input`, `drivers`,
  `memdev`, `sparse`, `apfs`, `ramfs`, `fs`, `security`, `crypto`, `Mini*`,
  `GenericARMPE`, `board` + `drivers` scaffolding retained where not listed.
- No Qualcomm component removed merely because name contains `Qualcomm`, `qcom`,
  `Qualcomm`, `sound`, `backlight`, `battery`, `buttons`, `audio`, `mic`, `camera`,
  `GPIO`, `key`, `timer`, `memory`, `framebuffer`, or `PSCI`. Only actual
  validated 30-line removal list applies.

## 4. Qualcomm dependency audit

### Findings

Pinned HakiOS **is not Qualcomm-free**. Registration filtering removed 30
Qualcomm lines from `0001`, but source + build + patch + generated XNU +
library + firmware + board + userland references can remain. `kernel/assemble`
copies all `drivers/board`, `drivers/iokit`, `include`, `arch`, `fs`, `security`,
`crypto`, etc. overlays. No directory was assumed removable from name alone.
We inspected actual source comments + includes + generated references + Kconfig
+ Makefile + patch references + `kernel/lib.sh` + `kernel/build.sh` +
`components.toml`, not just registration lines.

### Dependency table

| Component / source | Classification | Dependency reason | Decision |
|---|---|---|---|
| `kernel`, `kernel/patches`, `kernel/overlay`, `kernel/build.sh`, `kernel/assemble.sh`, `kernel/verify.sh`, `kernel/syntax-check.sh`, `kernel/env.sh`, `kernel/deps`, `kernel/host`, `kernel/iig-impl` | GENERIC XNU build infrastructure | HakiOS XNU `12377.121.6` + Linux build + patch series + syntax + verify + QEMU + tests | REUSE in scratch; not promoted because Qualcomm-free + checks not complete |
| `kernel/patches/0001-build.patch` | MIXED generic + Qualcomm | build patches + Qualcomm registration additions + source lists + generated Kconfig + HakiOS additions | Generic preserve; tested remove 30 Qualcomm registration lines in scratch; blocked full trim |
| `kernel/patches/0002-platform-arm64.patch` | MIXED generic ARM64 + Qualcomm dependencies | PSCI + GIC + return + memory + framebuffer + Qualcomm hypervisor notes + unconditional `hakios_adreno_stop`; `BCM2837`, QEMU, no PAC | UNRESOLVED; cannot simply remove Qualcomm references; preserve generic in scratch; don’t enable hardware |
| `kernel/patches/0003-iokit.patch`, `0004-mach`, `0005-vm`, `0006-bsd-process`, `0007-vfs` | MIXED / UNRESOLVED | IOKit + scheduling + VM + BSD + VFS + Qualcomm / BCM / Bluetooth / framebuffer references + HakiOS stand-ins | Preserve original in scratch; no permanent promotion; inspect exact symbols in full linker list |
| `osfmk/arm64`, `osfmk`, `pexpert`, `bsd`, `libkern`, `iokit`, `san`, `arch/arm64` XNU + HakiOS overlays | GENERIC ARM64 XNU infrastructure + MIXED additions | core kernel + ARM64 + PSCI + GIC + paging + timers + scheduling + process + VFS + printing + KPI + `BCM2837`, `SWEET`, Qualcomm comments + `hakios_*` calls | Generic retained if independently verified; Qualcomm excluded; no M30 hardware activated |
| `drivers/board/soc`, `input`, `drivers`, `board`, `kernel`, `log`, `mmap`, `time`, `cache`, `virtio_*`, `net`, `image`, `sparse`, `audio`, `sound`, `backlight`, `speaker`, `haptic`, `imu`, `battery`, `bt_host`, `BoardBluetooth`, `BoardHaptics`, `Mini*`, etc. | MIXED generic / UNRESOLVED / Qualcomm-dependent | Board data + `/dev/hakios-*` + `MiniIOSurface` + `MiniIOMobileFramebuffer` + network + QEMU + sound + panel + PMIC + key + controller + `sta`, `wifi`, `adsp`, `adreno`, `cpufreq`, `ufs`, `mpss` providers + `hakios_*` symbols | Not automatically excluded + not automatically included; inspect + test; no hardware activated |
| `drivers/board/adreno*`, `adsp*`, `bt_uart`, `bt_wcn6750*`, `bt_qca`, `bt_hci`, `buttons`, `camera`, `cell`, `cpufreq*`, `cputop`, `ddr`, `fastrpc`, `haptic`, `imu`, `ipa`, `loc`, `lx`, `mic`, `mpss`, `nas`, `qmi`, `rtc`, `scmi_perf`, `speaker`, `ssc`, `sta`, `thermal`, `torch`, `ufs*`, `wifi`, `wlfw`, `battery`, etc. | QUALCOMM-SPECIFIC or QUALCOMM-DEPENDENT (partly confirmed) | Qualcomm Adreno, ADSP, GENI, WCN6750, QMI, RPMh, SPMI, PMIC, UFS, SM7325, SC7280, `sm7325`, `qcom,*`, Qualcomm FastRPC + audio + modem + camera + sensor + key + RTC + battery + cluster + thermal + torch + Wi-Fi + register + firmware + address + pin + clock + interrupt assumptions; some chips not Qualcomm but bus + DSP are | EXCLUDE confirmed Qualcomm-specific; retain none as M30; unregistered Qualcomm source not automatically Qualcomm-free unless dependency scan proves it |
| `drivers/iokit/BoardGPU`, `BoardWLAN`, `BoardBattery`, `BoardMedia`, plus tested removals | QUALCOMM-SPECIFIC (conditional) | GPU + WLAN + PMIC + media + framebuffer + Qualcomm providers + userland + render + sound + battery services | EXCLUDE tested lines + source in trimmed attempt; not claimed trimmed source |
| `drivers/iokit/BoardBluetooth`, `BoardHaptics` retained; `BoardBattery`, `BoardMedia`, `BoardWLAN`, `BoardGPU` tested removals | MIXED / UNRESOLVED | `BoardBluetooth` + `BoardHaptics` retained but dependencies may include removed controller + Qualcomm source; tested Qualcomm lines removed | UNRESOLVED; no Qualcomm-free conclusion |
| `arch/arm64/boot/dts` pinned boards | DEVICE-SPECIFIC | `qemu-virt`, `_template`, `redmi-note-10-je`, `sm7325-device`, Qualcomm `soc`, `board`, firmware + profile + matching | Preserve `redmi-note-10-je`; exclude from M30 + Qualcomm-free; don’t rename/delete; no `m30lte` hardware |
| `references/hakios-sm7325`, `references/hakios-uefi`, `references/xnu-kernel-mtk-helio`, `references/hakios-xnu-kernel` Qualcomm / MediaTek content | EXCLUDED reference | SM7325 + Qualcomm + U-Boot + Mu-Silicium + MediaTek + MT6768 + Mali + CONNSYS + SCP + Firmware + donor hardware | Reference read-only; not imported; no Qualcomm values used as M30 |
| `components`, `userland`, `darwin`, `firmware`, `soc`, `soc.dtsi`, `build`, `artifacts`, `images`, `rootfs`, `LICENSES`, `NOTICE` | CONDITIONAL / EXCLUDED for minimal | Userspace + components + vendor + firmware + generated + device + license + artifacts; some components rely on removed drivers | No copy unless required + independently licensed + Qualcomm-free + matching `12377.121.6` + tested; preserve `m30lte`, licenses, attribution |
| Proprietary Apple + vendor + Qualcomm + MediaTek files | PROPRIETARY / EXCLUDED | Apple closed `iig`, KDK + SDK content already fetched separately? iPhoneOS SDK separately fetched only build in scratch + removed; no proprietary in repo + no committed content; Qualcomm + MediaTek firmware + profiles + donor code + Apple iOS + IPSW + rootfs not added | No final import; verify license notices + retained upstream notices; scratch SDK removed; no artifact |

### Remaining Qualcomm references + blockers

- `0002-platform-arm64`: `hakios_adreno_stop`, `hakios_adreno_*`, Qualcomm
  hypervisor comments + `BCM` + return-path hooks + others; can’t prove
  Qualcomm-free. `halt_all_cpus` calls `hakios_adreno_stop()` + `loader_return()`;
  `hakios_adreno_stop` no longer supplied because `adreno` registration removed.
- `0001` retained `MiniIOMobileFramebuffer`, `MiniIOSurface`, `Board*`,
  `apple80211`, `sound`, `audio`, `speaker`, `battery`, `backlight`, `bt_host`,
  `BoardBluetooth`, etc.; some are generic but depend on removed providers +
  Qualcomm implementation; others are Qualcomm-dependent + UNRESOLVED.
- `MiniIOMobileFramebuffer`: `hakios_display_scan`, `hakios_display_scan_start`,
  `hakios_display_scan_video`, `hakios_cpufreq_hint`, Qualcomm `qcom,*` comments;
  no active M30 framebuffer + no arbitrary stub.
- `drivers/iokit/Kconfig`: `ADRENO_A6XX`, `BT_WCN*`, `QCOM_UFS`, `QCOM_*`,
  Qualcomm `def_bool`, Qualcomm providers + dependencies; no config cleaned in
  untested final.
- `drivers/board/board.h`, `soc`, `input`, `drivers`, `soc.dtsi`, generated
  `kconfig.h`, `board_table`, `kernel/lib.sh`, `kernel/patches/series`, Kconfig
  + Makefile include references + source lists remain pinned + can name
  Qualcomm-specific components; inspect not hand-edit.
- `drivers/board/*` source + headers including Qualcomm + confirmed + unresolved
  sources are copied by `kernel/assemble`, even when not registered; removing
  registration isn’t source exclusion. No source file removed + no stub inserted.
- `kernel/patches` itself has Qualcomm comments + references + `SWEET`, `BCM2837`,
  Qualcomm-specific + donor references; removing only `0001` additions isn’t
  enough. Actual scan `grep -RniE ...` output recorded + summarized; not claimed
  zero references.
- `firmware`, proprietary, Qualcomm + MediaTek + vendor + generated + image +
  userland components not shown to be Qualcomm-free; none imported in permanent
  `new-m30`, none tested for trimmed build.
- No `M30LTE`, Exynos 7904 / S5E7904, `m30lte`, SM-M305F hardware configuration;
  no GIC/PSCI/CPU/timer/memory/framebuffer/eMMC/touch/GPIO/key/clock/interrupt/
  reserved-memory + other M30 activation; no invented values.

### Source-patch verification results

- Original pinned `kernel-verify` FAIL hunk-label-only.
- Scratch `kernel-assemble` + filtered `0001` PASS; not `kernel-verify` PASS.
- `kernel-syntax-check` pinned FAIL; scratch `vm_bsd` corrected check PASS;
  not full upstream + not trimmed `kernel-syntax-check`.
- `make check` pinned FAIL `redmi-note-10-je`; not patched + board preserved.
- `m30lte` `boards.py check/show/gen`, `dtc` + structure checks + hardware
  classification + protection checks + generated board tables PASS on disposable
  full HakiOS + `m30lte`; no trimmed `m30lte` + Qualcomm-free build.
- `kernel-syntax-check`, `kernel-verify`, `make check`, `kernel-build` outputs
  are separate from `m30lte` + no diagnostic hidden.

## 5. Full scratch kernel build command + actual result

### Commands

```sh
# inside disposable Qualcomm registration-filtered HakiOS copy
git apply --check filtered-0001-build-refined.patch   # separate patch test
# generated XNU + patches already assembled; full scratch HakiOS + filtered 0001

cd disposable-registration-filtered-hakios

DARWIN_SDK=.../iPhoneOS16.5.sdk \
TOOLCHAIN=llvm \
XNU_CLANG_DIR=/usr/bin \
XNU_SRC=.../qualcomm-free-xnu \
XNUDEPS=.../qualcomm-free-xnu-deps \
MACHINE_CONFIG=BCM2837 \
KERNEL_CONFIG=DEVELOPMENT \
ARCH_CONFIG=ARM64 \
PYTHONDONTWRITEBYTECODE=1 \
./kernel/build.sh
```

Full linker run:

```sh
./kernel/build.sh -j1 'LDFLAGS_KERNEL_ONLY+=-Wl,--error-limit=0'
```

### Source acquisition + commit verification

XNU tag `xnu-12377.121.6`; commit `ac9718…`; HakiOS `e72c3ed…`; original
`0001` + `0002-0007` patches + `kernel/overlay` + `kernel/lib.sh`; no M30 patch;
no Qualcomm hardware + no source exclusion + no proprietary + no `m30lte`
board; no external `HAKIOS_OBJECTS`; no Wi-Fi `kernel/lx` object; no Qualcomm
firmware; no iOS rootfs. iPhoneOS `16.5` SDK + LLVM scratch dependencies +
HakiOS dependencies fetched only in scratch + removed.

### Patches applied

- `0001-build.patch` — **scratch filtered version**: only validated removal of
  30 explicitly Qualcomm registration lines; all non-Qualcomm preserved.
- `0002-platform-arm64.patch`
- `0003-iokit.patch`
- `0004-mach.patch`
- `0005-vm.patch`
- `0006-bsd-process.patch`
- `0007-vfs.patch`
- `kernel/overlay`
- **No** original HakiOS `0001` in full link test; filtered version only.
- **No** M30 patches + no Qualcomm removal patches beyond listed registration +
  no arbitrary stubs + no declaration + no `kextsymboltool` suppression change
  beyond pinned HakiOS patch already present.
- **No** Qualcomm source removal + no source + include rewiring + no Kconfig
  rewrite + no `drivers.c`, `apple8021`, `Mini*`, `loader_return`, `board`, `soc`,
  `Kconfig`, `MakeInc`, `board_table`, `kconfig`, or other patch edits.

### Configuration

- `MACHINE_CONFIG=BCM2837` (**generic ARM64 reference**, **not M30**)
- `KERNEL_CONFIG=DEVELOPMENT`
- `ARCH_CONFIG=ARM64`
- XNU `ARM64`, no PAC for `BCM2837`, `xnu-12377.121.6`
- `TOOLCHAIN=llvm`, `XNU_CLANG_DIR=/usr/bin`
- `XNU_ARCH=arm64`; `XNU_CPU_FLAGS` inherited pinned default unless
  overridden; no M30 CPU choice
- QEMU reference configuration separate + not run
- `m30lte` disabled + not added
- `MACHINE_CONFIG=BCM2837` doesn’t imply Qualcomm; pinned HakiOS BCM2837 uses
  non-Apple open + Qualcomm-inclusive source in pinned repo; scratch filtering
  not full Qualcomm exclusion.

### Compiler + linker

- `clang version 23.1.5`, target `x86_64-pc-linux-gnu` host + `arm64` XNU
  target, `clang++`
- `LLD 23.1.5`; **`ld64.lld`** Mach-O linker; `llvm-libtool-darwin`
- `llvm-nm`, `llvm-strip`; `mig`, `tcsh`, `unifdef`, generated XNU tools;
  `python3 3.14.10`; `git 2.56.1`
- HakiOS `kernel/host/llvm` `ld`, `libtool`, `place-kernel.py`, `xnu-clang`;
  not physical `ld64` + not Xcode/macOS Apple linker + no cctools
- No Cortex-A53 + Exynos 7904 + M30 CPU flags + no M30 machine
- Linker wrapper `clang++` + `ld64.lld`, `-Wl,--error-limit=0`
  passed via `LDFLAGS_KERNEL_ONLY+=...` in full linker test.

### Results

- Source acquisition + exact commit verification: **PASS** (Phase 4 + repeat).
- Patch application: **PASS for scratch `0001` + pinned remaining patches**;
  pinned `kernel-verify` itself FAIL hunk-label formatting; no permanent patch.
- Host dependency setup: **PASS in scratch** (iPhoneOS16.5 + LLVM + HakiOS
  deps); no permanent SDK/deps; no full Qualcomm-free dependency proof.
- Syntax: pinned FAIL; scratch `vm_bsd` PASS with `MACH_KERNEL_PRIVATE` +
  `CONFIG_SCHED_TIMESHARE_CORE` + correct `osfmk/kern/ast.h` inclusion;
  no permanent upstream + no trimmed full check. No `mach_ast` generated +
  no `mach_ast.h`; no `ast_t` added. No diagnostics suppressed.
- Kernel compilation: **PASS; final link FAIL**. No C/C++ compiler error lines;
  no incomplete type + no syntax error in full log. Build exited `2`. Initial
  truncated test + full `72` list recorded. No generated artifact retained.
- **First Qualcomm-related undefined symbol:** `_hakios_adreno_stop`, referenced
  from `osfmk/arm64/machine_routines.c`, `halt_all_cpus`, added by pinned
  `0002-platform-arm64`. Full list isn’t all Qualcomm; generic XNU KPI + VM +
  `kalloc` + `MiniIOSurface` + framebuffer + return-path + others remain.
- **Other missing HakiOS Qualcomm symbols** listed in complete 72-symbol table.
- Kernel artifact path: **none**; `mach.development.bcm2837` not retained; no
  failed partial output claimed as artifact.
- Artifact size: **none**; artifact SHA-256: **none**. No checksum invented.
- Warnings: latest full link log has no `warning:` lines; earlier pinned scratch
  had nonfatal `awk`, `egrep`, make jobserver, `SYMSETPLIST`,
  `kextsymboltool`, no C error; no linker failure called warning.
- Remaining errors: complete **72 unique undefined symbols**, `ld64.lld`
  `clang++` link failure; `kernel-verify`, `kernel-syntax`, `make check`, QEMU
  pinned failures; scratch `kernel-verify` + syntax observations; no hidden
  failure.

### Complete undefined symbols (72)

```text
_HakiosBatteryReport
_HakiosWLANStart
__Z18MiniIOSurfaceDrawnP13MiniIOSurfacey
_hakios_adreno_init
_hakios_adreno_minute
_hakios_adreno_quiesce
_hakios_adreno_stop
_hakios_adsp_apr
_hakios_adsp_apr_events
_hakios_adsp_fw_file
_hakios_adsp_fw_free
_hakios_adsp_init
_hakios_adsp_quiesce
_hakios_adsp_stop
_hakios_bt_uart_init
_hakios_bt_uart_quiesce
_hakios_bt_wcn6750_init
_hakios_bt_wcn6750_quiesce
_hakios_buttons_init
_hakios_buttons_power_down
_hakios_buttons_woke
_hakios_camera_init
_hakios_camera_quiesce
_hakios_cpufreq_hint
_hakios_cpufreq_init
_hakios_ddr_quiesce
_hakios_display_scan
_hakios_display_scan_start
_hakios_display_scan_video
_hakios_gpu_trim_all
_hakios_mic_quiesce
_hakios_mmio_watch
_hakios_mpss_init
_hakios_mpss_quiesce
_hakios_mpss_stop
_hakios_rtc_init
_hakios_scmi_perf_init
_hakios_scmi_perf_quiesce
_hakios_sta_ask_join
_hakios_sta_ask_leave
_hakios_sta_ask_power
_hakios_sta_ask_scan
_hakios_sta_channels
_hakios_sta_country
_hakios_sta_heard
_hakios_sta_join_by_darwin
_hakios_sta_powered
_hakios_sta_present
_hakios_sta_state
_hakios_thermal_init
_hakios_thermal_quiesce
_hakios_torch_init
_hakios_torch_quiesce
_hakios_ufs_close
_hakios_ufs_init
_hakios_ufs_quiesce
_hakios_ufs_report
_hakios_var_save_on_return
_hakios_wifi_file
_hakios_wifi_init
_hakios_wifi_quiesce
_hakios_wifi_stop
_kalloc_type_impl
_kfree_type_impl
_mach_vm_allocate
_mach_vm_deallocate
_mach_vm_map
_mach_vm_remap
_processor_exit
_vm_allocate
_vm_fault
_vm_map
```

## 6. QEMU results

**Phase 5B QEMU not run because Qualcomm-free compilation + linking didn’t
succeed.** No `m30lte` QEMU test. No sound / processor / SMP diagnosis claimed
from new Phase 5B evidence. No physical testing. No generated image.

### Separately recorded pinned results (not Qualcomm-free, not M30)

From Phase 4 + Phase 5A on disposable pinned HakiOS `BCM2837` QEMU `qemu-virt`,
XNU `12377.121.6`, QEMU UEFI + `qemu-system-aarch64`, output retained in
`VERIFICATION.md`, `PHASE5A_VERIFICATION.md`, `m30lte` not involved:

1. `qemu_boot_test`: **FAIL; `108 ok`, `2 FAIL`, `no panic`.**
   - `its second processor joins it`; expected `2 processors running`; `hw.ncpu`
     answered `2`; no proven cause.
   - `its sound device plays a tone of 440 Hz, through the virtio sound
     driver`; `tone_in_wav.py` rejected `sound.wav`. No actual measured Hz +
     duration retained; no test-harness vs kernel vs audio vs timing diagnosis
     invented.
2. `qemu_smp_test`: **FAIL; `8 ok`, `2 FAIL`, `no panic`.**
   - `all four processors start and run`; expected `all started: 4 processors
     running`; `hw.ncpu=4`, `hw.activecpu=4`; no proven cause.
   - `on one processor: it starts, and programs are told one`; expected `all
     started: 1 processor running`, `hw.ncpu=1`; no proven cause.
   - `nproc=2`; four-thread **speed** not judged on <4 hosts, but processor
     start failed; no root cause invented. No claim host `nproc` is cause.
   - No panic output + `threads`, `locks`, byte-locks, FIFO, kqueue, mapping,
     network, filesystem + other checks printed `ok`; no full pass.
3. `qemu_post_test`: **PASS; `34 of kernel's tests`, `1483 checks`, `0 failed`;
   first process starts.** Not total QEMU PASS + not M30.
4. `qemu_helpers_test`: **PASS**, `7`, incl `tone_in_wav`, `screen_shows_draw`;
   printed `ResourceWarning`s; checker test not actual QEMU 440Hz output.
   `tone_in_wav` requires 16-bit first-channel WAV + >0.5 s + `440 ± 2%`;
   no actual QEMU sound output diagnosis.
5. `make qemu` stopped at `qemu_boot_test`; `qemu_post`, `qemu_smp` separate.
   QEMU results separated boot + post + SMP + sound; full serial + QEMU logs in
   removed scratch + actual outputs summarized + no output invented.

### Remaining QEMU diagnosis

Capture full serial + QEMU `qemu.err` + `sound.wav`, `WAV` format + samples +
`tone_in_wav` measured output; test `qemu-kernel --cpus 1`, `--cpus 2`, `--cpus 4`
+ single + SMP + PSCI + GIC + timer + SGI + INTID + `CPU_ON`, `CPU_OFF` + which
core `all started` lines expected + actual; reproduce `440Hz` `tone`, `tone 440
1`, `virtio-sound`, `virtio-sound-pci`, `QEMU_AUDIODEV`, `wav`, rate + channel +
duration + generated `WAV`; distinguish test-harness limitation + kernel failure;
no root cause claimed. No QEMU + sound + processor + SMP check called passed.

## 7. `kernel-verify` hunk-header mismatch

**Reproduced.** `kernel-verify` says `0003-iokit.patch` isn’t what export
gives; `cmp` fails. Original committed + regenerated patch:

- `238` lines both
- `raw_equal=false`
- `hunk_header_normalized_equal=true` (after removing only trailing `@@`
  section labels; `@@` ranges + payload match)
- only `@@ -x,y +a,b @@` trailing context-label changes in `IOPMrootDomain.cpp`
  hunks; no source + patch-body + hunk-range + context + added + removed change
- actual `@@` lines + source shown in Phase 4 + Phase 5A + reproduced in
  Phase 5B disposable scratch.
- `payload_plus_ranges_equal=true`.
- Regenerated `@@` trailing labels include `static uint32_t gDarkWakeFlags...`,
  `IOPMrootDomain::start(...)`, `IOPMrootDomain::checkSystemSleepAllowed(...)`;
  committed hunks omit labels in those places. Other generated hunks already
  match. No generated `index` effect; HakiOS export strips `index`. No source
  content change.

**Supported verification configuration tested:** Git `2.56.1`, per-disposable
`X.git/info/attributes`, `*.cpp diff=nofunc`, `*.c`, `*.h`, etc.,
`git config diff.nofunc.xfuncname 'a^'`, run `kernel/assemble`, `kernel/export`,
`cmp`. **`xfuncname=a^` FAIL exact `cmp`; `payload_plus_ranges_equal=true`.**
It can remove generated trailing context + alter other hunks; no supported
configuration found in tested `a^`, per-file + per-hunk + `nofunc`. No patch
edit + no test weakening. Need reproduce generated output with matching Git /
HakiOS version + `git diff` `xfuncname` + attributes + config, or apply
hunk-header-normalized comparison + payload + `@@` range verification while
leaving patch unchanged; can’t claim `kernel-verify` PASS. Harmless formatting
isn’t silently called content drift + isn’t used to mark test pass.

## 8. `kernel-syntax-check` diagnosis

Pinned **FAIL**, `osfmk/arm64/vm_bsd.c`, `1 of 103`:

```text
incomplete definition of type 'struct thread'
undeclared identifier 'TH_OPT_VMPRIV'
incomplete definition of type 'struct task'
```

**Inspection + scratch tested fixes**, no permanent source + no arbitrary
declaration + no suppression:

- `struct thread`, `struct task`, `options`, `TH_OPT_VMPRIV`, `current_thread`,
  `current_task`, `task_shared_region_slide` exist in pinned XNU.
- `struct thread` + `TH_OPT_VMPRIV` + `options` need **`MACH_KERNEL_PRIVATE`**.
- `struct thread` definition `#ifdef MACH_KERNEL_PRIVATE`.
- `TH_OPT_VMPRIV`, `task_shared_region_slide`, `task` fields + `struct task`
  + `options` are in XNU `osfmk/kern`; `TH_OPT_VMPRIV=0x0004`.
- Pinned `kernel/syntax-check` defines `KERNEL`, `KERNEL_PRIVATE`,
  `XNU_KERNEL_PRIVATE`, `BSD_KERNEL_PRIVATE`, `PRIVATE`, scheduler + generated
  Kconfig + board + XNU includes + generated `mach_*`, but not
  **`MACH_KERNEL_PRIVATE`**, doesn’t select real generated + build headers,
  + creates empty `mach_*`, + filters output. Real pinned kernel compilation
  defines + uses real generated XNU + Apple + Darwin internals + scheduler +
  `MACH` config + generated `mach` headers.
- **No `mach_ast` / `mach_ast.h` generated in pinned syntax check, source, or
  real scratch kernel; not required.** Phase 5A `mach_ast` hypothesis corrected.
- `ast_t` is in `osfmk/kern/ast.h`, which itself includes `kern/thread.h`.
  `#include <kern/ast.h>` resolves `bsd/kern/ast.h`, not `osfmk/kern/ast.h`,
  due `X/bsd`, `X/osfmk`, `X/osfmk/libsa`, `X/libkern`, `X/iokit`, `X/pexpert`,
  `X/EXTERNAL_HEADERS`, `X/security`, `X/san/memory`, generated include order.
- In scratch `osfmk/arm64/vm_bsd.c`, include **`../kern/ast.h` before
  `kern/thread.h`** + `-DMACH_KERNEL_PRIVATE`; `ast_t` errors disappear.
  Next `sched_prim.h` `Enable at least one scheduler algorithm in
  osfmk/conf/MASTER.XXX`. Adding pinned generated + build
  **`CONFIG_SCHED_TIMESHARE_CORE=1`** + matching XNU scheduler config makes
  **only `vm_bsd.c` check PASS** (`1 file compiles; syntax + type + format;
  no files need real build; 0 skipped`).
- Correct ordering + generated headers + `MACH_KERNEL_PRIVATE` +
  `CONFIG_SCHED_TIMESHARE_CORE` is a scratch result, **not upstream `kernel-
  syntax-check.sh` PASS** + not full syntax + not Qualcomm-free. Need test all
  103 with real kernel generated headers + scheduler + machine config, no hiding
  errors. No `mach_ast`, no arbitrary `ast_t`, `struct thread`, `struct task`,
  `TH_OPT_VMPRIV`, or `CONFIG` inserted in permanent source.

## 9. `make check` / `redmi-note-10-je`

**FAIL reproduced; not weakened.**

```text
test_the_repository_names_no_phone
Expected directory names under arch/arm64/boot/dts/:
  README.md _template qemu-virt
Actual:
  README.md _template qemu-virt redmi-note-10-je
Ran 86 tests; FAILED (failures=1)
```

- `git ls-files`, `git show`, `find`, `git check-ignore`, pinned repo inspection
  confirm `arch/arm64/boot/dts/redmi-note-10-je/board.dts`,
  `arch/arm64/boot/dts/redmi-note-10-je/soc.dtsi`, + `README.md` are **tracked
  at pinned HakiOS commit `e72c3ed…`**, not generated scratch + not created by
  my test + not removed + not renamed. `git status` clean.
- Conflict is upstream test contradiction with upstream repo content at pinned
  repo + commit. `test_the_repository_names_no_phone` expects no phones +
  repo has Qualcomm `redmi-note-10-je`. No test patched + no board removed
  merely to pass. No `git rm`, `mv`, `checkout`, `reset`, `clean`, `rebase`.
- `lint`, `boards`, `kconfig`, `docs`, `m30lte`, `qemu-virt`, `_template`, +
  many other checks printed output + `ok` + `0 failed`; not total PASS. Full
  `make check` didn’t reach all checks after `boards_test`.
- `shellcheck` unavailable; `qemu-aarch64` + `aarch64-linux-gnu-gcc`
  unavailable; optional checks not called passed; `m30lte` `boards.py` tests +
  `dtc` separate. No test contradiction called actual kernel failure + no
  upstream contradiction called caused by me.
- Preserve upstream `redmi-note-10-je` + Qualcomm source + test + repo; no
  clean `make check` claim. Resolve upstream test vs repo in upstream review +
  separate Qualcomm-free source testing, without weakening test.

## 10. Syntax + unit + QEMU testing boundary

**Actual Phase 5B checks run:** patch checks + tree diff + assembly + scratch
kernel compilation + full scratch link + source + dependency scan + generated
board + `vm_bsd` scratch syntax + pinned `kernel-verify` + `kernel-syntax` +
`make check` + QEMU `qemu_helpers_test`, `boards_test`, `m30lte`. No test output
fabricated. **Not run** trimmed QEMU because compile/link + Qualcomm-free not
successful. Physical testing not run. No artifact + no checksum. No patch +
no test modified in references + no test result misrepresented.

### Scratch `kernel-syntax-check` output

```text
syntax-check.sh: ok: 1 files compile (syntax, types and formats); 0 need the real build (kernel-syntax-check.skip)
```
with disposable corrected include + `MACH_KERNEL_PRIVATE` + scheduler +
real generated XNU + not upstream; **no full upstream claim.**

### Scratch patch output

```text
git_apply_check=PASS
applied_result_matches_independently_constructed_expected_result=PASS
xwork_matches_independently_applied_expected_result=PASS
actual_different_files=['bsd/conf/files','iokit/conf/files']
added_lines_relative_to_full=[] other_changes=[] removed_line_count=30
kernel/assemble.sh + filtered 0001 + pinned 0002-0007 + overlay PASS
```
with refined list `removed-lines-refined`. **Patch transformation method
validated**, not full Qualcomm-free source + build validated.

## 11. Hardware status + unknowns

No M30 hardware fact added + no inherited value promoted. M30 remains
**non-bootable disabled skeleton**. `m30lte` target `SM-M305F`, `m30lte`,
Exynos 7904 / S5E7904, ARM64. No `m30lte` `features`, hardware node, register,
address, pin, clock, interrupt, memory, framebuffer, eMMC, touchscreen, GPIO,
key, GIC, PSCI, CPU topology, timer, reserved memory, cache, display, controller,
firmware, rootfs, matching Darwin userland, secure boot, recovery, bootloader,
or other driver activation. No hardware value invented.

**GIC/PSCI** unknown: GICv2 / GICv3, register + address + size + match +
D + CPU + redistributor, INTID + SGI + source + target + EOI + group + security
+ priority + secure world + per-CPU + `smc` / `hvc`, `CPU_ON`, `CPU_OFF`,
MPIDR + `reg` + topology + boot + cluster + reset + cache + power + entry +
context + rendezvous + firmware. No CPU + GIC + PSCI + secondary test.
**Timer** unknown source + CNT + CNTP + CNTV + frequency + epoch + INTID +
FIQ + IRQ + per-CPU + scheduler + secure + firmware + counter + tick.
**Memory** unknown base + total + bank + reserved + kernel + root + payload +
framebuffer + trust + `boot_args` + `mem_size` + page + VA + TTBR + MMU + cache
+ PAC + handoff + `phys_base`. No `mkadt` + inherited address used.
**Framebuffer** unknown address + reservation + size + width + height + stride
+ format + byte order + cache + scanout + panel + power + clock + reset +
pinmux + `DECON_F` + timing + output + logo + console. No physical logo test.
**eMMC/rootfs** unknown eMMC vs UFS + controller + address + registers +
version + FIFO + bus + DMA + timing + clocks + pads + power + reset + match +
commands + block + error + GPT + partition + offset + size + `darwin` + root +
authentication + rootfs + matching `12377.121.6` Darwin userland + signatures
+ trust + entitlements + `launchd`. No USERDATA + SYSTEM + RECOVERY + BOOT +
partition + image.
**Keys/touch** unknown ALIVE + GPIO + register + offset + pin + pinmux +
polarity + interrupt + keycodes + power + key + touch + controller + bus +
address + pin + reset + power + firmware + geometry + matching driver. No
touchscreen + key + key test. Other peripherals unknown + disabled. No
hardware fact promoted `UNVERIFIED`→`VERIFIED`; `UNKNOWN` + `UNVERIFIED` +
`VERIFIED` distinction retained. Authoritative SM-M305F + S5E7904 + vendor +
bootloader + live DT + hardware evidence + testing required.

## 12. Remaining blockers + evidence required

1. **Correctly trim + rewire Qualcomm.** Filter registration + remove confirmed
   Qualcomm + preserve generic + verify no Qualcomm source + proprietary +
   Qualcomm Kconfig + Make + patch + include + symbol dependency + `Kconfig`
   + `board`, `soc`, `drivers`, `apple8021`, `sound`, `audio`, `speaker`,
   `battery`, `backlight`, `bt_host`, `Board*`, `Mini*`, return-path + test
   link. No arbitrary stubs; no `hakios_adreno_stop` no-op unless real patch
   removes call + Qualcomm-free tests pass. No other donor hardware.
2. **Undefined symbol closure.** Resolve complete 72 with actual generic +
   Qualcomm source + KPI + VM + kalloc + MiniIOSurface + MiniIO +
   `loader_return` + `var_store` + libpthread + FireHose + generated XNU KPI
   dependencies. First blocker `_hakios_adreno_stop`, then Qualcomm +
   generic unresolved. `kextsymboltool` won’t solve source references.
3. **Upstream `kernel-verify`.** Reproduce hunk-header formatting in matching
   Git / HakiOS environment + `xfuncname` + attributes + patch generation;
   verify payload + range + no content difference. Keep committed `0003`. No
   test weakening + no patch edit just to pass. Reproduce + diagnose generated
   patch hunk label output + version + source + no silent patch.
4. **Upstream `kernel-syntax`.** Run full `kernel/syntax-check` with real
   generated XNU + machine + scheduler + `MACH_KERNEL_PRIVATE`, `ast_t`,
   correct `osfmk/kern/ast.h`, `kern/thread.h`, `kern/task.h`, `sched.h`,
   `sched_prim`, generated `mach`, `kconfig`, `BCM2837`, no skipped diagnostic;
   verify `vm_bsd` scratch result full run. No `mach_ast` hypothesis.
5. **`make check`.** Resolve upstream `test_the_repository_names_no_phone`
   + tracked `redmi-note-10-je` without deletion + test weakening; reproduce
   full run + `shellcheck`, `qemu-aarch64`, `aarch64-linux-gnu-gcc`; separate
   upstream contradiction + environment + actual build failures.
6. **QEMU.** Only after Qualcomm-free kernel compilation + link + artifact,
   run `make qemu`, `qemu_boot_test`, `qemu_post_test`, `qemu_smp_test` +
   sound checker + `tone_in_wav` + full serial + QEMU + WAV + SMP + processor
   + `440Hz` + `hw.ncpu`, `hw.activecpu`, `all started`, `CPU_ON`, `CPU_OFF`
   + `PSCI`, `GIC`, `timer`, `SGI`, `INTID`, `MPIDR`, `cpus`, `boot`, `SMP`;
   diagnose previous `108/2`, `8/2`, `34/1483`, + pinned sound + processor
   results only from measured evidence. No M30.
7. **Reproducible artifact.** Clean Qualcomm-free repo + pinned XNU + HakiOS
   + generated patch + dependency manifest + scratch + build + verify + syntax
   + test + artifact + `stat` + `sha256sum` + no SHA unless produced +
   `SHA-256`, size + path + warnings + no output claim. No promote partial.
8. **M30 evidence.** Before M30-specific patch + `m30lte` hardware + GIC +
   PSCI + CPU + timer + RAM + framebuffer + eMMC + touchscreen + GPIO + keys +
   clocks + interrupts + reserved memory + other M30 hardware, obtain
   authoritative SM-M305F + S5E7904 + Exynos 7904 + source + commit + exact
   register + address + pin + clock + interrupt + memory + firmware + matching
   Darwin `12377.121.6` + rootfs + secure + recovery + evidence. No invented
   value + no unverified enabling + no M30 claim + no physical test + no
   Apple logo + iOS + boot success.

## 13. Protection + safety verification

After cleanup verify:

- `old-main` HEAD `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`, tree
  `6f661edf4f75d45998f1fbbc3ba4f6de250c942c`, inventory checksum
  `8290439815b41be7d719575152516a15065702babf215c092a45f87aa8e044ac`, clean +
  no diff + no staged + no untracked + no source edit + read-only
- `old-main` remote `main` + `old-main` `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`
- references `hakios-xnu-kernel` `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`;
  `xnu-kernel-mtk-helio` `fa0e15fe6a991a0ec28157a934103c65b8f86038`;
  `hakios-sm7325` `43e09ef377f4f113d741ca5e029a0354889af34e`;
  `hakios-uefi` `93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c`; clean + original +
  only four + no scratch + no test output + no checkout + no change
- remote `main` + remote `old-main` unchanged `e5f4147…`; no other remote
  branch + tag + commit + history + visibility + content change; no push +
  no publish + no repo rename + no repo delete + no repo create
- no nested `.git`, `.orig`, `.rej`, `.tmp`, `.phase5b`, `.phase5a`, `.tmp`,
  `.deps`, `.logs`, `.m30-staging`, `.baseline`, generated artifact, generated
  image + generated kernel + generated rootfs + scratch in `new-m30`, `old-main`,
  `references`
- no generated `BOOT`, `BOOT` backup, `USERDATA`, `SYSTEM`, `RECOVERY`, disk,
  flash, `.img`, `.iso`, `.dtb`, `.bin`, `.apfs`, `.hfs`, `.dmg`, `.ipsw`,
  rootfs, `Boot` + `System` + `Recovery` output + device image in `new-m30`
- no phone connection + physical testing + `adb`, `fastboot`, `heimdall`,
  `odin`, `mtkclient`, `m30`, `reboot`, `recovery`, `flash`, `boot`, `BOOT`,
  `USERDATA`, `SYSTEM`, `RECOVERY`, partition reads/writes + image writing +
  physical image creation + installation + bootloader + secure + recovery
  changes. No `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` + no `checkout`,
  `reset`, `clean`, `rebase`, `merge`, `cherry-pick`, `restore`, `stash`,
  `commit`, `tag`, `branch`, `push`, `remote` change + no delete + no rename
  + no `old-main`, `main`, remote `old-main`, remote `main` modification.
- `m30lte`, `VERIFICATION`, `PHASE5A`, `PHASE5B`, `UPSTREAM`, `NOTICE`,
  `LICENSES`, `HARDWARE`, `README`, `soc.dtsi`, `board.dts`, `m30` + attribution
  intact. No M30 value invented.

### Physical + publication boundary

No physical-device interaction. No flashing + rebooting + recovery + restore +
partition access + image creation + installation + BOOT backup + BOOT + USERDATA
+ SYSTEM + RECOVERY. No push + publish. **Phase 5B source transformation +
diagnosis + report only; no physical + publication phases started.** No M30
hardware + iOS + Apple-logo success.
**Do not begin M30 hardware bring-up or publish changes.** Stopped at first
meaningful Qualcomm-free patch + Qualcomm + link + verification blocker, not
manufacturing success.
