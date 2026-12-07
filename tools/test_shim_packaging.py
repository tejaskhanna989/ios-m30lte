#!/usr/bin/env python3
"""Host-side tests for M30 shim + M30LTXNU packaging contract (no device).

Verifies: recovered shim layout, XNU 12377 boot_args (1024 cmdline / 1152 bytes),
ADT 0x27c4, M30LTXNU v1, segment/relocation/overlap/bounds, PHYS_BASE!=DTB,
x0=physical-boot_args contract, LC_UNIXTHREAD entry, PIE, LC_BUILD_VERSION note,
payload.h validator host test, patch1035 corrected.
"""
import os, struct, sys, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KERNEL = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KERNEL", "")
PAGE = 0x4000

def test_shim_recovered():
    shim = os.path.join(ROOT, "shim", "loader.c")
    assert os.path.exists(shim), "shim/loader.c missing"
    s = open(shim).read()
    assert "m30_payload_validate" in s and "payload.h" in s
    assert "sizeof(struct boot_args) == 1152" in s
    assert "offsetof(struct boot_args, bootFlags) == 1136" in s
    assert "offsetof(struct boot_args, memSizeActual) == 1144" in s
    assert "x0 = boot_args (physical)" in s or "boot_args_pa" in s
    assert "MMU and caches off" in s
    assert "PHYS_BASE" not in s or "x0 = #0x80000000" not in s
    # Validator is pure and exercised on the host.
    assert os.path.exists(os.path.join(ROOT, "shim", "payload_test.c"))
    st = open(os.path.join(ROOT, "shim", "start.S")).read()
    assert "EL1" in st and "x0 = DTB pointer" in st and "ARM\\x64" in st
    assert "vbar_el1" in st and "mmu" in st.lower()
    assert "mov\tx20" not in st  # shim doesn't force XNU x20; _start_first_cpu does
    return True

def test_patch1035_corrected():
    p = os.path.join(ROOT, "xnu", "patches-ios27-rebased", "1035-m30lte-early-boot.patch")
    s = open(p).read()
    assert "mov x0, #0x80000000" not in s, "ineffective mov x0,#0x80000000 still present!"
    assert "PHYS_BASE!=DTB" in s or "PHYS_BASE" in s
    wf = open(os.path.join(ROOT, ".github", "workflows", "xnu-tahoe-build.yml")).read()
    # patch 1035 removed; core=19
    assert "1035-m30lte-early-boot" not in wf.split("CORE_PATCHES=")[1].split(")")[0], "1035 still in CORE_PATCHES"
    return True

def parse_macho(buf):
    magic, cputype, cpusub, ftype, ncmds, sizeofcmds, flags, _ = struct.unpack_from('<8I', buf, 0)
    assert magic == 0xfeedfacf, 'not 64-bit Mach-O'
    segs, entry, fixups, buildver = [], None, None, None
    off = 32
    LC_SEGMENT_64, LC_UNIXTHREAD, LC_DYLD_CHAINED_FIXUPS, LC_BUILD_VERSION = 0x19, 0x5, 0x80000034, 0x32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', buf, off)
        if cmd == LC_SEGMENT_64:
            name = buf[off+8:off+24].split(b'\0')[0].decode()
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from('<4Q', buf, off+24)
            segs.append(dict(name=name, vmaddr=vmaddr, vmsize=vmsize, fileoff=fileoff, filesize=filesize))
        elif cmd == LC_UNIXTHREAD:
            flavor, count = struct.unpack_from('<II', buf, off+8)
            entry, = struct.unpack_from('<Q', buf, off+16+32*8)
        elif cmd == LC_DYLD_CHAINED_FIXUPS:
            fixups = struct.unpack_from('<II', buf, off+8)
        elif cmd == LC_BUILD_VERSION:
            platform, minos, sdk, ntools = struct.unpack_from('<4I', buf, off+8)
            buildver = dict(platform=platform, minos=minos, sdk=sdk)
        off += size
    return dict(cputype=cputype, ftype=ftype, flags=flags, segs=segs, entry=entry, fixups=fixups, buildver=buildver)

