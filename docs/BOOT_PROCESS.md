# Boot process — Samsung Galaxy M30 (SM-M305F, `m30lte`, Exynos 7904 / S5E7904)

Scope: first real XNU boot on the physical M30. Sources of truth in this repo are
`kernel/patches/`, `kernel/overlay/`, `arch/arm64/boot/`, `tools/mkxnup.py`, `xnu/`, `m30lte/`,
`uboot-m30lte/`, and `docs/`. Historical XNU-8796 M30LTXNU evidence and donor repositories are retained
in the old `~/Projects/m30lte-ios/` archive until separately reviewed and are not active sources.
Nothing here claims a physical boot; what is verified vs. historical vs. donor-derived vs. unknown is
cross-referenced to `m30lte/PROVENANCE.md`. **No device operation was performed.**

---

## 1. The loader actually present (HakiOS `arch/arm64/boot/loader.efi`)

Build: `HAKIOS_DEVICES=new-m30 bash arch/arm64/boot/build.sh` → `loader.efi`, `/subsystem:efi_application`,
entry `efi_main`, reproducible; placeholder iPhone identity when no iPhone `DeviceTree.bin` (Darwin then will
not start); `m30lte` board package (`new-m30/m30lte/`, injected as a device package into
`arch/arm64/boot/dts/m30lte/`); `tools/boards.py check` / `gen` produce `platforms[]` incl. `platform_m30lte`;
`features = <>;`. Loader itself is a UEFI application; it leaves UEFI resident.

### Entry / handoff contract (source-verified on HakiOS loader + QEMU; not physical on M30)

1. Something starts `loader.efi`. Under UEFI it is `efi_main(image, st)`.
2. A `XNUP` payload (`XNUP` magic `0x50554E58`, `u32 size`, `name[16] + u32 size + u32 reserved`, padded
   16-byte entries, empty-name terminator) is at `PAYLOAD_BASE = 0xF0000000`, within `PAYLOAD_MAX_SIZE = 64 MiB`.
   Entries read by `parse_payload`: `kernel`, `ramdisk`, `cmdline`, `checkpoint`, `physbase`, `rdres`, `identity`,
   `adt`, `physical`, `usb`, `memsize`; unknown entries passed over. `PAYLOAD_BASE` reservation `hakios-payload@f0000000`
   or equivalent in the firmware memory map is required. Payload `size` bounds every read; malformed/truncated
   payloads are rejected; `physical` sets `pi.physical_handoff`; `adt` carries an Apple device tree blob that
   overrides the loader-made one; `memsize` (hex) carries memory size; `physbase` can force `win_base` (but
   forces claiming up to 8 GB; converter does not emit it); `cmdline` is the payload's own.
3. Kernel `kernel` = a linked `mach_header_64` + `LC_SEGMENT_64`/`LC_UNIXTHREAD`; `kernel_layout` verifies
   everything; `vm_lo >= KERNEL_VIRT_BASE + KERNEL_LINK_OFFSET`. `KERNEL_VIRT_BASE=0xfffffff004000000`,
   `KERNEL_LINK_OFFSET=0x3000000`, `PAGE_SIZE_MAX=0x4000`, `BASE_ALIGN=0x200000`, `MAX_MEM_SIZE=8 GB -`
   window rules; `PANIC_LOG_RESERVE=1 MB`.
4. `choose_window` claims a contiguous 32 MB-aligned block up to 8 GB in UEFI conventional memory, keeping
   `0xF0000000..+64 MiB`, `LOW_DMA_SIZE`, etc. clear; `win_base`, `win_size`. `phys_base = win_base`;
   `slide = phys_base - KERNEL_VIRT_BASE`; `physBase = phys_base`; `virtBase = KERNEL_VIRT_BASE`.
   `forced_base` only from `physbase`.
5. Every kernel `LC_SEGMENT_64` piece: `memset(vmaddr + slide, 0, vmsize); memcpy(..., kernel + fileoff, filesize)`;
   vmsize > filesize zero fill; `fileoff + filesize`, `vmaddr + vmsize`, sizes checked.
