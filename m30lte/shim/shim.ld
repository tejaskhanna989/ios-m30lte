ENTRY(_start)
SECTIONS
{
	/* Position-independent: Samsung S-Boot copies the kernel slot to a
	 * fixed address (0x80080000 on Exynos7904, donor-probe measured) and
	 * jumps there regardless of the boot-image kernel_addr field. Link
	 * at 0 and rely only on PC-relative addressing (no ABS64). */
	. = 0;
	.text.head : { *(.text.head) }
	.text : { *(.text) *(.text.*) }
	.rodata : { *(.rodata) *(.rodata.*) }
	.data : { *(.data) *(.data.*) }
	. = ALIGN(16);
	_bss_start = .;
	.bss : {
		*(.bss)
		*(.bss.*)
		*(COMMON)
		. = ALIGN(16);
	}
	_bss_end = .;
	_image_end = .;
	/DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) }
}
