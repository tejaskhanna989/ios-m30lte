#!/usr/bin/env python3
"""Host-only checks for the M30LTE U-Boot overlay.

Standard library only, offline, read-only. These are structural/textual
checks, not a hardware model and not a proof that any value works on a phone.
"""
from __future__ import annotations

import re
import subprocess
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

UBOOT = Path(__file__).resolve().parents[1]
OVERLAY = UBOOT / "profiles/samsung/m30lte/u-boot/files"
DEFCONFIG = OVERLAY / "configs/m30lte_defconfig"
DTS = OVERLAY / "dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
BOARD_DIR = OVERLAY / "board/samsung/m30lte"
BOARD_C = BOARD_DIR / "m30lte.c"
BOARD_MK = BOARD_DIR / "Makefile"
HAKIOS_ENV = UBOOT / "shared/u-boot/files/board/hakios.env"
MANIFEST = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"
VERIFIER = UBOOT / "scripts/verify-m30-evidence.py"
PATCH = UBOOT / "patches/m30lte/0001-m30lte-board.patch"

# Source-level design constants (NOT physical M30 measurements).
# PAYLOAD_BASE/PAYLOAD_MAX come from shared cmd/hakios.c and pack.py.
PAYLOAD_BASE = 0xF0000000
PAYLOAD_MAX = 0x04000000 - 0x100000
# Vendor exynos7884-rmem.dtsi framebuffer handover region.
FRAMEBUFFER = (0xEC000000, 0x01400000)

REQUIRED_CONFIG = {
    "CONFIG_ARM": "y",
    "CONFIG_ARCH_EXYNOS": "y",
    "CONFIG_TARGET_EXYNOS_MOBILE": "y",
    "CONFIG_M30LTE_BOARD": "y",
    "CONFIG_SKIP_LOWLEVEL_INIT": "y",
    "CONFIG_POSITION_INDEPENDENT": "y",
    "CONFIG_DEFAULT_DEVICE_TREE": '"exynos/exynos7904-m30lte"',
    "CONFIG_CMD_HAKIOS": "y",
    "CONFIG_CMD_BOOTEFI": "y",
    "CONFIG_USB_FUNCTION_FASTBOOT": "y",
}

FORBIDDEN_CONFIG = (
    "CONFIG_CLK_EXYNOS7870",
    "CONFIG_CLK_EXYNOS850",
    "CONFIG_PINCTRL_EXYNOS78x0",
    "CONFIG_TARGET_A2CORELTE",
    "CONFIG_FASTBOOT_FLASH",
    "CONFIG_FASTBOOT_FLASH_MMC_DEV",
)

DONOR_TOKENS = ("exynos7870", "jackpotlte", "exynos850", "a2corelte", "a30", "a40s")


def parse_defconfig(text: str) -> dict[str, str]:
    """Read CONFIG_NAME=value assignments; comments and blanks are ignored."""
    result = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^(CONFIG_[A-Za-z0-9_]+)=(.*)$", stripped)
        if match:
            result[match.group(1)] = match.group(2).strip()
    return result


def check_defconfig(cfg: dict[str, str]) -> list[str]:
    errors = []
    for name, expected in REQUIRED_CONFIG.items():
        actual = cfg.get(name)
        if actual != expected:
            errors.append(f"defconfig: {name} must be {expected}, got {actual!r}")
    for name in FORBIDDEN_CONFIG:
        if name in cfg:
            errors.append(f"defconfig: {name} is not allowed in the M30 port")
    if "CONFIG_M30LTE" in cfg:
        errors.append("defconfig: CONFIG_M30LTE is not a defined Kconfig symbol")
    return errors


def _strip_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def parse_nodes(text: str) -> dict[str, str]:
    """Return {node_name: body} using a brace/stack scan (no DTC semantics)."""
    clean = _strip_comments(text)
    nodes: dict[str, str] = {}
    stack: list[tuple[str, int]] = []
    segment = ""
    for index, char in enumerate(clean):
        if char == "{":
            words = segment.split()
            name = words[-1] if words else "/"
            stack.append((name, index + 1))
            segment = ""
        elif char == "}":
            if stack:
                name, start = stack.pop()
                nodes[name] = clean[start:index]
            segment = ""
        elif char == ";":
            segment = ""
        else:
            segment += char
    return nodes


