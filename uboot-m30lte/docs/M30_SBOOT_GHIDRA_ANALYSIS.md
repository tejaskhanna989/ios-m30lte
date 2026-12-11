# M30 S-Boot Ghidra Analysis (AArch64:LE:64)

## Status
**REAL ANALYSIS RUNNING.** A private authorized firmware source is now configured (private
release asset via `M30_FIRMWARE_RELEASE_TOKEN` + `M30_FIRMWARE_RELEASE_*` variables; the firmware
itself is not in this public repo). First real run `48786746216` reached validation and exposed
a wrong required anchor (`Invalid DTB length` does not exist; the real string is
`Invalid DT LENGTH!` at `0xee3c1`). After fixing the anchor and hardening the exporter
(linear-sweep preScript, base `0x2000000`, ADRP+ADD scan), real runs pass validation and upload
the `m30-sboot-ghidra-evidence` artifact (evidence JSON/TXT/log + metadata only, no firmware).
Key real-binary findings so far: all required anchors present at the previously recorded offsets;
`BOOTING TIME`/`Locked` print sites resolve with xrefs, while `Starting kernel at`,
`ANDROID!`, `boot.img` and the parser strings have no direct ADRP+ADD reference in the binary
(runtime string-pool access), recorded as-is. The nine manifest records remain UNKNOWN/null
pending instruction-level promotion review.

## Workflow
- `.github/workflows/m30-sboot-ghidra.yml`:
  - `preflight` resolves an authorized source without printing URLs/tokens.
  - `ghidra` runs only when a source is configured; otherwise the workflow reports **SKIPPED**
    and does not mark the push as an analysis failure.
- Pinned Ghidra: `11.2.1` (`20241105`), Java 21, `AARCH64:LE:64:v8A`, `BinaryLoader` base `0x2000000`
  (IRAM literal-pool addresses in the image header), with a linear-sweep disassembly preScript
  (`SweepDisassemble.java`) so analyzers see code across the whole raw image.
- Fetch/verify: `uboot-m30lte/scripts/ghidra/fetch_verify_sboot.sh` (HTTPS secret URL, private
  release asset, or CI-only synthetic fixture).
- Export: `uboot-m30lte/scripts/ghidra/ExportSbootEvidence.java`.
- Validator: `uboot-m30lte/scripts/ghidra/validate_evidence.py`.
- Tests: `.github/workflows/m30-sboot-ghidra-tests.yml` (input/hash gates, redaction, synthetic
  Ghidra smoke run).

## Required input (blocker)
The proprietary BL package is not in the repository and must not be committed. The workflow
requires one authorized source for:

- `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip`
- ZIP SHA-256 `a0da4c8fb3aa926a2f885f80199d66e1c7d6aba3cb41b11275e6e75e1e01bb92`
- Inner TAR.MD5 SHA-256 `38726f9b8b4a9aab2f76ce9a01f35f142437e2b3f9db64d575b836a96ce9ed82`
- `sboot.bin` SHA-256 `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`
- Size `1,972,752` bytes

Accepted source configuration is documented in `M30_SBOOT_CI_INPUT.md`:

1. secret `M30_FIRMWARE_ZIP_URL` (+ optional `M30_FIRMWARE_ZIP_AUTH_HEADER`);
2. secret `M30_FIRMWARE_RELEASE_TOKEN` plus variables `M30_FIRMWARE_RELEASE_REPO`,
   `M30_FIRMWARE_RELEASE_TAG`, `M30_FIRMWARE_RELEASE_ASSET`;
3. manual `workflow_dispatch` input `firmware_zip_url` for a short-lived authorized URL.

**Current audit (2026-12-11):** option 2 is configured — secret `M30_FIRMWARE_RELEASE_TOKEN`
plus variables `M30_FIRMWARE_RELEASE_REPO`/`_TAG`/`_ASSET` pointing at a **private** repository
release asset. Firmware remains out of this public repo and out of public artifacts; preflight
reports source kind `release_asset` without printing values.

## Analysis configuration (pinned)
- JVM: JDK 21 (`/usr/lib/jvm/java-21-openjdk-amd64`), exported via `JAVA_HOME`/`PATH`. Ghidra
  11.2.1's OSGi resolver fails with `osgi.ee=UNKNOWN` on newer JDKs, which prevents Java
  post-scripts from loading.
- Processor: `AARCH64:LE:64:v8A`
- Loader: `BinaryLoader` (`blockName=sboot`, `baseAddr=0x0`) — raw image, no ELF symbols.
- Entry: not forced beyond base 0; prior static evidence shows valid A64 decode at 0x0
  (`B`, `LDR literal`, `MOVZ`), but the entrypoint must be confirmed by exported evidence.
- Outputs (CI artifact `m30-sboot-ghidra-evidence`):
  - `sboot_evidence.json` / `sboot_evidence.txt`
  - `ghidra_headless.log`
  - `analysis_metadata.json` (hashes, sizes, Ghidra/processor/loader settings, run URL; no
    URL/token/auth fields)

## What the export captures (bounded)
- Entry instructions at image base (first 32).
- Required anchors + xrefs/functions: `ANDROID!`, boot/recovery names, size/DTB strings,
  `Starting kernel`, signature/PIT symbol strings.
- Optional boot-mode/alternate-payload anchors (reported when present, never required):
  fastboot/download/ramdisk/dtbo/vendor_boot/init_boot/Odin/U-Boot/secure-boot/eret/EL2/SMC/
  boot-mode/reboot/reason/LPM/charge.
- Signature function resolution (symbol or xref-to-string), callers, call-site context
  (instructions before/after each call), first 48 instructions, return/conditional-branch counts.
- Handoff function summary, last 64 instructions, and final instruction near `Starting kernel`.
- Full-image indirect control-flow mnemonic counts (`blr`/`br`/`ret`) as a bounded
  alternate-path presence signal.

## Limitations
- Raw binary, no symbols; function boundaries/xrefs depend on Ghidra auto-analysis quality.
- No live execution/emulation; MMU/EL/cache/DAIF state at handoff cannot be proven from static
  disassembly alone.
- Indirect target resolution is bounded; absence of an observed alternate-payload path is not
  proof of impossibility.
- The synthetic smoke fixture proves the pipeline, not any S-Boot behavior.

## Promotion rule
Only promote a manifest record from UNKNOWN when instruction-level evidence from the real
artifact satisfies the evidence gate. Otherwise keep `value=null`.
