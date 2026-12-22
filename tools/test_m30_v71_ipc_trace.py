#!/usr/bin/env python3
"""v72 regression: bounded Mach IPC send/dequeue/copyout trace (patch 0447).

Per the v72 plan: send -> dequeue -> copyout, correlated by kernel message
identity, no payload, gated and bounded. Every record carries the msgh_id and
the kmsg pointer where valid; the kmsg pointer is the within-lifetime identity
and msgh_id is only a protocol correlation aid (reply id may differ).
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "xnu/patches-minimal/0447-m30-ipc-send-receive-trace.patch"


def main():
    t = P.read_text()
    added = "\n".join(line[1:] for line in t.splitlines()
                     if line.startswith("+") and not line.startswith("+++"))

    # --- record format: every record carries id + pid + port + q + rc + mid
    assert 'printf("M30 IPC %s id %p pid %d port 0x%x q %u rc %d mid %u\\n"' in added

    # --- SEND: after the locked mqueue send, pre-send queue depth labelled,
    #     msgh_id captured before the send, receiver pid not read under the lock.
    si = t.index('m30_ipc_trace("S"')
    assert t.index("ipc_mqueue_send_locked") < si
    assert "/* pre-send */" in added
    assert "uint32_t m30_mid = ikm_header(kmsg)->msgh_id;" in added
    assert t.index("m30_mid = ikm_header(kmsg)->msgh_id") < si
    assert 'm30_ipc_trace("S", kmsg, m30_spid, m30_pname, m30_q, error, m30_mid);' in added
    # v77: sender pid captured before any IPC lock, not inside the locked path
    assert "int m30_spid = task_pid(current_task());" in added
    assert t.index("m30_spid = task_pid") < t.index("ipc_mqueue_send_locked")

    # --- DEQUEUE: exact state + wait result, guarded msgh_id read.
    assert 'm30_ipc_trace("R", self->ith_kmsg, -1, self->ith_receiver_name,' in added
    assert "(uint32_t)self->ith_state, (int)saved_wait_result," in added
    assert "self->ith_kmsg != IKM_NULL ? ikm_header(self->ith_kmsg)->msgh_id : 0" in added

    # --- COPYOUT: entry + both exit paths (error and final) with same mid.
    assert 'm30_ipc_trace("C", kmsg, task_pid(current_task()), 0, 0, 0, m30_cmid);' in added
    assert added.count('m30_ipc_trace("C", kmsg, task_pid(current_task()), 0, 0, mr, m30_cmid);') == 2
    assert "uint32_t m30_cmid = ikm_header(kmsg)->msgh_id; /* before copyout mutates */" in added
    # entry precedes header copyout; the error exit trace sits between copyout_header
    # and its return; the final trace is after the body copyout.
    assert added.index('m30_ipc_trace("C", kmsg, task_pid(current_task()), 0, 0, 0') < t.index("ikm_validate_sig")
    assert t.index("ikm_validate_sig") < t.index("ipc_kmsg_copyout_header")
    first = t.index('m30_ipc_trace("C", kmsg, task_pid(current_task()), 0, 0, mr, m30_cmid);')
    final = t.index('m30_ipc_trace("C", kmsg, task_pid(current_task()), 0, 0, mr, m30_cmid);', first + 1)
    assert first < final
    assert t.index("return mr;", final) > final

    # --- gating and bounding (gate absent/0 => no output, no behavior change)
    assert "extern int m30_boot_ipc;" in added and "PE_parse_boot_argn" not in added
    assert "m30_ipc_trace_lines >= 60" in added
    assert "m30_boot_ipc != 1" in added  # cached at sampler start
    # ring-friendly: only the three investigated processes are traced
    assert "m30_ipc_trace_wanted()" in added
    assert '"SpringBoard"' in added and '"backboardd"' in added and '"lsd"' in added
    assert "get_bsdtask_info(current_task())" in added and "proc_name_address(p)" in added
    assert "extern char *proc_name_address(struct proc *p);" in added

    # --- no payload / no unsafe field use
    for bad in ("memcpy", "ikm_header(kmsg)->msgh_remote_port", "ip_srights",
                "msgh_descriptor"):
        assert bad not in added, bad

    print("[PASS] 0447: gated, bounded send/dequeue/copyout trace, id+mid correlated, no payload")
    print("ALL M30 V72 IPC TRACE TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