6. `ramdisk` (if any): placed at `kern_hi`, `rd=md0` (not inserted when `physical`); `rd=` in payload wins.
7. Device tree: loader-made XNU ADT for QEMU-class machines; in `physical`, `pi.adt` replaces it at `dt_pa`,
   `deviceTreeP`, `deviceTreeLength`; `dt_pa`, `ba_pa`, `top`, `topOfKernelData`, room checked; `ba_pa` on a
   page; `ba` (XNU `struct boot_args`, 1112 B in this loader; old chain 736 B; `BOOT_LINE_LENGTH` 1024 vs 608)
   `memset` full page; `revision=version=2`; `machineType` 0; `memSize`/`memSizeActual` = `win_size - PANIC_LOG_RESERVE`;
   `physical` && `memsize` && `memsize <= win_size - PANIC_LOG_RESERVE` → `memSize = memSizeActual = memsize`.
8. Video: QEMU ramfb / GOP framebuffer; `physical` uses `PLAT->fb_base`, `PLAT->fb_width`, `PLAT->fb_height`,
   `PLAT->fb_stride`, `v_depth=32`, `v_display`, `-v`; **m30lte FB `0xec000000`, 1080×2340, stride 4320**
   (historical/donor, not re-measured); video only when the machine provides; `m30lte` board `fb-base`.
9. Command line: base `debug=0x8` (+`serial=3` if UART & none in payload); QEMU-only inserts `lowdma`, `cpus=1`,
   `rd=md0`, `hv_wdt_pet=1`, `ufs_shared_pa`, `battery_shared_pa`, ...; **`physical` keeps payload's own line
   only**; `cpus=`/`cpumask=`/`bootcpu=` in payload still honored by loader's `kernel_mpidr` logic but the
   old converter does not add; `bootcpu` uses `core_shift` (unverified on M30); overflow refused; length cap
   (BOOT_LINE_LENGTH-1).
10. Entry address `entry_va + slide` (= `entry_va + (phys_base - KERNEL_VIRT_BASE)` = PA); old shim `entry_pa`.
11. `jump_to_kernel(boot_args_pa, ...)` — actual signature `jump_to_kernel(uint64_t entry, uint64_t
    boot_args_pa, int physical)`. `x0 = boot_args_pa`; `br entry`. Caches: `dc cvac` stack; `flush_dcache`
    kernel/window; run.c flushes. Non-physical: disable `SCTLR.M`, `SCTLR.C`, `SCTLR.I`, `ic iallu`, `isb`,
    `dsb`. **`physical` (old handoff): MMU/cache disabling skipped; what the machine's bootloader left is kept;**
    DAIF masked. This choice is source-supported but **incoming MMU/cache state at entry is UNVERIFIED on M30.**
12. `loader_save_ctx` saves firmware context; `loader_return_stub` can return; on `physical` no **GICv3**
    `ICC_PMR`, `ICC_IGRPEN1`, `ICC_BPR1` reads/restores (`loader_save_physical`); **M30 has GICv2 + GICC,
    not GICv3;** loader relies on UEFI for interrupts; `loader_return_stub` restore of GICv3 regs also
    conditional. `other_cpu_return_stub` path (`kernel_mpidr != this_mpidr`) still has GICv3 accesses;
    not used by converter output; not verified. Conditional runtime flag; QEMU path unchanged.
13. **Watchdog:** HakiOS `watchdog.c` = Qualcomm Haven virtual watchdog SMCs `0x86000005..8`; disabled only
    when `PLAT == platform_qemu_virt` or board `m30lte`; `wdt_armed` then false; **no Qualcomm SMCs sent on
    m30lte; no Samsung watchdog replacement;** physical XNU would need machine watchdog policy. Historical
    old shim poked Samsung `0x10160000`, which was **removed as unsupported** in old-main physical candidates.
14. **GICv3-only loader vs M30 GICv2:** loader's `struct platform` says GICv3 `gic_dist`, `gic_redist`,
    `gic_redist_size`, `gic_redist_stride`; **GICv2 + GICC `0x12301000`/`0x12302000`, `0x12304000`,
    `0x12306000`, timer INTID 27 (historical), no redistributor;** my physical conditional only avoids
    reading GICv3 registers in `loader_save_ctx` when `physical`; **it does not implement GICv2 driving.**
15. `PSCI` only for `run_on_other_cpu`; `psci_hvc=0` on m30lte = SMC; **M30 PSCI not verified**; no use in
    converter output. 

---

## 2. Converter (`tools/mkxnup.py`, host-side, standalone): `M30LTXNU` → `XNUP`

