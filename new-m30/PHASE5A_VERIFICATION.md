# Phase 5A verification — Qualcomm-free XNU `12377.121.6` foundation attempt

## Final status

**Partial / blocked; success criterion not met.** No reproducible **Qualcomm-free**
XNU `12377.121.6` host-build foundation has been retained in `new-m30/`. No
Qualcomm-free kernel artifact was produced. What exists remains the Phase 4
independent disabled `m30lte` skeleton + XNU/HakiOS pin + attribution +
hardware ledger + verification. **Generic ARM64 compilation was previously
verified only on disposable untouched Qualcomm-inclusive pinned HakiOS; it is
not M30 configuration or Qualcomm-free proof.**

No `old-main/`, `references/`, remote `main`, or remote `old-main` modification.
No physical testing, BOOT, USERDATA, SYSTEM, RECOVERY, phone, partition, image,
recovery, flashing, rebooting, restoration, push, publication, Phase 5B, or
physical bring-up. No invented M30 hardware value. No original Apple-logo boot
stall diagnosis + no M30 boot claim.

## 1. Files created / modified under `new-m30/`

### Permanent in Phase 5A

- `PHASE5A_VERIFICATION.md` — this report.

### Reconfirmed permanent Phase 4 content (not replaced)

- `m30lte/board.dts`, `m30lte/soc.dtsi`
- `m30lte/README.md`, `m30lte/HARDWARE.md`
- `VERIFICATION.md`
- `UPSTREAM.md`, `NOTICE.md`, `LICENSES/other/APSL-2.0`, `LICENSES/preferred/MIT`
- Disabled `features = <>;`, no active M30 hardware, no inherited Qualcomm /
  MediaTek / A5XELTE / HEROLTE / SWEET / SM7325 / BCM2837 / other donor value.

### Temporary scratch created + removed

- `.phase5a-diagnose`
- `.phase5a-syntax-test`
- `.phase5a-qualcomm-free`
- `.phase5a-qualcomm-free-xnu`
- `.phase5a-qualcomm-free-assemble.log`
- `.phase5a-logs`
- `.tmp` scratch
- Other temporary scratch inside `.phase5a-*`
- No permanent source + build infrastructure addition, no patch, no generated
  kernel, rootfs, SDK, image, or artifact retained.

### Files changed in `old-main/`, `references/`, remote

None. No patch silently edited, no upstream checkout changed, no `old-main` /
`references` `checkout`, `reset`, `clean`, `rebase`, rename, delete, commit, or
branch creation. No `git push`.

## 2. Exact pins

### Apple XNU

