#!/usr/bin/env python3
"""The historical M30LTXNU payload to the loader's XNUP: the Samsung chain's payload (old-main's
tools/mkpayload.py) to the one arch/arm64/boot/mkpayload.py makes (XNUP).

  mkxnup.py M30LTXNU OUT

The old payload is taken apart the way the old shim read it -- the magic and the version, the boot line
with its end, the segments with their file offsets and memory sizes and their zero fill, the device tree
where the old loader placed it, the physical base the old kernel was placed at -- and put into the loader's
payload, as the entries the loader's parser reads (arch/arm64/boot/src/payload.c):

    kernel      the linked kernel image, reassembled whole: the old shim copied the payload's flat segments
                into the kernel's memory; the loader needs a Mach-O to read load commands from, and the
                segments are put back at the in-file offsets their load commands name, their bytes at their
                original place, everything else left to be zeroed (the loader zeroes it), the translation is
                the old handoff's (phys_base) either way
    ramdisk      an image the old payload put at the end of the kernel's, which the old loader handed the
                kernel as its md0 (the loader does the same: rd=md0)
    cmdline      the boot arguments, with the end the kernel takes
    adt          the Apple device tree the old loader placed (the old payload's), which the loader's physical
                handoff hands to the kernel instead of the one it would make
    physical    1: the handoff is the old bootloader's, not the loader's own -- the machine keeps its own
                display and its own MMU and cache state, and the kernel takes them from the handoff context
    memsize     how much memory the kernel is given (the old payload's `mem_size`), when it says; the loader
                hands `memSize`/`memSizeActual` only when it covers what was loaded and is no more than
                the window claimed

The old payload is validated before it is taken apart: one that is truncated, whose boot line has no end, whose
segments run past it, overlap, or whose kernel is not a Mach-O is refused, not repaired; the boot arguments
and the physical base are the old payload's own, and are taken as they are; `memsize` carries the
`mem_size`, and `physbase` is not emitted (the loader chooses which memory the kernel gets).

The output is the loader's payload: an XNUP directory of entries, as tools/image.py's payload_pack writes one.
"""
import argparse
import struct
import sys
from pathlib import Path

XNUP_MAGIC = 0x50554E58      # "XNUP"
M30LTXNU_MAGIC = b"M30LTXNU"
VERSION = 1
HEADER_SIZE = 0x2A8          # magic, version and segments, the boot line and the segment table end where they begin
CMDLINE_OFFSET, CMDLINE_LENGTH = 0x48, 608
SEGMENT = 32                 # vmaddr, vmsize, file_off, file_size
ENTRY_HEADER = 24            # name[16] + size + reserved, before the data padded to 16
XNUP_END = 24                 # the entry that ends the directory: an empty name
MACHO_MAGIC = 0xFEEDFACF     # MH_MAGIC_64
MACHO_LEAD = b"\xcf\xfa\xed\xfe"      # as it lies in the file, little-endian
LC_SEGMENT_64 = 0x19


class MkXnupError(Exception):
    """A payload the converter refuses: with what was wrong, not a repaired one."""


def _u32(data, at):
    return struct.unpack_from("<I", data, at)[0]


def _u64(data, at):
    return struct.unpack_from("<Q", data, at)[0]


def _rebuild_kernel(blob, segs, text_at):
    """The kernel image the old payload carries piecewise, as one Mach-O, and which pieces of it were taken.

    [piece] -> (kernel image, used piece indices, listed kernel segments)"""
    payload_off, payload_len = segs[text_at][2], segs[text_at][3]
    if payload_len < 32:
        raise MkXnupError("the kernel's Mach-O header runs past the payload piece")
    magic, _cputype, _cpusubtype, _filetype, ncmds, sizeofcmds, _flags, _reserved = struct.unpack_from(
        "<8I", blob, payload_off)
    if magic != MACHO_MAGIC:
        raise MkXnupError("the kernel is not a Mach-O at the start of the payload")
    if payload_len < 32 + sizeofcmds:
        raise MkXnupError("the kernel's load commands run past the payload piece")
    at, end_cmds = payload_off + 32, payload_off + 32 + sizeofcmds
    listed = []
    for _ in range(ncmds):
        if at + 8 > end_cmds:
            raise MkXnupError("the kernel's load commands run past their own room")
        cmd, size = struct.unpack_from("<II", blob, at)
        if size < 8 or at + size > end_cmds:
            raise MkXnupError("a kernel load command does not fit")
        if cmd == LC_SEGMENT_64:
            name = blob[at + 8:at + 24].split(b"\0")[0].decode(errors="replace")
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<4Q", blob, at + 24)
            if vmaddr + vmsize > (1 << 64) - 1:
                raise MkXnupError(f"the kernel's segment {name!r}: address + size overflows")
            if fileoff + filesize > (1 << 64) - 1:
                raise MkXnupError(f"the kernel's segment {name!r}: file offset + size overflows")
            listed.append(dict(name=name, vmaddr=vmaddr, vmsize=vmsize, fileoff=fileoff, filesize=filesize))
        at += size
    image_len = max([32 + sizeofcmds] + [s["fileoff"] + s["filesize"] for s in listed])
    try:
        image = bytearray(image_len)
    except (OverflowError, MemoryError, ValueError) as error:
        raise MkXnupError(f"the kernel's image cannot be reassembled: {error}") from error
    image[0:32 + sizeofcmds] = blob[payload_off:payload_off + 32 + sizeofcmds]
    used = set()
    for s in listed:
        if s["filesize"] == 0:
            continue
        match = next((i for i, p in enumerate(segs)
                      if p[0] == s["vmaddr"] and i not in used and p[3] >= s["filesize"]), None)
        if match is None:
            raise MkXnupError(f"the kernel's segment {s['name']!r} has no pieces in the payload")
        image[s["fileoff"]:s["fileoff"] + s["filesize"]] = blob[segs[match][2]:segs[match][2] + s["filesize"]]
        used.add(match)
    return bytes(image), used, listed


