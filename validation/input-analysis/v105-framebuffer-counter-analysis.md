# v105 — framebuffer swap/present divergence: counter semantics and failure boundary

Host/source only. No physical access, patch, rebuild or partition write.

## 1. Exact counter semantics and increment conditions

Source of truth: `xnu/iokit/Kernel/arm/SweetFramebuffer.cpp` in the v68 build tree,
with patches 0046/0056/0079/0442-0445. Hashes: 0442
`8d9d7475f25fb7a0f643dab4fb328706dcdc6a50114073848de35d1fbb8547a1`,
0443 `d96a4695643584103d050d91f080b6ffe5d1cae96dce2bf341bbd62a4c42a2c2`,
0444 `4eb37f48433aece664bd457350f41a5feb898b1cff5510ccdd7364bedb57f607`,
0445 `5c8cb8e2150e5ce9f978a7b35bdaa2d5c5e4a0ac0c5df229b5f9d3f53474e9d3`.

| field | set/incremented where | meaning |
|---|---|---|
| `v` | `vsyncFired`: `count = ++fVsyncCount`; heartbeat emitted when `++fDiagTick % 600 == 0` | vsync timer tick; independent of presentation (0442; v82 §3.1) |
| `sw` | `AppleCLCD::swap()` on selector 5 (`SwapEnd`) after structure-input validation: `memcpy(fPending, rec, 0x46c); fDirty=true; fSwapCalls++` | frames submitted by the producer (backboardd) |
| `pr` | `AppleCLCD::present()`: `fPresentCalls++` at entry | vsync-driven panel copies attempted, whether or not any layer copies |
| `copied` | `present()`: per layer, add `w*h*4` only when mask bit set, id nonzero, surface exists and is not `fSurface`, geometry valid, `bpe==4`; then `fPresentBytes += copied` | cumulative bytes actually copied into panel RAM |
| `skip` | four `fPresentSkips++` branches in `present()`: (1) layer disabled/id 0; (2) surface NULL or equals `fSurface`; (3) invalid geometry/memory; (4) `bpe != 4` | cumulative rejected layers; `last` is the most recent reason 1-4 |
| `dirty` | set true in `swap()` and on power-on; cleared in `vsyncFired` when `fDirty && count % fFlushTicks == 0` allocates a record and copies `fPending` | pending, unflushed submitted frame; `ticks=2` means copy every 2 vsyncs |
| `cl` | `fClients->getCount()` | registered framebuffer user clients (1 in both boots) |

`present()` then emits `done #N` (`fSwapDone = fPresentCalls`) and a `notify
mask=0x... done=N` line. 0444 pushes all registered notification types; mask 0x0
means no callback/port was registered, not that the copy failed. 0443's blocking
`SwapWait` was removed in 0444/v67 because it regressed commits from five to one;
the v68 `SwapWait` is non-blocking and returns the current present count.

## 2. Expected transition after present #4

Producer: SwapBegin(4) -> SwapEnd(5, 0x46c record) -> kernel `swap()` copies into
`fPending`, sets `fDirty`, `sw++`. Consumer: vsync timer fires; if `fDirty` and
`count % 2 == 0`, it allocates a copy of `fPending`, clears `fDirty`, calls
`present()` -> `pr++`, copies layers, emits `present #`, `done #`, `notify mask`.
If no new SwapEnd arrives, `fDirty` stays false, `present()` is never called, and
the heartbeat freezes at its last `sw/pr/copied/skip` while `v` keeps advancing.

Swaps may coalesce: multiple SwapEnds can overwrite `fPending` before one flush.
In the reproduction, `staged #1-#4` are logged (0442 caps at 4) but `sw=5` at
`v=6000` proves a fifth unlogged SwapEnd; it was folded into the pending frame
that `present #4` consumed, which is why `sw=5, pr=4, dirty=0` is consistent, not
a lost present. Accepted reached `sw=6, pr=4` by `v=15600` with `dirty=0`: two
submissions were coalesced/zero-copy, not a display failure.

## 3. Conditions that produce `pr=4, sw=5, dirty=0` with no progress

1. **Producer stops submitting SwapEnd** after five swaps. Then `fDirty` is
   cleared by the last flush and never re-set; `v` advances, counters freeze.
   This is sufficient and matches every field.
