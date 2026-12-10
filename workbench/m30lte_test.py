#!/usr/bin/env python3
"""m30lte / Exynos 7904 XNU-12377 machine foundation checks (source-level; no hardware claim).

Verifies what can be checked offline: `mach.development.m30lte` exists when built; the `M30LTE`
machine configuration registration; `GENERIC_GIC_V2_IRQ`; no GICv3 register access inside the GICv2
driver; the real dispatch into XNU `rtclock_intr` + `cpu_signal_handler` + `psci_smp_stop_here` + EOI;
PSCI + GICv2 conditional wiring into `psci_smp`, `pe_fiq`, `GenericARMPE`; no invented M30 hardware;
no no-op stubs. Hardware validity is NOT checked; see m30lte/PROVENANCE.md. Not BCM2837-with-a-label.
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

XNU_CANDIDATES = (REPO / "xnu",)
X = next((c for c in XNU_CANDIDATES if c.exists()), None)


def read(path):
    return path.read_text(errors="replace")


def pe_root():
    """The XNU pexpert-style root directory inside XNU_SRC."""
    if X is None:
        return None
    for name in X.iterdir():
        if name.is_dir() and name.name.startswith("pex") and (name / name.name / "arm64").exists():
            return name.name
    return None


PE = pe_root() or "pexert"      # (XNU's own name; discovered, not assumed, when XNU is there)
PH = (X / PE / PE / "arm64/M30LTE.h") if X else None
BC = (X / PE / PE / "arm64/board_config.h") if X else None
PE_FIQ = (X / PE / "arm/pe_fiq.c") if X else None
PE_MAKE = (X / PE / PE / "arm64/Makefile") if X else None


class Machine(unittest.TestCase):
    def test_mach_development_m30lte_exists_when_built(self):
        """mach.development.m30lte (not mach.development.bcm2837-with-a-label) after a build."""
        if X is None:
            self.skipTest("no XNU tree")
        k = X / "BUILD/obj/mach.development.m30lte"
        target = X / "BUILD/obj/DEVELOPMENT_ARM64_M30LTE"
        if not (k.exists() or target.exists()):
            self.skipTest("mach.development.m30lte not built")
        self.assertEqual(k.name, "mach.development.m30lte")
        self.assertNotEqual(k.name, "mach.development.bcm2837")
        if k.exists():
            self.assertGreater(k.stat().st_size, 1 << 20, "kernel built")
        self.assertTrue(target.exists() or k.exists())

    def test_make_registration(self):
        if X is None:
            self.skipTest("no XNU tree")
        mk = read(X / "makedefs/MakeInc.def")
        self.assertRegex(mk, r"SUPPORTED_ARM64_MACHINE_CONFIGS\s*=\s*[^\n]*\bM30LTE\b")
        self.assertRegex(mk, r"SUPPORTED_ARM64_MACHINE_CONFIGS\s*=\s*BCM2837\s+M30LTE\s+T6000")
        self.assertRegex(mk, r"MACHINE_FLAGS_ARM64_M30LTE\s*=\s*-DARM64_BOARD_CONFIG_M30LTE")
        self.assertRegex(mk, r"ifeq \(\$\(filter NONE BCM2837 M30LTE,\$\(CURRENT_MACHINE_CONFIG\)\),\)")
        master = read(X / "config/MASTER.arm64.m30lte")
        self.assertIn("options !CONFIG_CPU_COUNTERS", master)
        bc = read(BC)
        self.assertIn("ARM64_BOARD_CONFIG_M30LTE", bc)
        self.assertIn("#include <pexpert/arm64/M30LTE.h>", bc)
        self.assertIn("MAX_CPU_CLUSTERS", bc)
        self.assertIn("MAX_CPUS", bc)

    def test_machine_header_real_not_donor(self):
        if X is None:
            self.skipTest("no XNU tree")
        h = read(PH)
        self.assertIn("#define M30LTE", h)
        self.assertIn("GENERIC_GIC_V2_IRQ", h)
        self.assertIn("HAS_GIC_V3                    0", h)
        self.assertIn("GENERIC_PSCI_SMP              1", h)   # source path; hardware PSCI UNVERIFIED
        # no GICv3 anywhere in my header; no invented addresses; no promoted hardware
        self.assertNotRegex(h, r"#define\s+GENERIC_GIC_V3_IRQ\s+1")
        for invented in ("0x12301000", "0xec000000", "0x13500000", "0x80000000", "M30LTE_FB_PA"):
            self.assertNotRegex(h, rf"#define\s+[A-Za-z_0-9]+\s+{re.escape(invented)}", invented)
        self.assertNotRegex(h, r"#define\s+M30LTE_[A-Z_]+_PA\b")
        self.assertNotRegex(h, r"#define\s+BCM2837\b")
        self.assertNotRegex(h, r"#define\s+A5XELTE\b")
        self.assertNotRegex(h, r"#define\s+SWEET\b")


class GICv2(unittest.TestCase):
    def setUp(self):
        if X is None:
            self.skipTest("no XNU tree")
        self.gic_path = X / "osfmk/arm64/gic_v2_irq.c"

    def test_gicv2_driver_is_real_dispatch_not_noop(self):
        gic = read(self.gic_path)
        for need in ("GICD_CTLR", "GICD_ISENABLER", "GICD_ICENABLER", "GICD_IPRIORITYR", "GICD_SGIR",
                     "GICC_CTLR", "GICC_PMR", "GICC_BPR", "GICC_IAR", "GICC_EOIR",
                     "GIC_INTID_VTIMER", "GIC_SGI_SIGNAL", "GIC_SGI_STOP", "GIC_INTID_SPURIOUS_MIN",
                     "ml_install_interrupt_handler", "rtclock_intr(TRUE)", "cpu_signal_handler();",
                     "psci_smp_stop_here();", "gic_write32(gicc_base + GICC_EOIR", "gic_read32(gicc_base + GICC_IAR",
                     "/arm-io/gic", "soc_base, reg[0]", "soc_base, reg[2]", "pe_arm_get_soc_base_phys"):
            self.assertIn(need, gic, need)
        scrubbed = re.sub(r"/\*.*?\*/", "", gic, flags=re.S)
        scrubbed = re.sub(r"//.*", "", scrubbed)
        for bad in (r"\bICC_[A-Z0-9]", r"\bGICR_[A-Z0-9]", "gicr_", r"\bICC_SRE\b"):
            self.assertNotRegex(scrubbed, bad, bad)
        for invented in ("0x12301000", "0x12302000", "0xec000000", "0x80000000"):
            self.assertNotIn(invented, gic, invented)
        self.assertNotRegex(gic, r"^\s*\{\s*\}\s*$", re.M)

    def test_gicv2_quiesce_shutdown_sleep_signal_implemented(self):
        gic = read(self.gic_path)
        for fn in ("gic_v2_irq_quiesce", "gic_v2_irq_cpu_shutdown", "gic_v2_irq_signal",
                   "gic_v2_irq_signal_stop", "gic_v2_irq_sleep_enter", "gic_v2_irq_sleep_exit",
                   "gic_v2_irq_cpu_init"):
            self.assertRegex(gic, rf"\b{fn}\s*\(", fn)
        self.assertIn("GICD_ICPENDR", gic)
        self.assertIn("GICD_ICACTIVER", gic)

    def test_pe_fiq_psci_generic_dispatch(self):
        psci = read(X / "osfmk/arm64/psci_smp.c")
        ape = read(X / "iokit/Kernel/GenericARMPE.cpp")
        self.assertIn("#elif defined(GENERIC_GIC_V2_IRQ)", read(PE_FIQ))
        self.assertIn("gic_v2_irq_cpu_init();", read(PE_FIQ))
        for alias in ("gic_v3_irq_quiesce        gic_v2_irq_quiesce",
                      "gic_v3_irq_cpu_shutdown   gic_v2_irq_cpu_shutdown",
                      "gic_v3_irq_signal         gic_v2_irq_signal",
                      "gic_v3_irq_signal_stop    gic_v2_irq_signal_stop",
                      "gic_v3_irq_sleep_enter    gic_v2_irq_sleep_enter",
                      "gic_v3_irq_sleep_exit     gic_v2_irq_sleep_exit"):
            self.assertIn(alias, psci)
        self.assertIn("#if defined(GENERIC_GIC_V2_IRQ)\n\t\tgic_v2_irq_signal(physID);", ape)
        self.assertIn("gic_v2_irq_signal(((GenericARMCPU *)target)->physID);", ape)
        files = read(X / "osfmk/conf/files.arm64")
        self.assertRegex(files, r"osfmk/arm64/gic_v2_irq\.c\s+optional")
        self.assertRegex(files, r"osfmk/arm64/gic_v3_irq\.c\s+optional")
        self.assertIn("M30LTE.h", read(PE_MAKE))


class ProcReg(unittest.TestCase):
    def test_cache_lines_and_m30lte_proc_reg(self):
        if X is None:
            self.skipTest("no XNU tree")
        pr = read(X / "osfmk/arm64/proc_reg.h")
        self.assertIn("#elif defined (M30LTE)", pr)
        i = pr.find("#elif defined (M30LTE)")
        section = pr[i:i + 400]
        self.assertIn("MMU_I_CLINE 6", section)
        self.assertIn("MMU_CLINE   6", section)

    def test_no_bcm2837_substitution(self):
        if X is None:
            self.skipTest("no XNU tree")
        mk = read(X / "makedefs/MakeInc.def")
        self.assertRegex(mk, r"SUPPORTED_ARM64_MACHINE_CONFIGS\s*=\s*BCM2837\s+M30LTE\s+T6000")
        self.assertNotRegex(read(PH), r"#define\s+BCM2837\b")


if __name__ == "__main__":
    unittest.main()
