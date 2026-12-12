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
	mov	x19, x0			/* save DTB pointer across stack setup */
	adrp	x0, shim_kernel_stack
	add	x0, x0, #:lo12:shim_kernel_stack
	add	sp, x0, #65536
	mov	x0, x19
	bl	shim_main
hang:
	wfe
	b	hang
