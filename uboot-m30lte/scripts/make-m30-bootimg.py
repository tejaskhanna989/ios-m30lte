#!/usr/bin/env python3
"""Build an experimental Android boot image (header v1) carrying the M30 U-Boot.

Target partition: BOOT (mmcblk0p12 on stock SM-M305F firmware), never
BOOTLOADER/BL/S-Boot/PIT. This script only *creates* an image file; it never
writes to any device or partition.

Evidence basis / honesty register:
  - DRAM base 0x80000000: exact-model vendor DTS (see
    Documentation/M30_EVIDENCE_MANIFEST.md, VENDOR_DRAM_BANKS).
  - Page size 2048, header v1: shared HakiOS pack.py convention used by this
    repository; NOT proven against the real S-Boot parser (SBOOT_IMAGE_FORMAT
    remains UNKNOWN in the manifest).
  - kernel/ramdisk/second/tags offsets: standard mkbootimg Exynos offsets
    relative to the DRAM base, NOT verified S-Boot contract values. Prior
    0xffffff80* "addresses" in this repo were ASCII string artifacts.
  - Kernel payload: the CI-built AArch64 U-Boot Linux image (ARMd header)
    with the M30 DTB appended (Samsung kernel convention Image+dtb; S-Boot
    entry-register/DTB convention for a U-Boot-as-kernel is UNVERIFIED).
  - Ramdisk: HKUB container with a single "env" entry (shared pack.py
    format), so ramdisk_size is non-zero; no loader/payload is included.
  - Signature: UNSIGNED. The real S-Boot contains signature-verification
    functions (Verify_Signature_With_Signingtype, pit_check_signature,
    pit_check_system_signature) and TIMA/SEAndroid checks. Acceptance of an
    unsigned custom image is UNPROVEN and presumed rejected. This image is
    experimental and NOT flash-ready.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import struct
import sys
from pathlib import Path

UBOOT_DIR = Path(__file__).resolve().parents[1]
PACK_PY = UBOOT_DIR / "shared" / "u-boot" / "pack.py"

PAGE_SIZE = 2048
DRAM_BASE = 0x80000000          # vendor DTS, evidence manifest VENDOR_DRAM_BANKS
KERNEL_OFFSET = 0x00008000      # standard mkbootimg offset (unverified for sboot)
RAMDISK_OFFSET = 0x01000000     # standard mkbootimg offset (unverified for sboot)
SECOND_OFFSET = 0x00F00000      # standard mkbootimg offset (unverified for sboot)
TAGS_OFFSET = 0x00000100        # standard mkbootimg offset (unverified for sboot)
HEADER_VERSION = 1
HEADER_SIZE = 1648              # Android boot image header v1 size

ARM64_IMAGE_MAGIC = b"ARM\x64"
FDT_MAGIC = b"\xd0\x0d\xfe\xed"


def load_pack():
    spec = importlib.util.spec_from_file_location("hakios_pack", PACK_PY)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def pad(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % PAGE_SIZE)


def build_header(kernel: bytes, ramdisk: bytes) -> bytes:
    kernel_size = len(kernel)
    ramdisk_size = len(ramdisk)
    # id field exactly like shared pack.py's boot_image(): SHA-1 over
    # kernel, ramdisk, second (empty), each followed by its u32 length,
    # then the recovery_dtbo size (0). Keep the two implementations in sync.
    sha = hashlib.sha1()
    for part in (kernel, ramdisk, b""):
        sha.update(part)
        sha.update(struct.pack("<I", len(part)))
    sha.update(struct.pack("<I", 0))  # recovery_dtbo_size
    fields = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!",
        kernel_size, DRAM_BASE + KERNEL_OFFSET,
        ramdisk_size, DRAM_BASE + RAMDISK_OFFSET,
        0, DRAM_BASE + SECOND_OFFSET,
        DRAM_BASE + TAGS_OFFSET,
        PAGE_SIZE, HEADER_VERSION, 0,
        b"", b"", sha.digest(), b"",
    )
    fields += struct.pack("<IQI", 0, 0, HEADER_SIZE)  # recovery_dtbo_size, offset, header_size
    assert len(fields) == HEADER_SIZE, len(fields)
    return fields


def build_image(uboot: bytes, dtb: bytes, ramdisk: bytes) -> tuple[bytes, dict]:
    if len(uboot) < 64 or uboot[0x38:0x3C] != ARM64_IMAGE_MAGIC:
        raise ValueError("U-Boot payload is not an AArch64 Linux image (ARMd header missing)")
    if len(dtb) < 4 or dtb[:4] != FDT_MAGIC:
        raise ValueError("DTB does not start with the FDT magic")
    dtb_total = struct.unpack_from(">I", dtb, 4)[0]
    if dtb_total != len(dtb):
        raise ValueError(
            f"DTB totalsize field ({dtb_total}) != file size ({len(dtb)}); refusing to package")
    kernel = uboot + dtb
    header = build_header(kernel, ramdisk)
    image = pad(header) + pad(kernel) + pad(ramdisk)
    info = {
        "kernel_offset_in_image": PAGE_SIZE,
        "kernel_size": len(kernel),
        "uboot_size": len(uboot),
        "dtb_offset_in_image": PAGE_SIZE + len(uboot),
        "dtb_size": len(dtb),
        "ramdisk_offset_in_image": PAGE_SIZE + len(pad(kernel)),
        "ramdisk_size": len(ramdisk),
        "total_size": len(image),
        "page_size": PAGE_SIZE,
        "header_version": HEADER_VERSION,
        "kernel_addr": DRAM_BASE + KERNEL_OFFSET,
        "ramdisk_addr": DRAM_BASE + RAMDISK_OFFSET,
    }
    return image, info


def verify_image(image: bytes, boot_partition_size: int | None) -> list[str]:
    """Structural self-check of a produced image. Returns error strings."""
    errors: list[str] = []
    if len(image) < PAGE_SIZE or image[:8] != b"ANDROID!":
        return ["bad boot image magic"]
    (kernel_size, _kaddr, ramdisk_size, _raddr, _second_size, _saddr,
     _tags, page_size, header_version, _osver) = struct.unpack_from("<10I", image, 8)
    if page_size != PAGE_SIZE:
        errors.append(f"page_size {page_size} != {PAGE_SIZE}")
    if header_version != HEADER_VERSION:
        errors.append(f"header_version {header_version} != {HEADER_VERSION}")
    header_size = struct.unpack_from("<I", image, HEADER_SIZE - 4)[0]
    if header_size != HEADER_SIZE:
        errors.append(f"header_size field {header_size} != {HEADER_SIZE}")
    kernel_off = PAGE_SIZE
    ramdisk_off = kernel_off + (-kernel_size % PAGE_SIZE) + kernel_size
    if kernel_size < 64 or image[kernel_off + 0x38:kernel_off + 0x3C] != ARM64_IMAGE_MAGIC:
        errors.append("kernel payload lacks ARMd header at expected offset")
    if ramdisk_off + ramdisk_size > len(image):
        errors.append("ramdisk extends past image end")
    if len(image) % PAGE_SIZE:
        errors.append("total image size is not page aligned")
    if boot_partition_size is not None and len(image) > boot_partition_size:
        errors.append(
            f"image size {len(image)} exceeds BOOT partition capacity {boot_partition_size}")
    return errors


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--u-boot", type=Path, required=True, help="AArch64 U-Boot image (u-boot.bin)")
    p.add_argument("--dtb", type=Path, required=True, help="M30 DTB (exynos7904-m30lte.dtb)")
    p.add_argument("--env", type=Path, help="optional HakiOS env text for the HKUB ramdisk entry")
    p.add_argument("--boot-partition-size", type=lambda s: int(s, 0),
                   help="BOOT partition capacity in bytes (hex ok); checked if given")
    p.add_argument("-o", "--output", type=Path, default=Path("u-boot-m30lte-boot.img"))
    a = p.parse_args()

    for path in (a.u_boot, a.dtb, a.env):
        if path is not None and not path.is_file():
            p.error(f"missing {path}")

    pack = load_pack()
    env_data = a.env.read_bytes() if a.env else b""
    ramdisk = pack.hkub([("env", env_data)])

    image, info = build_image(a.u_boot.read_bytes(), a.dtb.read_bytes(), ramdisk)
    errors = verify_image(image, a.boot_partition_size)
    if errors:
        for error in errors:
            print(f"make-m30-bootimg: ERROR: {error}", file=sys.stderr)
        return 1

    a.output.write_bytes(image)
    digest = hashlib.sha256(image).hexdigest()
    print(f"{a.output}: {info['total_size']} bytes; kernel {info['kernel_size']} "
          f"(U-Boot {info['uboot_size']} + DTB {info['dtb_size']}), "
          f"ramdisk {info['ramdisk_size']} bytes")
    print(f"kernel_addr=0x{info['kernel_addr']:08x} ramdisk_addr=0x{info['ramdisk_addr']:08x} "
          f"page={PAGE_SIZE} header=v{HEADER_VERSION}")
    if a.boot_partition_size is None:
        print("BOOT partition capacity: UNKNOWN (not supplied; size check skipped)")
    else:
        print(f"BOOT partition capacity: {a.boot_partition_size} bytes (fits)")
    print(f"SHA256 {digest}")
    print("WARNING: UNSIGNED EXPERIMENTAL IMAGE. Real S-Boot contains signature "
          "verification (Verify_Signature_With_Signingtype / PIT / TIMA-SEAndroid); "
          "acceptance of unsigned images is UNPROVEN and presumed rejected. "
          "NOT flash-ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