def convert(blob):
    """The entries of the loader's payload for one M30LTXNU payload, or an error said why it is not taken.

    [ENTRY] -> [(ENTRY, bytes)]"""
    if len(blob) < HEADER_SIZE:
        raise MkXnupError("truncated: the header and the boot line are not there")
    if blob[:8] != M30LTXNU_MAGIC:
        raise MkXnupError("not a M30LTXNU payload")
    version, nsegs = _u32(blob, 8), _u32(blob, 12)
    if version != VERSION:
        raise MkXnupError(f"unsupported payload version {version}")
    if nsegs < 1:
        raise MkXnupError("no segments")
    if len(blob) < HEADER_SIZE + SEGMENT * nsegs:
        raise MkXnupError("truncated: the segment table is past the payload")
    virt_base, entry_va, adt_off, adt_size, kernel_end, phys_base, mem_size = struct.unpack_from("<7Q", blob, 0x10)

    field = blob[CMDLINE_OFFSET:HEADER_SIZE]
    end = field.find(b"\0")
    if end < 0:
        raise MkXnupError("the boot arguments have no end")
    cmdline = field[:end]

    if adt_off + adt_size > len(blob):
        raise MkXnupError("the device tree is outside the payload")

    segs = []
    for i in range(nsegs):
        vmaddr, vmsize, file_off, file_size = struct.unpack_from("<4Q", blob, HEADER_SIZE + SEGMENT * i)
        if file_off + file_size > len(blob):
            raise MkXnupError(f"the segment table's segment {i} runs past the payload")
        if vmsize == 0:
            raise MkXnupError(f"the segment table's segment {i} has no memory")
        if vmaddr + vmsize > (1 << 64) - 1:
            raise MkXnupError(f"the segment table's segment {i}: address + size overflows")
        if file_off + file_size > (1 << 64) - 1:
            raise MkXnupError(f"the segment table's segment {i}: file offset + size overflows")
        segs.append((vmaddr, vmsize, file_off, file_size))

    text_at = next((i for i, s in enumerate(segs) if blob[s[2]:s[2] + 4] == MACHO_LEAD), None)
    if text_at is None:
        raise MkXnupError("the kernel is not a Mach-O at the start of the payload")

    kernel_img, used, listed = _rebuild_kernel(blob, segs, text_at)

    leftovers = [i for i in range(len(segs)) if i not in used and segs[i][3] != 0]
    if len(leftovers) > 1:
        raise MkXnupError(f"the payload's segments are not a kernel and its image ({len(leftovers)} pieces are not)")
    ramdisk = None
    if leftovers:
        i = leftovers[0]
        ramdisk = blob[segs[i][2]:segs[i][2] + segs[i][3]]

    regions = [(s["vmaddr"], s["vmsize"]) for s in listed if s["vmsize"] > 0]
    regions += [(segs[i][0], segs[i][1]) for i in leftovers]
    ordered = sorted(regions)
    for before, after in zip(ordered, ordered[1:]):
        if before[0] + before[1] > after[0]:
            raise MkXnupError("the segments overlap")

    entries = [(b"kernel", kernel_img)]
    if ramdisk is not None:
        entries.append((b"ramdisk", ramdisk))
    entries.append((b"cmdline", cmdline + b"\0"))
    entries.append((b"adt", blob[adt_off:adt_off + adt_size]))
    entries.append((b"physical", b"1\x00"))
    entries.append((b"memsize", b"%x\x00" % mem_size))    # the old payload's `mem_size`, as the kernel is given it
    return [(name.decode(), bytes(data)) for name, data in entries]


def pack_xnup(entries):
    """An XNUP payload directory of [(name, bytes)], as tools/image.py's payload_pack writes one."""
    body = b""
    for name, data in entries:
        encoded = name.encode()
        if len(encoded) >= 16:
            raise MkXnupError(f"an entry name of 16 bytes or more: {name}")
        body += struct.pack("<16sII", encoded, len(data), 0) + data + b"\0" * (-len(data) % 16)
    body += b"\0" * XNUP_END
    return struct.pack("<II", XNUP_MAGIC, len(body)) + body


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("m30ltxnu", help="the payload the old Samsung bootloader booted: old-main's tools/mkpayload.py out")
    parser.add_argument("out", help="where the loader's payload (XNUP) is to be written")
    arguments = parser.parse_args(argv)
    blob = Path(arguments.m30ltxnu).read_bytes()
    entries = convert(blob)
    Path(arguments.out).write_bytes(pack_xnup(entries))
    for name, data in entries:
        print(f"{name}: {len(data)} bytes")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MkXnupError as error:
        print(f"mkxnup: {error}", file=sys.stderr)
        sys.exit(1)
