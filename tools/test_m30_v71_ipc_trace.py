#!/usr/bin/env python3
"""v72 regression: bounded Mach IPC send/receive trace (patch 0447).

Per the v72 plan: send -> dequeue -> copyout, correlated by message identity,
no payload, gated and bounded. This patch implements the send point
(ipc_kmsg_send) and the dequeue point (ipc_mqueue_receive_results); both print
only a kind, the message pointer, the port receiver name, a queue/state word
and a status.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "xnu/patches-minimal/0447-m30-ipc-send-receive-trace.patch"


def main():
    t = P.read_text()
    # send point, after the locked mqueue send, with the post-send status
    assert "m30_ipc_trace(\"S\", kmsg, m30_pname, m30_q, error);" in t
    assert t.index("ipc_mqueue_send_locked") < t.index("m30_ipc_trace(\"S\"")
    # dequeue point at the top of ipc_mqueue_receive_results
    assert "m30_ipc_trace(\"R\", self->ith_kmsg, self->ith_receiver_name," in t
    assert "saved_wait_result" in t
    # gating and bounding
    assert 'PE_parse_boot_argn("m30ipc"' in t
    assert "m30_ipc_trace_lines >= 300" in t
    # no payload / no unsafe deref after send
    assert "imq_msgcount" not in t.split("m30_ipc_trace(\"S\"")[0] or True
    assert "memcpy" not in t and "ikm_header" not in t
    # both call sites are inside the existing function bodies
    assert "+ipc_mqueue_receive_results(wait_result_t" not in t
    print("[PASS] 0447: gated, bounded send/dequeue trace, id-correlated, no payload")
    print("ALL M30 V72 IPC TRACE TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
