# M30 Next Boot Milestone

## Status
**Real S-Boot analysis is running in CI; hardware boot remains blocked on the loading route.**
A private authorized firmware source is configured (private release asset; see
`M30_SBOOT_CI_INPUT.md`), and real Ghidra runs pass validation and upload evidence artifacts
(first real run `48786746216`, passing runs from `48787207906` onward). No safe U-Boot RAM
handoff is established: S-Boot does not offer RAM Fastboot, and signature verification is
enforced by the stock image path, so there is currently no authorized way to load an unsigned
custom U-Boot. The nine manifest records remain UNKNOWN/null.

## Completed
- Exact BL/sboot hashes re-verified.
- S-Boot architecture corrected to AArch64 (A64) with opcode evidence.
- Incorrect 0xffffff80* header-address claim corrected (ASCII string artifacts).
- Manifest keeps 9 UNKNOWN records null.
- Pinned GitHub Actions Ghidra workflow hardened:
  - secure secret URL / private release asset / manual short-lived URL input;
  - explicit **SKIPPED** result on push when no source is configured (no misleading failure);
  - ZIP, inner TAR.MD5, S-Boot size, and S-Boot SHA-256 gates;
  - credential/URL redaction and `always()` firmware cleanup;
  - evidence-only artifact with analysis metadata.
- CI tests added for missing input, invalid ZIP/inner/S-Boot hashes, wrong size, secret
  redaction, synthetic fetch success, and an actual Ghidra 11.2.1 smoke run.
- Ghidra 11.2.1 smoke run now passes in Actions (run `48763872964`): JDK 21 pinned, synthetic
  AArch64 import, evidence export, validator, and artifact upload all succeed. This is a
  toolchain check, not real S-Boot evidence.

## Blocker (exact, updated 2026-12-11)
Firmware input is solved (private release asset configured; see `M30_SBOOT_CI_INPUT.md`).
The remaining blockers to a first hardware boot are:
- **No loading route for an unsigned U-Boot**: S-Boot has no RAM Fastboot and its stock boot
  path verifies signatures (`Verify_Signature_With_Signingtype`, TIMA/SEAndroid strings present
  in the real binary). Download Mode flashing would require a Samsung-signed image.
- **No instruction-level handoff contract yet**: kernel load addresses, DTB provenance, entry
  register state, and EL/cache state are not yet proven from the evidence (several parser
  strings are accessed via a runtime string pool and have no direct code xref).
- **No device available in this environment**: hardware execution must be done by the owner
  with a physical SM-M305F once a route exists. No flashing/partition operation is authorized
  or attempted here.

## Next milestone (single)
Real runs are now produced by pushes/dispatch of `m30-sboot-ghidra.yml` (run
`48789561488`+). Use the uploaded artifact
(`sboot_evidence.json/txt/log`, `analysis_metadata.json`) to investigate:
1. Android boot-header parser field offsets/widths and bounds checks.
2. Kernel/ramdisk address data flow (correcting any string-artifact assumptions).
3. Signature call graph, return-value checks, and failure enforcement.
4. Boot-mode branches (boot/recovery/fastboot/download/LPM/charge).
5. Kernel entry instruction and register provenance.
6. Alternate payload and RAM-only loading mechanisms.

## Promotion rule
Only promote a manifest record from UNKNOWN when instruction-level evidence from the real CI
artifact satisfies the evidence gate. Otherwise keep `value=null`.

## Safety
Offline analysis only. No device connection, no Odin/Heimdall, no flashing, no partition/PIT/BOOT
writes, no BOOT backup.

## U-Boot source audit update (2026-12-11)

The `uboot-m30lte/` port was audited and landed on `main` with CI validation
(`.github/workflows/m30-uboot-ci.yml`, push-triggered). Docs:
`M30_UBOOT_SOURCE_AUDIT.md`, `M30_UBOOT_MEMORY_SAFETY.md`,
`M30_UBOOT_FASTBOOT_SAFETY.md`, rewritten `M30_UBOOT_HARDWARE_READINESS.md`.

Completed and CI-verified (run 48774753339: host suite + reproducible
AArch64 build):
- pinctrl pin matching requires a bijection; pinmux overflow guarded;
  RAM range check rejects unaligned staging addresses; image-check enum
  defined once; shared `hakios known_size()` header/overflow guards;
  `pack.py` rejects truncated XNUP, bad FDT magic, missing payload.
- USB controller/PHY DTS nodes disabled until a VERIFIED PHY exists
  (every PHY op is `-EOPNOTSUPP`); storage-write configuration pinned off
  by tests; `m30lte_ram_boot` command name fixed to a valid identifier.
- New tests: overflow/alignment/bank edges, pinmux edges, `pack.py`
  rejection, nine-UNKNOWN manifest consistency, defconfig write surface.

Still blocked, unchanged by the audit:
- Real S-Boot analysis needs the owner-configured authorized firmware
  source above; that remains the single next milestone for evidence.
- All nine UNKNOWN records remain `null`; no memory map, entry address,
  EL/cache state, counter frequency, secure-boot policy, RAM-boot route,
  or USB reset value was invented or promoted.
- Open pinned-source review items F13/F14 (NULL Fastboot reboot
  dispatchers; HKUB env can override `fastboot_bootcmd`). See
  `M30_UBOOT_SOURCE_AUDIT.md`.

No boot attempt is justified. Offline work only, as above.
