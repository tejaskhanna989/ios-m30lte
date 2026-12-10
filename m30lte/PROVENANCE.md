# Provenance of the M30 (SM-M305F) hardware constants — the physical handoff

Every hardware constant the old M30LTXNU chain put in the payload, the shim, the board
macros and the boot arguments has a provenance here, so that nothing moves from
"verified on M30" to "donor value" by accident. The classification of a constant is
**not** its use in this port: a value may be VERIFIED for the old M30 chain and still be
a donor-derived value for the new-m30 handoff until it is re-measured on the SM-M305F.

## Classification legend

- **VERIFIED** — backed by authoritative M30 evidence for this exact device
  (live M30 device tree + vendor kernel + bootloader evidence, preserved physical M30
  source documentation, or an actual M30 inspection/boot), not inferred from another phone.
- **HISTORICAL** — from M30 code that is preserved but was not independently verified for
  the physical device (the shim, the packer, the patches), or from that chain's own notes.
- **DONOR-DERIVED** — from a donor device (M20/SWEET/Qualcomm/MediaTek/...), carried over
  into M30 code, pending re-verification for the M30.
- **UNKNOWN** — no evidence at all; the constant must not be invented.

## Physical handoff / entry contract (old M30LTXNU chain, traced 2026-12-09)

| Constant | Value | Classification | Evidence |
|---|---|---|---|
| Payload magic | `M30LTXNU` | VERIFIED (chain-internal) | old-main `tools/mkpayload.py`, `xnu_loader.c` |
| Payload header size / segment-table offset | 0x2a8 (`_Static_assert` in `shim/loader.c`) | HISTORICAL | old-main `shim/loader.c` |
| Kernel `virtBase` / `KERNEL_LINK_OFFSET` | `0xfffffff004000000` / `0x03000000` | VERIFIED (HakiOS loader design) | new-m30 loader `src/conventions.h`, `src/xnu.h` |
| XNU kernel entry (LC_UNIXTHREAD pc) | `0xfffffff007427488` → PA `0x81427488` | VERIFIED (from the linked image) | old-main `NOTES.md`, `tools/mkpayload.py` |
| Shim load address | `0x10008000` (BOOT.img header) / linked at `0x80080000` (physically proven candidate) | UNKNOWN — the two did not reconcile | old-main `NOTES.md`, `shim/shim.ld`, candidates |
| Incoming exception level at XNU entry | — | UNKNOWN (blocker) | old-main `NOTES.md` ("no CurrentEL handling on main's shim"; proven candidates installed EL2→EL1 state themselves) |
| MMU / cache state at XNU entry | — | UNKNOWN (blocker) | old-main `NOTES.md` ("MMU/cache state at entry UNKNOWN"); shim took the state from the bootloader |
| Register arguments at XNU entry | x0 = boot_args PA (then x1.. = log/length/reason per return convention) | HISTORICAL (shim) / VERIFIED (loader) | old-main `shim/shim.c`, new-m30 loader `src/return.c` |
| Boot-args revision / version | 2 / 2 | HISTORICAL (shim) / VERIFIED (loader) | old-main `shim/shim.c`, new-m30 loader `src/run.c` |
| Old boot-args size / command line | 736 B / 608 B | HISTORICAL | old-main `shim/loader.c` (`_Static_assert`s) |
| New loader boot-args size / command line | 1112 B / 1024 B | VERIFIED (HakiOS design, `src/xnu.h`) | new-m30 loader `src/xnu.h` |

## M30 machine constants (old-main M30 patches, shim device config, NOTES)

