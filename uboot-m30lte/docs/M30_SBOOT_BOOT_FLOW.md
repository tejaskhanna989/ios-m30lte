# M30 S-Boot Boot-Flow Investigation (Exynos 7904)

Evidence-backed reconstruction of the stock S-Boot (BL_M305FDDU8CVK1,
`sboot.bin` SHA-256 `f5b56d12…`, analyzed in CI with Ghidra 11.2.1 +
linear-sweep disassembly) BOOT loading path.

Markings: **VERIFIED** = instruction/string evidence in the real binary or
device-read artifacts. **LIKELY** = strong indirect evidence, not directly
proven. **UNKNOWN** = no sufficient evidence; do not implement against it.

## 1. BOOT loading path

| Stage | Finding | Mark |
|---|---|---|
| Image detection | Magic `ANDROID!` at file offset `0xee498` exists; size/length error strings `kernel size = 0x%x, ramdisk size = 0x%x` (`0xee1a0`), `Invalid KERNEL LENGTH!`, `Invalid RAMDISK LENGTH!`, `Invalid DT LENGTH!`, `loading boot image from %d..` all present. No direct code xref to any of them (runtime string-pool access) — parser function identity is **not** xref-proven. | Strings VERIFIED; parser identity UNKNOWN |
| Header parsing | Length validation exists (error strings above). Exact fields read (version/page/addresses) not instruction-proven for any field. | UNKNOWN |
| Kernel loading | `load_kernel` name present in function-name table (`0xe21b8`) and in a boot-strings array (`0xecc48`, near `boot`, `autoboot aborte…`). Function entry not identified. | Name VERIFIED; entry UNKNOWN |
| DTB loading | Separate **DTB partition** exists in PIT name list (`BOOTLOADER, KEYSTORAGE, DTB, DTBO, SYSTEM…` at `0xeeb28`); DTB validated via a **DTBH header** (`ERROR: DTBH magic 0x%x is not correct`, `DTBH size is smaller/bigger than a page…`, `<dtbh_header Info> magic/version…` strings at `0xf5ccf`/`0x10238f` regions). | VERIFIED (strings + partition namespace) |
| Address selection | No instruction-proven kernel/ramdisk/DTB load addresses. Prior `0xffffff80*` values were ASCII artifacts (retracted). | UNKNOWN |
| Entry transfer | Kernel-start jump not identified; exported candidates (printf→indirect-branch windows) are dispatchers/callbacks, none proven as the entry jump. `Starting kernel at 0x%x…` (`0xedff8`) has no direct reference. | UNKNOWN |

## 2. Signature verification

| Item | Finding | Mark |
|---|---|---|
| Function existence | `Verify_Signature_With_Signingtype` is a name-table entry (`0xe1c88`) between `read_bl1` and `ace_hash_sha_digest`/`ace_hash_sha_init` (Samsung ACE hash API names) — signature verification via ACE SHA is a real code path. Entry point/callers not xref-identified (name-table strings only). | Existence VERIFIED; call graph UNKNOWN |
| `pit_check_signature` / `pit_check_system_signature` | Name-table entries (`0xe2290`/`0xe22e8`) within a block of `pit_*` names — PIT integrity functions exist. | Existence VERIFIED; call sites UNKNOWN |
| Algorithm | ACE SHA (`ace_hash_*`) present; exact algorithm/signed-ranges UNKNOWN. | UNKNOWN |
| Certificate/key source | No certificate/key material identified in evidence. Samsung signing keys are not available to us. | UNKNOWN |
| Rejection branch | `Set invalid sign flag` string present (`0xee558` region, referenced as a message fragment at `0x6b088`); `SEANDROIDENFORCE` name-table entry (`0xe21c8`); TIMA strings `[TIMA trusted boot]: SEANDROID ENFORCING`, `SEAndroid MAGIC failure (boot.img)`. Whether failure hard-rejects or merely flags is **not** proven — the two hardware attempts behaved differently (v1 → charger screen; v2 → frozen logo), neither consistent with a proven single branch. | UNKNOWN — do not assume |
| Signing-type input | `Verify_Signature_With_Signingtype` name implies a signing-type parameter; its source (header field vs PIT property vs fuse) is not identified. | UNKNOWN |

## 3. Packaging format expectations — stock image decoded (2026-12-11)