- Source `https://github.com/apple-oss-distributions/xnu.git`
- Tag `xnu-12377.121.6`
- Commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`
- Source commit verification was performed in Phase 4 + relied on here;
  original XNU `xnu-12377.121.6` source tag + commit match pinned HakiOS
  `kernel/UPSTREAM`.
- Original `old-main` XNU `xnu-8796.141.3` commit
  `1b191cb58250d0705d8a51287127505aa4bc0789` was not reused.

### HakiOS

- Repository `https://github.com/oosexgang/hakios-xnu-kernel.git`
- Commit `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`
- XNU `xnu-12377.121.6`, XNU commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`
- Reference only; not modified; no full Qualcomm-free HakiOS fork was produced.
- Original `old-main` commit `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`;
  remote `main` + remote `old-main` unchanged.

### Target

- Samsung Galaxy M30 SM-M305F, `m30lte`, Exynos 7904 / S5E7904, ARM64
- Non-bootable disabled skeleton; no GIC / PSCI / CPU / timer / RAM /
  framebuffer / eMMC / touchscreen / GPIO / keys / clocks / interrupts /
  reserved-memory / driver activation; no invented hardware.

## 3. Qualcomm-free dependency + source audit

### Pinned HakiOS reality

Pinned HakiOS `kernel/patches/0001-build.patch` adds registration for many
Qualcomm-specific HakiOS drivers. `kernel/lib.sh` `OVERLAY_PLACES` would copy
`drivers/board`, `drivers/iokit`, includes, APFS/ramfs, architecture, security,
and crypto overlays. Full pinned HakiOS **is not Qualcomm-free**. Phase 4 tested
it as a **Qualcomm-inclusive** `BCM2837` baseline. Phase 5A did not claim that
successful compilation excludes Qualcomm.

Qualcomm-specific items to exclude include but are not limited to:

- SWEET; SM7325; SM7350; Qualcomm Snapdragon; `redmi-note-10-je`; `sm7325-device`;
  `xiaomi,sweet`; `qcom,kryo470`; Kryo470
- Adreno + BoardGPU + GPU + GMU + zap + Adreno register/address + drivers
- Qualcomm UFS + `ufs` + `ufshc` + UFS host + Qualcomm storage + partitions
- WCN6750 + WCN6855 + Bluetooth + Wi-Fi + `BoardWLAN` + `BoardBluetooth` +
  `apple80211` + `wlfw` + `sta` + `lx` + Qualcomm Wi-Fi DSP + Bluetooth firmware
- `BoardBattery`, Qualcomm PMIC + SPMI + PMIC battery + charger + key + RTC +
  power + regulator + voltage + `buttons-pmic`
- `adsp`, `mic`, `speaker`, `sound`, `audio`, `haptic`, `imu`, `torch`, `camera`,
  `mic`, `speaker`, Qualcomm audio DSP + firmware + `WCD938x`, `AW88261`,
  `AW86927`, `PM8350C`, camera `SM7325`, `PM8008`, `MIC` + `WCD`
- `adreno`, `adsp`, `apple80211`, `bt_*`, `camera`, `cell`, `cpufreq`, `ddr`,
  `fastrpc`, `ipa`, `loc`, `mpss`, `nas`, `qmi`, `qrtr`, `rpmh`, `scmi`,
  `smem`, `smmu`, `spmi`, `thermal`, `torch`, `ufs`, `wifi`, `wlfw`
- Qualcomm UEFI + Mu-Silicium + U-Boot Qualcomm profiles + firmware + DTB +
  board profiles + Qualcomm loader assumptions
- Qualcomm clocks + pinctrl + interrupts + addresses + registers + reserved
  memory + bus + power + reset + timing + secure-monitor + TrustZone + SCM +
  SMMU + RPMh + command DB + `soc_*` + `qcom_*`
- `hakios-sm7325` + `hakios-uefi` Qualcomm/U-Boot content (reference only)
- MediaTek `xnu-kernel-mtk-helio`, `MT6768`, `MSDC`, `Mali`, `CONNSYS`, `SCP`,
  `MT6358`, `TD4160`, `FocalTech`, `Infinix`, `x6826b`, MediaTek firmware +
  register + pin + address + profile
- A5XELTE, HEROLTE, SWEET donor hardware; BCM2837 device values; no donor
  address / register / pin / clock / interrupt / memory / hardware value
- Qualcomm / MediaTek userland + FairPlay / trust components introduced for
  other devices + proprietary Apple / vendor files; no iOS 16.7.16 XNU8796 root

### `m30lte` verification

- Active `m30lte` `board.dts`, `soc.dtsi` scan: no Qualcomm-specific hardware
  values, no Qualcomm match string, no Qualcomm register / address / pin / clock
  / interrupt / memory; no inherited Qualcomm-specific hardware support
- `m30lte features=<>`; `soc.dtsi` empty; `board.dts` has only `name`,
  `description`, `soc`, `features`
- HakiOS `boards.py check`, `show`, `gen` on disposable **full** HakiOS +
  `m30lte` passed in Phase 4; scratch removed
- `m30lte` board configuration alone is **not** Qualcomm-free XNU build evidence.

### Attempted trimmed scratch

A disposable scratch test was created to filter added Qualcomm-specific driver
registration lines from `0001-build.patch`. **No permanent patch was changed.**
It did not reach `kernel/assemble` because my generated hunk-count rewriting was
incorrect: `git apply` reported `corrupt patch at ...0001-build.patch:14`.
That is a blocker in my scratch patch transformation, **not** evidence that
upstream Qualcomm-free XNU can't build. I did not silently repair it. Other
Qualcomm source removal + custom driver rewiring was not completed. No trimmed
build + test tree retained. **This is the first blocker for this attempted
Qualcomm-free foundation.**

## 4. Phase 4 failures — reproduction + evidence-based diagnosis

### 4.1 `kernel/verify.sh`: generated `0003-iokit.patch` hunk headers

**Reproduced FAIL.** On clean disposable pinned HakiOS:

```sh
kernel/verify.sh
```

Failure `kernel/patches/0003-iokit.patch is not what an export ... gives; assemble, then export`.
Captured generated + committed patches in scratch. Committed + regenerated files
have 238 lines + identical payload + `@@` ranges; `raw_equal=false`;
**`hunk_header_normalized_equal=true`** when only trailing `@@` section labels
are removed. Regenerated hunks include `static uint32_t gDarkWakeFlags...`,
`IOPMrootDomain::start(...)`, `IOPMrootDomain::checkSystemSleepAllowed(...)`,
`IOPlatformExpertDevice::generatePlatformUUID`, `IOService::*`, `IOCopyPropertyCompatible`,
`IOFindBSDRoot`, `KernelConfigTables`, etc.; patch body + `@@` ranges unchanged.
**Diagnosis:** harmless generated hunk-header function-context / section-label
formatting difference, **not patch-content drift**. Because upstream verify uses
exact `cmp`, pinned `kernel/verify.sh` still fails at pinned commit / current
Git output. No patch edited. A Qualcomm-free rebuild must reproduce clean
patch application + export after upstream's verification environment / patch
regeneration is settled; hunk-label normalization can diagnose it but is not
claimed as upstream PASS.

### 4.2 `kernel/syntax-check.sh`: `osfmk/arm64/vm_bsd.c`

**Reproduced FAIL; 1 of 103 files.** Actual errors:

```text
osfmk/arm64/vm_bsd.c:18:26: error: incomplete definition of type 'struct thread'
osfmk/arm64/vm_bsd.c:18:38: error: use of undeclared identifier 'TH_OPT_VMPRIV'
osfmk/arm64/vm_bsd.c:27:23: error: incomplete definition of type 'struct task'
```

**Inspection:**

- `vm_bsd.c` includes `<kern/thread.h>`, `<kern/task.h>`, `<vm/vm_kern_xnu.h>`.
- `current_thread()`, `current_task()`, `options`, `TH_OPT_VMPRIV`,
  `task_shared_region_slide`, `struct thread`, `struct task` are present in XNU.
- `struct thread` definition in `osfmk/kern/thread.h` is `#ifdef MACH_KERNEL_PRIVATE`.
- `TH_OPT_VMPRIV` + `options` are in `struct thread`; `task_shared_region_slide`
  + `task_shared_region_slide` in `kern/task.h`.
