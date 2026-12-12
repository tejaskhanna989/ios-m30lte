#!/usr/bin/env python3
"""Build an original Android boot image (header v1 or v2) carrying our M30 U-Boot.

Written from scratch for the SM-M305F (m30lte) U-Boot port. No copied
packaging code, no reference image, no XNU involvement. This script only
creates an image file; it never writes to any device or partition.

Target partition: BOOT only. Never BOOTLOADER/BL/S-Boot/PIT.

Design basis (all labelled, nothing invented silently):
  - Samsung format (default): layout decoded byte-for-byte from the stock
    TWRP recovery image read off the device (which S-Boot boots): base
    0x10000000 addresses, DTBH section after the ramdisk, SEANDROIDENFORCE
    trailer. The stock DTB partition is empty, so DTB comes from the image.
  - bootimg format: DRAM base 0x80000000 (vendor DTS), standard mkbootimg
    v1/v2 offsets; retained for comparison. S-Boot's exact expected version
    remains UNVERIFIED (manifest SBOOT_IMAGE_FORMAT remains UNKNOWN).
  - DTB handoff: the pinned upstream U-Boot exynos-mobile glue saves the
    entry register x0 as the previous-bootloader FDT address
    (save_boot_params/get_prev_bl_fdt_addr), falls back to it in
    board_fdt_blob_setup(), parses DRAM banks from its /memory nodes and
    the timer rate from its timer node, and reads /chosen/linux,initrd-*.
    We therefore append the M30 DTB to the kernel payload (Samsung
    Image+dtb convention; the caller is expected to enter with x0 pointing
    at it, per the ARM64 Linux image protocol) and patch /chosen in the
    packaged DTB copy with bootargs and the exact ramdisk range.
  - Ramdisk: HKUB container (format implemented below) holding a single
    "env" entry, so ramdisk_size is non-zero.
  - Signature: UNSIGNED. The real S-Boot contains signature verification
    (Verify_Signature_With_Signingtype / PIT / TIMA-SEAndroid). Acceptance
    of unsigned images is UNPROVEN and presumed rejected. NOT flash-ready.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import zlib
from pathlib import Path

PAGE_SIZE = 2048
DRAM_BASE = 0x80000000
KERNEL_OFFSET = 0x00008000
RAMDISK_OFFSET = 0x01000000
SECOND_OFFSET = 0x00F00000
TAGS_OFFSET = 0x00000100
HEADER_VERSION = 2
HEADER_SIZE_V1 = 1648
HEADER_SIZE_V2 = 1660
DTB_OFFSET = 0x01F00000         # standard mkbootimg dtb offset (unverified for sboot)
DEFAULT_CMDLINE = "console=ttySAC2"

HEADER_SIZE = HEADER_SIZE_V2    # default header version's size (kept for callers)

ARM64_IMAGE_MAGIC = b"ARM\x64"
FDT_MAGIC = 0xD00DFEED

HKUB_MAGIC = b"HKUB"
HKUB_VERSION = 1
HKUB_ENTRY_ALIGN = 0x1000


# --------------------------------------------------------------------------
# HKUB container (our own implementation of the documented format):
#   header: u32 magic "HKUB", u32 version=1, u32 count, u32 header_size
#   entries[count]: char name[16], u32 offset, u32 size, u32 crc32, u32 rsvd
#   entry bodies follow the header, each starting 4 KiB aligned.
# --------------------------------------------------------------------------

def hkub(entries: list[tuple[str, bytes]]) -> bytes:
    header_size = 16 + 32 * len(entries)
    first = (header_size + HKUB_ENTRY_ALIGN - 1) & ~(HKUB_ENTRY_ALIGN - 1)
    table = bytearray()
    body = bytearray()
    for name, data in entries:
        encoded = name.encode("ascii")
        if len(encoded) >= 16:
            raise ValueError(f"HKUB entry name too long: {name!r}")
        offset = first + len(body)
        if offset + len(data) > 0xFFFFFFFF:
            raise ValueError(f"HKUB entry {name!r} exceeds 32-bit container limit")
        table += struct.pack("<16sIIII", encoded, offset, len(data), zlib.crc32(data), 0)
        body += data
        body += b"\0" * (-len(body) % HKUB_ENTRY_ALIGN)
    head = struct.pack("<4sIII", HKUB_MAGIC, HKUB_VERSION, len(entries), header_size) + table
    return head + b"\0" * (first - len(head)) + body


# --------------------------------------------------------------------------
# Minimal FDT parser/serializer sufficient to patch /chosen in a DTB.
# Standard flattened-device-tree format (big-endian throughout).
# --------------------------------------------------------------------------

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


class FdtNode:
    __slots__ = ("name", "props", "children")

    def __init__(self, name: str):
        self.name = name
        self.props: list[tuple[str, bytes]] = []
        self.children: list[FdtNode] = []

    def child(self, name: str) -> FdtNode | None:
        for node in self.children:
            if node.name == name:
                return node
        return None

    def set_prop(self, name: str, value: bytes) -> None:
        for i, (key, _) in enumerate(self.props):
            if key == name:
                self.props[i] = (name, value)
                return
        self.props.append((name, value))

    def get_prop(self, name: str) -> bytes | None:
        for key, value in self.props:
            if key == name:
                return value
        return None


def _align4(n: int) -> int:
    return (n + 3) & ~3


def parse_fdt(data: bytes) -> tuple[FdtNode, bytes, tuple[int, ...]]:
    """Return (root node, mem_rsvmap bytes, original header fields 2..9)."""
    if len(data) < 40:
        raise ValueError("DTB shorter than its header")
    fields = struct.unpack_from(">10I", data, 0)
    magic, totalsize = fields[0], fields[1]
    if magic != FDT_MAGIC:
        raise ValueError("bad FDT magic")
    if totalsize != len(data):
        raise ValueError(f"FDT totalsize {totalsize} != file size {len(data)}")
    (_m, _t, off_struct, off_strings, off_rsv, version, last_comp,
     _boot_cpu, size_strings, size_struct) = fields
    strings = data[off_strings:off_strings + size_strings]
    rsvmap = data[off_rsv:off_struct]
    pos = off_struct
    end = off_struct + size_struct
    stack: list[FdtNode] = []
    root: FdtNode | None = None

    def read_string(table: bytes, offset: int) -> str:
        stop = table.index(b"\0", offset)
        return table[offset:stop].decode("utf-8", "replace")

    while pos < end:
        (token,) = struct.unpack_from(">I", data, pos)
        pos += 4
        if token == FDT_BEGIN_NODE:
            stop = data.index(b"\0", pos)
            name = data[pos:stop].decode("utf-8", "replace")
            pos += _align4(stop - pos + 1)
            node = FdtNode(name)
            if stack:
                stack[-1].children.append(node)
            elif root is None:
                root = node
            else:
                raise ValueError("multiple root nodes")
            stack.append(node)
        elif token == FDT_END_NODE:
            stack.pop()
        elif token == FDT_PROP:
            length, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            value = data[pos:pos + length]
            pos += _align4(length)
            if not stack:
                raise ValueError("property outside node")
            stack[-1].props.append((read_string(strings, nameoff), value))
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            raise ValueError(f"bad FDT token {token} at {pos - 4:#x}")
    if root is None:
        raise ValueError("no root node in DTB")
    return root, rsvmap, fields[5:]


def serialize_fdt(root: FdtNode, rsvmap: bytes, header_tail: tuple[int, ...]) -> bytes:
    strings = bytearray(b"\0")
    string_off: dict[str, int] = {}

    def intern(name: str) -> int:
        if name not in string_off:
            string_off[name] = len(strings)
            strings.extend(name.encode("utf-8") + b"\0")
        return string_off[name]

    struct_block = bytearray()

    def emit(node: FdtNode) -> None:
        struct_block.extend(struct.pack(">I", FDT_BEGIN_NODE))
        raw = node.name.encode("utf-8") + b"\0"
        struct_block.extend(raw + b"\0" * (-len(raw) % 4))
        for key, value in node.props:
            struct_block.extend(struct.pack(">III", FDT_PROP, len(value), intern(key)))
            struct_block.extend(value + b"\0" * (-len(value) % 4))
        for child in node.children:
            emit(child)
        struct_block.extend(struct.pack(">I", FDT_END_NODE))

    emit(root)
    struct_block.extend(struct.pack(">I", FDT_END))

    version, last_comp, boot_cpu = header_tail[0], header_tail[1], header_tail[2]
    off_rsv = 40
    off_struct = off_rsv + len(rsvmap)
    off_strings = off_struct + len(struct_block)
    totalsize = off_strings + len(strings)
    header = struct.pack(
        ">10I", FDT_MAGIC, totalsize, off_struct, off_strings, off_rsv,
        version, last_comp, boot_cpu, len(strings), len(struct_block))
    return header + rsvmap + bytes(struct_block) + bytes(strings)


def patch_chosen(dtb: bytes, cmdline: str, initrd_start: int, initrd_end: int) -> bytes:
    """Return a copy of dtb with /chosen bootargs + initrd range set."""
    root, rsvmap, tail = parse_fdt(dtb)
    acells_raw = root.get_prop("#address-cells")
    address_cells = struct.unpack(">I", acells_raw)[0] if acells_raw else 2
    if address_cells not in (1, 2):
        raise ValueError(f"unsupported #address-cells {address_cells}")

    def cells(value: int) -> bytes:
        if address_cells == 2:
            return struct.pack(">II", (value >> 32) & 0xFFFFFFFF, value & 0xFFFFFFFF)
        if value > 0xFFFFFFFF:
            raise ValueError("initrd address does not fit 32-bit cells")
        return struct.pack(">I", value)

    chosen = root.child("chosen")
    if chosen is None:
        chosen = FdtNode("chosen")
        root.children.insert(0, chosen)
    chosen.set_prop("bootargs", cmdline.encode("utf-8") + b"\0")
    chosen.set_prop("linux,initrd-start", cells(initrd_start))
    chosen.set_prop("linux,initrd-end", cells(initrd_end))
    return serialize_fdt(root, rsvmap, tail)


def chosen_prop(dtb: bytes, name: str) -> bytes | None:
    root, _rsv, _tail = parse_fdt(dtb)
    chosen = root.child("chosen")
    return None if chosen is None else chosen.get_prop(name)


# --------------------------------------------------------------------------
# Android boot image v1
# --------------------------------------------------------------------------

def pad(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % PAGE_SIZE)


def build_header(kernel: bytes, ramdisk: bytes, dtb: bytes, cmdline: str,
                 header_version: int) -> bytes:
    encoded = cmdline.encode("utf-8")
    if len(encoded) > 511:
        raise ValueError("cmdline exceeds the 512-byte bootimg field")
    if header_version not in (1, 2):
        raise ValueError(f"unsupported header version {header_version}")
    sha = hashlib.sha1()
    if header_version == 1:
        parts = (kernel, ramdisk, b"")
    else:
        parts = (kernel, ramdisk, b"", dtb)
    for part in parts:
        sha.update(part)
        sha.update(struct.pack("<I", len(part)))
    if header_version == 1:
        sha.update(struct.pack("<I", 0))  # recovery_dtbo_size
    header_size = HEADER_SIZE_V1 if header_version == 1 else HEADER_SIZE_V2
    fields = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!",
        len(kernel), DRAM_BASE + KERNEL_OFFSET,
        len(ramdisk), DRAM_BASE + RAMDISK_OFFSET,
        0, DRAM_BASE + SECOND_OFFSET,
        DRAM_BASE + TAGS_OFFSET,
        PAGE_SIZE, header_version, 0,
        b"", encoded, sha.digest(), b"",
    )
    fields += struct.pack("<IQI", 0, 0, header_size)
    if header_version == 2:
        fields += struct.pack("<IQ", len(dtb), DRAM_BASE + DTB_OFFSET)
    assert len(fields) == header_size
    return fields


def build_image(uboot: bytes, dtb_raw: bytes, env_data: bytes, cmdline: str,
                header_version: int = HEADER_VERSION) -> tuple[bytes, dict]:
    if len(uboot) < 64 or uboot[0x38:0x3C] != ARM64_IMAGE_MAGIC:
        raise ValueError("U-Boot payload is not an AArch64 Linux image (ARMd header missing)")
    ramdisk = hkub([("env", env_data)])
    ramdisk_addr = DRAM_BASE + RAMDISK_OFFSET
    dtb = patch_chosen(dtb_raw, cmdline, ramdisk_addr, ramdisk_addr + len(ramdisk))
    if header_version == 1:
        kernel = uboot + dtb
        dtb_section = b""
    else:
        kernel = uboot
        dtb_section = dtb
    kernel = stamp_arm64_header(kernel)
    header = build_header(kernel, ramdisk, dtb, cmdline, header_version)
    image = pad(header) + pad(kernel) + pad(ramdisk)
    if header_version == 1:
        dtb_offset = PAGE_SIZE + len(uboot)  # appended to the kernel payload
    else:
        dtb_offset = len(image)              # separate section after ramdisk
    if dtb_section:
        image += pad(dtb_section)
    info = {
        "kernel_offset_in_image": PAGE_SIZE,
        "kernel_size": len(kernel),
        "uboot_size": len(uboot),
        "dtb_offset_in_image": dtb_offset,
        "dtb_size": len(dtb),
        "ramdisk_offset_in_image": PAGE_SIZE + len(pad(kernel)),
        "ramdisk_size": len(ramdisk),
        "total_size": len(image),
        "page_size": PAGE_SIZE,
        "header_version": header_version,
        "kernel_addr": DRAM_BASE + KERNEL_OFFSET,
        "ramdisk_addr": ramdisk_addr,
        "dtb_addr": DRAM_BASE + DTB_OFFSET,
    }
    return image, info


# --------------------------------------------------------------------------
# Samsung format (decoded from the TWRP recovery image read off the device,
# which S-Boot boots successfully): v0-style header at base 0x10000000,
# kernel = raw ARM64 image, ramdisk, then a DTBH section (header + 32-byte
# entries + DTB blobs in 0x800-aligned slots), terminated by the 16-byte
# "SEANDROIDENFORCE" trailer magic. The stock image also carries a binary
# segment between DTBH and the trailer (signature-related, semantics
# UNKNOWN) which we do NOT fabricate.
# --------------------------------------------------------------------------

SAMSUNG_BASE = 0x10000000
SAMSUNG_KERNEL_ADDR = 0x10008000
SAMSUNG_RAMDISK_ADDR = 0x11000000
SAMSUNG_SECOND_ADDR = 0x10F00000
SAMSUNG_TAGS_ADDR = 0x10000100
DTBH_MAGIC = b"DTBH"
DTBH_VERSION = 2
DTBH_ENTRY_SIZE = 32
DTBH_CHIP_ID = 0x1ECD
DTBH_HW_REV = 0x50A6
DTBH_HASH = 0x217584DA
SEANDROID_TRAILER = b"SEANDROIDENFORCE"


def build_dtbh(dtb: bytes) -> bytes:
    if len(dtb) < 8 or dtb[:4] != b"\xd0\x0d\xfe\xed":
        raise ValueError("DTB does not start with the FDT magic")
    totalsize = struct.unpack_from(">I", dtb, 4)[0]
    if totalsize != len(dtb):
        raise ValueError("DTB totalsize field != file size")
    slot = (totalsize + 0x7FF) & ~0x7FF
    header = struct.pack("<4sII", DTBH_MAGIC, DTBH_VERSION, 1)
    entry = struct.pack(
        "<8I", DTBH_CHIP_ID, DTBH_HW_REV, DTBH_HASH, 0, 0,
        PAGE_SIZE, slot, DTBH_ENTRY_SIZE)
    section = header + entry
    section += b"\0" * (PAGE_SIZE - len(section))
    section += dtb + b"\0" * (slot - len(dtb))
    return section


def build_xnup(entries: list[tuple[str, bytes]]) -> bytes:
    """XNUP payload container (format: arch/arm64/boot/src/payload.c).

    header {u32 magic "XNUP", u32 size}; entries {char name[16], u32 size,
    u32 reserved} + data padded to 16 bytes; terminated by a 24-byte
    all-zero entry. Written from the format spec, for direct-boot images
    whose kernel payload is a HakiOS/XNU kernelcache.
    """
    body = bytearray()
    for name, data in entries:
        encoded = name.encode("ascii")
        if len(encoded) >= 16:
            raise ValueError(f"XNUP entry name too long: {name!r}")
        body += struct.pack("<16sII", encoded, len(data), 0)
        body += data
        body += b"\0" * (-len(data) % 16)
    body += b"\0" * 24
    return struct.pack("<II", 0x50554E58, len(body)) + bytes(body)


def stamp_arm64_header(kernel: bytes) -> bytes:
    """Stamp stock ARM64 Image header fields (donor-pack semantics).

    text_offset/flags copied from the stock kernel header values decoded
    from the AP boot.img (0x80000 / 0xa); image_size covers the payload
    plus 64 KiB headroom, page-aligned. S-Boot copies the kernel slot to
    its fixed load address and enters there; zeroed fields (our earlier
    images) break that contract.
    """
    if len(kernel) < 64 or kernel[0x38:0x3C] != ARM64_IMAGE_MAGIC:
        raise ValueError("kernel payload is not an AArch64 Linux image (ARMd header missing)")
    out = bytearray(kernel)
    image_size = (len(kernel) + 0x10000 + 0xFFF) & ~0xFFF
    struct.pack_into("<3Q", out, 8, 0x80000, image_size, 0xA)
    return bytes(out)


def build_samsung_image(uboot: bytes, dtb_raw: bytes, env_data: bytes,
                        cmdline: str, xnup_data: bytes | None = None) -> tuple[bytes, dict]:
    if len(uboot) < 64 or uboot[0x38:0x3C] != ARM64_IMAGE_MAGIC:
        raise ValueError("U-Boot payload is not an AArch64 Linux image (ARMd header missing)")
    encoded = cmdline.encode("utf-8")
    if len(encoded) > 511:
        raise ValueError("cmdline exceeds the 512-byte bootimg field")
    entries = ([("payload", xnup_data)] if xnup_data else []) + [("env", env_data)]
    ramdisk = hkub(entries)
    dtb = patch_chosen(dtb_raw, cmdline, SAMSUNG_RAMDISK_ADDR,
                       SAMSUNG_RAMDISK_ADDR + len(ramdisk))
    dtbh = build_dtbh(dtb)
    kernel = stamp_arm64_header(uboot)
    sha = hashlib.sha1()
    for part in (kernel, ramdisk, b""):
        sha.update(part)
        sha.update(struct.pack("<I", len(part)))
    header = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!",
        len(uboot), SAMSUNG_KERNEL_ADDR,
        len(ramdisk), SAMSUNG_RAMDISK_ADDR,
        0, SAMSUNG_SECOND_ADDR,
        SAMSUNG_TAGS_ADDR,
        PAGE_SIZE, len(dtbh), 0,
        b"", encoded, sha.digest(), b"",
    )
    assert len(header) == 1632  # v0-style header; page padding follows
    # Donor-probe semantics (Exynos7904 S-Boot): the kernel slot is copied
    # to a fixed load address and entered there; the ARM64 header fields
    # are stamped from the stock kernel header values (text_offset
    # 0x80000, flags 0xa, image_size = aligned len + 64 KiB headroom).
    # Unlocked S-Boot still looks for the SEANDROIDENFORCE end marker,
    # so the marker is appended (no signature segment is fabricated).
    image = pad(header) + pad(kernel) + pad(ramdisk) + dtbh + SEANDROID_TRAILER
    info = {
        "format": "samsung",
        "kernel_offset_in_image": PAGE_SIZE,
        "kernel_size": len(uboot),
        "uboot_size": len(uboot),
        "dtb_offset_in_image": PAGE_SIZE + len(pad(uboot)) + len(pad(ramdisk)) + PAGE_SIZE,
        "dtb_size": len(dtb),
        "dtbh_size": len(dtbh),
        "ramdisk_offset_in_image": PAGE_SIZE + len(pad(uboot)),
        "ramdisk_size": len(ramdisk),
        "total_size": len(image),
        "page_size": PAGE_SIZE,
        "header_version": 0,
        "kernel_addr": SAMSUNG_KERNEL_ADDR,
        "ramdisk_addr": SAMSUNG_RAMDISK_ADDR,
        "dtb_addr": 0,
    }
    return image, info


# --------------------------------------------------------------------------
# v68 direct-XNU layout (decoded byte-for-byte from the recovered
# ~/ap-work/old/ios-boot.img, SHA-256 fa3cdd88..., the image that reached
# XNU/SpringBoard on the physical M30; source commit 18322e15):
#   header v0-style, page 2048, cmdline "debug=0xc serial=3 keepsyms=1",
#   kernel_addr=0x80080000, tags=0x80000100, ramdisk/second size 0,
#   word@40=0, word@44(os_version-like)=0x14000145, id all zero.
#   kernel slot = shim padded to PAYLOAD_SLOT_OFFSET, then the payload
#   (our XNUP) appended inside the slot; no ramdisk/DTBH/trailer/signature
#   segment exists in the proven image. The shim finds the payload by
#   scanning from its own load base (loader.c PAYLOAD_SLOT_OFFSET).
# --------------------------------------------------------------------------

PAYLOAD_SLOT_OFFSET = 0x20000
V68_KERNEL_ADDR = 0x80080000
V68_TAGS_ADDR = 0x80000100
V68_WORD44 = 0x14000145
V68_NAME = b"m30lte"
V68_DEFAULT_CMDLINE = "debug=0xc serial=3 keepsyms=1"


V68_ENTRY_WORD = 0xd5384241   # mrs x1, CurrentEL (v68 slot+0 instruction)
# EL2-normalization encodings that must appear in the entry stub:
V68_STUB_ENCODINGS = {
    0xd51c1101: "msr hcr_el2,x1", 0xd51c211f: "msr vttbr_el2,xzr",
    0xd51c115f: "msr cptr_el2,xzr", 0xd51c113f: "msr mdcr_el2,xzr",
    0xd51ce101: "msr cnthctl_el2,x1", 0xd51ce07f: "msr cntvoff_el2,xzr",
    0xd5181001: "msr sctlr_el1,x1", 0xd51c4021: "msr elr_el2,x1",
    0xd51c4001: "msr spsr_el2,x1", 0xd69f03e0: "eret",
}


def build_v68_image(shim: bytes, xnup_data: bytes,
                    cmdline: str = V68_DEFAULT_CMDLINE) -> tuple[bytes, dict]:
    # The v68 kernel slot starts with executable stub code, not an ARM64
    # Image header; stamping header fields at +8.. would corrupt it.
    if len(shim) < 64 or struct.unpack_from("<I", shim, 0)[0] != V68_ENTRY_WORD:
        raise ValueError("shim does not start with the v68 EL-normalization "
                         "stub (mrs x1, CurrentEL at slot+0)")
    if len(shim) > PAYLOAD_SLOT_OFFSET:
        raise ValueError(
            f"shim ({len(shim)} bytes) exceeds payload slot offset "
            f"{PAYLOAD_SLOT_OFFSET:#x}; loader scan/BSS layout would collide")
    if xnup_data[:4] != b"XNUP":
        raise ValueError("payload does not start with XNUP magic")
    kernel = shim + b"\0" * (PAYLOAD_SLOT_OFFSET - len(shim)) + xnup_data
    # No stamp_arm64_header: the entry stub is executable code at +0.
    encoded = cmdline.encode("utf-8")
    if len(encoded) > 511:
        raise ValueError("cmdline exceeds the 512-byte bootimg field")
    header = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!",
        len(kernel), V68_KERNEL_ADDR,
        0, 0,
        0, 0,
        V68_TAGS_ADDR,
        PAGE_SIZE, 0, V68_WORD44,
        V68_NAME, encoded, b"\0" * 32, b"",
    )
    assert len(header) == 1632  # v0-style header; page padding follows
    # The proven v68 packer stores SHA1(kernel slot) at header offset
    # 1600 (tail of extra_cmdline; verified byte-exact on fa3cdd88...).
    # Reproduce it: this eliminates the only header difference between
    # our image and the proven one besides kernel_size.
    header = bytearray(header)
    header[1600:1620] = hashlib.sha1(kernel).digest()
    image = pad(bytes(header)) + kernel
    info = {
        "format": "v68",
        "kernel_offset_in_image": PAGE_SIZE,
        "kernel_size": len(kernel),
        "uboot_size": len(shim),
        "payload_offset_in_image": PAGE_SIZE + PAYLOAD_SLOT_OFFSET,
        "payload_size": len(xnup_data),
        "ramdisk_size": 0,
        "dtb_size": 0,
        "total_size": len(image),
        "page_size": PAGE_SIZE,
        "header_version": 0,
        "kernel_addr": V68_KERNEL_ADDR,
        "ramdisk_addr": 0,
        "dtb_addr": 0,
    }
    return image, info


def verify_v68_image(image: bytes, boot_partition_size: int | None) -> list[str]:
    errors: list[str] = []
    if len(image) < PAGE_SIZE + PAYLOAD_SLOT_OFFSET or image[:8] != b"ANDROID!":
        return ["bad boot image magic"]
    (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size,
     second_addr, tags_addr, page_size, word40, word44) = struct.unpack_from(
        "<10I", image, 8)
    if page_size != PAGE_SIZE:
        errors.append(f"page_size {page_size} != {PAGE_SIZE}")
    if kernel_addr != V68_KERNEL_ADDR or tags_addr != V68_TAGS_ADDR:
        errors.append("v68 kernel/tags addresses mismatch")
    if (ramdisk_size, ramdisk_addr, second_size, second_addr) != (0, 0, 0, 0):
        errors.append("v68 layout requires zero ramdisk/second fields")
    if word40 != 0 or word44 != V68_WORD44:
        errors.append("v68 word40/word44 mismatch")
    if image[48:64].split(b"\0")[0] != V68_NAME:
        errors.append("v68 board name mismatch")
    kernel_off = PAGE_SIZE
    if struct.unpack_from("<I", image, kernel_off)[0] != V68_ENTRY_WORD:
        errors.append("kernel slot does not start with v68 stub (mrs CurrentEL)")
    stub_words = {struct.unpack_from("<I", image, kernel_off + i)[0]
                  for i in range(0, 0x200, 4)}
    for enc, name in V68_STUB_ENCODINGS.items():
        if enc not in stub_words:
            errors.append(f"v68 entry stub missing encoding for {name}")
    if image[1600:1620] != hashlib.sha1(image[kernel_off:kernel_off + kernel_size]).digest():
        errors.append("header @1600 is not SHA1(kernel slot) (v68 packer field)")
    payload_off = kernel_off + PAYLOAD_SLOT_OFFSET
    if image[payload_off:payload_off + 4] != b"XNUP":
        errors.append("XNUP payload magic missing at payload slot offset")
    if kernel_off + kernel_size != len(image):
        errors.append("kernel size / image end mismatch (v68 has no trailing sections)")
    if boot_partition_size is not None and len(image) > boot_partition_size:
        errors.append(
            f"image size {len(image)} exceeds BOOT partition capacity {boot_partition_size}")
    return errors


def verify_samsung_image(image: bytes, boot_partition_size: int | None) -> list[str]:
    errors: list[str] = []
    if len(image) < PAGE_SIZE + 16 or image[:8] != b"ANDROID!":
        return ["bad boot image magic"]
    (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, _ss, second_addr,
     tags_addr, page_size, dtbh_size, _osv) = struct.unpack_from("<10I", image, 8)
    if page_size != PAGE_SIZE:
        errors.append(f"page_size {page_size} != {PAGE_SIZE}")
    if kernel_addr != SAMSUNG_KERNEL_ADDR or ramdisk_addr != SAMSUNG_RAMDISK_ADDR:
        errors.append("samsung base addresses mismatch")
    if second_addr != SAMSUNG_SECOND_ADDR or tags_addr != SAMSUNG_TAGS_ADDR:
        errors.append("second/tags address mismatch")
    kernel_off = PAGE_SIZE
    ramdisk_off = kernel_off + (kernel_size + PAGE_SIZE - 1) // PAGE_SIZE * PAGE_SIZE
    dtbh_off = ramdisk_off + (ramdisk_size + PAGE_SIZE - 1) // PAGE_SIZE * PAGE_SIZE
    if image[kernel_off + 0x38:kernel_off + 0x3C] != ARM64_IMAGE_MAGIC:
        errors.append("kernel payload lacks ARMd header at expected offset")
    if image[dtbh_off:dtbh_off + 4] != DTBH_MAGIC:
        errors.append("DTBH magic missing at expected offset")
    if dtbh_off + dtbh_size + len(SEANDROID_TRAILER) != len(image):
        errors.append("DTBH section size / trailer position mismatch")
    if image[-len(SEANDROID_TRAILER):] != SEANDROID_TRAILER:
        errors.append("SEANDROIDENFORCE trailer missing at image end")
    else:
        toff, isize, flags = struct.unpack_from("<3Q", image, kernel_off + 8)
        if toff != 0x80000 or flags != 0xA or isize < kernel_size:
            errors.append("ARM64 header fields not stamped to stock values")
    if boot_partition_size is not None and len(image) > boot_partition_size:
        errors.append(
            f"image size {len(image)} exceeds BOOT partition capacity {boot_partition_size}")
    return errors


def verify_image(image: bytes, boot_partition_size: int | None) -> list[str]:
    errors: list[str] = []
    if len(image) < PAGE_SIZE or image[:8] != b"ANDROID!":
        return ["bad boot image magic"]
    (kernel_size, _ka, ramdisk_size, _ra, _ss, _sa, _tags,
     page_size, header_version, _osv) = struct.unpack_from("<10I", image, 8)
    if page_size != PAGE_SIZE:
        errors.append(f"page_size {page_size} != {PAGE_SIZE}")
    if header_version not in (1, 2):
        errors.append(f"header_version {header_version} not in (1, 2)")
        return errors
    expected_header_size = HEADER_SIZE_V1 if header_version == 1 else HEADER_SIZE_V2
    # header_size field itself always sits at offset 1644 (end of the v1 part).
    if struct.unpack_from("<I", image, HEADER_SIZE_V1 - 4)[0] != expected_header_size:
        errors.append("header_size field mismatch")
    kernel_off = PAGE_SIZE
    ramdisk_off = kernel_off + (kernel_size + PAGE_SIZE - 1) // PAGE_SIZE * PAGE_SIZE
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
    p.add_argument("--dtb", type=Path, help="M30 DTB (exynos7904-m30lte.dtb); not used by --format v68")
    p.add_argument("--env", type=Path, help="optional HakiOS env text for the HKUB ramdisk entry")
    p.add_argument("--xnu-payload", type=Path,
                   help="XNUP payload file (direct XNU boot: shim is the kernel, "
                        "this becomes the HKUB 'payload' entry; samsung format only)")
    p.add_argument("--cmdline", default=DEFAULT_CMDLINE,
                   help=f"bootargs / header cmdline (default: {DEFAULT_CMDLINE!r})")
    p.add_argument("--header-version", type=int, choices=(1, 2), default=HEADER_VERSION,
                   help="Android boot image header version (bootimg format only; default: 2; "
                        "v1 appends the DTB to the kernel, v2 uses a DTB section)")
    p.add_argument("--format", choices=("samsung", "bootimg", "v68"), default="samsung",
                   help="samsung: stock-style layout decoded from the device recovery "
                        "image (base 0x10000000, DTBH section, SEANDROID trailer, default); "
                        "bootimg: generic Android v1/v2")
    p.add_argument("--boot-partition-size", type=lambda s: int(s, 0),
                   help="BOOT partition capacity in bytes (hex ok); checked if given")
    p.add_argument("-o", "--output", type=Path, default=Path("ios-m30lte-direct-xnu-boot.img"))
    a = p.parse_args()

    if a.format != "v68" and a.dtb is None:
        p.error("--dtb is required unless --format v68")
    for path in (a.u_boot, a.dtb, a.env, a.xnu_payload):
        if path is not None and not path.is_file():
            p.error(f"missing {path}")

    env_data = a.env.read_bytes() if a.env else b""
    xnup_data = a.xnu_payload.read_bytes() if a.xnu_payload else None
    if xnup_data is not None and a.format == "bootimg":
        p.error("--xnu-payload requires --format samsung or v68")
    if a.format == "v68":
        if xnup_data is None:
            p.error("--format v68 requires --xnu-payload")
        v68_cmdline = (V68_DEFAULT_CMDLINE if a.cmdline == DEFAULT_CMDLINE
                       else a.cmdline)
        image, info = build_v68_image(a.u_boot.read_bytes(), xnup_data, v68_cmdline)
        errors = verify_v68_image(image, a.boot_partition_size)
    elif a.format == "samsung":
        image, info = build_samsung_image(a.u_boot.read_bytes(), a.dtb.read_bytes(),
                                          env_data, a.cmdline, xnup_data)
        errors = verify_samsung_image(image, a.boot_partition_size)
    else:
        image, info = build_image(a.u_boot.read_bytes(), a.dtb.read_bytes(), env_data,
                                  a.cmdline, a.header_version)
        errors = verify_image(image, a.boot_partition_size)
    if errors:
        for error in errors:
            print(f"make-m30-bootimg: ERROR: {error}", file=sys.stderr)
        return 1

    a.output.write_bytes(image)
    digest = hashlib.sha256(image).hexdigest()
    print(f"{a.output}: {info['total_size']} bytes; kernel {info['kernel_size']} "
          f"(U-Boot {info['uboot_size']}), DTB {info.get('dtb_size', 0)} bytes, "
          f"ramdisk {info['ramdisk_size']} bytes")
    print(f"format={a.format} kernel_addr=0x{info['kernel_addr']:08x} "
          f"ramdisk_addr=0x{info['ramdisk_addr']:08x} "
          f"cmdline={a.cmdline!r} page={PAGE_SIZE}")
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
