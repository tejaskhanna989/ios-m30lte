# M30 S-Boot CI Firmware Input (Secure, Reproducible)

## Status
**Configured and verified with the real firmware (2026-12-11).** Option 2 below is in use:
secret `M30_FIRMWARE_RELEASE_TOKEN` plus variables `M30_FIRMWARE_RELEASE_REPO`, `_TAG`, `_ASSET`
pointing at a release asset in a **private** repository owned by the same account. Real runs
(e.g. `48787207906`) fetch, hash-verify, and analyze the exact ZIP; no firmware is committed to
this public repository or included in public artifacts. Token values are never printed by the
workflow (preflight reports only the source kind).

This document defines the only accepted input path for
`.github/workflows/m30-sboot-ghidra.yml`:

- `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip`
- ZIP SHA-256 `a0da4c8fb3aa926a2f885f80199d66e1c7d6aba3cb41b11275e6e75e1e01bb92`
- Inner TAR.MD5 SHA-256 `38726f9b8b4a9aab2f76ce9a01f35f142437e2b3f9db64d575b836a96ce9ed82`
- `sboot.bin` SHA-256 `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`
- `sboot.bin` size `1,972,752` bytes

Every value is verified before Ghidra starts. Any mismatch fails closed.

## Supported sources (preferred order)

### 1. Secret HTTPS URL (preferred)
Configure a repository secret pointing at an authorized private HTTPS artifact:

| Name | Kind | Required | Meaning |
|---|---|---|---|
| `M30_FIRMWARE_ZIP_URL` | secret | yes | HTTPS URL to the exact BL ZIP |
| `M30_FIRMWARE_ZIP_AUTH_HEADER` | secret | no | Full header line, e.g. `Authorization: Bearer <token>` |

```bash
gh secret set M30_FIRMWARE_ZIP_URL --repo tejaskhanna989/ios-m30lte
gh secret set M30_FIRMWARE_ZIP_AUTH_HEADER --repo tejaskhanna989/ios-m30lte  # only if needed
```

Do not use a public URL for proprietary firmware. A signed URL is acceptable only if it is
short-lived and the storage location is authorized for this analysis.

### 2. Authorized private GitHub Release asset
Use a release asset in a **private** (or otherwise access-controlled) repository. A public
release is not acceptable for proprietary firmware.

| Name | Kind | Required | Meaning |
|---|---|---|---|
| `M30_FIRMWARE_RELEASE_TOKEN` | secret | yes | Token with read access to the private release asset |
| `M30_FIRMWARE_RELEASE_REPO` | variable | yes | `owner/repo` containing the release |
| `M30_FIRMWARE_RELEASE_TAG` | variable | yes | Release tag |
| `M30_FIRMWARE_RELEASE_ASSET` | variable | yes | Exact asset file name (the BL ZIP name) |

```bash
gh variable set M30_FIRMWARE_RELEASE_REPO --repo tejaskhanna989/ios-m30lte
gh variable set M30_FIRMWARE_RELEASE_TAG --repo tejaskhanna989/ios-m30lte
gh variable set M30_FIRMWARE_RELEASE_ASSET --repo tejaskhanna989/ios-m30lte
gh secret set M30_FIRMWARE_RELEASE_TOKEN --repo tejaskhanna989/ios-m30lte
```

Use a fine-grained token limited to the private source repository's release contents. Do not
store a broad personal token.

### 3. Manual dispatch URL (short-lived only)
For a one-off, authorized, short-lived URL:

```bash
gh workflow run m30-sboot-ghidra.yml --repo tejaskhanna989/ios-m30lte \
  -f firmware_zip_url='https://...'
```

The URL is masked in logs. Prefer options 1 or 2 for reproducibility.

## Current repository audit (exact blocker)

As of the last audit:

- Repository `tejaskhanna989/ios-m30lte` is **public**.
- Configured actions secrets: only `MCM_METADATA_B64` (unrelated). No
  `M30_FIRMWARE_ZIP_URL`, no `M30_FIRMWARE_ZIP_AUTH_HEADER`, no
  `M30_FIRMWARE_RELEASE_TOKEN`.
- Configured repository variables: none. No `M30_FIRMWARE_RELEASE_REPO`,
  `M30_FIRMWARE_RELEASE_TAG`, or `M30_FIRMWARE_RELEASE_ASSET`.
- No environment (and therefore no environment-scoped secrets).
- No release asset in this repository matches `M305`, `sboot`, `BL_`, `tar.md5`, or
  `QB59594757`; all existing assets are unrelated iOS/diagnostic artifacts.
- A local copy exists outside the repository, but it cannot be used by a GitHub-hosted runner
  without first placing it in an authorized, access-controlled remote source. Uploading
  proprietary firmware to a public repository or public release is not permitted.

**Owner action required:** configure option 1 or option 2 above with an authorized source.
No code change is needed after that; dispatch the workflow.

## Security properties

- No firmware, URL, token, or auth header is written to the repository.
- URL/token/auth values are never echoed; download errors are reported generically.
- ZIP, inner TAR.MD5, S-Boot size, and S-Boot SHA-256 are all gated.
- The workstation/runner writes firmware only under `/tmp`; temporary ZIP/inner/LZ4 files are
  shredded after extraction, and the final `sboot.bin` is removed in an `always()` cleanup.
- The uploaded artifact contains evidence JSON/TXT, the Ghidra log, and analysis metadata only.
- `actions/checkout` uses `persist-credentials: false`.

## Push behavior

A push to `main` does not fail when no source is configured. The `preflight` job emits
`analysis_enabled=false`, writes an explicit **SKIPPED** summary, and the analysis job is
skipped. A configured but malformed source (for example, a release token without repo/tag/asset)
fails with a clear configuration error.

## Tests (GitHub Actions only)

`.github/workflows/m30-sboot-ghidra-tests.yml` runs on GitHub-hosted runners and covers:

- missing input (skips/fails closed);
- invalid ZIP SHA-256;
- invalid inner TAR.MD5 SHA-256;
- invalid S-Boot SHA-256;
- incorrect extracted size;
- secret redaction for URL/auth/release tokens;
- successful synthetic input through the exact production fetch/verify script;
- an actual Ghidra 11.2.1 headless smoke run on a synthetic AArch64 fixture, producing and
  validating the evidence JSON/TXT artifact.

The smoke test is not real firmware evidence and does not promote any manifest record. The smoke
job passed in Actions run `48763872964`: Ghidra 11.2.1 headless import, post-script export,
validator, and artifact upload all completed on a synthetic AArch64 fixture (JDK 21 pinned via
`JAVA_HOME`).

## Device safety

Offline analysis only. No phone connection, Download Mode, Odin/Heimdall, flashing, partition
or PIT writes, or BOOT backup.