- `kernel/syntax-check.sh` uses `-DKERNEL -DKERNEL_PRIVATE -DXNU_KERNEL_PRIVATE
  -DBSD_KERNEL_PRIVATE -DPRIVATE`, generated `mach_*.h`, generated board +
  Kconfig headers, XNU includes, + clang ARM64 Darwin target; it does **not**
  define `MACH_KERNEL_PRIVATE`, does not use build-generated `mach_ast`, and
  filters output to `error:`.
- **Scratch test:** adding only `-DMACH_KERNEL_PRIVATE` in a disposable copy
  changes failure to missing `ast_t`, requiring XNU generated/internal
  `mach_ast` / `kern/ast.h` include configuration. An attempted `#include
  <kern/ast.h>` resolves `bsd/kern/ast.h`, not `osfmk/kern/ast.h`, due include
  ordering; `mach_ast` placeholders made by `kernel/syntax-check.sh` are empty.
- **Diagnosis remains evidence-based, not a proven patch:** need correct
  internal include ordering + generated `mach_ast` + `MACH_KERNEL_PRIVATE` (or
  test using real kernel-generated headers) + run checks; no arbitrary `struct
  thread`, `struct task`, `ast_t`, or `TH_OPT_VMPRIV` declarations inserted.
- Separate **kernel compilation** passed in pinned Phase 4, which is evidence
  real kernel build configuration differs from standalone syntax-check; it does
  not make standalone check PASS.

### 4.3 `make check`: `test_the_repository_names_no_phone`

