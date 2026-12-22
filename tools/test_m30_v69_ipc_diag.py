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
    # ith_receiver_name is only used to label a port set, not as the v69 wait source
    assert "pend_name[pend_n] = thread->ith_receiver_name;" in t
    assert t.count("thread->ith_receiver_name") == 1
    assert "rcv 0x%x q %u op %d" in t
    assert "wq type %d ev 0x%llx" in t, "non-port waitq must report type + raw wait event, never converted"
    assert "thread->wait_event" in t
    added = "\n".join(line[1:] for line in t.splitlines()
                      if line.startswith("+") and not line.startswith("+++"))
    assert "memcpy" not in added and "kmsg" not in added, "no payload dumping"
    assert "n < cap - 48" in t and "cap - n" in t, "bounded line"
    # v74: stable process identity and post-unlock owner resolution
    assert "get_task_uniqueid(task)" in t
    assert 'pid %d uid 0x%llx tid 0x%llx' in t and "thread->thread_id" in t
    assert "owner_pids[8]" in t and "owner_n < 8" in t, "bounded owner cache"
    assert "proc_find(owner_pids[i])" in t and "proc_rele(op)" in t
    assert "extern proc_t proc_find(int pid);" in t and "extern int proc_rele(proc_t p);" in t
    assert "extern uint64_t proc_uniqueid(proc_t p);" in t
    assert "proc_uniqueid(op)" in t and "proc_name_address(op)" in t
    assert 'SMP pidmap %d %s uid 0x%llx' in t and 'SMP pidmap %d <gone>' in t
    assert t.index("task_unlock(task)") < t.index('printf("SMP pidmap'), \
        "owner resolution must happen after task_unlock (no process lock during IPC)"
    # v76: validated SMP budget and an explicit truncation marker
    assert "uint32_t budget = sweet_sample_budget;" in t
    assert "if (budget < 64)" in t and "budget = sizeof(sweet_sample_out);" in t
    assert "truncated++;" in t and 'truncated %d lines to %u-byte budget' in t
    # v76: display inventory runs late, exactly once, after task_unlock
    assert "extern void m30_display_inventory(void);" in t
    # v79: the summary repeats on every blocked sample (no one-shot guard) so
    # the latest copy stays near the ring tail; runnable frames are capped at 6
    assert "m30_disp_done" not in t
    assert "frames = waiting ? 2 : 6;" in t
    assert t.index("task_unlock(task)") < t.index("m30_display_inventory();"), \
        "IOKit inventory must run after task_unlock"
    # v80: gates cached at sampler start, visible beside blocked samples
    assert "int m30_boot_ipc = -1;" in t and "int m30_boot_disp = -1;" in t
    assert 'printf("M30 DIAG ipc=%d disp=%d budget=%u\\n", m30_boot_ipc,' in t
    assert t.index('M30 DIAG ipc=') > t.index("task_unlock(task)")
    # v78: independent per-pass budget so runnable output cannot starve waits
    loop = t.index("for (int pass = 0; pass < 2; pass++)")
    assert loop < t.index("used = 0;", loop) < t.index("queue_iterate", loop)
    # v78: the inventory follows SpringBoard's blocked receive, once
    assert "int sb_blocked = 0;" in t
    assert t.count('strcmp(name, "SpringBoard")') == 2  # port and port-set
    assert "if (sb_blocked) {" in t and 'strcmp(name, "backboardd")' not in t
    # v77: port-set membership referenced under lock, traversed after unlock
    assert "waitq_set_foreach_member_locked" in t
    assert "ips_reference(ps)" in t and "ips_release(ps)" in t
    assert "ips_mq_lock(ps)" in t and "ips_mq_unlock(ps)" in t
    assert "pend_pset[4]" in t and "ip->n < 6" in t, "bounded set/member output"
    assert "empty-queues" in t and '" empty"' in t
    assert t.index("task_unlock(task)") < t.index("ips_mq_lock(ps)"), \
        "no IPC set lock while holding task_lock"
    assert t.index("m30_display_inventory();") > t.index("sweet_sample_out", t.index("task_unlock(task)")), \
        "inventory call is at the end of the sample"
    print("[PASS] 0446: waitq port/queue/owner + v74 pid attribution, bounded, no payload")

    c = CAP.read_text()
    assert "-s $PSTORE" in c and "exit 3" in c and "exit 4" in c
    print("[PASS] capture_pstore.sh still fails closed on empty/mismatched pulls")
    print("ALL M30 V71 IPC WAITQ DIAG TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
