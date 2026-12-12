ENTRY(_start)
SECTIONS
{
	. = 0x10008000;
	.text.head : { *(.text.head) }
	.text : { *(.text) *(.text.*) }
	.rodata : { *(.rodata) *(.rodata.*) }
	.data : { *(.data) *(.data.*) }
	.bss : {
		*(.bss)
		*(.bss.*)
		*(COMMON)
		. = ALIGN(16);
	}
}
