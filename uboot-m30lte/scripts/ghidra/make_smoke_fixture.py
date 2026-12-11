#!/usr/bin/env python3
"""Create a tiny synthetic AArch64 fixture for the Ghidra CI smoke test.

This is NOT firmware and contains no proprietary data. It only proves that the
pinned Ghidra version, processor, BinaryLoader, post-script, and validator can
run end-to-end in GitHub Actions. The real analysis still requires the exact
hash-gated firmware input.
"""
import struct
import sys
from pathlib import Path

ANCHORS = [
    "ANDROID!",
    "boot.img",
    "recovery.img",
    "kernel size = 0x%x, ramdisk size = 0x%x",
    "Invalid DTB length",
    "loading boot image from %d..",
    "Starting kernel",
    "Verify_Signature_With_Signingtype",
    "pit_check_signature",
    "pit_check_system_signature",
    # Optional anchors used by the deeper export.
    "fastboot",
    "download mode",
    "ramdisk",
    "dtbo",
    "vendor_boot",
    "init_boot",
    "odin",
    "U-Boot",
    "secure boot",
    "signature",
    "eret",
    "EL2",
    "EL1",
    "smc",
    "boot mode",
    "reboot",
    "reason",
    "LPM",
    "charge",
]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: make_smoke_fixture.py <output.bin>", file=sys.stderr)
        return 2
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)

    # A few valid AArch64 instructions so Ghidra has code to disassemble:
    #   nop; ret; b .; ldr w0, [x0]
    code = b"".join(
        struct.pack("<I", insn)
        for insn in (
            0xD503201F,  # nop
            0xD65F03C0,  # ret
            0x14000000,  # b .
            0xB9400000,  # ldr w0, [x0]
        )
    )
    code = code.ljust(0x100, b"\x00")
    data = b"\x00".join(a.encode("ascii") for a in ANCHORS) + b"\x00"
    out.write_bytes(code + data)
    print(f"wrote {out} size={out.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
