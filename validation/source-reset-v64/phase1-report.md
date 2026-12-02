# Phase 1 — Recover v64 exactly: source commit and reconstruction evidence

Date: 2026-12-02. Branch: `main`. No source code was changed in this phase.

## 1. Exact v64 source commit

- **Commit**: `49e8e046fe72fa827d2101ad0bf2635b1c393505`
- **Message**: `v64 diagnostic: capture bounded SpringBoard stderr writes to pstore`
- **Author date**: 2026-11-24T19:23:18+05:30
- **Parent**: `0075b3ab` (v63 physical result: rejected, blank screen)
- **Files introduced by the commit**: `NOTES.md`, `tools/test_m30_stderr_capture.py`,
  `xnu/patches-minimal/0441-m30-stderr-capture.patch`, and read-only v63 symbolication
  evidence (`validation/physical-boot-test/20261124-ios-v63-boot/deep-symbols.*`).

This is the commit whose source tree was built by CI run `45408136163` and packaged
as candidate v64 in commit `f1da00ac`.

## 2. Provenance and CI artifact verification

- `gh run view 45408136163 --repo tejaskhanna989/ios-m30lte`:
  `conclusion=success`, `headSha=49e8e046fe72fa827d2101ad0bf2635b1c393505`,
  display title `M30LTE XNU Kernel Build`, created 2026-11-24T13:53:35Z.
- CI artifacts themselves have expired (repo retention is 1 day), so byte verification
  was performed against the artifacts preserved in Git history at `f1da00ac`
  (`validation/ios-candidate-v64-out/`). Those files were later removed from the
  working tree by cleanup commit `09dd9237` but remain fully recoverable via Git.
- Hash verification (recomputed from Git blobs, all exact):

| Artifact | SHA-256 |
|---|---|
| linked kernel `inputs/kernel.development.m30lte` | `6423955750328015b6bbbd9a395acdb1b5487c157ad1111708f9fae8fe1fffae` |
| `ios-boot.img` | `d401a26494b26981edd5c6a9f75f16a8ce69680058dc70df8b791736eb43232b` |
| `shim-boot.img` | `d396bb549000993a009f7febf2e879f42626d6c7b0af5b34d8fe127f452d8960` |
| `combined.bin` | `d8a9f46bd415a57f0ec695464134e56f188a24d1ebcffd2efc945eed04b0e223` |

- Source hashes certified by the v64 README: `pexpert/arm/pe_serial.c`
  `3a85e204...`, `bsd/kern/sys_generic.c` `438bc846...`; ADT and shim unchanged
  from v62 (`2dc36c05...`, `2d7aea80...`, ELF `a3fd2653...`).
- Payload cmdline: `debug=0xc serial=3 cpus=6 keepsyms=1 maxmem=292 rd=emmcroot0
  emmcroot=USERDATA emmcprobe=1 emmcwrite=1 a5fb_noconsole=1 a5fb_keep_on=1`.

## 3. Exact v64 source state

- `xnu/patches-minimal/` at v64: **166 files**.
- `xnu/patches-minimal/` at HEAD: **175 files**.
- `git diff --name-status 49e8e046 HEAD -- xnu/patches-minimal` reports **9 additions
  and zero modifications/deletions**:
  `0442` framebuffer-commit diag, `0443` SwapWait handshake, `0444` notify push,
  `0445` selector trace, `0451` Melfas touch, `0453` UI heartbeat, `0454` UI-HB
  framebuffer, `0455` lock-screen diag, `0460` CA-transaction diag.
- Therefore the v64 patch set is intact and recoverable without any history rewrite:
  the reconstruction is `xnu/patches-minimal/ = git show 49e8e046:...` (remove the
  9 later additions), plus restore the modified build files listed below.

## 4. Every difference v64 .. HEAD (source scope: `.github`, `tools`, `xnu`)

Total: **49 files**, 5,080 insertions, 13 deletions.

- `xnu/patches-minimal/`: 9 added patches (listed above); no v64 patch changed.
- `.github/workflows/` (11 files):
  - Added: `ios-abi-extract.yml`, `ios-root-tests.yml`, `m30touch.yml`.
  - Modified: `xnu.yml` (+124 lines: `ui_exact` input, patch-chain gates for 0442–0445,
    0451, 0453–0455, `set -o pipefail` on verification steps, retention 7→1 days),
    `ios-root-build.yml`, `ios-root-verify.yml`, `m30lte-build.yml`, and the four
    archived `xnu_old*.yml` files.
- `tools/` (29 files):
  - Modified: `build_ios_root.sh`, `m30lte-root-tweaks.py`, `verify_m30_buildtree.py`.
  - Added: `decode_sweet_sample.py`, `generate_catrans_patch.py`, `hfsplus_ro.py`,
    `m30touch.py`, `make_mcm_build_input.py`, `mcm_reconcile.py`, 15 `test_*.py`
    scripts, and 5 `verify_*.py` scripts.

Not in source scope and to be preserved unchanged: all commits, `NOTES.md`,
`validation/` (physical-boot evidence, ABI analysis, input analysis), `site/`,
and all diagnostic logs/reports from v65–v119.

## 5. Reconstruction plan (to be executed only after approval)

1. Stay on `main`; create a NEW commit (no reset, no rebase, no force-push).
2. Restore the tracked tree paths `.github/`, `tools/`, `xnu/` to exactly
   `49e8e046` (`git restore --source=49e8e046 -- .github tools xnu`).
   This removes the 9 post-v64 patches and reverts the modified workflows/tools.
3. Leave `validation/`, `NOTES.md`, `docs/`, `site/`, and all untracked evidence
   untouched. No partition, device, flash or reboot operation.
4. Verify: `git diff --stat 49e8e046 -- .github tools xnu` is empty; patch count
   back to 166; `git apply --check` of the v64 patch set against the pristine
   XNU source; YAML parse of the restored workflow.
5. Record the reconstructed tree hash and the diff evidence in `NOTES.md`.

## 6. Phase 1 conclusion

The exact v64 baseline is commit `49e8e046fe72fa827d2101ad0bf2635b1c393505`, with
a GREEN CI certification (`45408136163`) and hash-verified artifacts recoverable
from Git. Reconstruction is deterministic and non-destructive: 49 source-scope
file differences, no v64 patch modified. No codebase change has been made in
Phase 1; awaiting instruction to execute the reconstruction in step 5.
