# v89 — STOP: 0455/0456 diagnostic BOOT candidate not buildable on exact v68 baseline

READ-ONLY preparation task. No CI build was triggered, no device access, no
flash, no reboot. STOP condition met: patch incompatibility with the requested
baseline. Existing physical evidence and artifacts preserved.

## Requested configuration

- Baseline: accepted v68 source commit `18322e15` (167 patches), BOOT image
  `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50`.
- Apply only `0455-m30-lockscreen-diag.patch` and
  `0456-m30-uihb-ring-budget.patch`; enable `m30sblockdiag=1`; keep complete
  USERDATA `5f2e2aa6…699b5` unchanged.

## Patch audit (contents / bounds / dependencies)

| Patch | SHA-256 | Audit |
|---|---|---|
| `0455-m30-lockscreen-diag.patch` | `526be667…4459b771` | Read-only, default-off (`m30sblockdiag=1`), samples `SpringBoard,backboardd` into durable pmsg via `m30_pmsg_diag_line` (defined by v68 patch `0442`); first sample at 45 s then every 60 s, at most 6 samples; `char line[96]`, `char hdr[192]`; no allocation, no injection, no UI/daemon/FS patching. Bounded. |
| `0456-m30-uihb-ring-budget.patch` | `21d43e8d…36695203` | Read-only: changes default sampler name to "-" (dormant), caps total sampler output at `m30samplebudget` KiB (default 2) with reserved truncation marker; `char buf[256]`; no allocation, no state change. Bounded. Depends on 0455's `extern m30_ls_diag...` lines. |

Neither patch changes boot flow, security/AMFI/code-signing, framebuffer,
iOS userspace or daemon behavior. They are diagnostic-only and bounded.

## Compatibility test — FAILED

The exact v68 CI buildtree artifact (run `45529035057`) is expired/absent. The
closest available preserved tree is `/home/tejas/opencode-work/v68t-buildtree/xnu`
(v68-era, default sampler, no 0455/0456). Applying the patches in order:

- `0455`: `git apply --check` fails at `bsd/dev/sweet_sample.c:27`. The patch
  context expects `extern int m30_irt_state_snapshot(void);` — a line added by
  **post-v68 patch `0453`** (SHA `9656b35f…c4786ec25`, adds the definition and
  extern at lines 9/20). The exact v68 baseline does not contain it.
- `0455` also fails on `osfmk/kern/exception.c` because its hunk is authored
  against a later tree revision.
- `0456` cannot be evaluated as a clean standalone addition to v68 because it
  depends on 0455's context; it is internally consistent with a tree that
  already has 0455 applied (verified in `v87base/ex/xnu`, where both are present).

Therefore **0455 is incompatible with "v68 baseline + only 0455/0456"**. Adding
`0453` (and likely `0454`) would satisfy the dependency but would violate the
explicit "apply only these two patches" instruction, so I stopped rather than
substituting a broader patch set.

## Result

- CI run: **none triggered**.
- Candidate BOOT size/hash: **none — no artifact produced**.
- Artifact location: **none**.
- Flash handoff: **not prepared**, because there is no candidate to flash.
- Proposed flash command: **not issued**. The physical device was not touched;
  USERDATA p28, BOOT p12, SYSTEM p20 and RECOVERY p13 remain as they were.
  Original BOOT backup `469c12d2…441e78` preserved.

## What would be needed to proceed (not authorized / not done)

Explicit authorization for one of:
1. include prerequisite patch `0453` (and any further prerequisite found by a
   clean rebuild) alongside 0455/0456 — a different patch set than requested; or
2. re-author 0455/0456 against the exact v68 source while preserving their
   bounded behavior and documenting the byte-level diff (still "only two
   patches", but not the current files).

No speculative SpringBoard/UIKit/FrontBoard/daemon patch is involved in either
option. Existing evidence and artifacts are unchanged.