| Constant | Value | Classification | Evidence |
|---|---|---|---|
| Board / SoC identity | `M30LTE=1`, SoC Exynos 7904 / S5E7904, `SWEET=1` | DONOR-derived for `SWEET`, VERIFIED for `M30LTE` | old-main `xnu/patches-minimal/0402-m30lte-board-config-header.patch` |
| GIC version | GICv2 (Distributor + CPU interface), `HAS_GIC_V3=0` | VERIFIED (M30 patch + XNU) | `0402-…`, `0086 pe_init_fiq`, old-main GIC audit |
| GIC Distributor / CPU interface | **GICv2**: GICD `0x12301000` +`0x1000`, GICC `0x12302000` +`0x1000`, `0x12304000` +`0x2000`, `0x12306000` +`0x2000`; **no GICv3 redistributor** | DONOR-derived / HISTORICAL, not re-measured | old-main `NOTES.md` GIC audit; `0402-…`, `0403-…`, shim `devices/m30lte.c` (shim `gicr_*` actually means GICC); `HAS_GIC_V3=0` |
| ARM architected timer INTID | 27 | DONOR-derived (number) | `M30LTE_VTIMER_INTID`, `0402-…` |
| Framebuffer PA / geometry | `0xec000000`, 1080×2340, stride 4320, depth 32, MARKER `0x93fff100`, BLOCKS 5, DOT_PITCH 409 | DONOR-derived (PA/geometry) | `0403-m30lte-hardware-overrides.patch`, `shim/devices/m30lte.c` |
| eMMC controller PA | `0x13500000` | DONOR-derived | `0403-…`, `shim/devices/m30lte.c` |
| Boot core MPIDR | `0x100` | DONOR-derived (numbering) | `M30LTE_BOOT_MPIDR`, `0402-…` |
| Memory / A53 delta | PA `0x80000000`, size ~`0x3da00000`, `M30_ADT_KVA_DELTA` | DONOR-derived (banks) | old-main `NOTES.md`, `shim/devices/m30lte.c` |
| CPU topology (6×A53 + 2×A73) | — | DONOR-derived (naming) | old-main `devices/m30lte.c`, M20→M30 notes |

## Constants of the new-m30 handoff (the loader the physical path now has)

| Constant | Value | Classification | Evidence |
|---|---|---|---|
| Payload reservation / kernel VA / window | `0xF0000000` / `0xfffffff004000000` / 8 GB | VERIFIED (HakiOS loader design; QEMU-tested) | new-m30 loader `src/conventions.h`, `src/window.c` |
| Panic-log reserve | 1 MB at the top of the window | VERIFIED (HakiOS design) | new-m30 loader `src/run.c` |
| Physical handoff payload entry | `physical` | new, source-side only | new-m30 loader `src/payload.c`, `src/run.c`, `src/return.c` (this session) |

## The `m30lte` loader board package (`new-m30/m30lte/`, injected as a HAKIOS_DEVICES package into
`arch/arm64/boot/dts/m30lte/`, `tools/boards.py check`, `tools/boards.py gen`, loader `build.sh` all pass;
`platforms[]` gets `platform_m30lte`, `features = <>;`, nothing of the machine is started)

| Constant | Value | Classification | Evidence |
|---|---|---|---|
| Loader `fb-base` | `0xec000000` | DONOR-derived / HISTORICAL, not re-measured on SM-M305F | `M30LTE_FB_PA`, old-main `0402…`; shim `framebuffer@0xEC000000`; old `Video.v_baseAddr` `0xec000000`; old `0403…` |
| `fb-width` / `fb-height` / `fb-stride` | `1080` / `2340` / `4320` (depth 32) | DONOR-derived / HISTORICAL, not re-measured | `M30LTE_FB_WIDTH/HEIGHT/STRIDE`, `0403…`; shim `fb_w/fb_h/fb_stride`; old `Video`; `1080*4` |
| `io-base` / `io-size` | `0x11000000` / `0x04000000` | **UNKNOWN** — provisional nonzero placeholder only; no record in old-main has the window's bounds; loader uses no driver inside it; find real base+size on a real machine before any driver of this machine runs; **not an M30 value** | checked requirement in `tools/boards.py` ("[loader] needs io_base and io_size"); no M30 evidence found in old-main (shim device config has no IO window; XNU arm64 uses absolute addresses) |
| `gic-dist` / `gic-redist` | `0x12301000` / `0x12302000` | DONOR-derived / HISTORICAL, not re-measured; `gic-redist` holds **GICC** (CPU interface) address on GICv2, cannot make HakiOS (GICv3) drive GICv2; `gic-redist-size` not claimed | shim `gicd_base/gicr_base`; `0402…` `GICD_BASE`; old-main GIC audit (GICv2!) |
| `cores` / `core-shift` | `8` / `8` | `cores` DONOR-derived/HISTORICAL (2×A73 + 6×A53); `core-shift` **UNVERIFIED** (encoding of which bit of MPIDR holds the core number; only used for `bootcpu=`) | shim `nr_cpus`, `cluster0/1`; `M30LTE_BOOT_MPIDR` `0x100`; loader `src/run.c` `PLAT->core_shift` |
| `psci` | `"smc"` | DONOR-derived / HISTORICAL, not re-measured | shim `psci_*` (Samsung SMC calling convention, `0x84000000`, `0xc4000003`); `0x0065-sweet-smp-psci` |
| `uart` / `ufs` | `0` / `0` | chain-internal honesty: no PL011 in the old chain's record; old shim `has_ufs = 0` (eMMC); pending verification | shim `devices/m30lte.c`, `SWEET_FRAMEBUFFER_SERIAL_CONSOLE`, `0403…` eMMC `0x13500000` |

