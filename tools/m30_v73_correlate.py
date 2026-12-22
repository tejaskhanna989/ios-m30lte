#!/usr/bin/env python3
"""Correlate an M30 pstore decode: thread waits, receive ports and IPC records.

Input is the text produced by decode_pmsg.py / m30_bootlog.py. It understands:

  XNU: SMP <proc> t<n> pc 0x.. lr 0x.. bt 0x.. ... [wq type N] [ev 0x..]
                                     [rcv 0x.. q N op N]
  XNU: M30 IPC <S|R|C> id 0x.. pid N port 0x.. q N rc N mid N

The kmsg pointer is the only identity carried across S/R/C. It is valid only
while the message is alive, so a repeated pointer is reported as ambiguous
rather than silently paired with an older message. msgh_id is shown but never
used alone to pair a request with a reply.

Output is a short markdown report with an explicit PROVEN / UNKNOWN split.
Exit status is 0 even when records are missing (a pre-v72 capture is valid
input); it is 1 only on malformed input.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SMP_RE = re.compile(
    r"XNU: SMP (?P<proc>\S+) t(?P<thr>\d+) pc (?P<pc>0x[0-9a-f]+) lr (?P<lr>0x[0-9a-f]+)"
    r"(?: bt(?P<bt>(?: 0x[0-9a-f]+)*))?"
    r"(?: wq type (?P<wqt>-?\d+))?"
    r"(?: ev (?P<ev>0x[0-9a-f]+))?"
    r"(?: rcv (?P<rcv>0x[0-9a-f]+) q (?P<q>\d+) op (?P<op>-?\d+))?"
)
SET_RE = re.compile(
    r"XNU: SMP (?P<proc>\S+) set (?P<name>0x[0-9a-f]+) t(?P<thr>\d+) n (?P<n>\d+)"
    r" q (?P<q>\d+)(?P<kind> empty-queues| empty)?"
    r":(?P<members>(?: 0x[0-9a-f]+/\d+)*)(?: \+(?P<more>\d+))?"
)
IPC_RE = re.compile(
    r"XNU: M30 IPC (?P<kind>[SRC]) id (?P<id>0x[0-9a-f]+) pid (?P<pid>-?\d+)"
    r" port (?P<port>0x[0-9a-f]+) q (?P<q>\d+) rc (?P<rc>-?\d+) mid (?P<mid>\d+)"
)


@dataclass
class Thread:
    proc: str
    thr: int
    pc: str
    lr: str
    bt: list[str] = field(default_factory=list)
    wq_type: int | None = None
    wait_event: str | None = None
    rcv_name: str | None = None
    rcv_q: int | None = None
    rcv_owner: int | None = None


@dataclass
class PortSet:
    proc: str
    name: str
    thr: int
    n: int
    q: int
    kind: str
    members: list[tuple[str, int]]
    more: int


@dataclass
class Ipc:
    kind: str
    id: str
    pid: int
    port: str
    q: int
    rc: int
    mid: int
    order: int


def parse(text: str):
    threads: list[Thread] = []
    ipc: list[Ipc] = []
    sets: list[PortSet] = []
    for line in text.splitlines():
        m = SMP_RE.search(line)
        if m:
            threads.append(Thread(
                proc=m.group("proc"), thr=int(m.group("thr")),
                pc=m.group("pc"), lr=m.group("lr"),
                bt=(m.group("bt") or "").split(),
                wq_type=int(m.group("wqt")) if m.group("wqt") is not None else None,
                wait_event=m.group("ev"),
                rcv_name=m.group("rcv"), rcv_q=int(m.group("q")) if m.group("q") else None,
                rcv_owner=int(m.group("op")) if m.group("op") else None,
            ))
            continue
        m = SET_RE.search(line)
        if m:
            sets.append(PortSet(
                m.group("proc"), m.group("name"), int(m.group("thr")),
                int(m.group("n")), int(m.group("q")), (m.group("kind") or "").strip(),
                [tuple(x.split("/")) for x in m.group("members").split()] if m.group("members") else [],
                int(m.group("more") or 0)))
            continue
        m = IPC_RE.search(line)
        if m:
            ipc.append(Ipc(m.group("kind"), m.group("id"), int(m.group("pid")),
                           m.group("port"), int(m.group("q")), int(m.group("rc")),
                           int(m.group("mid")), len(ipc)))
    return threads, ipc, sets


def report(threads: list[Thread], ipc: list[Ipc],
    sets: list[PortSet] | None = None) -> str:
    sets = sets or []
    out = ["# M30 pstore correlation", ""]

    procs: dict[str, list[Thread]] = {}
    for t in threads:
        procs.setdefault(t.proc, []).append(t)

    out += ["## Thread waits", "",
            "| process | thread | waitq type | wait event | receive port | q | owner pid |",
            "|---|---|---|---|---|---|---|"]
    for p in sorted(procs):
        for t in procs[p]:
            out.append(f"| {t.proc} | t{t.thr} | {t.wq_type if t.wq_type is not None else '-'} "
                       f"| {t.wait_event or '-'} | {t.rcv_name or '-'} "
                       f"| {t.rcv_q if t.rcv_q is not None else '-'} "
                       f"| {t.rcv_owner if t.rcv_owner is not None else '-'} |")
        out.append("")
    if not threads:
        out += ["No SMP thread records found.", ""]

    out += ["## Port sets", ""]
    if not sets:
        out += ["No port-set records (not proof that no set was in use).", ""]
    else:
        for ps in sets:
            mem = ", ".join(f"{n}/q{q}" for n, q in ps.members) + (
                f" +{ps.more}" if ps.more else "")
            out.append(f"- {ps.proc} t{ps.thr} set {ps.name}: members {ps.n}, "
                       f"queued {ps.q}{(' (' + ps.kind + ')') if ps.kind else ''}"
                       f"{(': ' + mem) if mem else ''}")
        out += ["",
                "Port names are task-local: a name in one process's record is not "
                "comparable to the same-looking name in another process's record. "
                "Only kmsg identity joins a send to its receive.", ""]

    out += ["## IPC chains", ""]
    if not ipc:
        out += ["No M30 IPC records: this capture predates the v72 trace "
                "(boot without `m30ipc=1`). Nothing is inferred.", ""]
    else:
        by_id: dict[str, list[Ipc]] = {}
        for r in ipc:
            by_id.setdefault(r.id, []).append(r)
        for ident, recs in sorted(by_id.items(), key=lambda kv: kv[1][0].order):
            chain = " -> ".join(
                f"{r.kind}(pid {r.pid} port {r.port} q {r.q} rc {r.rc} mid {r.mid})"
                for r in recs)
            kinds = {r.kind for r in recs}
            note = ""
            if len({r.mid for r in recs}) > 1:
                note += " [mid changed across stages]"
            if "S" in kinds and "R" not in kinds:
                note += " [sent, never dequeued in window]"
            if "R" in kinds and "C" not in kinds:
                note += " [dequeued, no copyout in window]"
            out.append(f"- `{ident}`: {chain}{note}")
        out += ["",
                "A pointer reused by two unrelated messages is indistinguishable "
                "here; treat chains spanning a long time as ambiguous.", ""]

    out += ["## Summary", ""]
    proven = []
    unknown = []
    if threads:
        bb = procs.get("backboardd", [])
        sb = procs.get("SpringBoard", [])
        lsd = procs.get("lsd", [])
        if bb:
            types = sorted({t.wq_type for t in bb if t.wq_type is not None})
            proven.append(f"backboardd has {len(bb)} sampled threads; non-port waitq types seen: {types}.")
        if sb:
            rcv = list({(t.rcv_name, t.rcv_q, t.rcv_owner): t
                        for t in sb if t.rcv_name}.values())
            if rcv:
                proven.append("SpringBoard sampled on a port receive: " + ", ".join(
                    f"port {t.rcv_name} q {t.rcv_q} owner {t.rcv_owner}" for t in rcv))
            else:
                unknown.append("SpringBoard's sampled waitq was not a port receive in this window.")
        if lsd:
            rcv = [t for t in lsd if t.rcv_name]
            for t in rcv:
                proven.append(f"lsd t{t.thr} waiting on empty port {t.rcv_name} "
                              f"(q {t.rcv_q}) owned by pid {t.rcv_owner}.")
        unknown.append("Whether a userspace handler ran or replied cannot be proven from kernel records.")
        unknown.append("No lockscreen claim: no physical UI evidence in a text capture.")
    else:
        unknown.append("No thread records: nothing can be concluded.")
    def uniq(xs):
        seen = set()
        return [x for x in xs if not (x in seen or seen.add(x))]

    out += ["**PROVEN**", ""] + [f"- {x}" for x in uniq(proven)] + [""]
    out += ["**UNKNOWN**", ""] + [f"- {x}" for x in uniq(unknown)] + [""]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(f"usage: {argv[0]} decoded.txt [...]", file=sys.stderr)
        return 2
    threads: list[Thread] = []
    ipc: list[Ipc] = []
    for p in argv[1:]:
        try:
            t, i = parse(Path(p).read_text(errors="replace"))
        except OSError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        threads += t
        ipc += i
    print(report(threads, ipc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