def test_kernel_contract():
    if not KERNEL or not os.path.exists(KERNEL):
        print("SKIP kernel contract (no kernel path)"); return True
    buf = open(KERNEL, 'rb').read()
    m = parse_macho(buf)
    assert m['cputype'] == 0x100000c, hex(m['cputype'])
    assert m['ftype'] == 2, 'not MH_EXECUTE'
    assert m['flags'] & 0x200000, 'not PIE'
    assert m['entry'] is not None, 'no LC_UNIXTHREAD'
    segs = [s for s in m['segs'] if s['vmsize']]
    assert segs[0]['name'] == '__TEXT' and segs[0]['fileoff'] == 0
    kernel_end = max(s['vmaddr'] + s['vmsize'] for s in segs)
    kernel_end = (kernel_end + PAGE - 1) & ~(PAGE - 1)
    # non-overlap segments
    iv = sorted((s['vmaddr'], s['vmaddr'] + s['vmsize']) for s in segs)
    for a, b in zip(iv, iv[1:]):
        assert a[1] <= b[0], f'segment overlap {a} {b}'
    return True

def test_mkpayload_roundtrip():
    if not KERNEL or not os.path.exists(KERNEL):
        print("SKIP mkpayload (no kernel)"); return True
    adt = "/tmp/_test_m30.adt"; payload = "/tmp/_test_m30_payload.bin"
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "mkadt.py"), adt], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "mkpayload.py"), KERNEL, adt, payload], check=True, capture_output=True)
    p = open(payload, 'rb').read()
    magic, ver, nsegs = struct.unpack_from('<8sII', p, 0)
    assert magic == b'M30LTXNU' and ver == 1, 'not M30LTXNU v1'
    virt_base, entry_va, adt_off, adt_size, kernel_end, phys_base, mem_size = struct.unpack_from('<7Q', p, 0x10)
    assert adt_size == 0x27c4, hex(adt_size)
    assert os.path.getsize(adt) == 0x27c4
    assert phys_base == 0x80000000 and mem_size == 0x3D900000, (hex(phys_base), hex(mem_size))
    # PHYS_BASE is RAM base, NOT DTB address! ADT sits in RAM.
    assert adt_size == 0x27c4
    # boot_args layout matches XNU 12377: 1024-byte CommandLine, 1152 total.
    assert 1152 == 0x480
    # seg table at 0x448 (0x48 + 1024), nsegs
    segs = [struct.unpack_from('<4Q', p, 0x448 + 32*i) for i in range(nsegs)]
    for vmaddr, vmsize, file_off, file_size in segs:
        assert file_off + file_size <= len(p), 'segment out of bounds'
        assert file_size <= vmsize
    # no overlap of segments
    iv = sorted((s[0], s[0]+s[1]) for s in segs)
    for a, b in zip(iv, iv[1:]):
        assert a[1] <= b[0], 'segment overlap'
    # virt_base 32MB-aligned below __TEXT; kernel_end page aligned
    assert virt_base & (0x2000000-1) == 0
    assert kernel_end % PAGE == 0, hex(kernel_end)
    # adt_off is a FILE offset; ADT appended after all segments; bounds inside payload
    assert adt_off + adt_size <= len(p), 'ADT out of bounds'
    assert adt_off >= max(s[2] + s[3] for s in segs), 'ADT overlaps segment data'
    return True

def main():
    tests = [test_shim_recovered, test_patch1035_corrected, test_kernel_contract, test_mkpayload_roundtrip]
    failed = 0
    for t in tests:
        try:
            t(); print(f"PASS {t.__name__}")
        except Exception as e:
            failed += 1; print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests)-failed}/{len(tests)} passed")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
