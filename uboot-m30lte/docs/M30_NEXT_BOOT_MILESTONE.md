# M30 Next Boot Milestone

## Status
**Blocked on evidence.** No safe U-Boot RAM handoff is established.

## Completed
- Exact BL/sboot hashes re-verified.
- S-Boot architecture corrected to AArch64 (A64) with opcode evidence.
- Incorrect 0xffffff80* header-address claim corrected (ASCII string artifacts).
- Manifest keeps 9 UNKNOWN records null.
- Reproducible GitHub Actions Ghidra workflow added (pinned, hash-gated) — requires explicit authorized `firmware_zip_url`.

## Next milestone (single)
Run `.github/workflows/m30-sboot-ghidra.yml` via `workflow_dispatch` with an authorized HTTPS `firmware_zip_url` for the exact BL ZIP (hash-gated). Use the exported artifact (`sboot_evidence.json/txt/log`) to:
1. Identify the real Android header parser function and field offsets/widths.
2. Prove signature call graph + return-value enforcement (or lack of proof).
3. Identify kernel handoff branch and register provenance.

## Promotion rule
Only promote a manifest record from UNKNOWN when instruction-level evidence from the CI artifact satisfies the evidence gate. Otherwise keep `value=null`.

## Safety
Offline analysis only. No device connection, no Odin/Heimdall, no flashing, no partition/PIT/BOOT writes, no BOOT backup.
