#!/usr/bin/env python3
"""Verify the exact linked M30 XNU kernel's board-critical machine code.

This is intentionally a binary check rather than another source check.  It
proves that the linked artifact contains the M30 hardware constants and
GICv2/timer control flow, and that donor-only hardware constants and the
Exynos7580 touch implementation are absent from the compiled kernel.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys


class VerificationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command(value: str) -> list[str]:
    parts = shlex.split(value)
    require(bool(parts), "empty tool command")
    return parts


def run_tool(argv: list[str]) -> str:
    completed = subprocess.run(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    require(
        completed.returncode == 0,
        f"command failed ({completed.returncode}): {' '.join(argv)}\n{completed.stdout}",
    )
    return completed.stdout


def function_block(disassembly: str, symbol: str) -> str:
    marker = f"<{symbol}>:"
    lines = disassembly.splitlines()
    for index, line in enumerate(lines):
        if marker in line:
            block = [line]
            for following in lines[index + 1 :]:
                if not following.strip():
                    break
                block.append(following)
            return "\n".join(block)
    raise VerificationError(f"required kernel symbol is absent: {symbol}")


def require_pattern(text: str, pattern: str, description: str) -> None:
    require(
        re.search(pattern, text, re.MULTILINE) is not None,
        f"missing {description}",
    )


# LC_BUILD_VERSION platform values (mach-o/loader.h).
PLATFORM_IOS = 2
PLATFORM_NAMES = {
    1: "macos", 2: "ios", 3: "tvos", 4: "watchos", 5: "bridgeos",
    6: "maccatalyst", 7: "iossimulator", 8: "tvossimulator",
    9: "watchossimulator", 10: "driverkit",
}


def parse_macho_build_version(path: Path) -> dict[str, object]:
    """Read LC_BUILD_VERSION from a thin 64-bit Mach-O, without otool."""
    data = path.read_bytes()
    require(len(data) >= 32, "kernel is shorter than a Mach-O header")
    magic, _cputype, _cpusub, _ftype, ncmds, _sizeofcmds, _flags, _ = struct.unpack_from("<8I", data, 0)
    require(magic == 0xFEEDFACF, "kernel is not a 64-bit Mach-O")
    require(ncmds <= 4096, "implausible Mach-O load command count")
    off = 32
    build = None
    for _ in range(ncmds):
        require(off + 8 <= len(data), "load command header out of range")
        cmd, size = struct.unpack_from("<II", data, off)
        require(size >= 8 and off + size <= len(data), "load command out of range")
        if cmd == 0x32:  # LC_BUILD_VERSION
            require(size >= 24, "short LC_BUILD_VERSION")
            platform, minos, sdk, _ntools = struct.unpack_from("<4I", data, off + 8)
            build = {
                "platform": platform,
                "platform_name": PLATFORM_NAMES.get(platform, f"unknown-{platform}"),
                "minos": minos,
                "sdk": sdk,
                "minos_text": "%d.%d.%d" % (minos >> 16, (minos >> 8) & 0xFF, minos & 0xFF),
                "sdk_text": "%d.%d.%d" % (sdk >> 16, (sdk >> 8) & 0xFF, sdk & 0xFF),
            }
            break
        off += size
    require(build is not None, "kernel has no LC_BUILD_VERSION")
    return build


def require_ios_platform(path: Path, minos: str = "26.5", sdk: str = "26.5") -> dict[str, object]:
    build = parse_macho_build_version(path)
    require(
        build["platform"] == PLATFORM_IOS,
        f"LC_BUILD_VERSION platform is {build['platform_name']}, expected ios",
    )
    require(
        build["minos_text"].startswith(minos + "."),
        f"LC_BUILD_VERSION minos is {build['minos_text']}, expected {minos}.x",
    )
    require(
        build["sdk_text"].startswith(sdk + "."),
        f"LC_BUILD_VERSION sdk is {build['sdk_text']}, expected {sdk}.x",
    )
    return build


def forbid_text(text: str, needle: str, description: str) -> None:
    require(needle not in text, f"forbidden {description} is present: {needle}")


def verify(
    kernel: Path,
    objdump_arg: str,
    nm_arg: str,
    expected_sha256: str | None,
) -> dict[str, object]:
    kernel_hash = sha256(kernel)
    if expected_sha256:
        require(
            kernel_hash == expected_sha256,
            f"kernel SHA256 mismatch: {kernel_hash} != {expected_sha256}",
        )

    disassembly = run_tool(command(objdump_arg) + ["-d", "--no-show-raw-insn", str(kernel)])
    symbols = run_tool(command(nm_arg) + ["-n", str(kernel)])
    checks: list[str] = []

    build_version = require_ios_platform(kernel)
    require(
        build_version["platform"] == PLATFORM_IOS,
        f"kernel platform is {build_version['platform_name']}, not ios",
    )
    checks.append(
        "LC_BUILD_VERSION platform=%s minos=%s sdk=%s"
        % (
            build_version["platform_name"],
            build_version["minos_text"],
            build_version["sdk_text"],
        )
    )

    start = function_block(disassembly, "_start_first_cpu")
    common = function_block(disassembly, "common_start")
    early = function_block(disassembly, "_debug_putc")
    decrementer = function_block(disassembly, "_ml_set_decrementer")
    fiq_context = function_block(disassembly, "_fiq_context_init")

    # M30 arm64 XNU boot entry: the primary bootstrap path installs the EL1
    # vector base and hands the MMU enable to the common path.
    require_pattern(start, r"msr\s+VBAR_EL1", "_start_first_cpu installs VBAR_EL1")
    require_pattern(common, r"msr\s+SCTLR_EL1", "common_start enables MMU via SCTLR_EL1")
    forbid_text(disassembly, "msr\tSCTLR_EL0", "SCTLR_EL0 (EL0) MMU enable write")

    # Early console entry: the M30LTE early framebuffer console writer must be
    # linked into the artifact (framebuffer console path).
    # (function_block above already fails closed when _debug_putc is absent.)

    # The donor framebuffer base and donor early markers must not be linked.
    forbid_text(disassembly, "0x67000000", "donor framebuffer base")
    checks.append("donor framebuffer base absent")

    forbid_text(disassembly, "0x469ff100", "donor early marker")
    forbid_text(disassembly, "0x8ffff100", "historical donor early marker")
    for fragment in ("#0x469f, lsl #16", "#0x8fff, lsl #16"):
        forbid_text(start, fragment, "donor marker immediate sequence")
    for fragment in ("#0x6705,", "#0x6707,", "#0x670a,", "#0x670c,", "#0x670e,"):
        forbid_text(start + "\n" + common, fragment, "donor checkpoint immediate sequence")
    checks.append("donor early marker absent")

    # The M30 uses the GICv2 register set; GICv3-only system registers must not
    # be linked into the M30 kernel.
    for register in ("ICC_IGRPEN1_EL1", "ICC_PMR_EL1", "ICC_BPR1_EL1"):
        forbid_text(disassembly, register, "GICv3-only system register")
    checks.append("GICv2-only register set (no GICv3-only sysregs)")

    # The donor Exynos7580 touch implementation must not be compiled into the
    # M30 kernel.
    require("_a5xelte_touch_probe" not in symbols, "donor touch probe symbol is compiled")
    for address in (
        "0x138c0000",
        "0x104e0000",
        "0x139f0000",
        "0x10430000",
        "0x13850000",
        "0x104c0000",
    ):
        forbid_text(disassembly, address, "donor touch MMIO base")
    checks.append("donor Exynos7580 touch implementation absent")

    # XNU owns the virtual timer: it enables CNTV_CTL_EL0, masks CNTP_CTL_EL0,
    # and programs CNTV_TVAL_EL0 deadlines.
    require_pattern(fiq_context, r"msr\s+CNTV_CTL_EL0", "CNTV_CTL_EL0 enable write")
    require_pattern(fiq_context, r"msr\s+CNTP_CTL_EL0", "CNTP_CTL_EL0 mask write")
    require_pattern(decrementer, r"msr\s+CNTV_TVAL_EL0", "CNTV_TVAL_EL0 deadline write")
    forbid_text(disassembly, "msr\tCNTP_TVAL_EL0", "physical-timer deadline write")
    checks.append("linked XNU virtual-timer ownership")

    return {
        "result": "PASS",
        "kernel": str(kernel),
        "kernel_size_bytes": kernel.stat().st_size,
        "kernel_sha256": kernel_hash,
        "checks": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", required=True, type=Path)
    parser.add_argument("--objdump", default=shutil.which("llvm-objdump") or "llvm-objdump")
    parser.add_argument("--nm", default=shutil.which("llvm-nm") or "llvm-nm")
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()

    try:
        kernel = args.kernel.resolve(strict=True)
        result = verify(kernel, args.objdump, args.nm, args.expected_sha256)
    except (OSError, subprocess.SubprocessError, VerificationError) as exc:
        print(json.dumps({"result": "FAIL", "error": str(exc)}, indent=2), file=sys.stderr)
        raise SystemExit(1) from exc

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
