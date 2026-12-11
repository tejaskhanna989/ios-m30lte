# M30 Signed-Boot Feasibility (SM-M305F / M305FDDU8CVK1)

Question: can this M30 legitimately boot our custom U-Boot **without
replacing Samsung S-Boot**?

Verdicts use three levels only: **SUPPORTED** (documented and reproducible),
**POSSIBLE BUT UNVERIFIED** (evidence exists, a critical requirement is
unknown), **UNAVAILABLE** (requires inaccessible credentials or
unsupported boot-chain changes). No signature material was forged,
extracted, or reproduced for this investigation; no device writes made.

## Evidence base

- Real S-Boot binary strings (BL `M305FDDU8CVK1`, SHA-256 `f5b56d12…`):
  - `get_oem_unlock_val` (name table, `0xe24d0` region) — S-Boot reads an
    OEM-unlock value.
  - `Custom Binary(%s) Blocked By OEM Lock`, `Custom binary blocked by OEM Lock.`
  - `custom binary! kernel rp skip checking..` and
    `custom binary! %s rp skip checking..` — in the custom-binary detection
    path, a check abbreviated "rp" is *skipped* for kernel (and `%s`)
    images when the binary is classified custom. "rp" expansion
    (rollback protection most likely) is **not** proven.
  - `OEM LOCK: %s`, `CURRENT BINARY: Custom (0x%x)`, `Secure Download : Enabled`
    (download-mode info display).
  - `KNOXGUARD` / `OEMLOCK` partition-name strings; `TOKEN size is too big`,
    `TOKEN unique is invalid` (LG/KG token checks in the same code area).
  - FUSE configuration names: `BAN_OEM_KEY`, `USE_OEM_KEY`, `OEM_KEY0/1`,
    `SANTIRBK`, `EFUSE_BLOW`, `EFUSE_FINAL`, `WARRANTY` — OEM-key usage is
    fuse-configurable, device-specific state we cannot read from here.
  - `androidboot.verifiedbootstate=%s` with values from a string array
    including `green` and `orange`.
- Device observations (this SM-M305F): TWRP 3.7.0_9-0 installed and booting
  (requires an unlocked bootloader on Samsung Exynos); kernel cmdline carries
  `androidboot.verifiedbootstate=orange` and
  `androidboot.bootloader=M305FDDU8CVK1`.
- Stock AP package `CVK1` boot/recovery images decoded privately (see
  `M30_SBOOT_BOOT_FLOW.md` §3/§9): Samsung format with DTBH section and a
  0x220-byte signature segment (`SEANDROIDENFORCE` + `SignerVer02` +
  signer metadata + 256-byte signature tail).
- Official web documentation: `developer.samsung.com/galaxy-bootloader-unlock`
  returns **404** (checked 2026-12-11); no reachable official Samsung
  custom-signing program for this model was found from this environment.
  Absence of a web page is not proof none exists — marked accordingly.

## Feasibility matrix

### SUPPORTED
1. **Custom recovery execution** — TWRP boots from the RECOVERY partition
   on this device (reproduced many times). The recovery path accepts a
   TeamWin-built image whose signature segment does not match Samsung's
   stock structure (different segment layout observed).
2. **Stock signed boot** — obviously, by the stock image.
3. **OEM-unlock mechanism exists on this S-Boot** — `get_oem_unlock_val`,
   OEM-lock block messages, `verifiedbootstate` reporting, and the device's
   own unlocked state (TWRP present, `orange` state reported).

### POSSIBLE BUT UNVERIFIED
1. **Unsigned custom BOOT execution in the unlocked state.** The
   `custom binary! kernel rp skip checking..` string proves a check is
   skipped for custom kernels, but which check "rp" denotes and whether
   RSA signature verification is among the skipped checks is unproven.
   Our three failed attempts used non-stock layouts (v1 base-0x80000000;
   v2 with wrong addresses/DTB placement/no trailer), so they do not
   distinguish "signature enforced" from "format rejected". The
   stock-layout (Samsung format) watchdog build is the discriminating
   test: reboot-loop ⇒ entered ⇒ acceptance of the format at least to
   jump; static logo ⇒ pre-jump rejection (signature or parser).
2. **DTBH-mediated DTB handoff** — layout decoded VERIFIED from stock
   images; entry-selection semantics (which entry, by which ids) LIKELY
   but not instruction-proven.
3. **Unlock changing acceptance policy** — the generic Samsung model
   (unlocked ⇒ custom images accepted) is widely observed on Exynos
   devices, but for *this* S-Boot build the policy branch is not
   xref-identified. Treated as hypothesis, per instructions.

### UNAVAILABLE
1. **Legitimate Samsung RSA signing of arbitrary custom images** —
   requires Samsung's private signing credentials (root key chain in
   EMC/RPMB/fuses). Not available to device owners; forging/extracting
   is prohibited and not attempted.
2. **Replacing or modifying S-Boot/BL** — prohibited by task boundaries
   and independently infeasible without the same credentials.
3. **Official custom-image signing program for SM-M305F** — no evidence
   found; the historical Samsung developer page is gone (404).

## Answer

**Can this M30 legitimately boot our custom U-Boot without replacing
Samsung S-Boot? POSSIBLE BUT UNVERIFIED.**

The legitimate path, if it exists, is: bootloader in unlocked state
(already the case on this device — TWRP runs, `verifiedbootstate=orange`)
+ stock Samsung image layout (decoded) + S-Boot's custom-binary check
skip applying to signature verification. The first two are in hand; the
third is exactly what the next BOOT-only test of the Samsung-format
watchdog build (`e076b389…`, HEAD `1e4f1d50`+) discriminates:
reboot-loop ⇒ entered (then debug early init via pstore); static logo ⇒
pre-jump rejection ⇒ BOOT path is **UNAVAILABLE** without credentials,
and effort should pivot to recovery-based or other legitimate routes.

Until that test, flashing anything else to BOOT remains unjustified:
three attempts already failed observably. No signatures were forged,
no credentials extracted, no partitions modified for this investigation.
