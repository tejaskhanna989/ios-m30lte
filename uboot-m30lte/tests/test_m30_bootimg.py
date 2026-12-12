#!/usr/bin/env python3
"""Host tests for our original M30 BOOT-partition image packager.

Synthetic fixtures only; no real firmware, device, or partition access.
The packager must be self-contained (no shared-packager import), must patch
/chosen in the packaged DTB (bootargs + initrd range, matching the header),
and must label its output as an unsigned experimental image.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
SCRIPT = UBOOT / "scripts/make-m30-bootimg.py"

spec = importlib.util.spec_from_file_location("make_m30_bootimg", SCRIPT)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def uboot_fixture(size: int = 256) -> bytes:
    data = bytearray(size)
    data[0x38:0x3C] = b"ARM\x64"
    return bytes(data)


def dtb_fixture() -> bytes:
    """Minimal valid FDT built with the module's own serializer."""
    root = mod.FdtNode("")
    root.set_prop("#address-cells", struct.pack(">I", 2))
    root.set_prop("#size-cells", struct.pack(">I", 1))
    memory = mod.FdtNode("memory@80000000")
    memory.set_prop("device_type", b"memory\0")
    memory.set_prop("reg", struct.pack(">III", 0, 0x80000000, 0x3DA00000))
    chosen = mod.FdtNode("chosen")
    chosen.set_prop("bootargs", b"\0")
    root.children = [memory, chosen]
    rsvmap = b"\0" * 16  # terminating empty reserve entry
    return mod.serialize_fdt(root, rsvmap, (17, 16, 0))


def unpack_cells(data: bytes) -> int:
    value = 0
    for i in range(0, len(data), 4):
        value = (value << 32) | struct.unpack_from(">I", data, i)[0]
    return value


