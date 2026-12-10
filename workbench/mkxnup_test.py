#!/usr/bin/env python3
"""tools/mkxnup.py: the historical M30LTXNU payload to the loader's XNUP, on a synthetic payload of the old
format, read back the way the loader's reader reads payloads (tools/image.py's payload_entries, the reader
the loader's own parser is kept in step with), and refused when a payload is not one. The old payload's
segments, boot line, device tree, physical base and handoff are compared against what the synthetic old
payload carried; the refusals are for what the old format allows and the converter must not take apart."""
import importlib.util
import os
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.pop('HAKIOS_DEVICES', None)  # (the phones of the machine's it runs on are not the test's)
spec = importlib.util.spec_from_file_location('mkxnup', ROOT / 'tools/mkxnup.py')
mkxnup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mkxnup)
spec = importlib.util.spec_from_file_location('image', ROOT / 'tools/image.py')
image = importlib.util.module_from_spec(spec)
spec.loader.exec_module(image)


class SyntheticM30:
    """A synthetic payload of the old M30LTXNU format: the kernel at the end of the high half, the boot line
    and the device tree the old shim put with it, the image the old loader placed past the kernel's."""

    KERNEL_VA = 0xfffffff007000000        # KERNEL_VIRT_BASE + KERNEL_LINK_OFFSET
    ENTRY_VA = 0xfffffff007427488          # the kernel's LC_UNIXTHREAD pc (PA 0x81427488 on the old handoff)
    VIRT_BASE = 0xfffffff004000000         # KERNEL_VIRT_BASE

    def reset(self):
        self.kernel = (
            struct.pack("<8I", 0xFEEDFACF, 12, 0, 1, 1, 72, 0, 0)      # ncmds=1 sizeofcmds=72
            + struct.pack("<II16s4Q4i", 0x19, 72, b"__TEXT\0" + b"\0" * 8,
                          0xfffffff007000000, 104, 0, 104, 0, 0, 0, 0)     # one __TEXT segment, itself
        )
        self.adt = b"the Apple device tree the old loader placed"
        self.cmdline = b"debug=0xc serial=3 keepsyms=1"
        self.phys_base = 0x80000000
        self.mem_size = 0x3da00000
        self.ramdisk = None
        self.entry_va = self.ENTRY_VA

    def payload(self):
        pieces = [(self.KERNEL_VA, len(self.kernel), self.kernel)]
        kernel_end = (self.KERNEL_VA + len(self.kernel) + 0x3fff) & ~0x3fff
        if self.ramdisk is not None:
            pieces.append((kernel_end, len(self.ramdisk), self.ramdisk))
            kernel_end = (kernel_end + len(self.ramdisk) + 0x3fff) & ~0x3fff
        nsegs = len(pieces)
        data_off = 0x2a8 + 32 * nsegs          # the segment table first, then the pieces
        placed, at = [], data_off
        for vmaddr, vmsize, data in pieces:
            placed.append((vmaddr, vmsize, at, len(data)))
            at += (len(data) + 15) & ~15
        buf = bytearray(at)
        buf[0:8] = b"M30LTXNU"
        struct.pack_into("<II", buf, 8, 1, nsegs)
        struct.pack_into("<7Q", buf, 0x10, self.VIRT_BASE, self.entry_va, 0, 0, kernel_end, self.phys_base, self.mem_size)
        for i, ((vmaddr, vmsize, file_off, file_size), (_, _, data)) in enumerate(zip(placed, pieces)):
            buf[file_off:file_off + len(data)] = data
            struct.pack_into("<4Q", buf, 0x2a8 + 32 * i, vmaddr, vmsize, file_off, file_size)
        self.adt_off = at
        buf[self.adt_off:self.adt_off + len(self.adt)] = self.adt
        struct.pack_into("<QQ", buf, 0x20, self.adt_off, len(self.adt))
        buf[0x48:0x2a8] = (self.cmdline + b"\0" * 608)[:608]
        return bytes(buf)