@dataclass(frozen=True)
class DtsInfo:
    compatibles: tuple[str, ...]
    nodes: dict[str, str]
    memory: tuple[tuple[int, int], ...]

    def status(self, name: str) -> str | None:
        body = self.nodes.get(name, "")
        match = re.search(r'status\s*=\s*"([^"]+)"', body)
        return match.group(1) if match else None

    def compatible(self, name: str) -> tuple[str, ...]:
        body = self.nodes.get(name, "")
        match = re.search(r'compatible\s*=\s*([^;]+);', body)
        if not match:
            return ()
        return tuple(re.findall(r'"([^"]+)"', match.group(1)))


def _cells(body: str, prop: str) -> list[int]:
    match = re.search(rf"\b{re.escape(prop)}\s*=\s*<([^>]*)>", body)
    if not match:
        return []
    return [int(cell, 0) for cell in match.group(1).split()]


def parse_dts(text: str) -> DtsInfo:
    nodes = parse_nodes(text)
    root_body = nodes.get("/", "")
    root_match = re.search(r'compatible\s*=\s*([^;]+);', root_body)
    root_compatibles = tuple(re.findall(r'"([^"]+)"', root_match.group(1))) if root_match else ()
    banks = []
    for name, body in nodes.items():
        if not name.startswith("memory@"):
            continue
        cells = _cells(body, "reg")
        if len(cells) >= 3:
            # Root is #address-cells=2 / #size-cells=1: <0 base size>.
            base = (cells[0] << 32) | cells[1]
            size = cells[2]
            if size:
                banks.append((base, size))
    return DtsInfo(root_compatibles, nodes, tuple(banks))


def check_dts(info: DtsInfo, text: str) -> list[str]:
    errors = []
    required = ("samsung,m30lte", "samsung,exynos7904", "samsung,Universal7904")
    for compatible in required:
        if compatible not in info.compatibles:
            errors.append(f"dts: root compatible lacks {compatible}")
    code = _strip_comments(text).lower()
    for token in DONOR_TOKENS:
        if token in code:
            errors.append(f"dts: donor token {token!r} must not appear in the M30 DTS")
    gic = ("arm,cortex-a15-gic" in info.compatible("interrupt-controller@12301000"))
    if not gic:
        errors.append("dts: GICv2 node (arm,cortex-a15-gic) is missing")
    if "arm,armv8-timer" not in info.compatible("timer"):
        errors.append("dts: ARM generic timer node is missing")
    if "samsung,exynos-dw-mshc" not in info.compatible("dwmmc0@13500000"):
        errors.append("dts: eMMC DWMMC node is missing")
    elif info.status("dwmmc0@13500000") != "okay":
        errors.append("dts: eMMC node is not enabled as in the vendor source")
    if info.status("usb@13600000") != "disabled":
        errors.append("dts: USB controller node must stay disabled until a VERIFIED PHY exists")
    if info.status("phy@135D0000") != "disabled":
        errors.append("dts: USB PHY node must stay disabled until a VERIFIED PHY exists")
    if "26000000" not in info.nodes.get("timer", ""):
        errors.append("dts: timer clock-frequency declaration is missing")
    return errors


def check_memory_layout(
    banks: tuple[tuple[int, int], ...],
    payload_base: int = PAYLOAD_BASE,
    payload_size: int = PAYLOAD_MAX,
    framebuffer: tuple[int, int] = FRAMEBUFFER,
) -> list[str]:
    """Pure range checks; no claim that these ranges exist on hardware."""
    errors = []
    if not banks:
        return ["memory: no DRAM banks declared"]
    ordered = sorted(banks)
    for (base, size), (other_base, other_size) in zip(ordered, ordered[1:]):
        if base + size > other_base:
            errors.append(f"memory: banks overlap: {base:#x}+{size:#x} / {other_base:#x}+{other_size:#x}")
    for base, size in ordered:
        if size <= 0:
            errors.append(f"memory: non-positive bank size at {base:#x}")

    payload_end = payload_base + payload_size
    if not any(base <= payload_base and payload_end <= base + size for base, size in banks):
        errors.append("memory: payload window is not contained in any declared DRAM bank")
    fb_base, fb_size = framebuffer
    if payload_base < fb_base + fb_size and fb_base < payload_end:
        errors.append("memory: payload window overlaps the source-level framebuffer reservation")
    return errors