**Source `M30LTXNU`** (old-main `tools/mkpayload.py`, version 1; `mkpayload`, `kexec_loader`, `xnu_loader`
context; old shim `8d74102` etc. read-only): `magic`, `version`, `nsegs`, `virt_base`, `entry_va`, `adt_off`,
`adt_size`, `kernel_end`, `phys_base`, `mem_size`, `cmdline[608]`, `nsegs × {vmaddr, vmsize, file_off,
file_size}`; pieces appended; `__TEXT`; per-piece `filesize`; `vmsize` ≥ `filesize`, zero fill; optional
ramdisk at kernel end; XNU chained-fixups applied; `entry_va` = `LC_UNIXTHREAD` pc; `phys_base`, `mem_size`.

**Rebuild kernel:** per `LC_SEGMENT_64`, pieces restored at in-file `fileoff`, `filesize`, `vmaddr`; in-file
padding left zero; `__TEXT` checked; `nsegs`, truncation, overlap, inside-payload, `vmsize`, `file_off`,
`file_size`, `vmaddr`, `vmsize`, `fileoff`, `filesize`, `ncmds`, `sizeofcmds`, arithmetic overflow,
malformed Mach-O, unsupported `version`, malformed `cmdline`, `adt`, `adt_off`, `adt_size`, `kernel_end`
checked; malformed refused, nothing repaired; original payload not modified.

**XNUP entries emitted:** `kernel`, `ramdisk`, `cmdline` + NUL, `adt`, `physical` `1`, `memsize` hex
(`mem_size`), ordering not semantic. **Not emitted:** `physbase` (converter does not force `win_base`; XNUP
has no physical-base field; old `phys_base` relocation semantics are satisfied by loader's `slide`, not by
forcing it); `checkpoint`, `identity`, `rdres`, `usb`. `virt_base`, `kernel_end`, `phys_base`, `mem_size`,
`entry_va`, `nsegs`, `version`, `adt_*`, `cmdline`, `ramdisk`, `kernel` read + checked; `memSize` conditional
fill in loader when `physical` + `memsize` + `memsize <= win_size - PANIC_LOG_RESERVE`, else loader-window.

**Entry translation checked:** `entry_va + slide` with `slide = phys_base(actual) - KERNEL_VIRT_BASE`; old
shim `pa_of_va_base = phys_base - virt_base`; old shim `entry_pa`; `physBase` actual. 

---

## 3. Old `M30LTXNU` chain (historical, read-only; NOT directly connectable to XNUP)

- `old-main/xnu_loader.c` kexec `M30LTXNU` scanner; `kexec_loader.c`; `tools/mkpayload.py` (XNU-8796
  `mkpayload`; chained-fixups; `adt_dram`; `ramdisk`); old shim (`shim_main`, `start.S`, `shim.ld`, `loader.c`,
  `device.h`, `devices/m30lte.c`, `mmu`, GIC, framebuffer; shim `0x80080000` + `kernel_addr 0x80080000`
  in preserved physical test; earlier conflicting `0x10008000`, `PAYLOAD_OFFSET 0x20000`, `KERNEL_OFFSET
  0x80000`; `0x10000000` etc.).
- Payload `memSize` etc.; segments; `adt` placement `kernel_end + pa_of_va_base`, `ba_pa = align16(adt_end,
  0x4000)`, `top = ba_pa + 0x4000`; `Revision=Version=2`, `machineType`; `CommandLine[608]`; `Video`
  `0xec000000` 1080×2340 stride 4320; `memSizeActual`; `mem_size`; `phys_base=0x80000000`; `virt_base`;
  `memory-map`. Final `x0=ba_pa`, `entry_pa`. Cache flush `dsb sy; ic iallu; dsb sy; isb`. 
- **Old shim cannot launch new loader.** `M30LTXNU` vs `XNUP`; old shim jumps XNU not `loader.efi`; old
  payload can't be used by XNUP loader unchanged; `mkxnup.py` converts payload format only, not a physical
  bridge. 
- **Old machine config** `0402-m30lte-board-config-header`, `0403-m30lte-hardware-overrides`, `0400`,
  `0401`, `0404`, `04xx`, `9998*`, `9999*`, `0086`, `0114`, `0403` target **XNU-8796**, not pinned
  XNU-12377; not applied; donor `SWEET`, `A5XELTE`, M20 etc. `m30lte` loader board ≠ XNU `m30lte` machine.
