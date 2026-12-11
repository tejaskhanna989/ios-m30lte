# M30 Boot Test Readiness — Final Pre-Flash Audit

Candidate: Samsung-format watchdog image built from HEAD at audit time
(see commit log; SHA-256 recorded in CI artifact `BOOTIMG-SHA256SUMS`).
Decision: **conditional GO** for exactly one controlled BOOT-only test
of the audited candidate, for the reasons and interpretation rules below.

## 1. Candidate verification (vs stock CVK1 boot.img)

| Field | Stock (AP decode) | Candidate | Match |
|---|---|---|---|
| Magic | `ANDROID!` | `ANDROID!` | ✅ |
| Page size | 2048 | 2048 | ✅ |
| kernel_addr | `0x10008000` | `0x10008000` | ✅ |
| ramdisk_addr | `0x11000000` | `0x11000000` | ✅ |
| second_addr / tags | `0x10f00000` / `0x10000100` | same | ✅ |
| word@40 | `0xa0000` (DTBH size) | our DTBH size (`0x2000` for current DTB) | ✅ semantics |
| word@44 | `0x1400016b` (os_version-like) | 0 | ⚠️ differs, semantics UNKNOWN |
| Kernel | raw ARM64 Image, no appended DTB | raw U-Boot ARM64 Image, no appended DTB | ✅ |
| Ramdisk | gzip cpio (13 MB stock) | HKUB env-only (4 KiB) | ⚠️ content differs by design (U-Boot reads via prev-BL FDT initrd props, which we patch into the packaged DTB) |
| DTBH | v2, count=4, entries chip `0x1ecd` rev `0x50a6` hash `0x217584da`, slots 0x28000 | v2, count=1, same chip/rev/hash, slot-aligned size | ✅ structure (single entry) |
| Signature segment | 0x220 B: metadata + 256 B signature tail | **absent** (deliberate; not fabricated) | ⚠️ known gap |
| EOF | ends with signature tail | ends at DTBH end, **no fabricated trailer** (audit fix) | ⚠️ differs by design |

No fabricated signature data exists in the candidate (audit-verified:
verifier rejects a fabricated trailer; packager appends none).

## 2. Watchdog hook safety (audit findings)

- **Defect found and fixed:** SP is not initialized until `crt0_64.S`
  (`_main`), which runs *after* `lowlevel_init`. The previous wrapper
  pushed to an undefined SP — a concrete crash-at-entry bug that could
  itself explain static-logo/no-marker on attempts #2/#3 *if* execution
  reached the hook. Fixed: asm MPIDR primary check first (secondaries
  return untouched), then switch SP to a private static 4 KiB stack via
  PC-relative addressing (PI-safe), save/restore x0–x18 + x29/x30, call C.
- **Register/DTP safety:** wrapper preserves all caller-saved regs and
  x29/x30; scratch x9–x11 are dead at this call boundary in `start.S`
  (apply_core_errata has returned; `lowlevel_init` produces its own
  return values after the hook). Saved `x0` DTB pointer (in `reg0` static,
  set by `save_boot_params` at `reset`) is never written by the hook.
- **Mapped writable memory:** marker write targets DRAM physical
  `0x92404000` with MMU off per entry protocol; if S-Boot enters with MMU
  on and no identity coverage, the write faults — that fault itself is
  diagnostic (static logo + no loop ⇒ pre-hook or fault-at-write).
- **Watchdog:** base `0x10060000` from stock DTB `watchdog@10060000`;
  standard Exynos WTCON/WTDAT/WTCNT offsets (decimal in code); WTCNT=
  WTDAT=65535, WTCON prescaler=3|enable|reset-enable. Timeout is
  approximate (source clock unverified) but any plausible clock gives a
  visible loop within seconds. Arming happens *after* the pstore write.
  Failure mode if regs are wrong: no loop (inconclusive, same as static).
- **Ramoops reservation:** `misc_init_r` LMB-reserves the region before
  `board_late_init` payload allocation (init-sequence order verified in
  pinned source); relocation targets bank-2 top (clear of region).

## 3. S-Boot custom-binary path (traced as far as evidence allows)

Strings cluster at `0xef130–0xef1c0`: `Custom Binary(%s) Blocked By OEM
Lock` → `custom binary! kernel rp skip checking..` →
`custom binary! %s rp skip checking..` → ENG-binary warning →
`steady.bin` → `TOKEN size is too big`/`TOKEN unique is invalid` →
`KNOXGUARD`/`OEMLOCK`. `get_oem_unlock_val` is a name-table entry.
**No ADRP+ADD/ADR/MOVZ/pool reference to any of these strings exists**
(exhaustive scans) — callers and the exact branch structure are
**UNKNOWN**, accessed via the runtime string pool like all boot-flow
strings. What can be stated: an OEM-lock gate exists in the custom-binary
check path, and *some* check abbreviated "rp" is skipped for custom
*kernel* (and `%s`) images. Whether "rp" is rollback protection only, or
includes authentication, is **not established**; RSA verification (EMC,
§9 of M30_SBOOT_BOOT_FLOW.md) and rollback protection are separate
mechanisms and must not be conflated. Unresolved indirect branches are
marked UNKNOWN throughout.

## 4. Test interpretation (define before flashing)

| Outcome | Meaning |
|---|---|
| Watchdog reboot loop (logo repeats) | U-Boot **entered** and reached the entry hook; hang is in/after `lowlevel_init` or later init. Check pstore for stage reached. |
| Static logo, no loop | **Inconclusive alone**: never entered, *or* entered but died before/at the hook (first-fetch fault, SP (now fixed), MMU mismatch), *or* watchdog programming ineffective. Do **not** treat as proof of signature rejection. |
| Charging-screen fallback | S-Boot cleanly rejected the image and fell back to LPM (attempt #1 pattern) — pre-entry rejection of *some* kind (format or signature). |
| U-Boot UART output | Entered and reached console init — success milestone; capture log. |
| Pstore marker present in TWRP | Entry hook ran: EL + x0/DTB address recorded; late lines show DRAM/reloc/UART stages reached. |
| Pstore empty | Weak negative only: never entered, *or* write faulted/scrubbed, *or* kernel parser rejected the record. Not proof of signature rejection by itself. |

## 5. Decision

**CONDITIONAL GO** for one controlled BOOT-only test of the audited
candidate, because: (a) format now matches stock layout in every
legitimately reproducible field; (b) the concrete hook defect (invalid
SP) is fixed; (c) the outcome is interpretable via the matrix above;
(d) failure recovery via TWRP is proven. **NO-GO** criteria that override:
any new CI failure, hash mismatch, or device not in expected TWRP state.
The signature segment remains absent by design — if S-Boot enforces it,
the expected outcome is pre-entry rejection, which this test will
finally distinguish from format/entry failures. No other partitions are
to be touched; no backup creation is part of this audit.