class BuildImageTest(unittest.TestCase):
    def _check_common(self, image, info, version):
        self.assertEqual(image[:8], b"ANDROID!")
        fields = struct.unpack_from("<10I", image, 8)
        self.assertEqual(fields[1], 0x80008000)   # kernel_addr
        self.assertEqual(fields[3], 0x81000000)   # ramdisk_addr
        self.assertEqual(fields[7], 2048)         # page size
        self.assertEqual(fields[8], version)      # header version
        self.assertEqual(image[64:64 + 16], b"console=ttySAC2\0")
        expected_hsize = mod.HEADER_SIZE_V1 if version == 1 else mod.HEADER_SIZE_V2
        self.assertEqual(struct.unpack_from("<I", image, mod.HEADER_SIZE_V1 - 4)[0], expected_hsize)
        self.assertEqual(image[2048 + 0x38:2048 + 0x3C], b"ARM\x64")
        packaged_dtb = image[info["dtb_offset_in_image"]:
                             info["dtb_offset_in_image"] + info["dtb_size"]]
        self.assertEqual(mod.chosen_prop(packaged_dtb, "bootargs"), b"console=ttySAC2\0")
        start = unpack_cells(mod.chosen_prop(packaged_dtb, "linux,initrd-start"))
        end = unpack_cells(mod.chosen_prop(packaged_dtb, "linux,initrd-end"))
        self.assertEqual(start, fields[3])                    # == ramdisk_addr
        self.assertEqual(end - start, fields[2])              # == ramdisk_size
        ram = image[info["ramdisk_offset_in_image"]:]
        magic, hver, count, hsize = struct.unpack_from("<4sIII", ram, 0)
        self.assertEqual((magic, hver, count), (b"HKUB", 1, 1))
        self.assertEqual(hsize, 16 + 32)
        name, off, size, crc, _rsv = struct.unpack_from("<16sIIII", ram, 16)
        self.assertEqual(name.rstrip(b"\0"), b"env")
        self.assertEqual(off, 4096)
        self.assertEqual(crc, zlib.crc32(ram[off:off + size]))
        self.assertEqual(len(image) % 2048, 0)
        self.assertEqual(mod.verify_image(image, None), [])
        return fields, packaged_dtb, ram

    def test_v2_layout_default(self):
        uboot, dtb = uboot_fixture(), dtb_fixture()
        image, info = mod.build_image(uboot, dtb, b"", "console=ttySAC2")
        fields, packaged_dtb, ram = self._check_common(image, info, 2)
        # v2: kernel is pure U-Boot; DTB is its own section after ramdisk.
        self.assertEqual(fields[0], len(uboot))
        self.assertEqual(info["dtb_offset_in_image"],
                         info["ramdisk_offset_in_image"] + 4096)
        dtb_size, dtb_addr = struct.unpack_from("<IQ", image, mod.HEADER_SIZE_V1)
        self.assertEqual(dtb_size, info["dtb_size"])
        self.assertEqual(dtb_addr, 0x81F00000)
        sha = hashlib.sha1()
        for part in (image[2048:2048 + fields[0]], ram[:fields[2]], b"", packaged_dtb):
            sha.update(part)
            sha.update(struct.pack("<I", len(part)))
        self.assertEqual(image[576:576 + 20], sha.digest())

    def test_v1_layout_appends_dtb(self):
        uboot, dtb = uboot_fixture(), dtb_fixture()
        image, info = mod.build_image(uboot, dtb, b"", "console=ttySAC2", 1)
        fields, packaged_dtb, ram = self._check_common(image, info, 1)
        self.assertEqual(fields[0], len(uboot) + info["dtb_size"])  # appended
        sha = hashlib.sha1()
        for part in (image[2048:2048 + fields[0]], ram[:fields[2]], b""):
            sha.update(part)
            sha.update(struct.pack("<I", len(part)))
        sha.update(struct.pack("<I", 0))
        self.assertEqual(image[576:576 + 20], sha.digest())

    def test_bad_uboot_magic_rejected(self):
        with self.assertRaises(ValueError):
            mod.build_image(b"\0" * 256, dtb_fixture(), b"", "console=ttySAC2")

    def test_bad_dtb_magic_rejected(self):
        bad = bytearray(dtb_fixture())
        bad[0:4] = b"NOPE"
        with self.assertRaises(ValueError):
            mod.build_image(uboot_fixture(), bytes(bad), b"", "console=ttySAC2")

    def test_truncated_dtb_rejected(self):
        with self.assertRaises(ValueError):
            mod.build_image(uboot_fixture(), dtb_fixture()[:-8], b"", "console=ttySAC2")

    def test_packager_is_self_contained(self):
        source = SCRIPT.read_text()
        self.assertNotIn("pack.py", source)
        self.assertNotIn("hakios_pack", source)
        self.assertNotIn("load_pack", source)

    def test_verify_rejects_tampered_magic_and_capacity(self):
        image, _info = mod.build_image(uboot_fixture(), dtb_fixture(), b"", "console=ttySAC2")
        tampered = bytearray(image)
        tampered[0:8] = b"NOTBOOT!"
        errors = mod.verify_image(bytes(tampered), None)
        self.assertTrue(any("magic" in e for e in errors), errors)
        errors = mod.verify_image(image, boot_partition_size=len(image) - 2048)
        self.assertTrue(any("capacity" in e for e in errors), errors)
        self.assertEqual(mod.verify_image(image, boot_partition_size=len(image)), [])


