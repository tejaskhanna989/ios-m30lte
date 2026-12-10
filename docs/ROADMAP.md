# Roadmap — first real XNU boot on Samsung Galaxy M30 (SM-M305F `m30lte`, Exynos 7904 / S5E7904)

Goal: boot our XNU-based OS (pinned HakiOS XNU-12377 + `m30lte` machine + verified ADT + root) on the
**physical** SM-M305F to first XNU execution, then later BSD/framebuffer/root. No QEMU/donor claims.
No physical operation without separate explicit authorization. Everything below inside `~/Projects/iOS-M30LTE`.
No pushes. `old-main/`, `references/`, protected partitions (BOOT itself until authorized, USERDATA,
SYSTEM, RECOVERY, modem, persist, backups) untouched; no BOOT backup; no flashing/rebooting/partition
access/format/erase/unlock/repartition; keep M30 hardware + touchscreen target; don't repeat old v68.

---

## Completed and independently verified

**Prior session, independently verified by re-reading + re-running checks this session:**
- cctools XNU-12377 `mach.development.bcm2837` kernel built; QEMU boot/smp/post/helpers suites green on
  pinned HakiOS + QEMU `BCM2837`/`qemu-virt`; not M30. ld64 path `cctools`, not lld-bootable claims.
  cctools duplicate `_mach_vm_remap`/`_mach_vm_map`/`_vm_map`/`_mach_vm_allocate`/`_mach_vm_deallocate`/
  `_vm_allocate` wrapper fix verified; `Private.arm64.exports` aliases; patches QF→core→WAV order; single
  `make check` contradiction documented not weakened. *(Not repeated this session beyond QEMU regression.)*
- `m30lte` loader board package source; `features = <>;`; `name=m30lte`, `soc=s5e7904`.
- Converter + loader + board + provenance + tests added + verified (see below); `memSize`,
  `loader_save_physical`, `watchdog` m30lte condition, converter `physbase` reconsidered (not emitted).

**This session changed (HakiOS loader repo + new-m30 + docs):**

HakiOS (`./`, branch `common`, my diffs atop pre-existing work; nothing committed):
- `arch/arm64/boot/src/payload.c` — `memsize` XNUP entry; `pi.memsize`. *(Earlier session: `adt`, `adt_size`,
  `physical_handoff`, `adt`, `physical`.)*
- `arch/arm64/boot/src/run.c` — physical `memSize`/`memSizeActual` from `pi.memsize` when `physical` +
  `memsize` + `memsize <= win_size - PANIC_LOG_RESERVE`; `loader_save_physical=physical`.
  *(Earlier session: physical branch, FB, cmdline, inserts `!physical`, ADT override, physical
  `jump_to_kernel`.)*
- `arch/arm64/boot/src/return.c` — `loader_save_physical`; conditional **GICv3 `ICC_PMR`, `ICC_IGRPEN1`,
  `ICC_BPR1` reads/restores skipped** when physical; **physical `jump_to_kernel` skips loader MMU/cache
  disable** *(earlier session).*
- `arch/arm64/boot/src/watchdog.c` — **Qualcomm Haven watchdog SMCs not called on `m30lte`** (or QEMU);
  `wdt_armed` false; no Samsung watchdog replacement.
- `arch/arm64/boot/src/platform.h` — `fb_width`, `fb_height`, `fb_stride`. *(Earlier.)*
- `tools/boards.py` — optional platform FB keys; loader output; schema. *(Earlier.)*
- `tools/mkxnup.py` *(new)* — **M30LTXNU → XNUP**, strict; `kernel`, `ramdisk`, `cmdline`, `adt`,
  `physical`, `memsize`; kernel Mach-O rebuild; no `physbase` forcing; `memSize` carry; overlap / truncated
  / malformed / overflowing / unsupported reject; original payload unmodified.
- `workbench/mkxnup_test.py` *(new)* + `workbench/run.sh`, `workbench/loader_test.c` checks; repo meta
  registration `MAINTAINERS`, `tools/README`, `workbench/README`; template `fb-width/height/stride`.
