# v74: Mach receive owner attribution

Status: kernel + tooling implemented and tested locally. CI pending. Not flashed.

## What changed

### 1. Sampler attribution (patch 0446, extended)

`osfmk/kern/exception.c`, `sweet_sample_task()`:

- Process header now carries a stable identity: `SMP <name>[<pid>] uid 0x<uniqueid> slide ...`
  (`get_task_uniqueid`, a plain field read before `task_lock`; no lock held for `printf`).
- Every sampled waiting thread line now ends with `pid <pid> uid 0x<uid> tid 0x<tid>`
  (`thread->thread_id`, read under `task_lock`).
- Port receive waits still print `rcv <name> q <depth> op <pid>`; non-port waits still
  print `wq type <n> ev <event>`.
- Port-owner PIDs are collected into a bounded, pass-local array (8 entries, deduped),
  and resolved only **after** `task_unlock` with `proc_find()` + `proc_name_address()` +
  `proc_uniqueid()` + `proc_rele()`:
  `SMP pidmap <pid> <name> uid 0x<uid>` (or `<gone>` if the process exited).
  This means no process-list lock is ever taken while IPC objects are inspected, and no
  unreferenced process pointer is dereferenced for the name lookup.

Known limitation: the owner PID itself is still read best-effort from the port's
receiving task under `task_lock` (as in v71). The name/identity lookup is the part that
is now reference-safe. PID 0 and exited processes resolve to `<gone>`.

### 2. IPC correlation (patch 0447, unchanged from v72)

S/R/C records carry `id <kmsg>`, `pid`, `port`, `q`, `rc`, `mid <msgh_id>`. The kmsg
pointer is the only identity used to join stages while the message is alive; msgh_id is
displayed but never used alone to pair a request with a reply.

### 3. Service-side completion

backboardd is a signed Apple userspace binary shipped in the dyld shared cache. It is
not present in this repository (device dumps and Apple artifacts are kept out of git),
and modifying it would be a production-binary change, which the project prohibits.
It is therefore **not instrumentable** in this setup. Service behaviour is inferred only
from kernel-side evidence: IPC records, wait states, port ownership and service
registration.

### 4. Analysis (tools/m30_v73_correlate.py)

Parses SMP and IPC records; prints the per-process wait table, one chain per kmsg id,
and flags `sent, never dequeued`, `dequeued, no copyout` and `mid changed across stages`.
Emits an explicit PROVEN / UNKNOWN summary. Pre-v72 captures parse and report
"No M30 IPC records" without inference.

## PID 27 from the v71 capture

`SpringBoard t2 rcv 0x903 q 0 op 27` - SpringBoard was waiting on an empty receive port
owned by PID 27. The v71 capture contains no PID-to-name table, so PID 27 is **not**
identified in that evidence. It is consistent with backboardd (the SystemShell service
peer) but that is a hypothesis, not a proven fact. A new capture with this build prints
`SMP pidmap 27 <name> uid 0x...`.

## Tests

- `tools/test_m30_v69_ipc_diag.py`: waitq fields, v74 identity fields, bounded owner
  cache, post-unlock resolution, `<gone>` path, no payload.
- `tools/test_m30_v74_correlate.py`: legacy capture, matching chain, mid change,
  missing dequeue/copyout, multiple processes, two sends on one port staying separate.