class SamsungLayoutTest(unittest.TestCase):
    """Stock-format layout decoded from the device recovery image."""

    def test_samsung_layout_fields_and_dtbh(self):
        uboot, dtb = uboot_fixture(), dtb_fixture()
        image, info = mod.build_samsung_image(uboot, dtb, b"", "console=ttySAC2")
        fields = struct.unpack_from("<10I", image, 8)
        self.assertEqual(fields[1], 0x10008000)   # kernel_addr (stock base)
        self.assertEqual(fields[3], 0x11000000)   # ramdisk_addr
        self.assertEqual(fields[5], 0x10F00000)   # second_addr
        self.assertEqual(fields[6], 0x10000100)   # tags_addr
        self.assertEqual(fields[7], 2048)         # page size
        self.assertEqual(fields[8], info["dtbh_size"])  # word40 = DTBH section size
        self.assertEqual(fields[0], len(uboot))   # kernel is pure U-Boot
        # DTBH section sits after the ramdisk.
        dtbh_off = info["ramdisk_offset_in_image"] + 4096
        self.assertEqual(image[dtbh_off:dtbh_off + 4], b"DTBH")
        ver, count = struct.unpack_from("<II", image, dtbh_off + 4)
        self.assertEqual((ver, count), (2, 1))
        entry = struct.unpack_from("<8I", image, dtbh_off + 12)
        self.assertEqual(entry[0], 0x1ECD)
        self.assertEqual(entry[1], 0x50A6)
        self.assertEqual(entry[2], 0x217584DA)
        self.assertEqual(entry[5], 0x800)         # DTB offset within section
        self.assertEqual(entry[6] % 0x800, 0)     # slot-aligned size
        self.assertEqual(entry[7], 0x20)
        packaged_dtb = image[dtbh_off + 0x800:dtbh_off + 0x800 + info["dtb_size"]]
        self.assertEqual(mod.chosen_prop(packaged_dtb, "bootargs"), b"console=ttySAC2\0")
        start = unpack_cells(mod.chosen_prop(packaged_dtb, "linux,initrd-start"))
        self.assertEqual(start, 0x11000000)
        # End marker present (unlocked S-Boot looks for it); ARM64 header stamped.
        self.assertEqual(image[-16:], b"SEANDROIDENFORCE")
        toff, isize, flags = struct.unpack_from("<3Q", image, 2048 + 8)
        self.assertEqual((toff, flags), (0x80000, 0xA))
        self.assertGreaterEqual(isize, len(uboot_fixture()))
        self.assertEqual(mod.verify_samsung_image(image, None), [])

    def test_samsung_verify_rejects_missing_trailer(self):
        image, _info = mod.build_samsung_image(uboot_fixture(), dtb_fixture(), b"", "console=ttySAC2")
        tampered = image[:-16] + b"XXXXXXXEXXXORCEX"
        errors = mod.verify_samsung_image(tampered, None)
        self.assertTrue(any("trailer" in e for e in errors), errors)


class XnuPayloadTest(unittest.TestCase):
    def test_xnup_round_trip_and_samsung_payload_entry(self):
        kernel = b"\xcf\xfa\xed\xfe" + b"K" * 5000  # synthetic Mach-O-ish fixture
        xnup = mod.build_xnup([("kernel", kernel), ("cmdline", b"cpus=1\0")])
        magic, size = struct.unpack_from("<II", xnup, 0)
        self.assertEqual(magic, 0x50554E58)
        self.assertEqual(size, len(xnup) - 8)
        image, info = mod.build_samsung_image(
            uboot_fixture(), dtb_fixture(), b"", "console=ttySAC2", xnup)
        self.assertEqual(mod.verify_samsung_image(image, None), [])
        ram = image[info["ramdisk_offset_in_image"]:]
        name, off, sz, _crc, _r = struct.unpack_from("<16sIIII", ram, 16)
        self.assertEqual(name.rstrip(b"\0"), b"payload")
        self.assertEqual(ram[off:off + sz], xnup)


def shim_fixture(size: int = 1024) -> bytes:
    """v68-contract shim fixture: EL stub encodings at slot+0."""
    data = bytearray(size)
    struct.pack_into("<I", data, 0, mod.V68_ENTRY_WORD)
    for i, enc in enumerate(mod.V68_STUB_ENCODINGS):
        struct.pack_into("<I", data, 0x40 + 4 * i, enc)
    return bytes(data)