class Convert(SyntheticM30, unittest.TestCase):
    def setUp(self):
        self.reset()

    def test_the_old_payload_to_the_loaders_entries(self):
        payload = self.payload()
        entries = mkxnup.convert(payload)
        self.assertEqual([name for name, _ in entries], ["kernel", "cmdline", "adt", "physical", "memsize"])
        self.assertEqual([data for _, data in entries], [self.kernel, self.cmdline + b"\0", self.adt, b"1\x00", b"3da00000\x00"])
        xnup = mkxnup.pack_xnup(entries)
        self.assertEqual(image.payload_entries(xnup), [
            ("kernel", self.kernel), ("cmdline", self.cmdline + b"\0"), ("adt", self.adt),
            ("physical", b"1\x00"), ("memsize", b"3da00000\x00")])

    def test_the_ramdisk_the_old_payload_placed_is_the_loaders(self):
        self.ramdisk = b"an image of the old root"
        payload = self.payload()
        entries = mkxnup.convert(payload)
        self.assertEqual([name for name, _ in entries], ["kernel", "ramdisk", "cmdline", "adt", "physical", "memsize"])
        self.assertEqual(entries[0][1], self.kernel)
        self.assertEqual(entries[1][1], self.ramdisk)

    def test_the_kernel_with_several_segments_and_zero_fill_is_reassembled_whole(self):
        """A kernel with a __TEXT, a __DATA whose memory is longer than its file, a __KLD: the payload holds
        each piece; the converter puts them back at the in-file offsets their load commands name, and what
        is past a segment's file size is the loader's to zero, not the converter's to invent."""
        KERNEL_VA = 0xfffffff007000000
        ncmds, sizeofcmds = 3, 3 * 72
        hdr = struct.pack("<8I", 0xFEEDFACF, 12, 0, 1, ncmds, sizeofcmds, 0, 0)
        header = 32 + sizeofcmds

        def seg(name, vmaddr, vmsize, fileoff, filesize):
            return struct.pack("<II16s4Q4i", 0x19, 72, name, vmaddr, vmsize, fileoff, filesize, 0, 0, 0, 0)

        commands = [
            seg(b"__TEXT\0" + b"\0" * 8, KERNEL_VA, 0x4000, 0, 0x100),
            seg(b"__DATA\0" + b"\0" * 8, KERNEL_VA + 0x4000, 0x2000, 0x100, 0x10),   # vmsize > filesize
            seg(b"__KLD\0" + b"\0" * 10, KERNEL_VA + 0x6000, 0x1000, 0x110, 0x10),   # another piece
        ]
        image = bytearray(0x120)
        image[0:header] = hdr + b"".join(commands)
        image[0x100:0x110] = b"X" * 0x10
        image[0x110:0x120] = b"Y" * 0x10

        pieces = [(bytes(image[0x0:0x100]), KERNEL_VA, 0x4000),            # __TEXT
                  (bytes(image[0x100:0x110]), KERNEL_VA + 0x4000, 0x2000), # __DATA
                  (bytes(image[0x110:0x120]), KERNEL_VA + 0x6000, 0x1000)] # __KLD

        at = 0x2a8 + 32 * len(pieces)
        buf = bytearray(at + sum((len(data) + 15) & ~15 for data, _, _ in pieces))
        buf[0:8] = b"M30LTXNU"
        struct.pack_into("<II", buf, 8, 1, len(pieces))
        struct.pack_into("<7Q", buf, 0x10, 0xfffffff004000000, KERNEL_VA + 0x100, 0, 0, KERNEL_VA + 0x8000, 0x80000000,
                         0x3da00000)
        for i, (data, vmaddr, vmsize) in enumerate(pieces):
            buf[at:at + len(data)] = data
            struct.pack_into("<4Q", buf, 0x2a8 + 32 * i, vmaddr, vmsize, at, len(data))
            at += (len(data) + 15) & ~15
        buf[0x48:0x2a8] = b"\0" * 608
        entries = dict(mkxnup.convert(bytes(buf)))
        self.assertEqual(entries["kernel"], bytes(image))

    def test_the_kernel_inside_the_payload_is_refused_when_its_arithmetic_overflows(self):
        KERNEL_VA = 0xfffffff007000000
        hdr = struct.pack("<8I", 0xFEEDFACF, 12, 0, 1, 1, 72, 0, 0)
        seg = struct.pack("<II16s4Q4i", 0x19, 72, b"__TEXT\0" + b"\0" * 8, KERNEL_VA, 1, 1 << 63, (1 << 63) + 1, 0, 0, 0, 0)
        kernel = hdr + seg                              # a kernel whose segment overflows, itself whole in the payload
        with self.assertRaises(mkxnup.MkXnupError):
            mkxnup._rebuild_kernel(kernel, [(KERNEL_VA, 1, 0, len(kernel))], 0)

    def test_the_old_payload_is_refused_when_it_is_not_one(self):
        good = self.payload()
        self.assertRaises(mkxnup.MkXnupError, mkxnup.convert, b"\0" * 0x400)
        self.assertRaises(mkxnup.MkXnupError, mkxnup.convert, b"X" * 0x400)
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            mkxnup.convert(good[:8] + struct.pack("<I", 2) + good[12:])
        self.assertIn("unsupported payload version", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            mkxnup.convert(good[:12] + struct.pack("<I", 0) + good[16:])
        self.assertIn("no segments", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            mkxnup.convert(good[:0x2a8 + 16])
        self.assertIn("truncated", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            mkxnup.convert(good[:0x48] + b"x" * 608 + good[0x2a8:])
        self.assertIn("no end", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            mkxnup.convert(good[:0x20] + struct.pack("<Q", 1 << 40) + good[0x28:])
        self.assertIn("device tree", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            mkxnup.convert(good[:0x2c0] + struct.pack("<Q", 1 << 20) + good[0x2c8:])
        self.assertIn("past the payload", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            self.ramdisk = b"x"
            two = self.payload()
            self.ramdisk = None
            start = struct.unpack_from("<Q", two, 0x2a8)[0]
            mkxnup.convert(two[:0x2c8] + struct.pack("<Q", start) + two[0x2d0:])
        self.assertIn("overlap", str(seen.exception))
        with self.assertRaises(mkxnup.MkXnupError) as seen:
            at_kernel, = struct.unpack_from("<Q", good, 0x2a8 + 16)
            mkxnup.convert(good[:at_kernel] + b"X" + good[at_kernel + 1:])
        self.assertIn("Mach-O", str(seen.exception))



if __name__ == "__main__":
    unittest.main()