- Preserved physical history (old-main; verified prints/flash logs vs. contradictions; NOT repeated): v4/v5
  attempts; `shim_fixed.elf`; physical shim region byte-identical; `CurrentEL` dispatch EL1 + EL2→EL1; GICv2
  init; framebuffer trigger; XNU `arm_init`, `arm_init` MMU on, `device_tree.c` fixes, CPU fixes, platform
  match `samsung,m30lte`, corrected ADT, framebuffer console; BSD/MAC (`vnguard`); hang at BSD root, no
  `rd=`, no root device output; contradiction: S-Boot `pit_check_signature`/`Verify_Signature_With_Signingtype`
  rejected custom BOOT + reset in kmsg while corrected user-screen transcription showed XNU output on the
  same v5 test. **No physical success for launchd/full OS claimed.** 

---

## 4. Samsung boot-chain integration (investigation result)

- SM-M305F ships Samsung S-Boot + Samsung secure-boot/TIMA trusted-boot + PIT partition validation.
  Preserved physical logs show `Verify_Signature_With_Signingtype`, `pit_check_signature (BOOT) invalid`,
  `SEAndroid MAGIC failure`, `Warranty Bit Set`, reset to recovery, `device_locked : 0`. **Custom BOOT
  images were rejected before/at kernel handoff in that attempt; no independently authorized, proven
  no-write temporary boot procedure documented.** Same-attempt screen evidence conflicts; don't reconcile
  by claiming XNU. 
- Conflicting preserved `start.S` comments: `ABL enters at EL1, MMU/D-cache off, x0=DTB`, vs. shim
  `CurrentEL` dispatch (EL1 + EL2→EL1); NOTES says S-Boot MMU enabled in one proof; exact incoming EL,
  SCTLR/TTBR/TCR/MAIR/CTR, caches, CNTFRQ_EL0, load address for currently proposed chain **UNKNOWN**.
- **Supported HakiOS bridge 1 — Mu-Silicium `mkboot.py`:** stock bootloader → Silicium `BootShim.bin` →
  `SILICIUM_UEFI.fd` (Silicium UEFI; per-board build, vendor drivers, DTB; `uefi { }` FD base/size;
  Android boot image; `mkboot.py`; `PAYLOAD_BASE` reservation; XNUP `0xF0000000`; payload injection)
  → `loader.efi`. **No `m30lte` Silicium profile; M30 (Samsung Exynos7904) is not a Silicium Qualcomm /
  MediaTek target in references; per-board FD base/size/DTB UNKNOWN.**
- **Supported HakiOS bridge 2 — HakiOS-UEFI U-Boot** (`references/hakios-uefi`): stock bootloader RAM-boot
  Android boot image v1 → `BootShim`-equivalent U-Boot → `hakios load` + `hakios boot` → `bootefi`
  `loader.efi` + XNUP `@0xF0000000`; **HKUB** container `loader`,`payload`,`env`; per-board U-Boot profile
  `UBOOT_DEFCONFIG`, DTB, firmware; `CMD_BOOTEFI`, `EFI_LOADER`, `CMD_HAKIOS`, `EFI_HAKIOS_USB_DEVICE`,
  PSCI, DRAM reserved `hakios-payload@f0000000`, secure-boot permitting. **No `m30lte`/Samsung Exynos7904
  U-Boot profile; U-Boot upstream board for SM-M305F not established; RAM-boot acceptance not proven.**
- **Smallest viable bridge:** replace old `M30LTXNU` shim stage with new arm64 shim → `loader.efi`, convert
  payload `mkxnup.py`, build `m30lte` XNU machine, verified ADT + `memSize`, then test under whichever
  Samsung custom-image route an authorized no-write RAM-boot offers; OR port per-board **M30 HakiOS-U-Boot**
  profile. Converting old payload + old shim + old XNU-8796 image to XNUP does not by itself produce
  XNU-12377 `m30lte`. No in-scope safe software-only bridge for Samsung trust verification found.

---

### Kexec hardboot / in-kernel loader path (scaffolding found, not proven; investigation result)

- `old-main/xnu_loader.c` *(read-only; not mine)*: Linux **kernel module**, `module_init`, reads
  `/data/local/tmp/payload.bin` (`M30LTXNU`), prints `magic`, `version`, `nsegs`, `virt_base`, `entry_va`,
  `phys_base`, `mem_size`, `kernel_end`, per-seg `vmaddr`,`vmsize`,`file_off`,`file_size`; intends to
  relocate pieces to `phys_base + (vmaddr - virt_base)`; claims **"Runs from within Android/TWRP kernel,
  bypassing ABL signature verification."** `kexec_loader.c` *(separate syscall program)* uses
  `SYS_kexec_load`, `SYS_reboot(LINUX_REBOOT_CMD_KEXEC)`, segments `buf`,`bufsz`,`mem`,`memsz`; repo also
  has `kexec_loader` **ELF** binary. NOTES has no physical kexec test. 
