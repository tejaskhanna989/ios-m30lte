#!/usr/bin/env python3
"""Read-only checks for the fail-closed M30LTE U-Boot scaffold."""
from pathlib import Path
import re

UBOOT = Path(__file__).resolve().parents[1]
ROOT = UBOOT.parent

REQUIRED = [
    "README.md",
    "UPSTREAM.md",
    "profiles/samsung/m30lte/README.md",
    "profiles/samsung/m30lte/profile.env.template",
    "profiles/samsung/m30lte/u-boot/files/README.md",
    "board/samsung/m30lte/README.md",
    "configs/README.md",
    "configs/m30lte_defconfig.template",
    "patches/README.md",
    "patches/m30lte/README.md",
    "docs/m30lte-board-plan.md",
    "scripts/build-m30lte.sh",
    "scripts/check-scaffold.py",
    "tests/test_scaffold.py",
]


def check():
    for name in REQUIRED:
        p = UBOOT / name
        assert p.is_file(), f"missing {p}"
        assert p.stat().st_size > 0, f"empty {p}"

    readme = (UBOOT / "README.md").read_text()
    for phrase in [
        "SM-M305F", "m30lte", "Exynos 7904", "S5E7904", "Samsung", "S-Boot",
        "uboot-m30lte/shared/u-boot", "mach.development.m30lte", "no hardware value is verified",
        "tejaskhanna989/ios-m30lte", "GitHub Releases", "existing `tejaskhanna989/ios-m30lte` repository",
    ]:
        assert phrase.lower() in readme.lower(), f"README lacks {phrase!r}"

    profile = (UBOOT / "profiles/samsung/m30lte/profile.env.template").read_text()
    assert "UNBOOT_DEFCONFIG" not in profile
    assert "UBOOT_DEFCONFIG=m30lte_defconfig" in profile
    assert not (UBOOT / "profiles/samsung/m30lte/profile.env").exists(), "no unverified buildable profile"
    assert not (UBOOT / "profiles/samsung/m30lte/u-boot/files/configs/m30lte_defconfig").exists(), "no invented defconfig"

    template = (UBOOT / "configs/m30lte_defconfig.template").read_text()
    assert not re.search(r"(?m)^\s*CONFIG_[A-Za-z0-9_]+\s*=", template)
    assert "DO NOT BUILD" in template

    build = (UBOOT / "scripts/build-m30lte.sh").read_text()
    for marker in [
        "set -euo pipefail", "PROFILE=samsung/m30lte", "HAKIOS_PROFILE_ROOT",
        "m30lte_defconfig.template is not enough", "profile.env.template is not enough",
        "uboot-m30lte/shared", "U-Boot did not produce", "SHA256SUMS", "u-boot-m30lte.bin",
    ]:
        assert marker in build, f"build script lacks {marker!r}"
    assert "m30lte-ios" not in build, "build script still depends on the old workspace"
    for forbidden in ["fastboot", "heimdall", "odin4", "mkpart", "repartition", "mke2fs", "wipefs", "fw_setenv"]:
        assert forbidden not in build.lower(), f"forbidden operation in build script: {forbidden}"

    workflow = ROOT / ".github/workflows/uboot-m30lte-release.yml"
    assert workflow.is_file(), f"missing {workflow}"
    w = workflow.read_text()
    for marker in ["m30lte-uboot-v", "SHA256SUMS", "contents: write", "gh release create", "tejaskhanna989/ios-m30lte"]:
        assert marker in w, f"release workflow lacks {marker!r}"
    assert "git push" not in w
    assert "fastboot" not in w.lower()
    assert "heimdall" not in w.lower()

    # Recovery check for active XNU loader source; this audit must not leave a placeholder.
    payload = ROOT / "arch/arm64/boot/src/payload.c"
    if payload.exists():
        source = payload.read_text()
        assert "PLACEHOLDER - DO NOT WRITE" not in source
        for marker in ["memsize_usable", "physical_handoff", "adt_size", "memsize", "adt"]:
            assert marker in source, f"active payload lost {marker}"


if __name__ == "__main__":
    check()
    print("M30LTE U-Boot scaffold checks: PASS (scaffold only; no hardware verification)")
