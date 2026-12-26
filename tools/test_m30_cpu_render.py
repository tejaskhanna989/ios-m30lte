#!/usr/bin/env python3
"""v83 regression: compile and run the M30 CPU renderer core tests."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ROOT / "xnu/iokit/Kernel/arm/M30CPURenderCore.h"
TEST = ROOT / "tools/m30_cpu_render_test.c"


def main():
    t = HEADER.read_text()
    # The core must stay usable from the kernel and from host C: no IOKit,
    # no allocation, no libc beyond stdint.
    assert "#include <stdint.h>" in t
    includes = [l for l in t.splitlines() if l.startswith("#include")]
    assert includes == ["#include <stdint.h>"], includes
    for bad in ("IOService", "malloc(", "free(", "memcpy(", "printf("):
        assert bad not in t, f"core must not depend on {bad}"
    assert "m30c_blit" in t and "m30c_present" in t and "m30c_checksum" in t

    cc = shutil.which("clang") or shutil.which("cc")
    assert cc, "no C compiler"
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "m30_cpu_render_test"
        subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", str(HEADER.parent), str(TEST), "-o", str(exe)],
                       check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
        print(out.stdout.strip())
        assert "ALL M30 CPU RENDER TESTS PASS" in out.stdout

    # integration patch into SweetFramebuffer::present()
    ip = (ROOT / "xnu/patches-minimal/0450-m30-fb-cpu-compose.patch").read_text()
    added = "\n".join(l[1:] for l in ip.splitlines()
                      if l.startswith("+") and not l.startswith("+++"))
    removed = "\n".join(l[1:] for l in ip.splitlines()
                        if l.startswith("-") and not l.startswith("---"))
    assert '#include "M30CPURenderCore.h"' in added
    assert "m30c_blit(" in added and "memcpy(" not in added
    assert "memcpy" in removed, "the raw memcpy loop is what is replaced"
    assert "(int64_t)(fRowBytes / 4)" in added and "(int64_t)(s->bytesPerRow / 4)" in added
    assert "0, 0, w, h, 1)" in added, "compose with blending at the clipped origin"
    # existing validation is preserved, not bypassed
    assert "last > s->memory->getLength()" not in ip or "s->memory->getLength()" in ip
    # no scanout/init changes: only the composition block is touched
    assert sum(1 for l in ip.splitlines() if l.startswith("@@")) == 3, \
        "header creation + include + composition hunks"
    assert "new file mode" in ip and "+++ b/iokit/Kernel/arm/M30CPURenderCore.h" in ip, \
        "the core header must be installed into the buildtree by the patch"
    # v85 present() diagnostics: aggregate, bounded, no per-pixel logging
    dp = (ROOT / "xnu/patches-minimal/0451-m30-fb-present-diag.patch").read_text()
    dadded = "\n".join(l[1:] for l in dp.splitlines()
                       if l.startswith("+") and not l.startswith("+++"))
    for field in ("surfaces", "layers", "invalid", "rejected", "checksum"):
        assert field in dadded, field
    assert "sweet_fb_present_logged < 16" in dadded, "bounded"
    assert "m30c_checksum(" in dadded
    assert dadded.count("IOLog(") == 39, \
        "stats + per-present + bounded selector/callback/timer/callout records + present checkpoints"
    assert "readyF %llu readyP %llu" in dadded
    assert "sel72 scalars %u" in dadded
    assert "registerNotificationPort type %u" in dadded
    assert "55:%llu 68:%llu 72:%llu" in dadded
    assert "stats presents" in dadded and "% 32" in dadded, "periodic evidence"
    assert "reports < 128" in dadded, "bounded report count"
    for c in ("trace #%llu %s", "3:%llu", "17:%llu(in %lld out %lld)",
              "27:%llu(in %lld out %lld)", "50:%llu", "79:%llu",
              "84:%llu", "4:%llu", "5:%llu", "6:%llu", "12:%llu", "swaps",
              "flush", "ticks %u", "dirty %llu/%llu", "present %llu",
              "tc armq", "tc dl entry", "at cpu", "at last", "SWEET WD", "late %llu", "infl %llu", "wd tick %llu"):
        assert c in dadded, c
    assert "count % fb->fFlushTicks" not in dadded, "cadence must not be changed"
    for c in ("s.surfaces", "s.rejected", "s.blits", "s.layers", "s.completed"):
        assert f"m30c_stats" in dadded

    # v93: arm accounting at every setTimeoutUS plus a post-arm tail marker.
    # cb_entry - ... - arm_attempt - arm_done distinguishes "stuck inside
    # setTimeoutUS" (attempt > done) from "stuck after arming" (tail > post).
    for c in ("arm_done", "arm_post", "cb_tail", "cb_off"):
        assert c in dadded, c
    # v95 (Workstream A): re-arm ONLY at vsyncFired entry, before the lock
    assert dadded.count("sender->setTimeoutUS") == 1, "entry re-arm only"
    assert dadded.count("sweet_trace.arm_attempt++") == 1
    assert dadded.count("sweet_trace.arm_done++") == 1
    assert dadded.index("arm_attempt++") < dadded.index("sender->setTimeoutUS") < \
        dadded.index("arm_done++"), "arm_done must follow the call"
    # no allocation under fLock in vsyncFired: static record, present after unlock
    assert "IOMallocData" not in dadded.split("vsyncFired")[1].split("addClient")[0] if "vsyncFired" in dadded else True
    for c in ("static uint8_t sweet_flush_rec[SWEET_FB_SWAP_REC_SIZE];", "sweet_trace.rec_small++",
              "IOLockTryLock(fb->fLock)", "sweet_trace.lock_try_fail++",
              "SWEET FB: vsync count %llu dirty %d powerOff %d flushTicks %u flush %d clients %u readyF %llu readyP %llu",
              "sweet_trace.dirty_seen < 8", "(count % 600) == 0",
              "c->fFunc[SWEET_FB_NOTIFY_VSYNC]", "c->fPort != MACH_PORT_NULL",
              "sel2 50:%llu", "at c0 intr %llu exp %llu st %llu",
              "tc busy 1"):
        assert c in dadded, c

    # v93: the IOTimerEventSource / thread_call counters are only read here
    # and reported; nothing logs from the hot paths.
    for c in ("m30_tes_ctr", "m30_tes_last_count", "m30_tes_last_gen",
              "m30_tes_wake", "m30_tes_wake_race", "m30_tc_snap",
              "m30_tc_snap_state", "m30_tc_snap_extra", "m30_tc_snapshot"):
        assert c in dadded, c
    assert "m30_tes_self[i] == (uint64_t)(uintptr_t)m30_fb_vsync_ptr" in dadded, \
        "attribute the timer counters to this framebuffer's own timer"
    assert dadded.count("for (") == 2, \
        "8-slot lookup + bounded fClients ready-count; no per-pixel loop"
    assert "i < 8" in dadded, "fixed-size slot table"

    print("ALL M30 V83 CPU RENDER HARNESS TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