## The converter (`tools/mkxnup.py`, host-side, standalone): M30LTXNU → XNUP

Nothing of this section is a hardware value. The old payload's format is read and checked against
old-main `tools/mkpayload.py` (layout at 0x0..0x2a8: `M30LTXNU`, version 1, nsegs, `virt_base`,
`entry_va`, `adt_off`, `adt_size`, `kernel_end`, `phys_base`, `mem_size`, `cmdline[608]`, then
`nsegs × {vmaddr, vmsize, file_off, file_size}`); output entries mirror `arch/arm64/boot/src/payload.c`.

| M30LTXNU | XNUP |
|---|---|
| kernel pieces (one per Mach-O `LC_SEGMENT_64` piece; `vmsize`, `filesize`, `vmaddr`, `fileoff` in the kernel; `vmsize` may exceed `filesize`, which is zero fill; multiple kernel segments; `LC_UNIXTHREAD` pc preserved byte-for-byte) | `kernel`: full kernel Mach-O, pieces restored at in-file offsets; nothing invented; zero-fill/zero-padding left for the loader; entry address from `LC_UNIXTHREAD`, jumped to `entry_va + slide` with `slide = phys_base(actual) − virtBase` = PA as the old shim `entry_pa`, `virtBase` = loader `KERNEL_VIRT_BASE`, `physBase` = `phys_base` actual (loader-chosen; `physbase` NOT emitted — it would force claiming 8 GB); `phys_base` read + checked; pieces/segments checked truncated, inside-payload, `vmsize>0`, non-overlapping, arithmetic overflow, Mach-O, `__TEXT`, `nsegs`; malformed/overlapping/overflowing/truncated/unsupported refused, not repaired |
| ramdisk piece at kernel end | `ramdisk`, checked not overlapping (loader re-places it; `rd=md0`) |
| `cmdline[608]`, NUL-terminated | `cmdline` + NUL, checked it has an end |
| `adt_off` / `adt_size`, ADT blob in payload | `adt`, every byte carried; checked inside the payload |
| old handoff itself | `physical` `1`: `pi.physical_handoff`, `jump_to_kernel(..., physical=1)`, old shim shape; boot args filled as physical; loader-added command line not inserted; machine's own framebuffer when platform provides; `memSize`/`memSizeActual` = `pi.memsize` when physical + `memsize` given + no more than `win_size − PANIC_LOG_RESERVE`, else loader-window `win_size − PANIC_LOG_RESERVE`; `memsize` XNUP entry = old `mem_size` hex; `memSize` source now carried; `mem_size`, `kernel_end`, `virt_base`, `entry_va`, `version`, `nsegs`, `adt_off`, `adt_size` read + checked; `kernel_end` recomputed by loader; `virt_base` loader-fixed to `KERNEL_VIRT_BASE`; `version`==1; `nsegs` verified |

