/* SPDX-License-Identifier: GPL-2.0 */
/*
 * M30 direct-boot shim entry (ARM64 Image layout).
 *
 * Loaded by Samsung S-Boot as the boot.img "kernel" at 0x10008000.
 * On entry (Linux Image protocol, which S-Boot must already satisfy for
 * its own kernel): CPU is at EL2 (or EL3/EL1), MMU off, x0 = DTB pointer
 * (the DTBH-selected DTB), SP undefined. We save x0, install our own
 * stack, and call the C loader. No U-Boot, no UEFI, no XNU entry logic
 * is borrowed: this is a minimal M30-specific handoff shim.
 */
	.section .text.head
	.globl _start
_start:
	b	shim_entry
	.space	0x34			/* text_offset/image_size/flags/reserved: 0 */
	.word	0x644d5241		/* "ARMd" at 0x38 */
	.word	0
shim_entry:				/* 0x40 */
	msr	daifset, #15		/* mask interrupts first (donor entry sequence) */
	/*
	 * Entry marker (diagnostic): write magic + CurrentEL + incoming x0
	 * (DTB pointer) to the device-verified ramoops dmesg slot
	 * (0x92404000, region 0x92400000+0x8000 from TWRP kernel params;
	 * disjoint from sec_avc_log/framebuffer/payload window), using only
	 * immediate materialization -- no stack, no C, no UART. Then arm the
	 * Exynos watchdog (base 0x10060000 from the stock DTB watchdog node)
	 * so reaching this point reboot-loops observably. x9-x11 are dead
	 * at this point in start.S; x0 is stored, not clobbered.
	 */
	mov	x10, #0x4000
	movk	x10, #0x9240, lsl #16	/* x10 = 0x92404000 */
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
	adrp	x0, shim_kernel_stack
	add	x0, x0, #:lo12:shim_kernel_stack
	add	sp, x0, #65536
	mov	x0, x19
	bl	shim_main
hang:
	wfe
	b	hang
