#!/bin/bash
# Build the shim and wrap it in a boot.img v2 that mirrors the stock PixelOS header.
set -euo pipefail
cd "$(dirname "$0")"
CC=aarch64-linux-gnu-gcc
OBJCOPY=aarch64-linux-gnu-objcopy
CFLAGS="-O2 -ffreestanding -nostdlib -fno-pic -mgeneral-regs-only -mstrict-align -fno-stack-protector -Wall -Wextra -Werror"
mkdir -p out
for f in start.S shim.c console.c mmu.c fdt.c loader.c ufs.c; do
	$CC $CFLAGS -c $f -o out/${f%.*}.o
done
# The image runs wherever ABL puts it with no relocation pass. PC-relative
# ADRP/ADD is fine; an absolute 64-bit relocation in a C object would be
# applied only at link time and would point at the wrong address on device.
for o in shim console mmu fdt loader ufs; do
	if aarch64-linux-gnu-readelf -r out/$o.o | grep -qE 'R_AARCH64_(ABS64|ABS32)'; then
		echo "error: absolute relocation in out/$o.o" >&2
		exit 1
	fi
done
$CC $CFLAGS -static -T shim.ld -Wl,--build-id=none -Wl,--no-warn-rwx-segments -Wl,-N \
	out/start.o out/shim.o out/console.o out/mmu.o out/fdt.o out/loader.o out/ufs.o -o out/shim.elf
$OBJCOPY -O binary out/shim.elf out/Image
# ABL copies the file; pad to image_size so .bss/stacks exist as zeroed bytes.
size=$(aarch64-linux-gnu-nm out/shim.elf | awk '$3=="_end"{print strtonum("0x"$1)}')
truncate -s "$size" out/Image
# Ramdisk: an xnu payload (tools/mkpayload.py) if given as $1 and not qemu mode, else an empty
# newc cpio (ABL dislikes a zero-size ramdisk on some builds) -> diagnostics.
if [ -n "${1:-}" ] && [ "${1:-}" != "qemu" ]; then
	cp "$1" out/ramdisk.bin
else
	(cd out && rm -rf rd && mkdir rd && cd rd && find . | cpio -o -H newc --quiet | gzip -9 > ../ramdisk.bin)
fi
# Minimal FDT placeholder for the boot image header. The shim itself parses the
# DTB that ABL passes in x0 (where /chosen linux,initrd-* lives); this file only
# satisfies the image format. Whether ABL forwards its own DTB or this one is a
# hardware-dependent, unresolved question (see NOTES.md).
python3 - <<'PY'
import struct
# fdt_header: magic, totalsize, off_dt_struct, off_dt_strings, off_mem_rsvmap,
# version, last_comp_version, boot_cpuid_phys, size_dt_strings, size_dt_struct
hdr = struct.pack('>10I', 0xd00dfeed, 40, 40, 40, 40, 17, 16, 0, 0, 0)
open('out/empty.dtb', 'wb').write(hdr)
PY
# Record the Image hash even when mkbootimg is unavailable (e.g. CI host).
sha256sum out/Image | awk '{print $1}' > out/Image.sha256
if ! command -v mkbootimg >/dev/null 2>&1; then
	echo "mkbootimg not found: built out/Image (+ .sha256); skipped boot.img packaging" >&2
	ls -l out/Image out/Image.sha256
	exit 0
fi
mkbootimg --header_version 2 --kernel out/Image --ramdisk out/ramdisk.bin \
	--dtb out/empty.dtb --base 0 --kernel_offset 0x8000 --ramdisk_offset 0x1000000 \
	--tags_offset 0x100 --dtb_offset 0x1f00000 --pagesize 4096 \
	--os_version 17.0.0 --os_patch_level 2035-06 \
	--cmdline "console=null" -o out/shim-boot.img
# Host render of the console layout.
gcc -O1 -Wall -o out/host_test console.c devices/m30lte.c host_test.c && ./out/host_test
# Host test for the payload validator compiled into the shim.
gcc -O1 -Wall -Wextra -Werror -o out/payload_test payload_test.c && ./out/payload_test
# Host test for the bounded FDT /chosen parser.
gcc -O1 -Wall -Wextra -Werror -o out/fdt_test fdt_test.c fdt.c && ./out/fdt_test
ls -l out/Image out/Image.sha256 out/shim-boot.img