- **A real kexec route would avoid S-Boot verification only because the shim runs after an already-booted
  custom kernel; it does not change Samsung's ability to boot that custom Android/TWRP kernel.**
  Requirements if device already runs custom Android/TWRP + root: `CONFIG_KEXEC`, **kexec-hardboot
  kernel patch**, reloadable kernel module, payload readable, no reset blocking, reserved contiguous
  RAM; corrected shim replacing bugs. Stock TWRP kernel can't be verified here.
- Known in-repo `xnu_loader` correctness gaps (not fixed; `old-main` read-only): `entry` = `hdr.entry_va`
  (VA) not `entry_pa = phys_base + (entry_va - virt_base)`; **no `boot_args` construction; no `x0` set;
  no ADT/boot-args placement; no `memSize`; no `machineType`; no `Video`; no `topOfKernelData`;
  `kernel_end`/`adt` placement not used; no `cmdline`; pieces only `file_size`, zero-fill attempted with
  wrong region; caches/MMU disable but no invalidate `ic iallu`; no `DSB/ISB`; SPAN bit only; no GIC;
  no verification of `version`, `nsegs`, `magic` beyond, `adt_off`, `adt_size`, `kernel_end`, `mem_size`,
  `phys_base`, `virt_base`, bounds, overlaps, overflows, incoming EL/MMU/cache; no `XNUP`**. `kexec_loader`
  `mem` should be PA + relocation + reserved PA, not XNU VA; `kexec_load` image type + arm64 kexec
  relocation + kernel `kexec-hardboot` requirements. `xnu_loader` would overwrite its own host kernel
  without reserved PA. **Corrected kexec shim remains concrete offline source work in `new-m30`, not
  physical proof.** 

## 5. Memory layout / `memSize` / kernel placement

- Kernel VA `KERNEL_VIRT_BASE=0xfffffff004000000`; `KERNEL_LINK_OFFSET=0x3000000`; `__TEXT` at
  `0xfffffff007000000`-class; `LC_UNIXTHREAD` `entry_va`; `slide=win_base - KERNEL_VIRT_BASE`;
  PA translation. Kernel can boot at loader-chosen `win_base`, not necessarily old `0x80000000`; real
  `win_size` chosen from firmware map; **physical `win_base`, `win_size`, actual `memSize`, kernel placement
  UNKNOWN on M30.**
- Old `phys_base=0x80000000`, `virt_base`, `kernel_end`, `mem_size` (shim `0x3da00000`, verified ADT
  `dram-base/size=0x80000000/0x3d900000` in some preserved records; `memory@80000000`; conflicting sizes
  in others), `boot_args` `memSize`, `memSizeActual`, `topOfKernelData`, `adt_pa`, `ba_pa`, `top`,
  `kernel_end`. `memSize` now from `memsize`, conditional as above; **not yet verified against real M30
  DRAM `dram-base/size`, reserved-memory, `kernel_end`, `top`, what XNU-12377 expects; not silently
  promoted.**

## 6. ADT / boot args validation status

- `mkxnup.py` carries `adt`, `cmdline`, `memsize`, `physical`, `kernel`, `ramdisk`. ADT bytes preserved;
  format conversion tested synthetic; **real corrected `m30lte-corrected.adt`, dram-base/size, chip-id,
  reserved-memory, cpu list, GICv2 nodes, memory-map, timer/clock, `CNTFRQ_EL0`, `memory-map` root disk,
  iBoot version, framebuffer node `m30lte-fbcon`, etc. UNVERIFIED for pinned XNU-12377 + `m30lte`;
  historical old corrected ADT belongs to XNU-8796 prints.** Boot args `machineType`, `bootFlags`,
  `Video`, `CommandLine`, `Revision`, `Version`, `machineType`, `deviceTreeP`, `topOfKernelData`; `-v`;
  `serial=3`; `debug=0x...`; `rd=`; `cpus=`; `bootcpu=`; `memSizeActual`. No claim.

## 7. What must happen next (see `ROADMAP.md`)

Smallest concrete software-only next action; physical action only if authorized.
