#!/usr/bin/env python3
"""M30 USB device-mode + safe Fastboot host tests; no physical access."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
OVERLAY = UBOOT / "profiles/samsung/m30lte/u-boot/files"
BOARD = OVERLAY / "board/samsung/m30lte"
DTS = OVERLAY / "dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
DEFCONFIG = OVERLAY / "configs/m30lte_defconfig"
PATCH = UBOOT / "patches/m30lte/0001-m30lte-board.patch"
MANIFEST = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"

RAM_BOOT = BOARD / "m30lte_ram_boot.c"
RAM_BOOT_H = BOARD / "m30lte_ram_boot.h"
RAM_BOOT_CMD = BOARD / "m30lte_ram_boot_cmd.c"
USB_PHY = BOARD / "m30lte_usb_phy.c"
M30LTE = BOARD / "m30lte.c"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def block(text: str, name: str) -> str:
    match = re.search(rf"{re.escape(name)}\s*\{{", text)
    assert match, name
    start = match.end()
    depth = 1
    index = start
    while index < len(text) and depth:
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
        index += 1
    return text[start:index - 1]


def evidence() -> dict:
    text = read(MANIFEST)
    raw = text.split("<!-- EVIDENCE_DATA_BEGIN -->", 1)[1].split("<!-- EVIDENCE_DATA_END -->", 1)[0]
    raw = re.search(r"```json\s*\n(.*?)\n\s*```", raw, re.DOTALL).group(1)
    return {record["id"]: record for record in json.loads(raw)["evidence"]}


class UsbControllerDtsTest(unittest.TestCase):
    def test_verified_m30_dwc3_controller_binding_and_status(self):
        usb = block(read(DTS), "usb@13600000")
        self.assertIn('compatible = "samsung,exynos-dwusb";', usb)
        self.assertIn("reg = <0x0 0x13600000 0x10000>;", usb)
        # Disabled until a VERIFIED Exynos7904 PHY exists (see DTS comment).
        self.assertIn('status = "disabled";', usb)
        self.assertIn("#address-cells = <2>;", usb)
        self.assertIn("#size-cells = <1>;", usb)
        self.assertIn("ranges;", usb)

        dwc3 = block(usb, "dwc3")
        self.assertIn('compatible = "synopsys,dwc3";', dwc3)
        self.assertIn("reg = <0x0 0x13600000 0x10000>;", dwc3)
        self.assertIn("interrupts = <0 135 0>;", dwc3)
        self.assertIn("phys = <&usbdrd_phy 0>, <&usbdrd_phy 1>;", dwc3)
        self.assertIn('phy-names = "usb2-phy", "usb3-phy";', dwc3)
        self.assertIn('dr_mode = "otg";', dwc3)
        self.assertIn('maximum-speed = "high-speed";', dwc3)
        self.assertIn("snps,quirk-frame-length-adjustment = <0x20>;", dwc3)

    def test_verified_exynos_usbdrd_phy_inventory_no_donor_variant(self):
        phy = block(read(DTS), "phy@135D0000")
        self.assertIn('compatible = "samsung,exynos-usbdrd-phy";', phy)
        self.assertIn("reg = <0x0 0x135D0000 0x200>", phy)
        self.assertIn("<0x0 0x135E0000 0x1000>", phy)
        self.assertIn("<0x0 0x135F0000 0x800>", phy)
        self.assertIn("samsung,pmu-syscon = <&pmu_system_controller>;", phy)
        self.assertIn("pmu_mask = <0x0>;", phy)
        self.assertIn("pmu_offset = <0x674>;", phy)
        self.assertIn("pmu_offset_dp = <0x66c>;", phy)
        self.assertIn("phy_version = <0x300>;", phy)
        self.assertIn("#phy-cells = <1>;", phy)
        self.assertIn('status = "disabled";', phy)
        phy_source = read(USB_PHY)
        for donor in ("exynos7870", "exynos850", "EXYNOS7870_USBDRD_PHY", "EXYNOS850_USBDRD_PHY"):
            self.assertNotIn(donor, phy_source, donor)

    def test_upstream_dwc3_and_m30_matching_integration(self):
        patch = read(PATCH)
        self.assertIn("drivers/usb/dwc3/dwc3-generic.c", patch)
        self.assertIn('+\t{ .compatible = "samsung,exynos-dwusb" },', patch)
        self.assertIn("CONFIG_DM_USB_GADGET=y", read(DEFCONFIG))
        self.assertIn("CONFIG_USB_DWC3=y", read(DEFCONFIG))
        self.assertIn("CONFIG_USB_DWC3_GENERIC=y", read(DEFCONFIG))
        self.assertIn("CONFIG_USB_GADGET=y", read(DEFCONFIG))
        self.assertIn("CONFIG_USB_FUNCTION_FASTBOOT=y", read(DEFCONFIG))
        self.assertIn("CONFIG_PHY=y", read(DEFCONFIG))

    def test_clocks_resets_regulators_pinctrl_and_phy_operations_are_not_invented(self):
        usb = block(read(DTS), "usb@13600000")
        phy = block(read(DTS), "phy@135D0000")
        dwc3 = block(usb, "dwc3")
        combined = "\n".join((usb.replace(dwc3, ""), phy, dwc3))
        for forbidden in (
            "clocks =", "clock-names", "resets", "reset-names", "reset-gpios",
            "vbus-supply", "vdd-supply", "regulator", "pinctrl-names", "pinctrl-0",
        ):
            self.assertNotIn(forbidden, combined, forbidden)
        self.assertNotIn("hs_tune_param", phy)
        records = evidence()
        for rid in ("VENDOR_USB_CLOCKS", "VENDOR_USB_RESETS", "VENDOR_USB_PINCTRL", "VENDOR_USB_REGULATORS", "VENDOR_USB_HS_TUNE"):
            self.assertIn(rid, records, rid)
        self.assertFalse(records["VENDOR_USB_CLOCKS"]["safe_for_implementation"])
        self.assertEqual(records["VENDOR_USB_RESETS"]["classification"], "UNKNOWN")
        self.assertFalse(records["VENDOR_USB_RESETS"]["safe_for_implementation"])

    def test_m30_phy_driver_fails_closed_every_operation(self):
        source = read(USB_PHY)
        self.assertIn("U_BOOT_DRIVER(m30lte_usbdrd_phy)", source)
        self.assertIn('.compatible = "samsung,exynos-usbdrd-phy"', source)
        for op in (".init", ".exit", ".reset", ".power_on", ".power_off"):
            self.assertIn(op, source, op)
        self.assertEqual(source.count("m30lte_usbdrd_phy_unsupported"), 6)
        self.assertIn("return -EOPNOTSUPP;", source)
        for forbidden in ("readl", "writel", "regmap_write", "regmap_update_bits", "clk_prepare", "reset_assert"):
            self.assertNotIn(forbidden, source, forbidden)


class SafeRamFastbootTest(unittest.TestCase):
    def test_fastboot_boot_is_rerouted_to_safe_m30_ram_boot_if_unset(self):
        source = read(M30LTE)
        self.assertIn('if (!env_get("fastboot_bootcmd"))', source)
        self.assertIn('env_set("fastboot_bootcmd", "m30lte_ram_boot");', source)
        patch = read(PATCH)
        # Existing reset-to-recovery/reboot/bootloader Fastboot dispatchers that
        # would write BCB are disabled; flash/erase were never enabled.
        for name in ("REBOOT_BOOTLOADER", "REBOOT_FASTBOOTD", "REBOOT_RECOVERY"):
            match = re.search(rf"\[FASTBOOT_COMMAND_{name}\].*?\.dispatch = NULL", patch, re.DOTALL)
            self.assertIsNotNone(match, name)
        self.assertNotIn("CONFIG_FASTBOOT_FLASH=y", read(DEFCONFIG))

    def test_command_only_accepts_ram_containers_and_calls_hakios_ram_path(self):
        source = read(RAM_BOOT_CMD)
        self.assertIn("U_BOOT_CMD(\n\tm30lte_ram_boot", source)
        self.assertIn("m30lte_ram_range_check", source)
        self.assertIn("m30lte_ram_banks_check", source)
        self.assertIn("m30lte_image_format", source)
        self.assertIn("CONFIG_FASTBOOT_BUF_SIZE", source)
        self.assertIn("gd->bd->bi_dram", source)
        self.assertIn("map_sysmem", source)
        self.assertIn('run_command("hakios load fastboot", 0)', source)
        self.assertIn('run_command("hakios boot", 0)', source)
        code = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
        code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)
        for forbidden in (
            "bootm", "flash", "erase", "blk_dwrite", "part_write", "mmc",
            "bcb_set", "bcb_store", "reset", "FLASH_MMC", "fastboot flash",
        ):
            self.assertNotIn(forbidden, code, forbidden)

    def test_ram_only_config_keeps_flash_erase_and_write_disabled(self):
        cfg = read(DEFCONFIG).lower()
        for forbidden in (
            "CONFIG_FASTBOOT_FLASH=y".lower(),
            "CONFIG_FASTBOOT_FLASH_MMC_DEV".lower() + "=",
            "CONFIG_FASTBOOT_FLASH_BLOCK=y".lower(),
            "CONFIG_FASTBOOT_CMD_OEM_FORMAT=y".lower(),
            "CONFIG_FASTBOOT_CMD_OEM_PARTCONF=y".lower(),
            "CONFIG_FASTBOOT_CMD_OEM_BOOTBUS=y".lower(),
            "CONFIG_CMD_MMC_SWRITE=y".lower(),
            "CONFIG_MMC_WRITE=y".lower(),
            "CONFIG_FS_FAT_WRITE=y".lower(),
        ):
            self.assertNotIn(forbidden, cfg, forbidden)

    def test_pure_range_and_format_helper_compiles_and_rejects_bad_bounds(self):
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        if not cc:
            self.skipTest("no host C compiler")
        harness = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "m30lte_ram_boot.h"
int main(void) {
    uint64_t banks[1][2] = { {0x80000000ULL, 0x1000ULL} };
    uint8_t hkub[4] = {'H','K','U','B'};
    uint8_t xnup[4] = {'X','N','U','P'};
    uint8_t loader[4] = {'M','Z',0,0};
    uint8_t nope[4] = {'N','O','P','E'};
    assert(m30lte_ram_range_check(0x80000000ULL, 4, 0x1000) == 0);
    assert(m30lte_ram_range_check(0, 4, 0x1000));
    assert(m30lte_ram_range_check(0x80000000ULL, 0, 0x1000));
    assert(m30lte_ram_range_check(0x80000000ULL, 3, 0x1000));
    assert(m30lte_ram_range_check(0x80000000ULL, 5, 4));
    assert(m30lte_ram_range_check(UINT64_MAX - 1, 4, UINT64_MAX));
    assert(m30lte_ram_banks_check(0x80000000ULL, 0x1000ULL, banks, 1) == 0);
    assert(m30lte_ram_banks_check(0x80000000ULL, 0x1001ULL, banks, 1));
    assert(m30lte_ram_banks_check(0x80000000ULL, 4, banks, 0));
    assert(m30lte_ram_banks_check(0x7fffffffULL, 4, banks, 1));
    assert(m30lte_ram_banks_check(UINT64_MAX - 1, 4, banks, 1));
    assert(m30lte_image_format(hkub) == M30LTE_IMAGE_HKUB);
    assert(m30lte_image_format(xnup) == M30LTE_IMAGE_XNUP);
    assert(m30lte_image_format(loader) == M30LTE_IMAGE_LOADER);
    assert(m30lte_image_format(nope) == M30LTE_IMAGE_UNKNOWN);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as folder:
            test_c = Path(folder) / "test_ram_boot.c"
            test_c.write_text(harness, encoding="utf-8")
            out = Path(folder) / "test_ram_boot"
            result = subprocess.run(
                [cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(BOARD), str(test_c), str(RAM_BOOT), "-o", str(out)],
                capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run([str(out)], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)


if __name__ == "__main__":
    unittest.main()
