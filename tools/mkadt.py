#!/usr/bin/env python3
"""Build an Apple Device Tree for the M30LTE xnu.

Default output is the *authoritative* embedded ADT (exact bytes, SHA-256
2dc36c05...), the same array the kernel restores at runtime and the blob in
tools/authoritative/m30_adt_expected.adt.  That is the canonical packaging
input for tools/mkpayload.py.

Synthetic trees are kept for QEMU and experiments and are clearly labelled:

  mkadt.py OUT.adt                  authoritative embedded ADT (default)
  mkadt.py OUT.adt --synthetic      deterministic synthetic M30 tree
  mkadt.py OUT.adt --qemu           deterministic synthetic QEMU virt tree
  mkadt.py OUT.adt --dump [...]     also print the tree

--seed HEX|STR / M30_ADT_SEED only affects synthetic output.  Synthetic output
is deterministic but is NOT byte-identical to the authoritative ADT; it must
never be labelled or packaged as such.
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adt  # noqa: E402
import adt_source  # noqa: E402

# Kernel-managed RAM window.  The authoritative ADT's /chosen says
# dram-base=0x80000000, dram-size=0x3D900000, i.e. [0x80000000, 0xbd900000),
# which matches M30_ADT_PHYS_BASE/M30_ADT_PHYS_LIMIT in the kernel header.
# The live DT's first memory bank is 0x3DA00000 bytes (986 MB) in total; the
# last 1 MiB is outside the kernel-managed window used here.
PHYS_BASE = 0x80000000
MEM_SIZE = 0x3D900000
SOC_BASE = 0x01000000

# Exynos 7904 interrupt-controller@123001000 raw reg tuples:
# distributor-like window 0x12301000/0x1000 and CPU-interface-like
# window 0x12302000/0x1000. Do not synthesize a GICv3 redistributor.
GICD, GICD_SIZE = 0x12301000, 0x1000
GICC, GICC_SIZE = 0x12302000, 0x1000
FB, FB_SIZE = 0xEC000000, 0x1400000
FB_W, FB_H, FB_STRIDE = 1080, 2340, 1080 * 4
# M30 uses eMMC, not UFS
EMMC, EMMC_SIZE = 0x13500000, 0x2000  # first raw DT reg tuple
VTIMER_INTID = 27  # PPI 11 -> GIC INTID 27
# QEMU virt (-M virt,gic-version=3 -cpu cortex-a76)
QEMU_GICD, QEMU_GICR = 0x08000000, 0x080a0000
QEMU_VTIMER_INTID = 27


D22AP_ADT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../research/ipsw-x/d22ap.adt')


def d22ap_product(path=D22AP_ADT):
    if not os.path.exists(path):
        print(f'warning: {path} missing, no /product node', file=sys.stderr)
        return None
    root, _ = adt.parse(open(path, 'rb').read())
    for c in root.children:
        if dict((k, v) for k, f, v in c.props).get('name') == b'product\0':
            return [(k, v) for k, f, v in c.props if not f and k not in ('name', 'AAPL,phandle')]
    raise SystemExit(f'{path}: no /product node')


u32 = lambda *v: struct.pack('<%dI' % len(v), *v)
u64 = lambda *v: struct.pack('<%dQ' % len(v), *v)
cstr = lambda s: s.encode() + b'\0'


def node(name, props=(), children=()):
    n = adt.Node()
    n.props = [('name', 0, cstr(name))] + [(k, 0, v) for k, v in props]
    n.children = list(children)
    return n


def build(seed=None, qemu=False):
    # deterministic by default (fixed 64-byte seed); override via seed arg / M30_ADT_SEED hex
    phys_base, mem_size = PHYS_BASE, MEM_SIZE
    gicd, gicc = (QEMU_GICD, QEMU_GICR) if qemu else (GICD, GICC)
    if seed is None:
        env = os.environ.get('M30_ADT_SEED')
        if env:
            raw = bytes.fromhex(env) if all(c in '0123456789abcdefABCDEF' for c in env) and len(env) % 2 == 0 else env.encode()
            seed = raw + b'\x00' * 64
            seed = seed[:64]
        else:
            seed = b'\x00' * 64  # deterministic default; was os.urandom(64). NOT byte-identical to saved m30_adt_expected.
    phandle = iter(range(1, 1000))
    ph = lambda: ('AAPL,phandle', u32(next(phandle)))

    chosen = node('chosen', [
        ph(),
        ('dram-base', u64(phys_base)),
        ('dram-size', u64(mem_size)),
        ('random-seed', seed),
        ('debug-enabled', u32(1)),
        ('firmware-version', cstr('m30lte-shim')),
        ('system-firmware-version', cstr('m30lte-shim')),
    ], [node('memory-map', [ph()]),
        node('asmb', [ph()])])

    cpu_nodes = []
    raw_cpus = [(0, 'arm,cortex-a73', 6), (1, 'arm,cortex-a73', 7),
                (0x100, 'arm,cortex-a53', 0), (0x101, 'arm,cortex-a53', 1),
                (0x102, 'arm,cortex-a53', 2), (0x103, 'arm,cortex-a53', 3),
                (0x200, 'arm,cortex-a53', 4), (0x201, 'arm,cortex-a53', 5)]
    if qemu:
        raw_cpus = [(0, 'arm,cortex-a53', 0)]
    for mpidr, compatible, logical_id in raw_cpus:
        cpu_nodes.append(node(f'cpu@{mpidr:x}', [
            ph(),
            ('device_type', cstr('cpu')),
            ('compatible', cstr(compatible) + cstr('arm,armv8')),
            ('reg', u64(mpidr)),
            ('logical-id', u32(logical_id)),
            ('enable-method', cstr('psci')),
        ]))
    cpus = node('cpus', [ph(), ('#address-cells', u32(2)),
                         ('#size-cells', u32(0))], cpu_nodes)

    # GICv2 node (from live DT: compatible="arm,cortex-a15-gic")
    gic = node('gic', [
        ph(),
        ('compatible', cstr('arm,cortex-a15-gic')),
        ('interrupt-controller', b''),
        ('virtual-timer-intid', u32(QEMU_VTIMER_INTID if qemu else VTIMER_INTID)),
        ('reg', u64(gicd - SOC_BASE, GICD_SIZE, gicc - SOC_BASE, GICC_SIZE)),
    ])
    arm_io = node('arm-io', [
        ph(),
        ('device_type', cstr('m30lte-io')),
        ('compatible', cstr('m30lte-io') + cstr('arm-io')),
        ('#address-cells', u32(2)),
        ('#size-cells', u32(2)),
        ('ranges', u64(0, SOC_BASE, 0x100000000 - SOC_BASE)),
    ], [gic,
        node('wdt', [ph(), ('no-pmu', u32(1))]),
        node('disp0', [
            ph(),
            ('device_type', cstr('display-subsystem')),
            ('compatible', cstr('m30lte,display')),
            ('canvas-width', u32(1080)),
            ('canvas-height', u32(2340)),
        ])])

    fbcon = node('m30lte-fbcon', [
        ph(),
        ('reg', u64(FB, FB_SIZE)),
        ('width', u32(FB_W)),
        ('height', u32(FB_H)),
        ('stride', u32(FB_STRIDE)),
    ])

    # M30 uses eMMC (DWMMC), not UFS
    emmc = node('m30lte-emmc', [
        ph(),
        ('compatible', cstr('samsung,dw-mshc')),
        ('reg', u64(EMMC, EMMC_SIZE)),
    ])

    defaults = node('defaults', [ph()])

    buttons = node('buttons', [
        ph(),
        ('button-names', cstr('volup') + cstr('voldown') + cstr('hold')),
        ('home-button-type', u32(2)),
        ('opposed-power-vol-buttons', u32(1)),
    ])

    product_props = d22ap_product()
    product = [node('product', [ph()] + product_props)] if product_props else []

    return node('device-tree', [
        ph(),
        ('compatible', cstr('samsung,m30lte') + cstr('samsung,exynos7904') + cstr('AppleARM')),
        ('model', cstr('samsung,m30lte')),
        ('target-type', cstr('SAMSUNG')),
        ('target-sub-type', cstr('M30LTE')),
        ('manufacturer', cstr('Samsung Electronics Co., Ltd.')),
        ('#address-cells', u32(2)),
        ('#size-cells', u32(2)),
    ], [chosen, defaults, cpus, arm_io, fbcon, buttons] + product + ([] if qemu else [emmc]))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    # Drop the value following --seed from the positional list.
    if '--seed' in sys.argv:
        i = sys.argv.index('--seed')
        if i + 1 >= len(sys.argv):
            raise SystemExit('--seed needs a value')
        seed_raw = sys.argv[i + 1]
        if seed_raw in args:
            args.remove(seed_raw)
    if not args:
        raise SystemExit('usage: mkadt.py OUT.adt [--dump] [--qemu] [--synthetic] [--seed HEX|STR]')
    out_path = args[0]

    qemu = '--qemu' in sys.argv
    synthetic = '--synthetic' in sys.argv or qemu
    if qemu and '--synthetic' not in sys.argv:
        # --qemu is inherently synthetic; keep one explicit label in output.
        pass

    if not synthetic:
        blob = adt_source.authoritative_adt()
        if '--seed' in sys.argv:
            print('note: --seed ignored for the authoritative ADT', file=sys.stderr)
    else:
        seed_arg = None
        if '--seed' in sys.argv:
            v = seed_raw
            seed_arg = bytes.fromhex(v) if (len(v) % 2 == 0 and all(c in '0123456789abcdefABCDEF' for c in v)) else v.encode()
        root = build(qemu=qemu, seed=seed_arg)
        blob = adt.serialize(root)
        # The kernel only restores a 0x27c4-byte region; synthetic trees are
        # padded so the packaging size stays comparable.  Padding does NOT
        # make them byte-identical to the authoritative ADT.
        if len(blob) < 0x27c4:
            blob += b"\x00" * (0x27c4 - len(blob))
        elif len(blob) > 0x27c4:
            raise ValueError(f"ADT too large: {len(blob)} > 0x27c4")

    assert len(blob) == 0x27c4, len(blob)
    open(out_path, 'wb').write(blob)
    if '--dump' in sys.argv:
        adt.dump(adt.parse(blob)[0])
    kind = 'authoritative' if not synthetic else ('qemu-synthetic' if qemu else 'synthetic')
    print(f'{out_path}: {len(blob)} bytes ({kind}, sha256={adt_source.sha256(blob)})',
          file=sys.stderr)