- `arch/arm64/boot/dts/_template/soc.dtsi`, `mkxnup` docs. *(Repo checks.)*

M30 port (`new-m30/`):
- `m30lte/board.dts` — `loader { fb-base=<0xec000000>; }`; `features=<>;`.
- `m30lte/soc.dtsi` — `platform { }`, `io-base`, `io-size`, `gic-dist`, `gic-redist`, `uart`, `ufs`,
  `cores`, `core-shift`, `psci`, `fb-width`, `fb-height`, `fb-stride`, corrected **GICv2 + GICC**,
  removed wrong `gic-redist-size`, provenance comments.
- `m30lte/PROVENANCE.md` — value + converter tables; **GICv2 + GICC not redistributor**; corrected
  `memSize`, `physbase`, `memsize`; classifications. Values remain HISTORICAL / DONOR-DERIVED / UNKNOWN /
  VERIFIED-for-old-chain-not-re-measured; no hardware constant promoted to verified M30.
- (Project-root) `docs/BOOT_PROCESS.md`, `docs/ROADMAP.md`.

**Builds and tests passed (offline; no physical; no claim):**
- `tools/boards.py check` repo + `m30lte` (`3 boards, 3 SoCs: ok`); repo-only ok; `tools/boards.py gen`;
  `platforms.h` has `platform_m30lte`; `platforms[]` includes it.
- `HAKIOS_DEVICES=new-m30 bash arch/arm64/boot/build.sh` `loader.efi` rebuilt; repo-only build ok; only
  warning placeholder iPhone identity → Darwin won't start; PE compile no warnings/errors.
- `workbench/mkxnup_test.py` **5 tests**; converter round trips; **real XNU `mach.development.bcm2837`
  (18,438,280 B, 10 kernel segments + zero-fill, chained-fixup-free)** + real old-main `mkpayload` +
  synthetic ADT/cmdline → M30LTXNU → XNUP; **kernel byte-identical**; **`kernel_layout=1`**; `cmdline`;
  `adt`; `physical`; `memsize`; `ramdisk`; negative malformed/truncated/overlap/overflow; `image.payload_
  entries`. 
- `workbench/loader_test.c` `payload`, `packed_payload`, `payload_damaged_ones`, `kernel_checked`, full
  scenario scan; `payload` checks `adt`, `physical`, `memsize`, `physbase`, `cmdline`, `kernel`, `usb`.
- `workbench/image_test.py`, `mkboot_test.py`, `boards_test.py`, `maintainers_test.py`, `tools_test.py`;
  `tools/lint.sh`, `check-links`, component checks. 
- **QEMU regression in my edited repo** `workbench/qemu_boot_test.sh` (+ separate `run-qemu-suite.sh`
  on pinned repo) **green**; `loader_save_physical` false on QEMU; `memSize` unchanged when `memsize=0`;
  m30lte watchdog condition not affecting QEMU; **not M30 evidence.**
- Repo `tools_test.py` etc. **Known pre-existing baseline failures, not mine, not weakened:** `boards_test
  test_the_repository_names_no_phone` (`redmi-note-10-je` in checkout; baseline fails on clean `HEAD`);
  pinned `make check` `redmi-note-10-je` contradiction noted earlier; `shellcheck` not installed; repo
  boards check passes. 

## Remaining blockers (ordered by distance to first XNU execution; nothing invented)

### B0. Can Samsung S-Boot reach *anything* custom at all?
- **S-Boot / Samsung trust verification** rejects custom BOOT in preserved physical test; `pit_check_
  signature`, `Verify_Signature_With_Signingtype`, `SEAndroid MAGIC failure`, reset recovery; `device_locked
  : 0` does not remove verification; `Warranty Bit Set` in that log; **no documented no-write authorized
  RAM-boot route**; no per-board UEFI/U-Boot; no proof S-Boot can start U-Boot, Silicium, or new shim;
  conflicting preserved screen evidence recorded, not reconciled. **Single hardest blocker.**