No AP package exists on the workstation, so the stock-format evidence below
comes from the device itself: the **DTB partition** (mmcblk0p14) and the
**RECOVERY partition** (mmcblk0p13, TWRP image that S-Boot boots on every
recovery entry), read read-only via TWRP `dd` and pulled off-device. The
BOOT partition currently holds our failed image, so no stock `boot.img`
could be sampled from the device.

| Question | Finding | Mark |
|---|---|---|
| QCDT? | No `QCDT` string anywhere in the binary. Not a Qualcomm DTB-table loader. | VERIFIED (absence) |
| DTB partition | **Completely zeroed (8 MiB)** on this device. S-Boot therefore does **not** source the DTB from the DTB partition here, despite the DTBH validation strings existing in its code (shared Samsung code path, unused on this model/configuration). | VERIFIED (device read) |
| DTB placement | TWRP recovery image carries DTBs in a **DTBH section after the ramdisk** (not appended to the kernel; no FDT magic inside the kernel payload). S-Boot passes the selected DTB to the kernel (the `/sys/firmware/fdt` seen by TWRP Linux is 161,919 bytes from this image family). | VERIFIED (device image) |
| DTBH format | Header 12 B: `DTBH`, version=2, count=4. Entries 32 B: `[chip_id=0x1ECD, hw_rev=0x50A6, hash=0x217584da, idx, sub, offset, size, 0x20]`; DTB blobs in 0x800-aligned slots (slot size field = totalsize aligned to 0x800; slots spaced 0x28000). Five DTB blobs present for four entries (last slot unlisted). Sections/offsets computed in the investigation log. | VERIFIED (decoded) |
| Header layout | TWRP image: `ANDROID!`, page 2048, `kernel_addr=0x10008000`, `ramdisk_addr=0x11000000`, `second_addr=0x10f00000`, `tags=0x10000100` (base **0x10000000**, not DRAM 0x80000000); word@40 = `0xa0000` (exactly the DTBH section size — Samsung-specific field, semantics LIKELY dtbh_size); word@44 nonzero (os-version-like, semantics UNKNOWN); cmdline `buildvariant=eng`. Kernel is a raw ARM64 Image (`ARMd`, `text_offset` in-kernel), not gzipped. | VERIFIED (bytes); word40/44 semantics LIKELY/UNKNOWN |
| Samsung trailer | Image ends with 16-byte `SEANDROIDENFORCE` magic; a further ~0x4800-byte binary segment beginning with the same magic sits between DTBH and the trailer (signature-related, semantics UNKNOWN — not fabricated by our packager). | Trailer VERIFIED; segment UNKNOWN |
| boot.img v1 vs v2 | The stock-family image uses the v0-style layout above (no v1/v2 header_size semantics). Our v1 (attempt #1) and v2 (attempts #2/#3) layouts therefore both differ from stock in addresses, DTB placement and trailer. | VERIFIED difference |

## 4. Header field treatment (updated)

Stock evidence now shows which values a booting image carries, but still
not which fields S-Boot *honours* vs ignores (no parser xref). Our packager
gains a `samsung` format (`--format samsung`, default) reproducing the
decoded layout byte-for-byte in structure: base `0x10000000` addresses,
word@40 = DTBH size, DTBH section (1 entry, device-matching chip/rev/hash),
`SEANDROIDENFORCE` trailer. The signature segment remains UNKNOWN and is
omitted — if S-Boot verifies it cryptographically, no unsigned image passes
regardless of layout.

## 4b. Header field treatment (parser view)

`kernel_addr`, `text_offset`, `dtb_addr`, page size, header version:
**none proven honored or ignored**. Our U-Boot image itself has
`text_offset=0` (verified in the built artifact header). Until the parser
function is identified instruction-level, every field value we emit is a
convention, not a contract.

## 5. Final kernel jump conventions

- **Register/EL/MMU/DTB convention: UNKNOWN** (jump not identified).
- Target-side constraints (pinned upstream U-Boot, for comparison): entry
  expects EL3/EL2/EL1 with MMU off, `x0` = DTB (saved by
  `save_boot_params`), DRAM banks/timer parsed from that DTB. This is the
  standard ARM64 Linux Image protocol S-Boot must already satisfy for its
  own kernel — compatibility is **LIKELY by design, UNVERIFIED in fact**.
- Indirect branches are plentiful (718 `blr` / 52 `br` in sweep count);
  the entry jump is one unidentified candidate among callback/dispatch
  sites.

## 6. Logo, errors, watchdog, charger fallback

| Behavior | Finding | Mark |
|---|---|---|
| Logo display | `display_on`/`display_off` name-table entries; logo shown before kernel load attempt (observed on device). | VERIFIED (strings + observation) |
| Boot-reason dispatch | Function at file offset `0x6c8a0` (3,528 bytes, 25 returns) switches on reason/sub-reason codes, prints via the printf-like logger (`0x69a78`), delays via `0x9e29c`; `BOOTING TIME` print at `0x6cbf4` resolved with xrefs. | VERIFIED (CI export) |
| Watchdog | `s5p_check_watchdog_bit`, `kick_charger_watchdog`, `set_charger_watchdog` name entries; charger watchdog exists for LPM. Whether the AP watchdog is armed during kernel load is UNKNOWN — static-logo hangs show no reset, suggesting it is not fed/armed to force a reset in that state, or S-Boot masks it. | Strings VERIFIED; arming UNKNOWN |
| Charger fallback | Attempt #1 (v1 image) fell back to charging circle/flash display; attempts #2/#3 (v2) froze at logo. LPM/charger path is format/state dependent. | Observed; mechanism UNKNOWN |
| Error strings | `(invalid magic)`, `(invalid dtb length)`, `(invalid ppi)`, `Could not do normal boot.*` family present. | VERIFIED (strings) |

## 7. Comparison with Exynos 7870 upstream U-Boot (hypothesis only)

Upstream U-Boot `board/samsung/exynos-mobile` (pinned source, read directly):
previous-BL FDT passed in `x0`, DRAM banks + timer rate parsed from that
FDT, Fastboot buffer LMB-allocated, `board_fdt_blob_setup` falls back to
the previous-BL FDT. This is Samsung's chainload contract for its Exynos
mobile U-Boot products. **LIKELY** the 7904 S-Boot kernel path honours the
same register contract for the stock kernel; **not proof** for a custom
payload, and it says nothing about signature acceptance, which upstream
U-Boot obviously does not exercise.

## 8. Call graph (CI-exported)

Latest CI exports (sweep disassembly, base `0x2000000`):
- printf-like logger identified by frequency: file offset `0x69a78` (1,994 calls); snprintf-like `0x69974`.
- Boot-reason dispatch `FUN_0206c8a0` resolved via `BOOTING TIME` xref; kernel-start candidates exported (none proven as entry jump).
- `bootFlowFunctions` export (this investigation, run `48825127908`):
  213 sweep-created functions in the `0x60000–0x72000` cluster with direct
  callees. Most-called targets: `0x69a78` (printf-like, 1,994 calls),
  `0x69974` (snprintf-like, 260), `0x7e700` (213), `0x7e800` (207).
  Largest log-heavy functions: `0x6eb80` (6,236 bytes, 49 callees),
  `0x6654c` (67 callees), `0x6a628` (79 snprintf-like calls — message
  builder). The boot-reason dispatch `0x6c8a0` has **no direct caller
  inside the cluster** (entered via indirect dispatch), and `load_kernel`
  remains unidentified — no function in evidence is proven to be the
  parser, the signature verifier, or the entry jump. Their identities are
  UNKNOWN, not merely unexported.

## 9. Signature segment decode (stock AP boot.img, 2026-12-11)

Decoded from the stock AP package (`AP_M305FDDU8CVK1…_meta_RKEY_OS10`,
matching BL build CVK1; extracted privately, no stock bytes committed).
Both stock `boot.img` (21,031,456 B) and stock `recovery.img`
(29,540,896 B) share the identical layout:

`header | kernel | ramdisk | DTBH (0xa0000) | segment (0x220) | EOF`

- Header: page 2048, `kernel_addr=0x10008000`, `ramdisk_addr=0x11000000`,
  `second_addr=0x10f00000`, `tags=0x10000100`; word@40 = `0xa0000` (DTBH
  section size, VERIFIED equality), word@44 = `0x1400016b` (Android 10
  os_version-style encoding, LIKELY); cmdline `androidboot.selinux=permissive…`;
  name field `SRPRK14G008KU` (boot) / `…RU` (recovery). Kernel is a raw
  ARM64 Image (no gzip, no appended DTB). **VERIFIED.**
- DTBH: as decoded in §3; identical bytes in boot and recovery images
  except expected per-image hashes. **VERIFIED.**
- Segment (544 bytes, immediately after DTBH, **no end trailer** — file
  ends with signature bytes):
  - `0x00` `SEANDROIDENFORCE` (16 B magic)
  - `0x10` `SignerVer02`
  - ASCII metadata fields: build number fragment (`59594757R…`),
    `M305FDDU8CVK1`, timestamp `20221123190035`, `SM-M305F_SWA_DD_GBL0`,
    `SRPRK14G008` ×2, `usr`, `mrk`, and the image filename
    (`boot.img` / `recovery.img` differ at exactly those bytes)
  - zero padding, scattered single bytes (e.g. `0x08` near `0x110`)
  - `0x120..0x220`: 256 bytes high-entropy — size matches an RSA-2048
    signature. **VERIFIED structure; RSA interpretation LIKELY.**
  - No plain MD5/SHA1/SHA256/SHA512 digest of the preceding image, kernel,
    header page, or DTBH section occurs inside the segment (searched
    exhaustively) — consistent with a PKCS#1-style RSA signature over an
    internally computed digest, not a stored raw hash. **VERIFIED absence;
    scheme LIKELY.**
- Boot vs recovery segments are identical except the filename field and
  the 256-byte tail (different signatures over different images). **VERIFIED.**
- The TWRP recovery image's ~0x4800-byte post-DTBH region differs: it
  begins with the same magic but continues with structured binary data and
  a second magic at the very end. That layout is a TeamWin construction,
  not Samsung's; S-Boot boots it via the recovery path. **VERIFIED layout
  difference; recovery-path policy UNKNOWN.**

S-Boot-side machinery (strings, VERIFIED as strings): EMC module
(`[EMC]Couldn't parse certificate`, `[EMC]Couldn't parse ROOT public key
to RSA format`, `[EMC]Certificate verify fail`, `[EMC]Token verify fail`,
`size of Sig: 0x%04x`), ACE hash contexts (`SHA_INIT`, `HASH_INFO`,
`ace_hash_ctx_t`, `image_info`, `shared_sigdata_t`), signer APIs
(`GetSignerInfo`/`GetSignerSig`/`GetSignerVer`,
`initialize_secdata_rpmb`), per-image lookup (`%s (%s) does not have
signature info`). Together with the segment layout this supports:
S-Boot parses signer metadata, hashes the image (ACE), and verifies an
RSA signature against a root public key (EMC). Which ranges are hashed,
which key/cert chain is trusted (fuse vs RPMB-stored), and the exact
rejection branch remain **UNKNOWN** — no validation function was
xref-identified.

**Go/no-go: NO-GO for unsigned images in general; conditional GO for one
discriminating test.** The segment is cryptographic (256-byte signature
tail, no stored digest), bound to signer metadata we cannot legitimately
forge, and three unsigned attempts have already failed observably. Our
packager therefore deliberately omits the segment and does not append a
fake trailer-only segment. However, S-Boot strings prove a custom-binary
path exists (`custom binary! kernel rp skip checking..`,
`get_oem_unlock_val`, OEM-lock block messages) and this device already
runs TWRP with `verifiedbootstate=orange`. All three failed attempts used
non-stock layouts; the stock-layout Samsung-format watchdog build
(HEAD `1e4f1d50`+) is the one discriminating test: reboot-loop ⇒ entered
(acceptance at least to jump), static logo ⇒ pre-jump rejection ⇒ BOOT
route UNAVAILABLE without credentials. See `M30_SIGNED_BOOT_FEASIBILITY.md`.
Recovery-path acceptance (TWRP) does not by itself transfer to BOOT.

## Bottom line for our image

Specified by evidence: Android boot image with `ANDROID!` magic and
length-validated kernel/ramdisk/DTB fields is the expected container
(VERIFIED strings), DTB most likely comes from the DTB partition via DTBH
validation (LIKELY), and entry almost certainly follows the Linux Image
protocol (LIKELY). **Not** established: header version, address fields,
signature acceptance for unsigned images, and the actual jump site.
Until those are instruction-proven (or a stock `boot.img` sample is
available for byte comparison), BOOT installation remains a gamble —
which is why attempts #1–#3 all failed observably.