def verify_hkub(data: bytes) -> list[str]:
    """Validate the shared HKUB container layout (magic, bounds, CRC)."""
    errors = []
    if len(data) < 16:
        return ["hkub: shorter than its header"]
    magic, version, count, header_size = struct_unpack(data[:16])
    if magic != b"HKUB":
        errors.append(f"hkub: bad magic {magic!r}")
    if version != 1:
        errors.append(f"hkub: unsupported version {version}")
    if count > 16:
        errors.append(f"hkub: too many entries ({count})")
    if header_size < 16 + 32 * count or header_size > len(data):
        errors.append("hkub: invalid header size")
    if errors:
        return errors
    for index in range(count):
        offset = 16 + index * 32
        name, entry_offset, size, crc, _reserved = struct_unpack_entry(data[offset:offset + 32])
        if entry_offset > len(data) or size > len(data) - entry_offset:
            errors.append(f"hkub: entry {name!r} runs past the container")
            continue
        if zlib.crc32(data[entry_offset:entry_offset + size]) != crc:
            errors.append(f"hkub: entry {name!r} failed CRC-32")
    return errors


def struct_unpack(head: bytes):
    import struct
    return struct.unpack("<4sIII", head)


def struct_unpack_entry(entry: bytes):
    import struct
    name, offset, size, crc, reserved = struct.unpack("<16sIIII", entry)
    return name.rstrip(b"\0").decode("ascii", "replace"), offset, size, crc, reserved


def verify_xnup(data: bytes) -> list[str]:
    if len(data) < 8:
        return ["xnup: shorter than its header"]
    if data[:4] != b"XNUP":
        return [f"xnup: bad magic {data[:4]!r}"]
    import struct
    declared = struct.unpack("<I", data[4:8])[0]
    errors = []
    if declared > len(data) - 8:
        errors.append(f"xnup: declared size {declared} exceeds available {len(data) - 8}")
    if len(data) - 8 > PAYLOAD_MAX:
        errors.append("xnup: payload exceeds the HakiOS design limit")
    return errors


def check_hakios_env(text: str) -> list[str]:
    values = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    errors = []
    for key in ("bootcmd", "hakios_start", "bootmenu_0", "hakios_sd_load"):
        if key not in values:
            errors.append(f"env: missing {key}")
    if "hakios load" not in values.get("bootcmd", ""):
        errors.append("env: bootcmd does not load the HakiOS container")
    if "hakios boot" not in values.get("hakios_start", ""):
        errors.append("env: hakios_start does not boot the loader")
    for key, value in values.items():
        if key == "hakios_sd_max":
            continue  # HakiOS generic design limit, not an M30 memory claim
        if re.search(r"0[xX][0-9A-Fa-f]+", value):
            errors.append(f"env: {key} contains a hard-coded address/size")
    return errors


def evidence_gate(files=None, manifest: Path = MANIFEST):
    """Run the existing evidence verifier over all M30 board files."""
    if files is None:
        files = [DEFCONFIG, DTS, *sorted(BOARD_DIR.glob("*.c"))]
    command = [sys.executable, str(VERIFIER), "--manifest", str(manifest)]
    for path in files:
        command.extend(("--scan", str(path)))
    env = {"PYTHONDONTWRITEBYTECODE": "1"}
    import os
    complete = dict(os.environ)
    complete.update(env)
    return subprocess.run(command, capture_output=True, text=True, env=complete, timeout=60)


def run_all() -> list[str]:
    """Run every structural check on the real overlay. Returns error strings."""
    errors = []
    for path in (DEFCONFIG, DTS, BOARD_C, BOARD_MK, HAKIOS_ENV, MANIFEST, VERIFIER, PATCH):
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"missing or empty required file: {path}")
    if errors:
        return errors
    cfg = parse_defconfig(DEFCONFIG.read_text())
    errors.extend(check_defconfig(cfg))
    dts_text = DTS.read_text()
    info = parse_dts(dts_text)
    errors.extend(check_dts(info, dts_text))
    errors.extend(check_memory_layout(info.memory))
    errors.extend(check_hakios_env(HAKIOS_ENV.read_text()))
    result = evidence_gate()
    if result.returncode:
        errors.append(f"evidence gate failed: {result.stderr.strip()}")
    return errors


def main() -> int:
    errors = run_all()
    if errors:
        for error in errors:
            print(f"validate-m30-board: ERROR: {error}", file=sys.stderr)
        print(f"validate-m30-board: FAIL ({len(errors)} error(s))", file=sys.stderr)
        return 1
    print(
        "validate-m30-board: PASS (structure only; no hardware, boot, USB or payload claim)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