- **Shim load address** conflicts preserved `0x10008000`, `kernel_addr=0x80080000`, `0x80080000`, shim
  linked `0x80080000`, BOOT `kernel` `0x80080000`, `PAYLOAD_OFFSET`, `KERNEL_OFFSET`, `BASE`, S-Boot
  `Starting kernel at 0x80080000`. Verified for historical shim test, not necessarily for XNUP chain.
- **Incoming EL** UNKNOWN; preserved shim handles EL1 + EL2→EL1; conflicting `start.S` comment says EL1
  + MMU/D-cache off + `x0=DTB`; physical corrected path starts XNU not new loader. Incoming EL at **XNU**
  vs incoming at **shim** vs incoming at **loader** distinguished; no current log.
- **Incoming MMU/cache** UNKNOWN exact SCTLR/TTBR/TCR/MAIR/CTR; S-Boot MMU on proven in one record;
  conflicting MMU/D-cache off comment; XNU reached `arm_init` MMU-on inside XNU but that doesn't show
  incoming state at shim; my `physical` choice preserves rather than disables MMU/caches; **not verified.**
- **Register args**: XNU `x0=boot_args` verified; old shim; **XNU reached, but exact incoming DTB/args for
  my chain UNKNOWN**; my converter does not affect shim→loader args; converter only makes XNUP. S-Boot→
  shim `x0=DTB` per preserved comment, not proven currently. x1..x29 etc at XNU verified by XNU contract
  as `arm_init(args)` only x0; not exhaustively logged.
- **Kexec hardboot (old scaffolding, not physical evidence):** `old-main/xnu_loader.c` kexec module +
  `kexec_loader.c` + `kexec_loader` ELF claim in-kernel `M30LTXNU` relocation + jump bypassing ABL
  verification, payload `/data/local/tmp/payload.bin`, pieces `vmaddr`,`vmsize`,`file_off`,`file_size`,
  `phys_base`,`virt_base`,`kernel_end`,`adt`,`mem_size`,`cmdline`. **NOTES has no physical kexec test;
  code has `entry_va`-not-`entry_pa`, no `boot_args`, no `x0`, no ADT, no `memSize`, no FB, no `cmdline`,
  no cache `ic iallu`, no `GIC`, no validation, no `XNUP`, kexec `mem` uses XNU VA;** relies on custom
  kexec-hardboot kernel + reserved PA + corrected shim + already-booted custom Android/TWRP root; S-Boot
  custom kernel blocker upstream remains. In-repo `xnu_loader.c` not patched (`old-main` read-only);
  no kexec-hardboot kernel source; cannot verify `CONFIG_KEXEC` on M30. **Reachable iff currently rooted
  custom kernel; not proven; source bugs enumerated.** 
- **Shim replacement**: no in-`old-main` changes; my bridge is proposal; cannot claim.

### B1. Real XNU kernel for M30
- `mach.development.m30lte` **now exists + builds**! Added **`M30LTE` XNU-12377 machine configuration**
  (`config/MASTER.arm64.m30lte`, `pexpert/pexpert/arm64/M30LTE.h`, `board_config`, `proc_reg`,
  `SUPPORTED_ARM64_MACHINE_CONFIGS`, `MACHINE_FLAGS_ARM64_M30LTE`, `ARM64_BOARD_CONFIG_M30LTE`,
  `options !CONFIG_CPU_COUNTERS`, KernelSupport filter). Output `BUILD/obj/mach.development.m30lte`;
  size ~18.4 MB; **0 undefined**; repo-level packaging findings (kernel `series` first-match routing; diffs merged into existing patches / repo `arch/arm64` adds); scratch `mach.development.m30lte` + `git apply` + build verified. 

- **`mach.development.bcm2837` ALSO still builds + QEMU regression.** `m30lte` runtime board +
  `mach.development.m30lte` machine config are distinct. 

