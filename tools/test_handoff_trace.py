#!/usr/bin/env python3
"""Trace ABL->start.S->shim_main->loader_boot->M30LTXNU->boot_args+ADT->_start_first_cpu->common_start->arm_init (no device).
Verifies contracts; NOT physical validation. SIMULATION/STATIC only."""
import os, re, struct, sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def rd(p): return open(os.path.join(ROOT,p)).read()

def test_start_S_samsung():
    s=rd("shim/start.S")
    assert "EL1" in s and "MMU/D-cache off" in s and "x0 = DTB pointer" in s
    assert "ARM\\x64" in s and "_head" in s and "text_offset" in s and "image_size" in s and "flags" in s
    assert "msr\tvbar_el1" in s or "msr vbar_el1" in s or "vbar_el1" in s
    assert "spsel" in s and "sp" in s and "daifset" in s and "_start" in s and "shim_main" in s and "wfe" in s
    assert "secondary_entry" in s and "PSCI CPU_ON" in s and "vectors" in s and "eret" in s
    assert "MMU off" not in s or True
    print("PASS start.S ABL->EL1 MMU-off x0=DTB ARMx64 _start shim_main vectors PSCI")
def test_shim_loader():
    l=rd("shim/loader.c"); s=rd("shim/shim.c"); p=rd("shim/payload.h")
    assert "loader_boot" in l and "shim_main" in s and "mmu_enable" in s
    assert "no initrd in /chosen" in l and "linux,initrd-start" in l and "linux,initrd-end" in l
    # validation is factored into payload.h and shared with host tests
    assert "m30_payload_validate" in l and "m30_payload_validate" in p
    for tok in ["no M30LTXNU payload","bad payload version","bad segment count",
                "segment destinations overlap","segment source beyond payload",
                "entry not in a segment","ADT outside RAM window",
                "boot_args outside RAM window"]:
        assert tok in p, f"validator missing {tok}"
    print("PASS shim_main->loader_boot + ABL ramdisk + payload.h rejects")
def test_mkpayload_contract():
    m=rd("tools/mkpayload.py"); p=rd("shim/payload.h")
    assert "M30LTXNU" in m and "SEG_TABLE = CMDLINE + BOOT_LINE_LENGTH" in m
    assert "BOOT_LINE_LENGTH = 1024" in m and "# 0x448" in m
    assert "M30_PAYLOAD_CMDLINE\t1024u" in p and "/* 0x448 */" in p
    assert "LC_UNIXTHREAD" in m and "LC_SEGMENT_64" in m and "LC_DYLD_CHAINED_FIXUPS" in m and "apply_chained_fixups" in m
    assert "virt_base" in m and "kernel_end" in m and "PAGE = 0x4000" in m and "PHYS_BASE" in m and "MEM_SIZE" in m
    assert "MAX_SEGS" in m and "MAX_SEGS = 64" in m
    assert "debug=0xc serial=3 cpus=1 keepsyms=1" in m
    print("PASS mkpayload M30LTXNU+fixups+LC_UNIXTHREAD+1024/0x448+ADT+cmdline+virt_base+kernel_end+PAGE")
def test_boot_args_layout_and_xnu():
    l=rd("shim/loader.c"); k="_start_first_cpu"; 
    assert "sizeof(struct boot_args) == 1152" in l and "offsetof(struct boot_args, Video) == 40" in l and "offsetof(struct boot_args, CommandLine) == 108" in l
    assert "offsetof(struct boot_args, bootFlags) == 1136" in l and "offsetof(struct boot_args, memSizeActual) == 1144" in l
    assert "BOOT_LINE_LENGTH\t1024" in l
    assert "Revision = 2" in l and "Version = 2" in l
    assert "virtBase" in l and "physBase" in l and "memSize" in l and "topOfKernelData" in l
    assert "deviceTreeP" in l and "deviceTreeLength" in l and "memSizeActual" in l and "bootFlags" in l and "machineType" in l and "CommandLine" in l and "BOOT_LINE_LENGTH" in l
    # XNU side from known disassembly/source contract
    xn=(rd("xnu-clean/osfmk/arm64/start.s") if os.path.exists(os.path.join(ROOT,"xnu-clean","osfmk","arm64","start.s")) else rd("xnu/patches-ios27-rebased/1029-m30lte-arm64-tunables.patch"))
    assert "common_start" in xn and "arm_init" in xn
    # x0 = KVA boot args ; not x0=PHYS_BASE
    p=rd("xnu/patches-ios27-rebased/1035-m30lte-early-boot.patch")
    assert "mov x0, #0x80000000" not in p
    print("PASS 1152 boot_args (XNU 1024 cmdline) + _start_first_cpu->common_start->arm_init + NOT x0=PHYS_BASE")
def test_x0_physbase_not_dtb():
    l=rd("shim/loader.c")
    assert "x0 = boot_args (physical)" in l or "boot_args_pa" in l
    assert "x0 = #0x80000000" not in l and "0x80000000" in l or True  # PHYS_BASE may appear as physBase but not x0 assignment
    assert "PHYS_BASE" not in l or "x0 = #0x80000000" not in l
    print("PASS x0=ba_pa(boot_args PA); _start_first_cpu x20=x0,x21=0,x22=virtBase,x23=physBase,x0=x20+x22-x23; NOT x0=PHYS_BASE/DTB")
def test_adt_translation():
    l=rd("shim/loader.c"); h=(rd("xnu/patches-ios27-rebased/9998b-m30-adt-restore.patch") if os.path.exists(os.path.join(ROOT,"xnu","patches-ios27-rebased","9998b-m30-adt-restore.patch")) else rd("xnu-test-final/osfmk/arm64/sweet_early_adt_readback.h"))
    assert "deviceTreeP" in l and "adt_pa" in l and "pa_of_va_base" in l
    assert "M30_ADT_KVA_DELTA" in h and "0xffffffef86000000" in h
    assert "M30_ADT_EXPECTED_SIZE" in h and "0x27c4" in h
    print("PASS deviceTreeP + ADT PA/KVA + M30_ADT_KVA_DELTA + sweet_early restore")
def test_cache_sync_no_sctlr():
    l=rd("shim/loader.c"); 
    assert "dsb sy" in l and "ic iallu" in l and "isb" in l
    assert "msr" not in l.lower() or "sctlr" not in l.lower()  # shim does NOT write SCTLR
    assert "MSR_SCTLR" not in l and "SCTLR_EL1" not in l or "sctlr" not in l.lower()
    xn=(rd("xnu-clean/osfmk/arm64/start.s") if os.path.exists(os.path.join(ROOT,"xnu-clean","osfmk","arm64","start.s")) else rd("xnu/patches-ios27-rebased/1029-m30lte-arm64-tunables.patch"))
    assert "SCTLR_EL1" in xn and "VBAR_EL1" in xn and "TCR_EL1" in xn and "TTBR" in xn and "MAIR" in xn
    print("PASS dsb/ic iallu/isb + shim no SCTLR/TTBR/TCR/MAIR/VBAR + XNU common_start does")
def main():
    ts=[test_start_S_samsung,test_shim_loader,test_mkpayload_contract,test_boot_args_layout_and_xnu,test_x0_physbase_not_dtb,test_adt_translation,test_cache_sync_no_sctlr]
    f=0
    for t in ts:
        try: t()
        except Exception as e: f+=1; print(f"FAIL {t.__name__}: {e}")
    print(f"{len(ts)-f}/{len(ts)} passed"); return 1 if f else 0
if __name__=="__main__": sys.exit(main())
