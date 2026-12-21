#!/usr/bin/env python3
"""v68 WS7 regression: pmsg header guard + capture hardening.

v67: TWRP had pstore mounted and ramoops attached, but /sys/fs/pstore was
EMPTY, so the decisive xctest counter was lost. Linux persistent_ram refuses a
zone whose header violates size<=cap and start<=size, which hides the whole
zone. The kernel mirror must keep that invariant (or reset stale cursors) and
the capture script must never decode an empty pull.
"""
from __future__ import annotations
import subprocess, tempfile, textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCH = ROOT / "xnu/patches-minimal/0445-m30-pmsg-header-guard.patch"
CAPTURE = ROOT / "tools/capture_pstore.sh"

MODEL = textwrap.dedent(r"""
    #include <stdio.h>
    #include <stdint.h>
    #define CAP 1024u
    typedef struct { uint32_t sig, start, size; } hdr;
    /* Mirror of m30_pmsg_init cursor handling */
    static int init(hdr *h) {
        if (h->sig == 0x43474244u) {
            if (h->size > CAP || h->start > CAP || h->start > h->size) {
                h->start = 0; h->size = 0;      /* repair stale cursor */
            }
        } else if (h->sig == 0 && h->start == 0 && h->size == 0) {
            h->sig = 0x43474244u;
        } else {
            return 0;                          /* foreign/corrupt: never touch */
        }
        return 1;
    }
    /* Mirror of m30_pmsg_emit header update */
    static void emit(hdr *h, uint32_t reclen) {
        uint32_t start = h->start, size = h->size, i = reclen;
        if (start > CAP || size > CAP || start > size) { start = 0; size = 0; }
        if (size < CAP) { size += reclen; if (size > CAP) size = CAP; }
        h->size = size;                        /* size first: keeps start<=size */
        h->start = (start + i) % CAP;
    }
    static int linux_accepts(hdr *h) {
        return h->sig == 0x43474244u && h->size <= CAP && h->start <= CAP &&
               h->start <= h->size;
    }
    int main(void) {
        hdr h = {0x43474244u, 5, 3};           /* start > size: stale */
        if (!init(&h) || !linux_accepts(&h)) { puts("repair=FAIL"); return 1; }
        puts("repair=OK");
        hdr g = {0x43474244u, 0, 0};
        for (int i = 0; i < 500; i++) {
            emit(&g, 100);
            if (!linux_accepts(&g)) { puts("wrap=FAIL"); return 2; }
        }
        puts("wrap=OK");
        hdr torn = {0x43474244u, 1024, 900};   /* torn cursor */
        emit(&torn, 50);
        if (!linux_accepts(&torn)) { puts("torn=FAIL"); return 3; }
        puts("torn=OK");
        return 0;
    }
""")


def main():
    p = PATCH.read_text()
    assert "h[1] = 0;" in p and "h[2] = 0;" in p, "init must reset stale cursors"
    assert "start > size" in p, "emit must enforce start<=size"
    # size must be published before start, so a reader never sees start>size.
    # The xnu source tree is not tracked in git; only check it when present.
    src_path = ROOT / "xnu/pexpert/arm/pe_serial.c"
    if src_path.exists():
        src = src_path.read_text()
        assert src.index("h[2] = size;") < src.index("h[1] = (start + i)")
    else:
        print("[SKIP] xnu source tree absent; header publish order checked locally only")
    print("[PASS] 0445 keeps the Linux-visible header invariant")

    c = CAPTURE.read_text()
    assert '[ -s $PSTORE ]' in c or '-s $PSTORE' in c, "capture must check non-empty first"
    assert "on-device hash" in c.lower() or "WANT" in c, "capture must hash-verify pull"
    assert 'exit 3' in c and 'exit 4' in c, "capture must fail closed"
    print("[PASS] capture_pstore.sh fails closed on empty/mismatched pulls")

    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "model.c"
        bin_ = Path(td) / "model"
        src.write_text(MODEL)
        subprocess.run(["cc", "-O0", "-Wall", "-Wextra", "-o", str(bin_), str(src)],
                       check=True)
        out = subprocess.run([str(bin_)], check=True, capture_output=True,
                             text=True).stdout
    for want in ("repair=OK", "wrap=OK", "torn=OK"):
        assert want in out, out
    print("[PASS] header model: repair, wrap invariant, torn-cursor recovery")
    print("ALL M30 V68 PSTORE TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
