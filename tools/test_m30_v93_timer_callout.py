#!/usr/bin/env python3
"""v93 regression: bounded timer/callout diagnostics (patches 0451-0453).

The framebuffer vsync stall is only distinguishable if the timer event
source, the thread_call machinery and the vsync callback all publish
cumulative counters that the existing bounded framebuffer trace can print
in one physical capture.  These checks cover the report format, the field
presence and the cross-file counter contract, plus a patch dry-run against
the pinned sources.  There is no device access.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PM = ROOT / "xnu/patches-minimal"
P_FB = PM / "0451-m30-fb-present-diag.patch"
P_TES = PM / "0452-m30-timer-callout-diag.patch"
P_TC = PM / "0453-m30-thread-call-diag.patch"
P_AT = PM / "0454-m30-timer-queue-diag.patch"
P_SMP = PM / "0455-m30-sampler-timer-stage.patch"


def added(patch: Path) -> str:
    return "\n".join(l[1:] for l in patch.read_text().splitlines()
                     if l.startswith("+") and not l.startswith("+++"))


def dimensions(text: str, name: str) -> tuple[str, ...] | None:
    m = re.search(
        rf"(?:extern\s+)?(?:uint64_t|int64_t)\s+{re.escape(name)}\s*((?:\[[^\]]*\])+)",
        text)
    if m is None:
        return None
    return tuple(d for d in
                 (x.strip() for x in re.findall(r"\[\s*([^\]]*?)\s*\]", m.group(1)))
                 if d)


def main():
    for p in (P_FB, P_TES, P_TC, P_AT, P_SMP):
        assert p.is_file(), p

    fb = added(P_FB)
    tes = added(P_TES)
    tc = added(P_TC)
    at = added(P_AT)

    # --- 0452: IOTimerEventSource ---------------------------------------
    assert "iokit/Kernel/IOTimerEventSource.cpp" in P_TES.read_text()
    assert "ARM64_BOARD_CONFIG_M30LTE" in tes, "M30 build only"
    assert "IOLog(" not in tes, "no logging in the timer hot path"
    assert "IOSleep" not in tes and "lck_" not in tes and "IOLock" not in tes
    # counters are 64-bit and cumulative
    assert "uint64_t m30_tes_ctr" in tes
    assert "int64_t  m30_tes_last_count" in tes
    # the original decision and increment are untouched (context lines)
    raw_tes = P_TES.read_text()
    assert "me->reserved->calloutGeneration == count" in raw_tes
    assert "reserved->calloutGeneration++;" in raw_tes
    # entry, generation match/mismatch, invoke entry/return, gate in/out
    for c in ("kM30TesEntry", "kM30TesGateIn", "kM30TesGateOut",
              "kM30TesGenMatch", "kM30TesGenMismatch",
              "kM30TesInvokeIn", "kM30TesInvokeOut"):
        assert c in tes, c
    assert "m30_tes_last_count[(slot)] = (c)" in tes
    assert "m30_tes_last_gen[(slot)] = (g)" in tes
    # non-atomic wakeAtTime calloutGeneration window is detected, not changed
    assert "SInt32 m30_gen0 = reserved->calloutGeneration;" in tes
    assert "SInt32 m30_gen1 = reserved->calloutGeneration;" in tes
    assert "m30_gen1 != m30_gen0 + 1" in tes
    assert "m30_tes_wake_race[(slot)]++" in tes
    # fixed-size attribution table, no allocation, no unbounded loop
    assert "m30_tes_self[8]" in tes and "i < 8" in tes
    assert "IOMalloc" not in tes and "new " not in tes

    # --- 0453: thread_call ----------------------------------------------
    assert "osfmk/kern/thread_call.c" in P_TC.read_text()
    assert "IOLog(" not in tc, "no logging in the callout hot path"
    for bad in ("zalloc", "IOMalloc", "thread_call_wake(", "timer_call_enter",
                "enqueue_head", "enqueue_tail", "panic("):
        assert bad not in tc, bad
    assert "THREAD_CALL_INDEX_KERNEL_HIGH" in tc, "attribute to the fb timer group"
    for c in ("kM30TcEnter", "kM30TcEnterLocked", "kM30TcArm",
              "kM30TcTimerRun", "kM30TcTimerPending", "kM30TcTimerSignal",
              "kM30TcFinish", "kM30TcFinishResched",
              "kM30TcFinishReinDelay", "kM30TcFinishReinPending",
              "kM30TcFinishRepend", "kM30TcEnqDelayResched",
              "kM30TcEnqPendingResched", "kM30TcDelayEntry",
              "kM30TcDelayEarly", "kM30TcDelayTail",
              "kM30TcDelayTailArmed", "kM30TcArmEmpty",
              "kM30TcArmNotMin", "kM30TcCancel", "kM30TcCancelArm",
              "kM30TcCancelTimer"):
        assert c in tc, c
    assert "uint64_t m30_tc_kh[kM30TcCount];" in tc
    assert "uint64_t m30_tc_state[8];" in tc
    assert "uint64_t m30_tc_stage[2];" in tc
    assert "m30_tc_set_stage(group, 13);" in tc
    assert "m30_tc_set_stage(group, 23);" in tc
    assert "m30_tc_set_stage(group, 33);" in tc
    assert "m30_tc_set_stage(group, 0);" in tc
    assert "m30_tc_count(group, kM30TcEnter);" in tc
    assert "m30_tc_count(group, kM30TcEnterLocked);" in tc
    # arm-time state is sampled under the group lock; no queue/lock change
    for c in ("m30_tc_state[3] = group->delayed_timers[flavor].tc_queue != NULL;",
              "m30_tc_state[4] = group->delayed_timers[flavor].tc_pqlink.deadline;",
              "m30_tc_state[5] = group->delayed_timers[flavor].tc_async_dequeue;",
              "m30_tc_state[6] = ml_get_cpu_number_local();"):
        assert c in tc, c
    assert "m30_tc_count(group, kM30TcDelayEntry);" in tc
    assert "m30_tc_count(group, kM30TcTimerRun);" in tc
    # v94: the callback in-flight window and the locked snapshot make the
    # entry/run ordering meaningful (the raw reads are from mixed epochs).
    assert "uint64_t m30_tc_snap[kM30TcCount];" in tc
    assert "m30_tc_snapshot(void)" in tc
    assert "m30_tc_delay_inflight = 1;" in tc
    assert "m30_tc_delay_inflight = 0;" in tc
    assert "m30_tc_snap_extra[1] = m30_tc_delay_inflight;" in tc
    assert "m30_tc_snap_extra[2] = m30_tc_delay_entry_time;" in tc
    assert "disable_ints_and_lock(group);" in tc
    # the report snapshots before printing any thread_call field
    assert fb.index("m30_tc_snapshot_try()") < fb.index("m30_tc_snap[0]")
    assert "m30_tc_snapshot();" not in fb, "selector trace must not block on the group lock (B6)"

    # --- 0454: generic timer queue (per-CPU hardware deadline) ---------
    raw_at = P_AT.read_text()
    assert "osfmk/arm/arm_timer.c" in raw_at
    assert "osfmk/kern/timer_call.c" in raw_at
    assert "IOLog(" not in at, "no logging in the timer interrupt path"
    for bad in ("panic(", "setPop(deadline);\n+\t\tKDBG"):
        assert bad not in at, bad
    for c in ("kM30AtIntr", "kM30AtExpire", "kM30AtEarly", "kM30AtResync",
              "kM30AtPopSet", "kM30AtPopSkipEq", "kM30AtPopSkipExp",
              "kM30AtAssign", "kM30AtAssignSet", "kM30AtAssignNoLower",
              "kM30AtAssignNotRun", "kM30AtCancel", "kM30AtCancelSet"):
        assert c in at, c
    assert "uint64_t m30_at_cpu[M30_AT_NCPU][kM30AtCount];" in at
    assert "uint64_t m30_at_last[8];" in at
    for c in ("uint64_t m30_at_stage[8][5];", "m30_at_mark(unsigned int stage",
              "m30_at_mark(1, abstime, 0, 0);", "m30_at_mark(2, abstime, 0, 0);",
              "m30_at_mark(3, call->tc_soft_deadline,",
              "m30_at_mark(4, mach_absolute_time(),",
              "m30_at_mark(5, mytimer->deadline, 0, 0);",
              "m30_at_mark(0, 0, 0, 0);"):
        assert c in at, c
    # the decisions themselves are unchanged: same comparisons, same calls
    for c in ("if (deadline < cpu_data_ptr->rtclock_timer.deadline) {",
              "timer_set_deadline(deadline);",
              "if (deadline < new_deadline) {",
              "timer_set_deadline(new_deadline);"):
        assert c in raw_at, c
    assert raw_at.count("timer_set_deadline(") == 2, "no extra programming"
    # v95: coherent stage tuples (seq guard) + ISR-gated resync marks +
    # early stage-3 before dequeue/prep carrying func
    for c in ("uint64_t m30_at_seq[8];", "uint64_t m30_at_isr[8];",
              "m30_at_seq[cpu]++;", "m30_at_snapshot_stage(unsigned int cpu, uint64_t *out)",
              "m30_at_isr[m30_at_cpu_now()] = 1;", "m30_at_isr[m30_at_cpu_now()] = 0;",
              "if (m30_at_isr[m30_at_cpu_now()]) {"):
        assert c in at, c
    assert at.count("m30_at_mark(3, call->tc_soft_deadline,") == 2, "early + invoke stage 3"
    # cross-file: the snapshot helper is a function, not a counter array
    assert "m30_at_snapshot_stage" in fb

    # --- cross-file contract: everything 0451 reads is defined ----------
    referenced = set(re.findall(
        r"extern\s+[^;]*?\b(m30_(?:tes|tc|at)_\w+)[^;]*;", fb))
    referenced -= {"m30_tc_snapshot", "m30_tc_snapshot_try", "m30_at_snapshot_stage"}   # report helpers, not counters
    assert referenced, "0451 must reference the published counters"
    defined = set(re.findall(r"^(?:uint64_t|int64_t)\s+(m30_\w+)\s*\[",
                             tes + "\n" + tc + "\n" + at, re.MULTILINE))
    missing = referenced - defined
    assert not missing, f"0451 reads undefined counters: {sorted(missing)}"
    for name in sorted(referenced & defined):
        if name.startswith("m30_at_"):
            # kernel uses symbolic dimensions (M30_AT_NCPU, kM30AtCount);
            # the trace indexes literals. Check both sides explicitly.
            continue
        d_ref = dimensions(fb, name)
        d_def = dimensions(tes + "\n" + tc, name)
        if d_ref and d_def:
            assert d_ref == d_def, f"{name}: {d_ref} vs {d_def}"
    assert "m30_at_cpu[8][14]" in fb
    assert "M30_AT_NCPU 8" in at and "kM30AtCount" in at
    # --- dry-run the patches against the pinned sources -----------------
    patch = shutil.which("patch")
    assert patch, "patch is required for the dry-run"
    with tempfile.TemporaryDirectory(prefix="m30-v93-") as td:
        tree = Path(td)
        def copy(rel: str) -> None:
            dst = tree / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "xnu" / rel, dst)
        copy("iokit/Kernel/IOTimerEventSource.cpp")
        copy("osfmk/kern/thread_call.c")
        copy("osfmk/arm/arm_timer.c")
        copy("osfmk/kern/timer_call.c")
        copy("iokit/Kernel/arm/SweetFramebuffer.cpp")
        # 0451 is incremental on top of 0450
        subprocess.run([patch, "-p1", "-s", "-i",
                        str(PM / "0450-m30-fb-cpu-compose.patch")],
                       cwd=tree, check=True)
        for p in (P_FB, P_TES, P_TC, P_AT):
            subprocess.run([patch, "-p1", "--dry-run", "-s", "-i", str(p)],
                           cwd=tree, check=True)
        # 0455 is incremental on 0054 + 0449: rebuild sweet_sample.c from
        # the patches themselves, then dry-run.
        rel = "bsd/dev/sweet_sample.c"
        text = P_SMP.read_text()
        src = []
        in_file = started = False
        for line in (PM / "0054-sweet-process-sampler.patch").read_text().splitlines():
            if line.startswith("diff --git "):
                in_file = rel in line
                started = False
                continue
            if not in_file:
                continue
            if line.startswith("+++ "):
                started = True
                continue
            if not started:
                continue
            if line.startswith("@@"):
                continue
            if line.startswith("+") and not line.startswith("+++"):
                src.append(line[1:])
            elif line.startswith(" "):
                src.append(line[1:])
        dst = tree / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("\n".join(src) + "\n")
        subprocess.run([patch, "-p1", "-s", "-i",
                        str(PM / "0449-m30-early-diag-gates.patch")],
                       cwd=tree, check=True)
        subprocess.run([patch, "-p1", "--dry-run", "-s", "-i", str(P_SMP)],
                       cwd=tree, check=True)

    # --- v94b: independent watchdog report ----------------------------
    for c in ("SWEET WD #%llu now %llu sel %llu cb %llu done %llu dirty "
              "%llu/%llu flush %llu present %llu",
              "SWEET WD #%llu cpuL %llu intrL %llu expL %llu intr0 %llu exp0 %llu busy %llu",
              "SWEET WD #%llu armq %llu eq %llu go %llu soft %llu hard %llu "
              "edl %llu late %llu infl %llu since %llu pend %llu",
              "SWEET WD #%llu dl %llu tail %llu run %llu fin %llu st0 %llu"):
        assert c in fb, c
    for c in ("thread_call_allocate_with_options(&sweet_wd_action",
              "THREAD_CALL_PRIORITY_HIGH", "THREAD_CALL_OPTIONS_ONCE",
              "SWEET_WD_MAX_TICKS", "SWEET_WD_MAX_CHANGES",
              "sweet_wd_ticks % 10", "thread_call_enter_delayed(sweet_wd_call",
              "sweet_wd_call != NULL", "sweet_wd_last_time = now;", "sweet_wd_last_tick = sweet_wd_ticks;",
              "#define SWEET_WD_MAX_TICKS   1200", "m30_at_snapshot_stage(0, st0)",
              "m30_at_cpu[0][0]", "m30_at_cpu[0][1]"):
        assert c in fb, c
    assert "fVsync->setTimeoutUS(SWEET_FB_VSYNC_US);\n+\tsweet_wd_start();" in P_FB.read_text()

    # --- 0455: sampler-side timer stage report (survives CPU0 hang) -----
    smp = added(P_SMP)
    assert "bsd/dev/sweet_sample.c" in P_SMP.read_text()
    for c in ("M30 TMR ticks 0x%llx cpuL %u st0 %llu at %llu age %llu",
              "M30 TC armq %llu soft %llu hard %llu eq %llu edl %llu",
              "m30_at_snapshot_stage(0, st0)", "m30_at_cpu[0][0]",
              "m30_at_cpu[cpuL][0]", "int tc_ok = m30_tc_snapshot_try();",
              "M30 TC busy 1", "busy %llu"):
        assert c in smp, c

    print("[PASS] 0452/0453/0454: bounded, payload-free counters; no hot-path logging")
    print("[PASS] 0451: reports timer/callout fields in bounded records")
    print("[PASS] cross-file counter contract and patch dry-run")
    print("ALL M30 V93 TIMER/CALLOUT DIAGNOSTIC TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
