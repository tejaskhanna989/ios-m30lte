#!/usr/bin/env python3
"""v74 regression: pstore correlation analyzer (tools/m30_v73_correlate.py)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("corr", ROOT / "tools/m30_v73_correlate.py")
corr = importlib.util.module_from_spec(spec)
sys.modules["corr"] = corr
spec.loader.exec_module(corr)


def run(text: str) -> str:
    threads, ipc, sets = corr.parse(text)
    return corr.report(threads, ipc, sets)


def check(name: str, cond: bool, detail: str = ""):
    assert cond, f"{name} failed {detail}"
    print(f"[PASS] {name}")


def main():
    legacy = "XNU: SMP SpringBoard t2 pc 0x1 lr 0x2 bt 0x3 rcv 0x903 q 0 op 27\n"
    r = run(legacy)
    check("legacy capture parses", "SpringBoard sampled on a port receive: port 0x903" in r)
    check("legacy has no IPC and says so", "No M30 IPC records" in r)
    check("legacy makes no lockscreen claim", "No lockscreen claim" in r)

    full = ("XNU: M30 IPC S id 0x1234 pid -1 port 0x903 q 0 rc 0 mid 100\n"
            "XNU: M30 IPC R id 0x1234 pid -1 port 0x903 q 0 rc 0 mid 100\n"
            "XNU: M30 IPC C id 0x1234 pid 27 port 0x0 q 0 rc 0 mid 100\n")
    r = run(full)
    check("matching chain shown", "S(pid -1 port 0x903" in r and "-> R(" in r and "-> C(pid 27" in r)
    check("matching chain has no missing-stage note",
          "[sent, never dequeued" not in r and "[dequeued, no copyout" not in r)
    check("mid change flagged when ids differ",
          "[mid changed across stages]" in run(full.replace("mid 100\n", "mid 101\n", 1)))

    r = run("XNU: M30 IPC S id 0xaa pid -1 port 0x1 q 1 rc 0 mid 7\n")
    check("sent-not-dequeued flagged", "[sent, never dequeued in window]" in r)
    r = run("XNU: M30 IPC R id 0xbb pid -1 port 0x1 q 1 rc 0 mid 8\n")
    check("dequeued-no-copyout flagged", "[dequeued, no copyout in window]" in r)

    multi = ("XNU: SMP backboardd t1 pc 0x1 lr 0x2 bt 0x3 wq type 5 ev 0x40\n"
             "XNU: SMP lsd t0 pc 0x1 lr 0x2 bt 0x3 rcv 0xa03 q 0 op 97\n"
             "XNU: M30 IPC S id 0x1 pid -1 port 0x903 q 0 rc 0 mid 1\n"
             "XNU: M30 IPC S id 0x2 pid -1 port 0x903 q 0 rc 0 mid 2\n")
    r = run(multi)
    check("multiple processes parsed", "backboardd" in r and "lsd" in r and "SpringBoard" not in r.split("## IPC")[0])
    check("two sends on one port stay separate chains",
          r.count("`0x1`:") == 1 and r.count("`0x2`:") == 1)
    check("backboardd wait type reported", "backboardd has 1 sampled threads" in r)

    r = run("XNU: SMP backboardd set 0x106 t4 n 2 q 0 empty-queues: 0x903/0 0x904/0\n")
    check("port-set record parsed",
          "backboardd t4 set 0x106: members 2, queued 0 (empty-queues)" in r)
    check("cross-process name comparison warned", "task-local" in r)

    print("ALL M30 V74 CORRELATION TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