**Reproduced FAIL; other checks shown don't prove full success.** Full `make
check` stopped at `workbench/boards_test.py`; `boards_test` 86-test run +
repository checks show:

```text
test_the_repository_names_no_phone
Expected under arch/arm64/boot/dts/: ['README.md','_template','qemu-virt']
Actual:   ['README.md','_template','qemu-virt','redmi-note-10-je']
FAILED (failures=1)
```

- `git -C references/hakios-xnu-kernel ls-files` + `git show` confirm
  `arch/arm64/boot/dts/redmi-note-10-je/board.dts`,
  `arch/arm64/boot/dts/redmi-note-10-je/soc.dtsi`, + `README.md` are **tracked
  at pinned HakiOS commit `e72c3edd…`**; not created by tests + not removed.
- Conflict is **upstream test vs upstream repository content at pinned commit**.
- No board renamed, deleted, or test patched. Nothing removed merely to make
  test pass. No full claim from outputs printed before failure. `shellcheck`
  missing; `qemu-aarch64` + `aarch64-linux-gnu-gcc` missing + not called passed.
- `tools/boards.py check`, `kconfig`, `docs`, `lint`, `m30lte`, + many component
  tests printed `ok` in full run; insufficient for total PASS.

### 4.4 QEMU boot + SMP + sound + post-boot

Phase 4 reproduced on disposable pinned **Qualcomm-inclusive** `BCM2837` XNU
`12377.121.6`, QEMU `qemu-virt`, QEMU `virt` + `QEMU_EFI.fd`, `XNU_CLANG_DIR`,
`TOOLCHAIN=llvm`, `KERNEL=mach.development.bcm2837`. **No M30 QEMU test.** Full
QEMU on disposable copy was removed; outputs preserved in Phase 4 `VERIFICATION`
+ this report. Phase 5A independently re-ran `workbench/qemu_helpers_test.py`
(7 tests OK, incl. `tone_in_wav` checker); **that checker test is not actual
QEMU sound output**. Phase 5A did not claim QEMU root-cause proof.

#### `qemu_boot_test.sh` / `make qemu`

**`make qemu` FAIL**; it stopped at `qemu_boot_test` + didn't reach other two
tests in that invocation; `qemu_post` + `qemu_smp` run separately.

**`qemu_boot_test`: `108 ok`, `2 FAIL`, `no panic`.**

Failed:

1. `its second processor joins it`; expected `2 processors running`. `hw.ncpu`
   separately answered `2`; not all SMP checks passed. No proven cause.
2. `its sound device plays a tone of 440 Hz, through the virtio sound driver`.
   `workbench/tone_in_wav.py` rejected `sound.wav`. The checker requires:
   - 16-bit WAV + first channel;
   - non-silence + >0.5 seconds;
   - frequency `440 ± 2%`.
   It would print `tone_in_wav: X Hz for Y s (asked: 440 Hz)`; actual QEMU
   failure log was inside `qemu_boot_test` scratch + not retained, so actual
   detected Hz + duration cannot be recovered. **Separate investigation remains
   needed; no claim it is a sound hardware issue vs test harness / audio timing
   / no tone generated / empty WAV / wrong format.**
   `qemu_helpers_test` output shows synthetic `tone_in_wav` checks including
   rejected `499.5 Hz`, rejected `0.30 s`, accepted `439.5 Hz`; doesn't diagnose
   QEMU sound. No physical sound test. No root cause invented.
   Other boot checks incl. framebuffer, network, APFS/ramfs, launchd, shell,
   input, process + `no panic` printed `ok`; overall FAIL.
   `ResourceWarning`s from unrelated `screen_shows_draw` tests printed during
   `qemu_helpers_test`, not QEMU sound failure.

#### `qemu_smp_test.sh`

**FAIL; `8 ok`, `2 FAIL`, `no panic`.** Failed:

1. `all four processors start and run`; expected `all started: 4 processors
   running`. `hw.ncpu=4`, `hw.activecpu=4` printed; not every required check
   passed. No proven cause.
2. `on one processor: it starts, and programs are told one`; expected `all
   started: 1 processor running`, `hw.ncpu=1`. No proven cause.

Passed checks include `threads`, `locks`, byte-locks, FIFO, mask, dir-walk,
watch, mapping, datagram, `fsize`, kqueue + file + `no panic`, + one-processor
`threads`, `locks`. Host `nproc=2`. Test says four-thread **speed** needn't be
judged on <4 host processors, but processor-start checks failed. No claim host
processor count is root cause. Full serial logs inside `qemu_smp_test` scratch
removed; output checks + failures recorded.

#### `qemu_post_test.sh`

**PASS** independently; `34 of the kernel's tests, 1483 checks passed, 0
failed`; first process starts after tests. **Separate evidence, not full QEMU
PASS + not M30.**

### Successful evidence preserved separately

1. **LLVM BCM2837 kernel compilation** — `kernel/build.sh`, `TOOLCHAIN=llvm`,
   `XNU_CLANG_DIR=/usr/bin`, `DARWIN_SDK=iPhoneOS16.5`, `MACHINE_CONFIG=BCM2837`,
   `DEVELOPMENT`, ARM64, XNU `xnu-12377.121.6`, output `mach.development.bcm2837`
   (`DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837`); printed size
   **18,441,664 bytes**; linked with LLVM tools. Build output was removed;
   **no SHA-256 was computed + no artifact retained**. Non-fatal `awk`, `egrep`,
   make jobserver, `SYMSETPLIST`, `kextsymboltool` output noted; no C error.
   `TOOLCHAIN=llvm` printed that layout is a check not physical `ld64`; physical
   `ld64` unavailable. **Generic ARM64 `BCM2837`, not M30; Qualcomm-inclusive;
   not Qualcomm-free.**
2. **QEMU post-boot `qemu_post_test.sh` PASS** — `34`, `1483`, `0`; separate.
3. `m30lte` `boards.py check/show/gen` PASS on disposable full + `m30lte`;
   disabled no-hardware config; not Qualcomm-free XNU proof.
4. `m30lte` `dtc` forced syntax passed; strict standalone `dtc` root-name
   diagnostic; HakiOS `boards.py` passed; no hardware value.

## 5. Build commands + actual results

### Pinned Phase 4 verification (disposable full copy, outputs preserved + summarized)

```sh
kernel/verify.sh
kernel/syntax-check.sh
make check
```

Actual results `FAIL`, `FAIL`, `FAIL` respectively, exact evidence above.
No Phase 5A permanent modifications required. No silent patch repair.

### Pinned LLVM `BCM2837` kernel build (disposable, output removed)

```sh
cd /path/to/disposable-hakios-xnu-kernel