class V68LayoutTest(unittest.TestCase):
    """v68 proven kernel-slot layout (recovered ios-boot.img fa3cdd88...)."""

    def test_v68_layout_fields_and_payload_slot(self):
        xnup = mod.build_xnup([("kernel", b"K" * 4096), ("cmdline", b"cpus=1\0")])
        image, info = mod.build_v68_image(shim_fixture(), xnup)
        fields = struct.unpack_from("<10I", image, 8)
        self.assertEqual(fields[0], info["kernel_size"])
        self.assertEqual(fields[1], 0x80080000)   # kernel_addr (v68)
        self.assertEqual(fields[2:6], (0, 0, 0, 0))  # ramdisk/second zero
        self.assertEqual(fields[6], 0x80000100)   # tags_addr (v68)
        self.assertEqual(fields[7], 2048)
        self.assertEqual(fields[8], 0)            # word40
        self.assertEqual(fields[9], 0x14000145)   # word44 (v68)
        self.assertEqual(image[48:56], b"m30lte\0\0")
        self.assertEqual(image[64:64 + 29], b"debug=0xc serial=3 keepsyms=1")
        # Payload appended inside the kernel slot at the fixed offset.
        off = 2048 + mod.PAYLOAD_SLOT_OFFSET
        self.assertEqual(image[off:off + 4], b"XNUP")
        self.assertEqual(image[off:off + len(xnup)], xnup)
        # Kernel ends the image: no ramdisk/DTBH/trailer sections.
        self.assertEqual(len(image), 2048 + info["kernel_size"])
        # v68 packer field: SHA1(kernel slot) at header offset 1600.
        self.assertEqual(image[1600:1620],
                         hashlib.sha1(image[2048:2048 + info["kernel_size"]]).digest())
        # No ARM64 header stamping over the executable stub.
        self.assertEqual(struct.unpack_from("<I", image, 2048)[0], mod.V68_ENTRY_WORD)
        self.assertNotEqual(image[2048 + 0x38:2048 + 0x3C], b"ARM\x64")
        self.assertEqual(mod.verify_v68_image(image, None), [])

    def test_v68_rejects_oversize_shim_and_bad_payload(self):
        xnup = mod.build_xnup([("kernel", b"K" * 64)])
        big = shim_fixture() + b"\0" * (mod.PAYLOAD_SLOT_OFFSET + 2048)
        with self.assertRaises(ValueError):
            mod.build_v68_image(big, xnup)
        with self.assertRaises(ValueError):
            mod.build_v68_image(shim_fixture(), b"NOPE" + b"\0" * 64)

    def test_v68_verify_rejects_wrong_kernel_addr(self):
        xnup = mod.build_xnup([("kernel", b"K" * 64)])
        image, _info = mod.build_v68_image(shim_fixture(), xnup)
        tampered = bytearray(image)
        struct.pack_into("<I", tampered, 12, 0x10008000)
        errors = mod.verify_v68_image(bytes(tampered), None)
        self.assertTrue(any("addresses mismatch" in e for e in errors), errors)


class CliTest(unittest.TestCase):
    def run_cli(self, folder: Path, *extra: str) -> subprocess.CompletedProcess:
        uboot = folder / "u-boot.bin"
        dtb = folder / "board.dtb"
        uboot.write_bytes(uboot_fixture())
        dtb.write_bytes(dtb_fixture())
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--u-boot", str(uboot), "--dtb", str(dtb),
             "-o", str(folder / "ios-m30lte-direct-xnu-boot.img"), *extra],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_cli_labels_image_unsigned_and_prints_sha256(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_cli(Path(folder))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("NOT flash-ready", result.stdout)
            self.assertIn("capacity: UNKNOWN", result.stdout)
            self.assertIn("console=ttySAC2", result.stdout)
            self.assertRegex(result.stdout, r"SHA256 [0-9a-f]{64}")
            out = Path(folder) / "ios-m30lte-direct-xnu-boot.img"
            self.assertEqual(
                hashlib.sha256(out.read_bytes()).hexdigest(),
                result.stdout.split("SHA256 ", 1)[1].split()[0],
            )

    def test_cli_capacity_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_cli(Path(folder), "--boot-partition-size", "2048")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("exceeds BOOT partition capacity", result.stderr)


if __name__ == "__main__":
    unittest.main()
