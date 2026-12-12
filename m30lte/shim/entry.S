/* SPDX-License-Identifier: GPL-2.0 */
/*
 * M30 direct-boot shim entry (ARM64 Image layout).
 *
 * Loaded by Samsung S-Boot as the boot.img "kernel" (donor-probe measured
 * load address 0x80080000 on Exynos 7904; header kernel_addr mirrors it).
 * Entry sequence adapts the proven v68 M30 shim (commit 18322e15):
 *   daifset -> asm entry marker + watchdog -> SPSel=1 -> own stack ->
 *   VBAR vectors -> zero .bss -> C loader.
 * The marker/watchdog block uses only immediate materialization: no
 * stack, no C, no UART, no DTB parsing can precede or break it.
 * x0 on entry = DTB pointer from S-Boot (saved across setup).
 */
	.section .text.head
	.globl _start
_start:
	b	shim_entry
	.space	0x34			/* text_offset/image_size/flags: stamped by packager */
	.word	0x644d5241		/* "ARMd" at 0x38 */
	.word	0
shim_entry:				/* 0x40 */
	msr	daifset, #15		/* mask interrupts first (donor entry sequence) */
	/*
	 * Entry marker (diagnostic): magic + CurrentEL + incoming x0 to the
	 * device-verified ramoops dmesg slot (0x92404000), then arm the
	 * Exynos watchdog (base 0x10060000, stock DTB watchdog node) so a
	 * reached entry reboot-loops observably. x9-x11 are dead here.
	 */
	mov	x10, #0x4000
	movk	x10, #0x9240, lsl #16
	str	x0, [x10, #16]		/* incoming DTB pointer */
	mrs	x9, CurrentEL
	str	x9, [x10, #8]
	mov	x9, #0x304d
	movk	x9, #0x4533, lsl #16
	movk	x9, #0x5452, lsl #32
	movk	x9, #0x5952, lsl #48	/* "M30ENTRY" magic (LE memory bytes) */
	str	x9, [x10]
	mov	x9, #0x60000
	movk	x9, #0x1006, lsl #16	/* watchdog base */
	mov	w11, #65535
	str	w11, [x9, #8]		/* WTCNT */
	str	w11, [x9, #4]		/* WTDAT */
	mov	w11, #0x321
	str	w11, [x9]		/* WTCON: prescale 3, enable, reset-enable */
	dsb	sy
	mov	x19, x0			/* save DTB pointer across stack setup */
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
2:	mov	x0, x19
	bl	shim_main
hang:
	wfe
	b	hang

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
	mov	x9, #0x4000
	movk	x9, #0x9240, lsl #16
	str	x29, [x9, #32]
	mrs	x10, esr_el1
	str	x10, [x9, #40]
	mrs	x10, elr_el1
	str	x10, [x9, #48]
	mrs	x10, far_el1
	str	x10, [x9, #56]
	dsb	sy
3:	wfe
	b	3b
