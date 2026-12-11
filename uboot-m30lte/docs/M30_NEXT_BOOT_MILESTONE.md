# M30 Next Boot Milestone

## Status
**Blocked on authorized CI firmware input.** No real S-Boot Ghidra run has completed and no safe
U-Boot RAM handoff is established.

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

## Blocker (exact)
`tejaskhanna989/ios-m30lte` has no authorized firmware source configured:
- only secret `MCM_METADATA_B64` exists (unrelated);
- no `M30_FIRMWARE_ZIP_URL` or `M30_FIRMWARE_RELEASE_TOKEN`;
- no `M30_FIRMWARE_RELEASE_*` variables;
- no environments;
- no matching release asset among existing assets (all are unrelated iOS/diagnostic artifacts);
- the repository is public, so proprietary firmware must not be committed or attached to a
  public release.

The owner must configure an authorized private HTTPS URL or an authorized private release asset
as documented in `M30_SBOOT_CI_INPUT.md`.

## Next milestone (single)
After the owner configures an authorized source, run:

```bash
gh workflow run m30-sboot-ghidra.yml --repo tejaskhanna989/ios-m30lte
```

(or dispatch with a short-lived `firmware_zip_url`). Then use the uploaded artifact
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