**Tests** (all synthetic; **not** real M30 evidence; no physical claim; no QEMU):
`workbench/mkxnup_test.py` (registered in `workbench/run.sh`): synthetic M30LTXNU payloads —
single segment; kernel + ramdisk; multi-segment `__TEXT`/`__DATA`(vmsize>filesize, zero fill)/`__KLD`;
ADT bytes; command line; round trip `M30LTXNU → XNUP →` read back by `tools/image.py` `payload_entries`
(the reader kept in step with the loader's `parse_payload`); output parsed by the **actual HakiOS
loader parser** (`workbench/loader_test.c`, scenario `payload`, incl. `kernel`, `cmdline`, `adt`,
`physical`, `memsize`, `physbase`, `forced_base`, `usb_mode`, `machine`-independent fields); negative tests: malformed magic, `version`, `nsegs`, truncated header /
segment table, `cmdline` without end, ADT out of range, segments past payload, overlaps, kernel not
Mach-O, `memsize` without end; arithmetic checked (payload `file_off + file_size`, `adt_off +
adt_size`, kernel `fileoff + filesize`, `vmaddr + vmsize`, `file_off + file_size`, size fields
64-bit; malformed/overflowing input refused).

## Unverified / pending physical validation (blockers, not guesses)

- The shim load address and the incoming EL/MMU/cache state at the XNU entry: **unknown**,
  still open against the physical device or preserved bootloader evidence.
- The M30 framebuffer, GIC, eMMC and CPU constants above are donor-derived or historical
  for the new-m30 handoff: they are used by the old chain and mirrored by the new physical
  branch, not re-measured on the SM-M305F.
- The `m30lte` loader board package **is** in `arch/arm64/boot/dts/m30lte/` (added); its `[loader]
  fb-base` + `platform { }` values are filled in per above; `[loader] fb-base`, `fb-width`,
  `fb-height`, `fb-stride`, `gic-*`, `cores`, `psci`, `fb-base`, display geometry are historical /
  donor-derived, `io-base`/`io-size`, `core-shift` unverified, nothing measured on the SM-M305F;
  nothing is enabled (`features = <>;`). The physical branch of the loader takes the machine's
  framebuffer from `struct platform` when the board provides it.

## Rule this table enforces

No constant moves from one classification to another without the evidence that justifies it;
nothing here enables a value, and no physical boot is claimed from any of these entries.


## Session: `mach.development.m30lte` + GICv2 (XNU-12377 source-level; no hardware claim)

**Build target.** Added `mach.development.m30lte` for pinned XNU-12377 + HakiOS `M30LTE` machine:
`config/MASTER.arm64.m30lte`, `pexpert/pexpert/arm64/M30LTE.h`, `board_config`, `proc_reg`, `pe_fiq`
(`pexpert/arm/pe_fiq.c`), `osfmk/arm64/gic_v2_irq.c`, `psci_smp`, `GenericARMPE`, `osfmk/conf`,
`pexpert`-path `Makefile`, `makedefs`, `startup`, `video_console`, `kernel/patches + repo `arch/arm64` (0008 as a name cannot claim files earlier patches own; see `kernel/patches/series` first-match)`.
`mach.development.m30lte` **builds** `BUILD/obj/mach.development.m30lte`, `nm -u` **0**;
**BCM2837 `mach.development.bcm2837` rebuilds + QEMU boot test passes; not M30.** Tests `m30lte_test`.

**What is verified (source-level only, NOT hardware):** `M30LTE` registration; GICv2 (not GICv3) source;
GIC-400 register **offsets**; real register reads/writes; `/arm-io/gic` `reg` read; `pe_arm_get_soc_base_phys`;
`soc + reg[0..3]`; distributor + per-CPU enable; `GICD_ISENABLER`, `ICENABLER`, `IPRIORITYR`, `ITARGETSR`,
`SGIR`, `ICPENDR`, `ICACTIVER`, `CPENDSGIR`, `GICC_PMR`, `GICC_BPR`, `CTLR`, `IAR`, `EOIR`; `rtclock_intr`;
`cpu_signal_handler`; `psci_smp_stop_here`; `gic_mask`; quiesce; shutdown; sleep; signal; stop; EOI; 
`GIC_INTID_VTIMER=27` **(historical, not verified on SM-M305F)**; `GIC_SGI_SIGNAL=0`, `GIC_SGI_STOP=1`
pinned HakiOS choice, not verified vs M30; `MMU_I_CLINE=6`, `MMU_CLINE=6`; `MAX_CPUS=8` **historical**;
`MAX_CPU_CLUSTERS=2` **historical**; PSCI **source** dispatch `GENERIC_PSCI_SMP`, PSCI hardware UNVERIFIED;
`CONFIG_CPU_COUNTERS=0`. **No invented** `io`,`mem`,`DRAM`,`memSize`,`mem_size`,`phys`,`kernel`,`FB`,`eMMC`,
`CNTFRQ`,`timer`,`interrupt`,`clock`,`pin`,`GIC address`,`machine`,`root`,`reserved`. `io-base/io-size`
remains loader-board provisional not M30. 

**What remains unverified / not implemented:** actual GICv2 base + size `/arm-io/gic`, `reg`, `soc`, cluster
layout; **GICD `0x12301000` + GICC `0x12302000`** are HISTORICAL from old-main not re-measured; GICv2
group assignment (Group0/1), `IGROUPR`, security `GICD_CTLR`, `AreNs`, `GICC_CTLR` flags, `BPR`, `PMR`
value vs XNU, `SGI` target encoding (Aff0/Aff1; cluster), `GICD_ITARGETSR` SPI CPU mask, `GICD_IPRIORITYR`
shared writes, `GICD_SGIR` filter, `CPENDSGIR` byte semantics, `SGI1` historical conflict, `IAR` bits
[12:10], spurious, masked PPI restore, SPI attach `gic_spi_handle`, `gic_v3_spi_*`, `GICD_IGROUPR`, 
`GICD_ICFGR`, `GICD_TYPER`, `GICD_IIDR`, extended SPIs, LPI, `GICC_APR`, `GICC_NSAPR`, `GICC_IIDR`,
`GICC_DIR`, `GICC_RPR`, `GICC_HPPIR`, `GICC_ABPR`, `GICC_AIAR`, `GICC_AEOIR`, `GICC_AHPPIR`; `SGI_STOP`
single-core behavior; `cpu_signal` physical id `Aff0`, `MPIDR` encoding + `core_shift`, `machineType`;
**timer** `CNTFRQ_EL0`, `CNTFRQ`, clock `26 MHz` historical, `CNTP`, `CNTV`, `CNTV_CTL`, `CNTV_CVAL`,
`CNTV_TVAL`, `CNTV_CTL_EL0`, physical INTID `26` historical + verify, rtclock rest, timer priority
`GIC_PRIORITY_*`, sleep `GIC_PRIORITY_SLEEP_*`, `hv_wdt_pet`, watchdog replacement; **PSCI** `PSCI_CPU_ON`,
`PSCI_CPU_OFF`, `PSCI_AFFINITY_INFO`, `PSCI_SLEEP`, `PSCI_SUSPEND`, `psci-method` `smc`, `PSCI_VERSION`,
`psci_hvc`, `PSCI_SUCCESS`, `psci_smp_start_cpu`, `psci_smp_cpu_running`, `psci_smp_cpu_off`,
`psci_smp_stop_*`, `psci_smp_sleep_boot_cpu`, `psci_smp_switch_off`, `cpus`, `bootcpu`, `cpus=1`, `cpumask`,
`cluster`, `core`; **CPU** `Cortex-A53`,`Cortex-A73`, `MPIDR`, `core_shift`, `MAX_CPU_CLUSTERS`,
`small_cores`, `cluster-type`, `E/P`, `A53/A73`, `CPU target`, `hw.board`, `machine`; **memory** `memSize`,
`memSizeActual`, `mem_size`, `physBase`, `virtBase`, `phys_base`, `kernel_end`, `top`, `topOfKernelData`,
`machine`, `ADT`, `m30lte-corrected.adt`, `/arm-io`, `memory-map`, `DRAM`, `dram-base`, `dram-size`,
`reserved`, `memory`, `memSize`, `memSizeActual`; **framebuffer** `0xec000000`, `1080`, `2340`, `4320`,
`v_display`, panel, cache, reserved, `SWEET FB`, `m30lte-fbcon`; **eMMC** `0x13500000`, rootfs, `rd=`,
`rd=md0`, `rd=emmcroot0`, `rd=ufsroot0`, `rootdev`, `mount`; **eMMC** eMMC itself; **FB** FB; 
**Exynos7904** drivers, `clock`, `pin`, `regulator`, `GPIO`, `key`, `touch`, `touchscreen`, `PMIC`, `UART`,
`PL011`, `UFS`, `storage`, `memory`, `reserved`, `secure`, `root`; `machineType`, `bootFlags`, `machine`,
`identity`, `iBoot`, `Video`. 

**Boot-path (Samsung reachability) unchanged:** no proven no-write SM-M305F loader reachability; kexec
scaffolding incomplete; S-Boot verification conflict preserved; incoming EL/MMU/cache/address unresolved;
old M30 chain XNU-8796 not XNU-12377; **no real M30 kernel + ADT + rootfs + verified hardware = no physical
claim.**
