/* SPDX-License-Identifier: GPL-2.0 */
/* MMIO bases: Exynos defaults; QEMU virt CI build overrides via -D. */
#ifndef SHIM_FB_BASE
#define SHIM_FB_BASE 0xec000000
#endif
#ifndef SHIM_DECON_BASE
#define SHIM_DECON_BASE 0x14860070
#endif
#ifndef SHIM_UART_BASE
#define SHIM_UART_BASE 0x13820000
#endif
/*
 * M30 direct-boot shim entry — reproduces the execution contract of the
 * proven v68 M30 image (recovered ios-boot.img, SHA-256 fa3cdd88...),
 * whose kernel slot begins with executable code, NOT an ARM64 Image
 * header (S-Boot enters slot+0 and ignores header fields at +8..+0x3c):
 *
 *   _start (slot+0): mrs x1, CurrentEL; dispatch EL1 / EL2.
 *   EL2 (v68 register setup, disassembly-verified): HCR_EL2=0x80000000
 *     (RW=1, VM=0 → stage-2 off), VTTBR_EL2=CPTR_EL2=MDCR_EL2=0,
 *     CNTHCTL_EL2=0x103, CNTVOFF_EL2=0, SCTLR_EL1=0x30d0800 (M/C/I=0),
 *     ELR_EL2=el1_path, SPSR_EL2=0x3c5 (EL1h, DAIF masked), eret.
 *   EL1 (direct or via eret): save x0 (DTB ptr), daifset, SPSel=1,
 *     own stack, VBAR vectors, zero .bss, THEN the ramoops entry marker
 *     stores, then bl shim_main.
 *   Any other EL: wfe hang (exactly as v68).
 *
 * No memory is touched before EL normalization + stack setup, and no
 * assumption is made about the EL/MMU/cache state S-Boot leaves behind:
 * the EL2 path forces stage-2 off and EL1 MMU/caches off; the direct
 * EL1 path relies only on the proven v68 behavior (S-Boot enters EL1
 * with MMU off for the stock/v68 kernels, donor-probe measured).
 * x0 is preserved across the EL2 path (only x1/x9/x10 are clobbered).
 */
	.section .text.head
	.globl _start
_start:				/* slot+0: first executed instruction */
	mrs	x1, CurrentEL
	cmp	x1, #4		/* EL1? */
	b.eq	el1_path
	cmp	x1, #8		/* EL2? */
	b.eq	el2_path
hang_other:
	wfe
	b	hang_other
el2_path:
	mov	x1, #0x80000000
	msr	hcr_el2, x1	/* RW=1, VM=0: stage-2 translation off */
	msr	vttbr_el2, xzr
	msr	cptr_el2, xzr
	msr	mdcr_el2, xzr
	mov	x1, #0x103
	msr	cnthctl_el2, x1
	msr	cntvoff_el2, xzr
	mov	x1, #0x800
	movk	x1, #0x30d0, lsl #16	/* SCTLR_EL1 = 0x30d0800: M=0,C=0,I=0 */
	msr	sctlr_el1, x1
	isb
	adr	x1, el1_path
	msr	elr_el2, x1
	mov	x1, #0x3c5	/* SPSR_EL2: EL1h, D/A/I/F masked */
	msr	spsr_el2, x1
	eret
el1_path:
	mov	x19, x0		/* save DTB pointer across setup */
	msr	daifset, #15	/* mask interrupts (direct-EL1 entry) */
	/* Keep S-Boot's MMU/cache state (M20 donor contract): with the MMU
	 * off, every data access becomes Device-nGnRnE, so unaligned
	 * accesses fault and loader copies crawl. Dirty D-cache lines are
	 * cleaned before the XNU handoff instead (clean_range in loader.c).
	 * XNU's own entry (A73 trampoline) turns the MMU off itself. */
	msr	spsel, #1
	adrp	x0, shim_kernel_stack
	add	x0, x0, #:lo12:shim_kernel_stack
	add	sp, x0, #65536
	adr	x1, vectors
	msr	vbar_el1, x1
	isb
	adr	x1, _bss_start
	adr	x2, _bss_end