DARWIN_SDK=/path/to/iPhoneOS16.5.sdk \
TOOLCHAIN=llvm \
XNU_CLANG_DIR=/usr/bin \
XNU_SRC=/path/to/scratch/xnu-12377-hakios \
XNUDEPS=/path/to/scratch/xnu-12377-hakios-deps \
MACHINE_CONFIG=BCM2837 \
KERNEL_CONFIG=DEVELOPMENT \
ARCH_CONFIG=ARM64 \
./kernel/build.sh
```

Actual `PASS`, size **18,441,664 bytes**, output path `.../BUILD/obj/
mach.development.bcm2837` symlinked to `DEVELOPMENT_ARM64_BCM2837/
mach.development.bcm2837`, linked with LLVM. **No SHA-256**. **Generic ARM64
`BCM2837`, Qualcomm-inclusive, not M30, not Qualcomm-free.**

### QEMU commands

```sh
make qemu KERNEL=.../mach.development.bcm2837
workbench/qemu_post_test.sh .../mach.development.bcm2837
workbench/qemu_smp_test.sh .../mach.development.bcm2837
```

Actual `make qemu` FAIL; `qemu_boot_test` `108 ok / 2 FAIL`; `qemu_post`
PASS `34 / 1483 / 0`; `qemu_smp` `8 ok / 2 FAIL`; `no panic` in output shown;
failed checks listed. `qemu_post` separate PASS not overall QEMU. QEMU `virt`,
not `m30lte`. `QEMU_FIRMWARE=/usr/share/edk2/aarch64/QEMU_EFI.fd`. No sound /
SMP / processor root cause proven. No test output fabricated.

### Sound checker

```sh
python3 workbench/qemu_helpers_test.py
```

**PASS** 7 tests incl. `tone_in_wav` checker; `ResourceWarning` output printed;
actual QEMU `440 Hz` test separately failed + not diagnosed. This test does not
replace reproducing QEMU sound output.

### M30 + skeleton checks

```sh
python3 tools/boards.py check
python3 tools/boards.py show m30lte
python3 tools/boards.py gen ...
```

**PASS** on disposable full HakiOS + `m30lte` `features=<>`. `m30lte` +
`soc.dtsi` + `board.dts` no hardware. Structure scan + `dtc` + protection
checks passed in Phase 4 + Phase 5A scratch checks. No `m30lte` kernel.

### Attempted Qualcomm-free trimmed scratch

```sh
# scratch only; no permanent output
# filter Qualcomm added registration in scratch 0001-build.patch
kernel/assemble.sh ...
```

**FAIL before patch application.** `git apply` `corrupt patch at scratch-
0001-build.patch:14`, caused by scratch hunk-count recalculation. No patch
silently repaired. No generated Qualcomm-free kernel + no SHA-256. No claim
patch application + syntax + host + QEMU for trimmed final because it wasn't
built. **No `m30lte` compilation.**

## 6. Build artifact SHA-256

**None produced for Phase 5A; none retained.** No artifact path + SHA-256 can
be reported. Phase 4 printed size only; its output was removed + no checksum
was computed then. No checksum invented. No generated image / BOOT / USERDATA /
SYSTEM / RECOVERY content created. No device image.

## 7. Generic ARM64 versus M30-specific status

### Achieved

- **Pinned** XNU `xnu-12377.121.6` + commit verification inherited + rechecked
  + source + patch structure inspection.
- **Separate verification** of `kernel/verify`, `kernel/syntax-check`, `make
  check`, QEMU + sound checker + generated board checks with actual output.
- **Diagnosis** `kernel/verify` harmless hunk-header formatting + no patch
  content change.
- **Diagnosis** `vm_bsd.c` internal macro + include requirements + generated
  `mach_ast`, `MACH_KERNEL_PRIVATE`, `ast_t`, + conflicting `kern/ast.h`
  include resolution. No arbitrary declaration inserted.
- **Diagnosis** `test_the_repository_names_no_phone` contradiction with tracked
  `redmi-note-10-je`. No deletion.
- **Diagnosis** QEMU failures are reproduced but **not root-caused**; sound
  checker's own tests pass but actual QEMU 440 Hz output failed + wasn't retained.
- **Generic ARM64** `BCM2837` compilation `PASS` on pinned Qualcomm-inclusive
  HakiOS + QEMU post `PASS`; **no Qualcomm-free artifact**; full QEMU `FAIL`.
- **M30** `m30lte` `SM-M305F`, `Exynos 7904 / S5E7904`, `m30lte`, ARM64
  **disabled + unconfigured + non-bootable**. No M30-specific machine +
  patch + drivers + `boot_args` + loader + memory + GIC + PSCI + timer + RAM +
  framebuffer + storage + matching Darwin userland + iOS.
- **Not** Genuine M30 native iOS; **not** actual M30 support; **not** generic
  Qualcomm-free + M30 combination; **not** Apple logo / iOS / boot success.

### Required before any claim

A separate **minimal Qualcomm-free HakiOS derivative** must remove Qualcomm
registration + sources + dependencies, preserve `xnu-12377.121.6`, test patch
application + verify + generated board checks + syntax + host + QEMU, + SHA256.
Then actual SM-M305F / S5E7904 evidence can justify any `m30lte` change.
**No hardware driver should be activated while `features=<>`.**

## 8. Remaining hardware unknowns

No new hardware fact was promoted. See `m30lte/HARDWARE.md`. Unknown /
unverified includes **GIC** version + registers + D + CPU-interface +
redistributor + address + size + match + group + security + priority + EOI +
SGI + secure-world + per-CPU; **PSCI** `smc` / `hvc` + calls + version +
implementation + CPU `reg` / MPIDR + topology + boot + cluster + reset + cache
+ power + entry + context + rendezvous + `CPU_ON` + `CPU_OFF`; **CPU**
model + count + boot + clusters + frequency + power + idle; **timer** + counter
+ INTID + frequency + epoch + source + routing + FIQ / IRQ; **RAM** + reserved +
bank + total + kernel + root + framebuffer + trust + payload + `boot_args`;
**paging** + page + VA + TTBR + cache + MMU + PAC + handoff; **framebuffer**
address + reserved + size + geometry + stride + format + byte-order + cache +
scanout + panel + clocks + reset + pinmux + power + `DECON_F` + timing +
console + output + logo; **eMMC** vs UFS + controller + address + register +
version + FIFO + bus + DMA + timing + clocks + pads + power + reset + match +
command + block + error + GPT + partition + offsets + size + `darwin` + root +
authentication + rootfs + matching userland; **ALIVE** + keys + GPIO + pinmux +
offset + interrupt + keycodes + polarity + power; **touchscreen** + GPIO +
controller + bus + address + pin + interrupt + reset + power + firmware +
geometry + matching driver; **Samsung secure boot** + recovery + bootloader +
RAM-boot + restore; other M30 peripherals; authoritative M30 device tree +
vendor kernel + bootloader + physical inspection + eventual hardware tests.

**VERIFIED** target identity only where supported by user + preserved M30 docs;
physical revision not checked. **UNVERIFIED** means plausible, not proven.
**UNKNOWN** means insufficient evidence. No inherited comments or donor values
promoted. **Search preserved `old-main` + `references` + `m30lte` docs found no
authoritative SM-M305F / S5E7904 register / address / pin / clock / interrupt /
memory / framebuffer / eMMC / GIC / PSCI evidence sufficient to enable a
driver.** No invented value.

## 9. Final protection

Verified after scratch cleanup:

- `old-main` HEAD `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`, tree
  `6f661edf4f75d45998f1fbbc3ba4f6de250c942c`, original inventory checksum
  `8290439815b41be7d719575152516a15065702babf215c092a45f87aa8e044ac`, clean +
  read-only, no diff, no staged + untracked
- All `references/` entries **unchanged**; exactly four repositories; clean;
  original commits intact; no test output artifacts; no nested `.git` changes
  in `new-m30`
- Four references remain `hakios-xnu-kernel`, `xnu-kernel-mtk-helio`,
  `hakios-sm7325`, `hakios-uefi`
- `hakios-xnu-kernel` commit `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`
- `xnu-kernel-mtk-helio` commit `fa0e15fe6a991a0ec28157a934103c65b8f86038`
- `hakios-sm7325` commit `43e09ef377f4f113d741ca5e029a0354889af34e`
- `hakios-uefi` commit `93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c`
- Remote `main` `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`
- Remote `old-main` `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`
- No `new-m30` nested `.git`, `.orig`, `.rej`, `.tmp`, `.baseline`, `.phase5a*`,
  `.phase5a-qualcomm-free*`, `.phase5a-diagnose`, `.phase5a-syntax-test`,
  generated kernel, generated image, rootfs, SDK, scratch, patch reject
- No image created / installed / accessed. No BOOT backup. No USERDATA, SYSTEM,
  RECOVERY, partition, image, phone, recovery, physical, flash, reboot, restore,
  bootloader, or secure-boot action. No push / publication / Phase 5B.

## Next meaningful blocker

Construct a **valid minimal Qualcomm-free patch transformation**, rather than
rewriting hunk counts ad hoc. First preserve hunk bodies + apply only added
registration-line removals, let Git / HakiOS recalc + re-export in scratch;
then verify `kernel/assemble`, `kernel/verify`, filtered source scan,
`kernel/syntax-check`, `kernel/build`, host + QEMU. Resolve pinned `kernel/
verify` hunk-label mismatch + `vm_bsd.c` generated/internal headers + `make
check` `redmi-note-10-je` conflict + QEMU processor + sound + SMP separately,
with actual logs. First **Qualcomm-free + syntax + kernel + test + artifact
SHA-256** result must precede any M30 hardware patch; no hardware values can
be inferred. **Phase 5B not started.**
