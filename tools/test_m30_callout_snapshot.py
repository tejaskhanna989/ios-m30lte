#!/usr/bin/env python3
"""v94 regression: the callout report must be a locked snapshot.

The v93 capture showed tail > run in one report, which is impossible in a
single epoch: the trace read the counters one at a time while the delayed
callback advanced.  This compiles and runs a host model of that read pattern
and of the under-lock snapshot added in v94.  It models our reading of the
code; it is not XNU.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST = ROOT / "tools/m30_callout_snapshot_test.c"


def main():
    assert TEST.is_file(), TEST

    cc = shutil.which("clang") or shutil.which("cc")
    assert cc, "no C compiler"
    with tempfile.TemporaryDirectory(prefix="m30-snap-") as td:
        exe = Path(td) / "m30_callout_snapshot_test"
        subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                        str(TEST), "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True,
                             text=True)
        print(out.stdout.strip())
        assert "ALL M30 CALLOUT SNAPSHOT MODEL TESTS PASS" in out.stdout

    tc = (ROOT / "xnu/patches-minimal/0453-m30-thread-call-diag.patch").read_text()
    added = "\n".join(l[1:] for l in tc.splitlines()
                      if l.startswith("+") and not l.startswith("+++"))
    # the snapshot copies under the group lock and reports the in-flight age
    assert "m30_tc_snapshot(void)" in added
    assert "m30_tc_snapshot_try(void)" in added
    assert "lck_ticket_lock_unlock_try" not in added
    assert "lck_ticket_lock_try_nopreempt" in added
    assert "lck_ticket_unlock_nopreempt" in added
    assert "m30_tc_snap_extra[4] = 1;" in added
    assert "m30_tc_snap_extra[4] = 0;" in added
    assert "disable_ints_and_lock(group);" in added
    assert "m30_tc_snap_extra[0] = mach_absolute_time();" in added
    assert "m30_tc_snap_extra[1] = m30_tc_delay_inflight;" in added
    assert "m30_tc_delay_inflight = 1;" in added
    assert "m30_tc_delay_inflight = 0;" in added
    # v95 (B5.2): try-failure zeroes the copied snapshot; readers print busy
    assert "for (unsigned int i = 0; i < kM30TcCount; i++) {" in added
    assert "m30_tc_snap[i] = 0;" in added and "m30_tc_snap_state[i] = 0;" in added
    assert "m30_tc_snap_extra[1] = 0;" in added and "m30_tc_snap_extra[3] = 0;" in added
    fb = (ROOT / "xnu/patches-minimal/0451-m30-fb-present-diag.patch").read_text()
    assert "m30_tc_snapshot_try" in fb
    assert "m30_tc_snapshot();" not in fb, "selector trace uses try only (B6)"
    assert "tc busy 1" in fb
    assert "busy %llu" in fb
    print("[PASS] 0453 reports a locked snapshot with a timestamp and "
          "in-flight window; the watchdog uses the try-lock variant")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