- **Actual Exynos 7904 components implemented:** `GICv2` driver `osfmk/arm64/gic_v2_irq.c` (GIC-400 + CPU
  interface `GICC`, `GICD` offsets; reads `/arm-io/gic` `reg` GICD offset+size + GICC offset+size; `soc`;
  `reg[0..3]`; overflow checks; map; distributor + per-CPU init; `GICD_ISENABLER`/`ICENABLER`, `GICD_IPRIORITYR`
  + `ITARGETSR`, `GICD_SGIR`; `GICC_PMR`, `GICC_BPR`, `GICC_CTLR`, `GICC_IAR`, `GICC_EOIR`; `GIC_INTID_VTIMER`
  (27, historical not verified); `GIC_SGI_SIGNAL`; `GIC_SGI_STOP`; `GICD_ICPENDR`,`ICACTIVER`,`CPENDSGIR`;
  mask; quiesce; shutdown; sleep; `GIC_PRIORITY_*`; EOI; dispatch into XNU `rtclock_intr`, `cpu_signal_handler`,
  `psci_smp_stop_here`, `gic_mask`, SPI hook pending; `GICv2` signal + stop (SGI targeting hypothesis, MPIDR
  UNVERIFIED); **no GICv3 `ICC_*` `GICR_*`.** 
- **Conditional wiring:** `GENERIC_GIC_V2_IRQ`; `pe_init_fiq` `#elif`; `GenericARMPE::initCPU` + `signalCPU`;
  `psci_smp` GICv3→GICv2 aliases (`quiesce`, `cpu_shutdown`, `signal`, `signal_stop`, `sleep_enter`,
  `sleep_exit`); `GENERIC_PSCI_SMP` source enabled (**PSCI on M30 UNVERIFIED**); `HAS_GIC_V3=0`.
- **Pinned XNU checked:** GICv3-only before; historical XNU-8796 `0086`, `0114`, `0402`, `0403` GICv2
  reference read; **not** copying donor/A5XELTE/SWEET/BCM2837. 

- **ProcReg + build conditionals:** `MMU_I_CLINE`/`MMU_CLINE` 6 (historical, verified architecture; not
  hardware re-measured); `MAX_CPUS` 8 + `MAX_CPU_CLUSTERS` 2 **historical unverified**; `MPIDR_*` placeholders
  build-only **not** verified; `CPMU_PMC_COUNT` build-time placeholder; `CONFIG_CPU_COUNTERS` **0**; 
  `video_console` + `startup` conditionals for `M30LTE`, not BCM2837 substitution; `m30lte` proc reg not donor.

- **Not done / unknown hardware:** no verified GICv2 register block `/arm-io/gic`, `soc`, `reg`; GICD/GICC
  addresses `0x12301000` `0x12302000` historical not my invention; **timer `CNTFRQ`, INTID physical 26 +
  virtual 27 verification**; PSCI `PSCI_CPU_ON`, `PSCI_CPU_OFF`, `PSCI_AFFINITY_INFO`, `bootcpu`, `cpus`,
  `core_shift`, `MPIDR`, cluster, `Aff*`, PSCI method `smc`, PSCI version; **memory `memSize`, `mem_size`,
  `phys_base`, `kernel_end`, `top`, `machine`, ADT**; **framebuffer** `0xec000000`, `1080x2340`, stride
  `4320`; **eMMC `0x13500000` + rootfs + `rd=`**; **Exynos7904 drivers**, clock, pin, regulator, panel,
  reserved, cache/MMU policy; `machineType`,`bootFlags`,`Video`,`v_display`, `machine`, `identity`, `secure`,
  `CNTFRQ_EL0`, `memSizeActual`, `topOfKernelData`, `memory-map`, `CNTFRQ`. No value promoted.

### B2. Hardware: verified vs historical vs donor vs unknown (see PROVENANCE)
**VERIFIED for old chain, not re-measured on my chain / SM-M305F:** FB `0xec000000`, `1080`, `2340`,
stride `4320`, depth32, FB size `0x1400000`, FB region; `m30lte-fbcon`; GICv2 (not v3); GICD `0x12301000`,
GICC `0x12302000`, `0x12304000`, `0x12306000` historical; `0x12301000/0x1000`, `0x12302000/0x1000`,
`0x12304000/0x2000`, `0x12306000/0x2000`; timer INTID `27`, `26`, CNTFRQ `26 MHz` historical not
register-read; eMMC `0x13500000`, eMMC type; `0x13540000` conflict donor; `0x11cb0000`, GPA1; marker
`0x93fff100`, `M30LTE_BOOT_MPIDR=0x100`; CPU 8 = 2×A73 + 6×A53; `S5E7904`; `samsung,m30lte`,
`samsung,exynos7904`, chip-id `0x8015`, `SWEET`, `D22AP` conflict; `m30lte` identity; `M30LTXNU`. 
**Physical FB proof** `SWEET FB AppleCLCD 1080x2340 stride 4320 at 0xec000000`, `m30lte-fbcon`.
**DONOR-DERIVED:** all `SWEET`, A5XELTE, M20, Qualcomm (SM7325/SM4350 Redmi etc.), HakiOS QEMU, Apple
`D22AP`, donor `io_base`, etc. **UNKNOWN:** `io-base`, `io-size`, `core-shift`, `psci` actual, `uart`,
`ufs`, `memory`, `memSize`, `reserved-memory`, `clock`, `pin`, `GPIO`, `key`, `touch`, `touchscreen`,
`GIC` exact, `PSCI`, `CPU`, `timer`, `CNTFRQ_EL0`, `CNTFRQ`, `memory-map`, `dram-base`, `dram-size`
actual (historical `0x80000000`, `0x3d900000`, `0x3da00000`, `0x3d900000/0x3da00000` conflicts),
`phys_base`, `virt_base`, `kernel_end`, `top`, `kernel` placement actual, `machineType`, `bootFlags`,
FB `v_display`, cache policy, secure, `rootfs`, eMMC root, `rd=`, `memSize`, `memSizeActual`, iBoot
version actual, incoming regs, incoming MMU/cache, EL. **io window** provisional placeholder NOT an M30
value. **mmio/eMMC** not enabled. 

### B3. Loader mechanics needing physical resolution
- GICv2 actual loader driving; my `loader_save_physical` only avoids GICv3 `ICC` reads on `physical`;
  UEFI (Silicium/U-Boot) GICv2 handoff incoming state; `gic-dist`,`gic-redist`,`gic-redist-size`,
  `gic-redist-stride`, `core_shift`, `psci_hvc`, `timeout_scale`, `small_cores`, `uart`, `ufs` values.
- `memSize` actual `win_size`, `win_base`, `PANIC_LOG_RESERVE` margins, `topOfKernelData`, `kernel_end`,
  `adt`, `adt_off`, `adt_size`, `kernel_end`, `phys_base`, `virt_base`, `memSizeActual`, `mem_size`;
  `memsize` currently conditional `memsize <= win_size - PANIC_LOG_RESERVE`, no proof `win_size >=
  memsize`. 
- `memsize` vs payload `mem_size` source; corrected `m30lte-corrected.adt`; `memory-map`, `RAMDisk`;
  `rd=`, `rd=md0`, `rd=ufsroot0`, `rd=emmcroot0`, `cpus=1`, `bootcpu`, `keepsyms`, `debug`, `serial`;
  **historical hang at BSD root without `rd=`; cannot test root.**
- Display `PLAT` FB values; `v_display`, `-v`, `serial=3`, `debug=0x`, `serial-device`, console flush;
  FB panel init/cacheability/reserved region; display policy. 
- `physical` **MMU/cache decision** currently preserves rather than disables; XNU arm64 start.s expects
  incoming MMU/cache off in *stock* XNU; physical incoming actual unknown; if physical XNU requires
  MMU-off, `physical` flag should *disable*, not skip; cannot assert. 
- `kernel_live`, checkpoint, return, watchdog, `hc`, logging; my `wdt_arm` disables Qualcomm on m30lte but
  no replacement; Samsung watchdog needed.
- `other_cpu`, PSCI `PSCI_CPU_ON`, `PSCI_CPU_OFF`, `PSCI_AFFINITY_INFO`, `bootcpu`, `cpus`, `core_shift`,
  MPIDR, cluster; not verified; `cpus=1`. 
- `memsize`, `memSize` when `win_size` < `memsize`; fallback prints none; verify. 

### B4. OS-level (not first-XNU but next milestones)
- rootfs / launchd; old hang at IOFindBSDRoot; Darwin can't start with placeholder iPhone identity; real
  iPhone `identity.h` NOT used; real M30 root; no claim. 

## Dependency map (current → first XNU execution on SM-M305F)

```
Samsung S-Boot + secure/PIT checks          [B0 UNKNOWN/blocked; no authorized no-write path]
  → RAM-boot image (custom signed or alternate chain)   [S-Boot accept UNVERIFIED]
      → shim / U-Boot / Silicium UEFI      [no m30lte profile; shim addr/EL/MMU/cache UNKNOWN; replacement proposal]
          → loader.efi @ correct address   [XNUP converter + mkboot path ready; PAYLOAD@0xF0000000 reserve UNVERIFIED]
              → XNUP `physical` payload   [kernel M30 MISSING; adt real MISSING; memsize real MISSING; cmdline real MISSING]
                  → XNU `m30lte` kernel   [pinned XNU-12377 machine MISSING; old XNU-8796 patches not portable]
                      → ADT verified      [real m30lte ADT + memory + timer + GICv2 + FB + CPU; UNVERIFIED]
                          → boot_args     [memSize+video+DT+cmdline+top+phys+virt+...; mostly source; physical memSize added; verify]
                              → XNU arm_init (first XNU execution)   [OLD CHAIN reached on M30 history; MY CHAIN not; no claim]
```

## Single most important next technical step

**Establish any Samsung-approved authorized no-write temporary-boot route (or signed per-board shim /
U-Boot / Silicium UEFI packaging accepted by S-Boot) and, in parallel offline, port + verify an actual
`m30lte` XNU-12377 kernel + verified corrected ADT + `memSize`, converting its `M30LTXNU` payload with
`tools/mkxnup.py`.** The conversion, loader `physical`, `memSize`, GICv2-`ICC` avoidance, M30 watchdog
skip, M30 board package, and verification are ready; nothing short of (a) a reachable first instruction at
the shim/loader and (b) an M30 XNU `m30lte` kernel + ADT + memory-map that passes verification can bring
first XNU execution on the actual SM-M305F. Concretely, offline first: `mkxnup.py M30LTXNU XNUP` +
`mkboot.py`, verified `kernel_layout`, verified `memSize`, verified `adt`, `cmdline`, `memsize`, `physical`.

## Real-device test possible now? **No.**

No S-Boot custom route, no per-board UEFI/U-Boot, no M30 XNU `m30lte` kernel + ADT, no physical
authorization; preserved old-main physical XNU `m30lte` prints belong to an older XNU-8796 shim chain,
with preserved contradictory S-Boot rejection, and do not validate my XNUP chain. Any physical operation
would need separately authorized **RAM-boot (not flash)** first, with serial/framebuffer capture, **no
BOOT backup created**, no USERDATA/SYSTEM/RECOVERY/protected-partition changes, exactly what would happen
and why, rollback/recovery verified, one test.

## Remaining uncertainty

- S-Boot trust model; ABL/S-Boot wording conflicts; `device_locked`; secure-boot; PIT `BOOT` signature;
  `BOOT_PROTOCOL` absent. 
- `io`, `memory`, `reserved`, `GICv2`, `PSCI`, `CPU`, `timer`, `CNTFRQ`, `FB`, `eMMC`, `touch`, `pin`,
  `clock`, `interrupt`, `root`, `identity`, `secure`, `machine` values; io placeholder; core-shift; psci.
- `memSize`, `phys_base`, `mem_size`, `kernel_end`, `top`, `virt_base`, `adt`, `machineType`, `bootFlags`,
  `memSizeActual`, `topOfKernelData`, FB `v_display`, caches, MMU, EL, x0..x28 at entry, which incoming EL
  ran in old test, which physical shim was in memory in old test, contradiction in preserved v5 test,
  historical XNU version gap. 
- Physical first-XNU + full-OS claims: none.
