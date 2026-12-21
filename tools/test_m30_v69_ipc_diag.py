#!/usr/bin/env python3
"""v69 regression: SpringBoard IPC blocker diagnostics.

v68 evidence: SpringBoard parked in _mach_msg2_trap (waits 6) after
BKSSystemShellService / FBSystemShell -initWithOptions: synchronous
NSXPC sends with no reply; separately blocked in _LSContextInitCommon while
lsd seeded. The sampler did not record WHICH receive port, so the exact
service could not be named. Patch 0446 records, for every waiting thread,
the receive port name and queued message count (no payload).
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "xnu/patches-minimal/0446-m30-sampler-receive-port-diag.patch"


def main():
    t = P.read_text()
    assert "ith_receiver_name" in t, "must name the receive port"
    assert "ipc_entry_lookup(task->itk_space" in t
    assert "imq_msgcount" in t, "must record queued message count"
    assert "io_otype(ie->ie_object) == IOT_PORT" in t, "only port entries"
    assert "io_active(ie->ie_object)" in t, "only live objects"
    # no payload dumping: only name + count are formatted
    assert "rcv 0x%x q %u" in t
    assert "memcpy" not in t and "kmsg" not in t, "must not dump message payloads"
    # bounded: respects the line cap
    assert "n < cap - 24" in t and "cap - n" in t
    print("[PASS] 0446: receive port + msgcount diagnostics, bounded, no payload")
    print("ALL M30 V69 IPC DIAG TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
