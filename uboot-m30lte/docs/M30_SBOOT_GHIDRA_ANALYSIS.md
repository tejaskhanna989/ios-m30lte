# M30 S-Boot Ghidra Analysis (AArch64:LE:64)

## Status
**BLOCKED (input not available to CI) / NOT EXECUTED YET.** No Ghidra run has been claimed successful. This document is the evidence contract for the GitHub Actions workflow; it must be updated with the artifact-backed run link and exported JSON summary after a successful run.

## Workflow
- Workflow: `.github/workflows/m30-sboot-ghidra.yml` (pinned Ghidra 11.2.1, AARCH64:LE:64:v8A, BinaryLoader base 0x0).
- Script: `uboot-m30lte/scripts/ghidra/ExportSbootEvidence.java` (headless postScript).
- Validator: `uboot-m30lte/scripts/ghidra/validate_evidence.py`.

## Required input (blocker)
The proprietary BL package is not in the repository and must not be committed. The workflow requires an explicit authorized HTTPS URL via `workflow_dispatch` input `firmware_zip_url` for:

- `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip`
- Expected ZIP SHA-256: `a0da4c8fb3aa926a2f885f80199d66e1c7d6aba3cb41b11275e6e75e1e01bb92`
- Expected extracted `sboot.bin` SHA-256: `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`
- Expected size: 1,972,752 bytes

The job fails closed if the URL is missing or any hash/size mismatches.

## Analysis configuration (pinned)
- Processor: `AARCH64:LE:64:v8A`
- Loader: `BinaryLoader` (`blockName=sboot`, `baseAddr=0x0`) — raw image, no ELF symbols.
- Entry: not forced beyond base 0; prior static evidence shows valid A64 decode at 0x0 (`B`, `LDR literal`, `MOVZ`) but entrypoint must be confirmed by exported evidence.
- Outputs (CI artifact `m30-sboot-ghidra-evidence`): `sboot_evidence.json`, `sboot_evidence.txt`, `ghidra_headless.log`.

## What the export captures (bounded)
- String anchors + xrefs: `ANDROID!`, boot/recovery names, size/DTB strings, `Starting kernel`, signature/PIT symbol strings.
- Signature symbol function resolution (symbol or xref-to-string), callers, first instructions, return/conditional-branch counts.
- Indirect control-flow mnemonic counts (`blr`/`br`/`ret`) as bounded alternate-path presence signal (not exhaustive target resolution).

## Limitations
- Raw binary, no symbols; function boundaries/xrefs depend on Ghidra auto-analysis quality.
- No live execution/emulation; MMU/EL/cache state at handoff cannot be proven from static disassembly alone.
- Indirect target resolution is bounded; absence of an observed alternate-payload path is not proof of impossibility.
