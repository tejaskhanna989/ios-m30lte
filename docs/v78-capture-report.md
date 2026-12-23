# v78 capture: BackBoard / SpringBoard receive attribution

Status: kernel v78 in CI; final capture pending. Not flashed at the time of writing.

## Question

Is BackBoard waiting for a message that nobody sends, or is a message sent but
never reaching its consumer? The answer decides whether the next fix belongs in
service initialization, Mach IPC, or userspace startup.

## Evidence so far (each capture is a separate boot)

| capture | raw pstore SHA-256 | proven | not captured |
|---|---|---|---|
| v71 | dcb38cd6… | lsd port 0xa03 (self), backboardd wq 5/1 | IPC port identity |
| v75 | 517eb3f6… | SpringBoard pid 26 on own port 0x1f03; lsd 98; bb 57 | IPC, DISP (ring) |
| v77a (budget 100) | 63c9ffc8… | v77 kernel ran (truncation markers) | every wait field |
| v77b (budget 200) | 8b3230cd… | SpringBoard pid 27 on own port 0x1e03; pidmap 27→SpringBoard, 98→lsd | sets, IPC, DISP |
| v78 (budget 200, per-pass) | eedd3cc4… | waiting pass survives: 10 wq records, pidmap 27→SpringBoard, 100→lsd | sets, IPC, DISP (ring shared with boot logs, ~3 rounds) |

## Proven

- SpringBoard's blocked thread waits on a receive port that SpringBoard itself
  owns, queue empty, across every capture where the field survived.
- PID numbers shift by one between boots (SpringBoard 26 then 27), so PID 27 in
  the v71 capture is consistent with SpringBoard itself; it is not proof and
  not backboardd.
- backboardd waits on a port SET (`WQT_PORT_SET`) and general queues
  (`WQT_QUEUE`), plus turnstiles (`WQT_TURNSTILE`), not on a single port.
- The v78 sampler gives each pass its own budget, so waiting records cannot be
  starved by runnable backtraces; the DISP inventory is triggered by
  SpringBoard's blocked receive instead of an early backboardd sample.

## v79 changes (authorized)

- One compressed DISP summary line (`M30 DISP acc=… gfx=… … done`) printed on
  every SpringBoard-blocked sample, so the latest copy is always near the ring
  tail; it stays under the ~231-byte pmsg record limit.
- Runnable backtraces capped at 6 frames (waiting threads keep 2 frames plus the
  port/port-set/pidmap fields).
- Next capture: return to TWRP ~45-50 s after the Apple logo.

## Unknown (not proof of absence)

- Which process owns the port SpringBoard waits on *at the moment of the wait*
  beyond the sampled fields, and whether a matching message was ever sent.
- Whether backboardd ever sends the reply (`S` sender pid), whether it is
  dequeued (`R`), and whether copyout succeeds (`C`).
- GPU/display service counts from the DISP inventory.
- LaunchServices seeding completion (userspace markers cannot appear in pstore).

## Interpretation rules

- Missing records mean the ring overwrote them or the budget truncated them,
  never that the subsystem did nothing.
- kmsg pointer is the only cross-stage identity; msgh_id is displayed but never
  used alone to pair a request with a reply.
- No lockscreen claim without physical UI evidence.

## Update: delayed-callout dispatch (H5)

The v93 discriminator (raw pstore 31e0d205…) proved the final re-arm was accepted
into thread_call (enter = locked = arm = 4038) but never dispatched
(run = finish = 4037), with the driver callback, gate, generation match and arm
result all healthy (try = done, tail = post, TES miss = 0, race = 0).

Source proof that reinsertion itself is sound: thread_call_finish converts
THREAD_CALL_RESCHEDULE into a queue entry under tcg_lock; the only discard path is
cancellation, which this driver never issues.

The v94 capture (raw pstore 6cb6a005…) showed the timer ISR and expiry path alive
(intr 19710, exp 14187, early 5523) and no cancellation of this callout
(tc cx 0/0/0), but its fields were read in separate log lines while the callback
could run on another CPU, so "tail 4095 > run 4094" is a mixed-epoch artifact and
cannot prove a block. The diagnostic now snapshots all thread_call counters and
the delayed-callback in-flight window under the KernelHigh group lock
(commit 18447ab6, structural fix 340b4986), so the next capture can distinguish
"callback blocked" (inflight 1, growing age) from "callback completed" (inflight 0).
