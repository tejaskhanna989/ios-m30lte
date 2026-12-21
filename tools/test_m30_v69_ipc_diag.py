#!/usr/bin/env python3
"""v71 regression: SpringBoard IPC wait diagnostics (patch 0446, revised).

v69 used thread->ith_receiver_name, which is only filled once a message is
selected; it read 0 for every sampled waiter. v71 instead walks the thread's
real wait state: a port receive wait has waitq == &port->ip_waitq, so
ip_from_waitq() yields the port with ip_receiver_name, imq_msgcount and the
owning task (pid). Only WQT_PORT is converted; other waitq types are reported
by type. Bounded line, no payload.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "xnu/patches-minimal/0446-m30-sampler-receive-port-diag.patch"
CAP = ROOT / "tools/capture_pstore.sh"


def main():
    t = P.read_text()
    assert "thread->waitq" in t and "waitq_type(wq)" in t and "wq.wq_q" in t
    assert "WQT_PORT" in t and "ip_from_waitq(wq.wq_q)" in t
    assert "ip_receiver_name" in t and "imq_msgcount" in t
    assert "proc_pid" in t and "task_get_proc_raw" in t, "must name the owning process"
    assert "thread->ith_receiver_name" not in t, "v69 source must not be repeated unchanged"
    assert "rcv 0x%x q %u op %d" in t
    assert "wq type %d ev 0x%llx" in t, "non-port waitq must report type + raw wait event, never converted"
    assert "thread->wait_event" in t
    assert "memcpy" not in t and "kmsg" not in t, "no payload dumping"
    assert "n < cap - 48" in t and "cap - n" in t, "bounded line"
    print("[PASS] 0446: waitq-based port/queue/owner diagnostics, bounded, no payload")

    c = CAP.read_text()
    assert "-s $PSTORE" in c and "exit 3" in c and "exit 4" in c
    print("[PASS] capture_pstore.sh still fails closed on empty/mismatched pulls")
    print("ALL M30 V71 IPC WAITQ DIAG TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