1:	cmp	x1, x2
	b.hs	2f
	str	xzr, [x1], #8
	b	1b
2:	/* Entry marker AFTER normalization/stack/VBAR/BSS: write a VALID
	 * TWRP pmsg record ("DBGC", start, size; format proven on M30) to
	 * both ramoops zone offsets, with "M30ENTRY" + CurrentEL + x0(DTB)
	 * as the data. Previously the magic was stored over the header, so
	 * an early hang left an invalid record that TWRP discarded.
	 * x9-x13 are dead here. */
	mrs	x9, CurrentEL
	mov	x10, #0x4000
	movk	x10, #0x9240, lsl #16		/* zone at +0x4000 */
	mov	x11, #0x9240
	lsl	x11, x11, #16			/* zone at +0x0000 */
	mov	w12, #0x4244
	movk	w12, #0x4347, lsl #16		/* "DBGC" */
	str	w12, [x10]			/* sig */
	str	wzr, [x10, #4]			/* start */
	mov	w12, #0x334d
	movk	w12, #0x4530, lsl #16		/* "M30E" */
	str	w12, [x10, #12]
	mov	w12, #0x544e
	movk	w12, #0x5952, lsl #16		/* "NTRY" */
	str	w12, [x10, #16]
	/* CurrentEL and DTB as aligned 4-byte stores: with the MMU off
	 * (Device-nGnRnE) an unaligned 8-byte store is an alignment fault. */
	str	w9, [x10, #20]
	lsr	x12, x9, #32
	str	w12, [x10, #24]
	str	w19, [x10, #28]
	lsr	x12, x19, #32
	str	w12, [x10, #32]
	mov	w12, #0x24
	str	w12, [x10, #8]			/* size: 12 + 24 data */
	ldr	w12, [x10]
	str	w12, [x11]
	ldr	w12, [x10, #4]
	str	w12, [x11, #4]
	ldr	w12, [x10, #8]
	str	w12, [x11, #8]
	ldr	w12, [x10, #12]
	str	w12, [x11, #12]
	ldr	w12, [x10, #16]
	str	w12, [x11, #16]
	ldr	w12, [x10, #20]
	str	w12, [x11, #20]
	ldr	w12, [x10, #24]
	str	w12, [x11, #24]
	ldr	w12, [x10, #28]
	str	w12, [x11, #28]
	ldr	w12, [x10, #32]
	str	w12, [x11, #32]
	dsb	sy
	/*
	 * Framebuffer entry proof: fill the first 8192 dwords (32 KiB) of
	 * the S-Boot handover framebuffer (0xec000000, live-DT-verified
	 * reserved-memory framebuffer@0xec000000 reg, size 0x01400000) with
	 * the v68 shim's red word 0xffff0000. This is the one observable
	 * that needs neither pstore parsing nor UART and cannot be scrubbed
	 * by a later TWRP boot's sec_debug init: if S-Boot transfers control
	 * and this stub completes, the display changes from the S-Boot logo
	 * to solid red. If XNU later takes the display via boot_args video
	 * (loader.c), the picture changes again. Bounded loop, registers
	 * only, no memory dependence beyond the fb itself.
	 */
	ldr	x10, =SHIM_FB_BASE
	mov	w9, #0xffff
	movk	w9, #0xff00, lsl #16
	str	w9, [x10]		/* single-word probe */
	dsb	sy
	/* Bisect marker: ONE framebuffer word written. Tag "M30FB1".
	 * Distinguishes "fb region not mapped/faults" from "full loop
	 * too slow" (device-memory writes) when M30FILL does not appear. */
	mov	x13, #0x334d
	movk	x13, #0x4630, lsl #16
	movk	x13, #0x3142, lsl #32
	bl	m30mark
	ldr	x10, =SHIM_FB_BASE
	mov	w11, #0x78d0
	movk	w11, #2, lsl #16
7:	str	w9, [x10], #4
	subs	w11, w11, #1
	b.ne	7b
	/* Bisect marker: the framebuffer fill loop completed. Tag "M30FILL". */
	mov	x13, #0x334d
	movk	x13, #0x4630, lsl #16
	movk	x13, #0x4c49, lsl #32
	movk	x13, #0x004c, lsl #48
	bl	m30mark
	/* DECON manual trigger (Exynos DECON_F_HW_SW_TRIG_CONTROL
	 * 0x14860070 = 0x1281, A40/v68-verified): without it the display
	 * controller never scans out the fill above. */
#if SHIM_DECON_BASE != 0
	ldr	x10, =SHIM_DECON_BASE
	mov	w9, #0x1281
	str	w9, [x10]
#endif
	dsb	sy
	/* Bisect marker: the framebuffer fill completed. Writes a valid
	 * pmsg record with the tag "M30FBOK" (see m30mark). */
	mov	x13, #0x334d
	movk	x13, #0x4630, lsl #16
	movk	x13, #0x4f42, lsl #32
	movk	x13, #0x004b, lsl #48
	bl	m30mark
	/*
	 * Earliest-entry UART diagnostic: after EL normalization, stack,
	 * VBAR and BSS setup (and after the ramoops marker above), emit a
	 * single 'M' (0x4d) on UART2 (0x13820000) before shim_main. This
	 * distinguishes "S-Boot jumped and asm ran" from "S-Boot rejected"
	 * on a serial capture, in one boot, without depending on C, DTB
	 * parsing or ramoops. Register sequence/values are identical to the
	 * C uart_init() in loader.c (S5P offsets; 26 MHz/115200 divisor 13,
	 * UDIVSLOT[1]=0x80; pinmux gpq0-3/4 func2 assumed already set by
	 * S-Boot for its own console, as the C driver also assumes).
	 * The TX-ready poll (UFSTAT bit24, as in uart_putc) is BOUNDED:
	 * on timeout the byte is skipped and boot continues normally --
	 * this diagnostic can never hang the entry path.
	 */
#if SHIM_UART_BASE != 0
	ldr	x10, =SHIM_UART_BASE
	mov	w9, #0x03
	str	w9, [x10, #0x08]	/* UFCON */
	str	wzr, [x10, #0x0c]	/* UMCON */
	str	w9, [x10, #0x00]	/* ULCON: 8N1 */
	mov	w9, #0x245
	str	w9, [x10, #0x04]	/* UCON */
	mov	w9, #13
	str	w9, [x10, #0x28]	/* UBORDIV: 26MHz/115200/16-1 */
	mov	w9, #0x80
	strh	w9, [x10, #0x2c]	/* UDIVSLOT[1] */
	mov	w11, #0x86a0
	movk	w11, #1, lsl #16	/* w11 = 100000 poll budget */
1:	ldr	w9, [x10, #0x18]	/* UFSTAT */
	tst	w9, #0x1000000		/* TX FIFO empty bit */
	b.ne	2f
	subs	w11, w11, #1
	b.ne	1b
	b	3f			/* timeout: skip byte, continue boot */
2:	mov	w9, #0x4d		/* 'M' */
	strb	w9, [x10, #0x20]	/* UTXH */
3:
#endif
	/* Bisect marker: the UART diagnostic completed (or timed out
	 * without hanging). Tag "M30UAOK". */
	mov	x13, #0x334d
	movk	x13, #0x5530, lsl #16
	movk	x13, #0x4f41, lsl #32
	movk	x13, #0x004b, lsl #48
	bl	m30mark
	mov	x0, x19
	bl	shim_main
hang:
	wfe
	b	hang

	/*
	 * m30mark: write a valid TWRP pmsg record ("DBGC", start, size 20,
	 * then the 8-byte tag in x13) to both ramoops zone offsets. The
	 * record format is the one proven on M30 TWRP (a test string on
	 * /dev/pmsg0 survives a reboot). Clobbers x10-x12; preserves x19.
	 */
m30mark:
	mov	x10, #0x4000
	movk	x10, #0x9240, lsl #16
	mov	x11, #0x9240
	lsl	x11, x11, #16
	mov	w12, #0x4244
	movk	w12, #0x4347, lsl #16	/* "DBGC" */
	str	w12, [x10]
	str	wzr, [x10, #4]		/* start */
	str	w13, [x10, #12]		/* tag low 32 */
	lsr	x12, x13, #32
	str	w12, [x10, #16]		/* tag high 32 */
	mov	w12, #20
	str	w12, [x10, #8]		/* size */
	ldr	w12, [x10]
	str	w12, [x11]
	ldr	w12, [x10, #4]
	str	w12, [x11, #4]
	ldr	w12, [x10, #8]
	str	w12, [x11, #8]
	ldr	w12, [x10, #12]
	str	w12, [x11, #12]
	ldr	w12, [x10, #16]
	str	w12, [x11, #16]
	dsb	sy
	ret

	/*
	 * A73 entry trampoline (PSCI CPU_ON target): iOS/XNU 16K-page
	 * kernels cannot run on Cortex-A53 (no 16K granule). If this
	 * loader itself runs on an A53, it starts XNU on the first A73
	 * (MPIDR 0) through this trampoline: drop EL2->EL1 if needed
	 * (A40-proven sequence), invalidate I-cache, publish alive magic,
	 * then br to the XNU entry with x0 = boot_args PA. Globals are
	 * defined in loader.c (a73_entry_pa / a73_boot_args / a73_alive).
	 */
	.globl	a73_start
a73_start:
	msr	daifset, #15
	mrs	x11, CurrentEL
	cmp	x11, #8
	b.ne	1f
	mov	x9, #0x80000000
	msr	hcr_el2, x9	/* RW=1: EL1 is AArch64 */
	msr	cptr_el2, xzr
	mov	x9, #3
	msr	cnthctl_el2, x9
	msr	cntvoff_el2, xzr
	movz	x9, #0x0800
	movk	x9, #0x30d0, lsl #16	/* SCTLR_EL1: MMU/caches off */
	msr	sctlr_el1, x9
	adr	x9, 1f
	msr	elr_el2, x9
	mov	x9, #0x3c5
	msr	spsr_el2, x9
	eret
1:	/* PSCI may enter this core at EL1 with the MMU on and only firmware
	 * regions mapped (A40 secondary-entry witness: fb worked, DRAM reads
	 * faulted). Force MMU/caches off before touching loader/kernel memory,
	 * whether we came here from EL2 or were entered at EL1 directly. */
	mrs	x9, sctlr_el1
	bic	x9, x9, #0x1
	bic	x9, x9, #0x4
	bic	x9, x9, #0x1000
	msr	sctlr_el1, x9
	isb
	ic	iallu
	dsb	sy
	isb
	/* Refuse to hand XNU to a small core.  The A40 witness reads Aff1
	 * (1 = A53, 0 = A73); jumping a 16K-page kernel into an A53 faults,
	 * so a mis-targeted CPU_ON must stop here, never reach 'br x9'. */
	mrs	x11, mpidr_el1
	ubfx	x11, x11, #8, #8
	cbz	x11, 2f
	adr	x9, a73_alive
	mov	x10, #0xa53
	str	x10, [x9]
	dsb	sy
3:	wfe
	b	3b
2:	adr	x9, a73_alive
	mov	x10, #0xa73
	str	x10, [x9]
	dsb	sy
	adr	x9, a73_boot_args
	ldr	x0, [x9]
	adr	x9, a73_entry_pa
	ldr	x9, [x9]
	mov	x1, xzr
	mov	x2, xzr
	mov	x3, xzr
	br	x9

	/*
	 * Observer-core entry (PSCI CPU_ON target, context x0 = loader_live
	 * physical address): EL2->EL1 drop if needed, own stack, mark alive,
	 * then C observer_main(live_pa). The observer polls the kernel's
	 * loader_live.heartbeat/crumb read-only and paints fb bands; it
	 * CPU_OFFs itself when done so the core is free for XNU's own SMP.
	 */
	.balign	8
	.globl	observer_start
observer_start:
	msr	daifset, #15
	mov	x19, x0		/* context: loader_live PA */
	/* paint y=1050 entry band, colour encodes entry EL:
	 * EL1=green word, EL2=magenta word, EL3=yellow word */
	mrs	x11, CurrentEL
	cmp	x11, #8
	b.eq	elel2
	cmp	x11, #12
	b.eq	elel3
	mov	w9, #0xff00
	movk	w9, #0xff00, lsl #16	/* EL1: green */
	b	eleldone
elel2:
	mov	w9, #0x00ff
	movk	w9, #0xffff, lsl #16	/* EL2: magenta */
	b	eleldone
elel3:
	mov	w9, #0xff00
	movk	w9, #0xffff, lsl #16	/* EL3: yellow */
eleldone:
	ldr	x10, =(SHIM_FB_BASE + 4536000)
	mov	w11, #0x78d0
	movk	w11, #2, lsl #16
entrypaint:
	str	w9, [x10], #4
	subs	w11, w11, #1
	b.ne	entrypaint
#if SHIM_DECON_BASE != 0
	ldr	x10, =SHIM_DECON_BASE
	mov	w9, #0x1281
	str	w9, [x10]
#endif
	dsb	sy
	mrs	x11, CurrentEL
	cmp	x11, #8
	b.ne	1f
	mov	x9, #0x80000000
	msr	hcr_el2, x9
	msr	cptr_el2, xzr
	mov	x9, #3
	msr	cnthctl_el2, x9
	msr	cntvoff_el2, xzr
	movz	x9, #0x0800
	movk	x9, #0x30d0, lsl #16
	msr	sctlr_el1, x9
	adr	x9, 1f
	msr	elr_el2, x9
	mov	x9, #0x3c5
	msr	spsr_el2, x9
	eret
1:	/* Firmware may enter this core at EL1 with MMU on and only its own
	 * regions mapped (fb worked, DRAM reads faulted). Force MMU/caches
	 * off explicitly (A40 secondary-entry pattern) before any C reads. */
	mrs	x9, sctlr_el1
	bic	x9, x9, #0x1
	bic	x9, x9, #0x4
	bic	x9, x9, #0x1000
	msr	sctlr_el1, x9
	isb
	ic	iallu
	dsb	sy
	isb
	adr	x9, observer_vectors
	msr	vbar_el1, x9
	isb
	msr	spsel, #1
	adrp	x0, observer_stack
	add	x0, x0, #:lo12:observer_stack
	add	sp, x0, #16384
	adr	x9, observer_alive
	mov	x10, #0xace1
	str	x10, [x9]
	dsb	sy
	mov	x0, x19
	bl	observer_main
2:	wfe
	b	2b

/* Observer fault handler: paint y=164 band + DECON kick, then hang.
 * Installed only on the observer core (its VBAR); loader/XNU cores keep
 * the main vectors table below. */
	.balign	0x800
observer_vectors:
	.rept	16
	.balign	0x80
	b	observer_fault
	.endr
observer_fault:
	movz	x10, #0x8a80
	movk	x10, #0xec86, lsl #16	/* fb + 2040*4320 = 0xec868a80 (fault slot) */
	mov	w9, #0xaaaa
	movk	w9, #0xffaa, lsl #16
	mov	w11, #0x78d0
	movk	w11, #2, lsl #16
1:	str	w9, [x10], #4
	subs	w11, w11, #1
	b.ne	1b
#if SHIM_DECON_BASE != 0
	ldr	x10, =SHIM_DECON_BASE
	mov	w9, #0x1281
	str	w9, [x10]
#endif
	dsb	sy
2:	wfe
	b	2b


/*
 * XNU early-exception return stub (copied by loader.c into the panic-log
 * reserve before transfer; slot[1] patched to its PA). Entered from the
 * kernel's Lloader_early_exception vector with MMU already turned OFF by
 * the vector code and registers: x0=log PA x1=len x2=1 x3=ESR x4=ELR
 * x5=FAR x6=LR x7=SP. Paints two bands then hangs:
 *   y2180: green if ELR inside kernel image range, magenta if outside
 *   y2260: red = instruction abort, orange = data abort, cyan = SMC/other
 *          exception class 0x16, purple = anything else
 * Patched quads (loader writes before transfer): stack top, text lo/hi PA.
 */
	.balign	8
	.globl	__return_stub_start
__return_stub_start:
	adr	x9, stub_stack_top
	ldr	x10, [x9]
	mov	sp, x10
	/* Persist the kernel log handed over in x2 (PA) / x3 (len) at
	 * pstore+0x2000, leaving the live pmsg record intact: marker, length
	 * and text, mirrored in the second ramoops record, then the record
	 * size is raised to cover it. */
	adr	x9, stub_pstore
	ldr	x9, [x9]
	cbz	x9, 30f
	cbz	x3, 30f
	mov	x16, #0x1f00
	cmp	x3, x16
	csel	x16, x3, x16, lo		/* x16 = n */
	add	x10, x9, #0x2000		/* main data */
	sub	x11, x10, #0x4000		/* mirror data */
	mov	w12, #0x334d
	movk	w12, #0x304b, lsl #16		/* "M30K" */
	mov	w13, #0x524c			/* "LR" */
	str	w12, [x10]
	str	w13, [x10, #4]
	str	w16, [x10, #8]
	str	w12, [x11]
	str	w13, [x11, #4]
	str	w16, [x11, #8]
	mov	x14, #0
31:	ldrb	w17, [x2, x14]
	strb	w17, [x10, x14]
	strb	w17, [x11, x14]
	add	x14, x14, #1
	cmp	x14, x16
	b.lo	31b
	/* header: signature (if absent) and size >= 0x200c + n */
	mov	w12, #0x4244
	movk	w12, #0x4347, lsl #16		/* "DBGC" */
	mov	w15, w16
	add	w15, w15, #0x2000
	add	w15, w15, #0xc
	ldr	w13, [x9]
	cmp	w13, w12
	b.eq	32f
	str	w12, [x9]
	str	wzr, [x9, #4]
32:	ldr	w13, [x9, #8]
	cmp	w13, w15
	csel	w13, w15, w13, lo
	str	w13, [x9, #8]
	sub	x17, x9, #0x4000
	ldr	w13, [x17]
	cmp	w13, w12
	b.eq	33f
	str	w12, [x17]
	str	wzr, [x17, #4]
33:	ldr	w13, [x17, #8]
	cmp	w13, w15
	csel	w13, w15, w13, lo
	str	w13, [x17, #8]
	/* clean headers and text of both records */
	dc	cvac, x9
	dc	cvac, x17
	add	x14, x10, x16
	add	x14, x14, #12
	mov	x13, x10
34:	dc	cvac, x13
	add	x13, x13, #64
	cmp	x13, x14
	b.lo	34b
	add	x14, x11, x16
	add	x14, x14, #12
	mov	x13, x11
35:	dc	cvac, x13
	add	x13, x13, #64
	cmp	x13, x14
	b.lo	35b
	dsb	sy
30:
	/* ELR region band (y2180) */
	adr	x9, stub_text_lo
	ldr	x10, [x9]
	cmp	x4, x10
	b.lo	1f
	adr	x9, stub_text_hi
	ldr	x10, [x9]
	cmp	x4, x10
	b.hs	1f
	mov	w9, #0xff00
	movk	w9, #0xff00, lsl #16	/* green word: ELR in kernel image */
	b	2f
1:	mov	w9, #0x00ff
	movk	w9, #0xffff, lsl #16	/* magenta-ish word: ELR outside */
2:	adr	x9, stub_fb_base
	ldr	x10, [x9]
	movz	x11, #0xc440
	movk	x11, #0x8f, lsl #16
	add	x10, x10, x11
	mov	w11, #0x78d0
	movk	w11, #2, lsl #16	/* 80 rows x 1080 */
3:	str	w9, [x10], #4
	subs	w11, w11, #1
	b.ne	3b
#if SHIM_DECON_BASE != 0
	ldr	x10, =SHIM_DECON_BASE
	mov	w9, #0x1281
	str	w9, [x10]
#endif
	dsb	sy
	/* fault-class band (y2260) from ESR */
	lsr	x11, x3, #26
	cmp	x11, #0x20
	b.eq	4f
	cmp	x11, #0x21
	b.eq	4f
	cmp	x11, #0x24
	b.eq	5f
	cmp	x11, #0x25
	b.eq	5f
	cmp	x11, #0x16
	b.eq	6f
	mov	w9, #0x00ff
	movk	w9, #0xff00, lsl #16	/* purple: other class */
	b	7f
4:	mov	w9, #0xffff
	movk	w9, #0xff00, lsl #16	/* red word: instruction abort */
	b	7f
5:	mov	w9, #0x8000
	movk	w9, #0xffff, lsl #16	/* orange word: data abort */
	b	7f
6:	mov	w9, #0xffff
	movk	w9, #0x00ff, lsl #16	/* cyan word: SMC/exception 0x16 */
7:	adr	x9, stub_fb_base
	ldr	x10, [x9]
	movz	x11, #0xf980
	movk	x11, #0x94, lsl #16
	add	x10, x10, x11
	mov	w11, #0x78d0
	movk	w11, #2, lsl #16
8:	str	w9, [x10], #4
	subs	w11, w11, #1
	b.ne	8b
#if SHIM_DECON_BASE != 0
	ldr	x10, =SHIM_DECON_BASE
	mov	w9, #0x1281
	str	w9, [x10]
#endif
	dsb	sy
9:	wfe
	b	9b
	.align	3
	.globl	stub_stack_top
stub_stack_top:
	.quad	0
	.globl	stub_text_lo
stub_text_lo:
	.quad	0
	.globl	stub_text_hi
stub_text_hi:
	.quad	0
	.globl	stub_fb_base
stub_fb_base:
	.quad	0
	.globl	stub_pstore
stub_pstore:
	.quad	0
	.globl	__return_stub_end
__return_stub_end:

/* Exception vectors (v68 vent pattern): stash slot in x29, record
 * slot/ESR/ELR/FAR to the marker slot using only x9/x10 (no stack --
 * SP may be invalid if the fault precedes stack setup), then hang. */
.macro vent slot
	.balign	0x80
	mov	x29, #\slot
	b	exc_common
.endm

	.balign	0x800
	.globl	vectors
vectors:
	vent 0
	vent 1
	vent 2
	vent 3
	vent 4
	vent 5
	vent 6
	vent 7
	vent 8
	vent 9
	vent 10
	vent 11
	vent 12
	vent 13
	vent 14
	vent 15

exc_common:
	/* APPEND to the existing pmsg record ("DBGC" header untouched):
	 * tag "M30EXC" + ESR_EL1 + ELR_EL1 + FAR_EL1, then size += 32, so
	 * the C log written before the fault survives in pstore.
	 * Only registers are used (SP may be invalid). */
	mov	x9, #0x4000
	movk	x9, #0x9240, lsl #16
	mov	x11, #0x9240
	lsl	x11, x11, #16
	ldr	w15, [x9, #8]		/* current record size */
	cmp	w15, #12
	b.hs	1f
	mov	w15, #12		/* clamp an empty/garbage record */
1:	mov	w10, #0x3f00
	cmp	w15, w10
	b.hi	9f			/* no room left: hang */
	add	x13, x9, x15		/* append at the end of the record */
	mov	w10, #0x334d
	movk	w10, #0x4530, lsl #16	/* "M30E" */
	str	w10, [x13]
	mov	w10, #0x5845
	movk	w10, #0x0043, lsl #16	/* "EXC" */
	str	w10, [x13, #4]
	mrs	x14, esr_el1
	str	w14, [x13, #8]
	lsr	x10, x14, #32
	str	w10, [x13, #12]
	mrs	x14, elr_el1
	str	w14, [x13, #16]
	lsr	x10, x14, #32
	str	w10, [x13, #20]
	mrs	x14, far_el1
	str	w14, [x13, #24]
	lsr	x10, x14, #32
	str	w10, [x13, #28]
	add	w15, w15, #32
	str	w15, [x9, #8]
	str	w15, [x11, #8]
	sub	x13, x13, x9		/* byte offset of the appended block */
	mov	x14, #0
2:	ldr	w10, [x9, x13]
	str	w10, [x11, x13]
	add	x13, x13, #4
	add	x14, x14, #4
	cmp	x14, #32
	b.ne	2b
	dsb	sy
9:	wfe
	b	9b