2. **Vsync timer stops** — excluded as the primary cause: `v` advances to 16200
   in this capture, and the earlier checkpoint advanced to `v=103200` with the
   same frozen `pr=4` (v93), proving the timer continues without presents.
3. **Missed wakeup in SwapWait** — excluded: 0444/v67 never blocks the client;
   all `wait #1-#8` records complete (`done` equals current `pr` at the next
   observation), and `done #4`/`notify` were emitted.
4. **Copy rejection** (skip reasons 1-4) — would increment `pr` and possibly
   leave `copied=0`; it cannot freeze `pr` at 4 with `dirty=0`.
5. **Power-off fade path** — excluded: `power=0` in every heartbeat and only one
   `power req=0 off=0` record exists.
6. **Different counter timing only** — excluded: the two captures share
   `v=15600/16200`, yet cumulative values differ (`copied=30,326,400` vs
   `40,435,200`, `sw=6` vs `5`, `skip=13` vs `12`). That is a real difference in
   accumulated work before the overlap, not a sampling phase shift.

## 4. Comparison only where evidence exists

Accepted pstore (SHA `7918d7b8…6128`, 151 records) survives from `done #4`
onward; its early `present #1-#3`, `staged #`, `wait #` and ABI lines are gone.
Reproduction pstore (SHA `076d7f12…950ca`, 162 records) survives from `v=3000`.

Verified at the overlap `v=15600`: accepted `sw=6 pr=4 copied=30,326,400 skip=13`;
reproduction `sw=5 pr=4 copied=40,435,200 skip=12`. Accepted later emits
`done #5-#8`, `v=24000 sw=9 pr=6 copied=50,544,000 skip=19`, then `v=25200 sw=11
pr=8 copied=70,761,600 skip=25`. Reproduction emits no `done #5`, no `staged #5+`
and stays `sw=5 pr=4 copied=40,435,200 skip=12` through `v=16200`.

The accepted `copied=30,326,400` at `pr=4` is exactly three full 10,108,800-byte
frames: one of its first four presents copied zero bytes; its surviving `done #4`
copied a full frame. The reproduction's four presents each copied a full frame.
That arithmetic is derived from the cumulative counters, not from a surviving
accepted `present #` line; it is **inference from real values**, not a recovered
record. No other accepted early record is assumed.

## 5. Failure boundary and confidence

Most likely boundary: **producer-side composition/swap submission**, i.e.
backboardd stopped issuing `SwapEnd` after the fifth swap. The kernel framebuffer
timer, copy path, done notification and client registration were still functional;
`dirty=0` proves it was idle rather than stuck. Confidence: **high** for "framebuffer
consumer/display path is not the stall point"; **moderate** for "producer stopped
submitting" (several upstream causes remain: SpringBoard/BackBoardServices not
producing a new layer, an IOSurface ownership/lookup failure, or a client waiting
on a response from selectors 79/74/etc. whose zero-filled answers were never
proven correct). Confidence: **low** for any specific upstream mechanism.

No DDIC/dsim driver exists in the XNU patch set; `dsim: Panel init commands`
and `decon: ... enable_interrupt` lines in earlier `last_kmsg` files are Android
recovery-kernel logs, not XNU. XNU uses a RAM framebuffer scanned by a software
vsync timer (0046/0079). Panel/DDIC initialization is therefore not a proven
XNU failure boundary. Recovered 0446 only caps heartbeat printing and cannot
raise an NSException; v69's different failure remains unexplained, not a mechanism.

## 6. Smallest next experiment (host/CI, no device)

Re-run the v104 symbolication tool over the **reproduction's own** `SWEET FB`/backboardd
selector records (sel 79/74/84/50/68/55) and the pinned genuine IOMobileFramebuffer
binary to determine whether the zero-filled selector responses satisfy the block
contract. This is read-only, uses existing artifacts, and can promote or reject
the "client waiting on selector response" hypothesis without another boot.
No kernel patch or physical action is justified by this report.

## 7. Preservation

Derived evidence: `validation/physical-boot-test/20261130-v105-fb-analysis/`
(`transition-evidence.json` SHA `3eb62f1ca409dbf1c59c8a89e1c0852fc48dcf13681a91c780b7ae16f0c5b079`,
`SHA256SUMS` covering it and the v103 raw/decoded inputs). Input hashes are listed
in v103 and in that `SHA256SUMS`; no source or evidence file was modified.
