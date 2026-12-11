# M30 hardware evidence manifest

This is the machine-readable contract behind `scripts/verify-m30-evidence.py`. It records which SM-M305F (`m30lte`, Exynos 7904 / S5E7904) facts have supporting evidence, which are plausible but unproven, and which are explicitly UNKNOWN. It does **not** authorize a board port: it only prevents unverified values from entering board code silently.

Everything here is **source-level evidence or preserved-log evidence**. No phone was accessed, nothing was flashed, no partition was read or written, and no hardware value was measured for this audit. Passing the verifier is not a claim that U-Boot, Fastboot, or iOS runs on M30 hardware.

## How to run

```sh
# Validate the manifest only (offline; the normal CI-style gate).
python3 uboot-m30lte/scripts/verify-m30-evidence.py

# Additionally scan proposed board-code files for prohibited/unregistered literals.
python3 uboot-m30lte/scripts/verify-m30-evidence.py \
  --scan uboot-m30lte/configs/m30lte_defconfig \
  --scan uboot-m30lte/board/samsung/m30lte/m30lte.c

# Use an alternate manifest (used by the tests).
python3 uboot-m30lte/scripts/verify-m30-evidence.py --manifest /path/to/MANIFEST.md
```

The verifier is Python 3 standard-library only, performs no network access, and writes nothing. A nonzero exit status means the manifest or a scanned file failed the gate.

## Classifications

- **VERIFIED** — directly present in the pinned source, a preserved log, or inspected tool documentation. A VERIFIED *source declaration* is still not a physical measurement of the phone. Only VERIFIED records may set `safe_for_implementation=true`, and they must list the exact `implementation_tokens` they authorize. Here `safe_for_implementation` means only "this literal is directly attested by pinned exact-model source and may be transcribed into M30 source-level files"; it never means hardware-verified, runtime-safe or bootable.
- **INFERRED** — a plausible engineering conclusion from VERIFIED evidence. It cannot authorize a register value, clock rate, address, config assignment, or DTS property. It must not contain a concrete hex or `CONFIG_...=` literal as its value.
- **UNKNOWN** — not established by available evidence. Its value must be `null` or the string `UNKNOWN`; it cannot authorize anything. UNKNOWN never becomes VERIFIED by passing this tool.

`physically_measured` must remain `false` for every record in this host-only source-level manifest. Physical results require separate, explicitly authorized hardware validation.

## Pinned revisions

| Pin | Revision | Evidence |
|---|---|---|
| U-Boot | `ece349ade2973e220f524ce59e59711cc919263f` | `uboot-m30lte/shared/u-boot/BASE_COMMIT`, `v2026.07` |
| Exact-model vendor source | `095206579f69121278ed1dd5fd0d7975c0705c6a` | `akhil1999/android_kernel_samsung_m30lte` |
| HakiOS UEFI source | `93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c` | `uboot-m30lte/UPSTREAM.md` |

The verifier hard-fails if any of these pins is missing or changed.

## Prohibited donor values

These are registered donor-board values and configurations. They are rejected as exact literal substrings in scanned files and are rejected inside an evidence record's `value` or `implementation_tokens`. They are **not** claims that the donor board is invalid — only that it is not M30 evidence.

| ID | Literal token | Reason |
|---|---|---|
| `PROHIBIT_EXYNOS7870_A2CORELTE` | `exynos7870-a2corelte` | Upstream Exynos7870 default DTB; not SM-M305F. |
| `PROHIBIT_JACKPOTLTE_DTB` | `exynos7885-jackpotlte` | Upstream Exynos7885 board DTB; not SM-M305F. |
| `PROHIBIT_CLK_EXYNOS7870` | `CONFIG_CLK_EXYNOS7870=y` | Exynos7870 clock selection from the upstream example defconfig; no verified Exynos7904 clock driver exists. |
| `PROHIBIT_PINCTRL_EXYNOS78X0` | `CONFIG_PINCTRL_EXYNOS78x0=y` | Upstream example defconfig selection; M30 pinctrl compatibility is unverified. |
| `PROHIBIT_CLK_EXYNOS850` | `CONFIG_CLK_EXYNOS850=y` | Exynos850 clock driver; unrelated SoC. |
| `PROHIBIT_FASTBOOT_BUF_DEAD` | `CONFIG_FASTBOOT_BUF_ADDR=0xdead0000` | Upstream example placeholder fastboot buffer; not an M30 reservation. |
| `PROHIBIT_LEGACY_BOOT_HEADER_ADDR` | `0x10008000` | Historical Android boot-image header value; not a verified U-Boot entry address on M30. |

New prohibitions may be added, but each needs a stable `id`, an exact literal `token`, and a non-empty `reason`.

## Evidence record summary

`source_ref` below is abbreviated; the authoritative data is the JSON block at the end of this file. VERIFIED source-level literals that are transcribed into the M30 DTS/defconfig are marked safe **as transcriptions only**; facts whose runtime state, conflict or U-Boot binding is unresolved keep `safe_for_implementation=false` and stay out of board code.

| ID | Classification | Safe in board code | Subject |
|---|---|---|---|
| `PIN_UBOOT_SOURCE` | VERIFIED | yes | Pinned U-Boot revision (build metadata) |
| `PIN_VENDOR_SOURCE` | VERIFIED | yes | Pinned exact-model vendor revision (build metadata) |
| `PIN_HAKIOS_SOURCE` | VERIFIED | yes | Pinned HakiOS UEFI revision (build metadata) |
| `VENDOR_SOC_COMPATIBLE` | VERIFIED | no | `samsung,exynos7904` / `samsung,Universal7904` declaration |
| `VENDOR_CHIP_ID` | VERIFIED | no | `model_info-chip = <7885>`; coexists with Exynos7904 label |
| `VENDOR_BOARD_REV` | VERIFIED | no | `model_info-hw_rev = <3>` vs "rev02" model string |
| `VENDOR_CPU_TOPOLOGY` | VERIFIED | no | Cortex-A53/A73 CPU declarations with PSCI enable method |
| `VENDOR_PSCI_METHOD` | VERIFIED | no | PSCI `method = "smc"` declaration |
| `VENDOR_PSCI_FUNCTION_IDS` | VERIFIED | no | Vendor CPU suspend/off/on function IDs |
| `VENDOR_GIC_COMPATIBLE` | VERIFIED | no | GICv2 compatible strings in vendor DTS |
| `VENDOR_GIC_REGS` | VERIFIED | yes (source literal) | GIC register tuples in vendor DTS |
| `VENDOR_TIMER_DECLARATION` | VERIFIED | yes (source literal) | ARMv8 timer PPIs and declared clock-frequency |
| `VENDOR_DRAM_BANKS` | VERIFIED | yes (source literal) | Vendor DRAM bank declarations; conflicts with historical ADT |
| `DRAM_POST_SBOOT_MAP` | UNKNOWN | no | Actual post-S-Boot banks, top, and reservations |
| `VENDOR_RESERVED_MEMORY` | VERIFIED | no | Vendor reserved-memory declarations incl. framebuffer |
| `VENDOR_RAMOOPS_REGION` | VERIFIED | yes (device-verified) | TWRP kernel ramoops region 0x92400000+0x8000, record 0x4000 |
| `VENDOR_UART_NODES` | VERIFIED | yes (source literal) | Enabled/disabled UART nodes in vendor DTS |
| `VENDOR_EMMC_CONTROLLER` | VERIFIED | yes (source literal) | DWMMC controller node in vendor DTS |
| `VENDOR_USB_NODE` | VERIFIED | yes (source literal) | Disabled USB device node and PHY in vendor DTS |
| `VENDOR_DISPLAY_PANEL` | VERIFIED | no | Panel resolution/refresh declarations |
| `UPSTREAM_NO_M30_TARGET` | VERIFIED | no | Absence of Exynos7904/m30lte DTS and defconfig upstream |
| `UPSTREAM_EXYNOS_MOBILE_HANDOFF` | VERIFIED | no | Upstream docs expect S-Boot/S-LK handoff |
| `SBOOT_CUSTOM_IMAGE_LOG` | VERIFIED | no | Preserved log of a custom boot image attempt |
| `INFER_SBOOT_LOADING` | INFERRED | no | S-Boot appears able to load an image into RAM in one attempt |
| `INFER_EXYNOS_MOBILE_REUSE` | INFERRED | no | Generic Exynos mobile framework may be a starting point |
| `SBOOT_RAM_BOOT_ROUTE` | UNKNOWN | no | Any no-write RAM-boot command or protocol |
| `SBOOT_IMAGE_FORMAT` | UNKNOWN | no | Accepted image version/header and signature policy |
| `UBOOT_ENTRY_ADDRESS` | UNKNOWN | no | Reliable U-Boot load/jump address |
| `PAYLOAD_BASE_DESIGN` | VERIFIED | no | HakiOS design constant only, not an M30 memory fact |
| `UBOOT_FRAMEWORK_BUILD_VALUES` | VERIFIED | yes (build constant) | Generic U-Boot malloc/bootm sizes, not M30 hardware |
| `PAYLOAD_NON_OVERLAP` | UNKNOWN | no | Non-overlap with firmware/DTB/U-Boot/reserved regions |
| `ENTRY_EL_CACHE_STATE` | UNKNOWN | no | Exception level, security, MMU and cache state at entry |
| `CNTFRQ_EL0_RUNTIME` | UNKNOWN | no | Runtime counter frequency register value |
| `SECURE_BOOT_POLICY` | UNKNOWN | no | Whether unsigned images are accepted on SM-M305F |

## How to add a new evidence record

1. Find exact-model or pinned-upstream evidence and record the precise file, revision, property, or symbol in `source_ref`.
2. Choose a stable uppercase `id` matching `^[A-Z][A-Z0-9_]{2,63}$`; never reuse or rename an existing ID.
3. Set `classification` honestly. Source text you read is VERIFIED as *text*, not as hardware behavior. If the live hardware state is not established, use UNKNOWN with `value: null`.
4. Set `safe_for_implementation=true` only for VERIFIED records whose value is directly usable, and list each exact literal in `implementation_tokens`. Keep `physically_measured: false`.
5. Complete `verification_requirements` with what is still needed (e.g. serial capture, exact-model source, authorized no-write test).
6. Edit only the JSON block between the markers below; keep the prose table in sync for review. Run both the verifier and the tests afterward.
7. If a value comes from a donor board, add it to `prohibited` instead of `evidence`.

## Detection scope and limitations

The verifier detects **exact literal tokens**, not semantics:

- Manifest integrity: required schema version, required revision pins, a single fenced JSON block, unique well-formed evidence and prohibition IDs, non-empty required fields, valid classifications, non-empty evidence, boolean fields, and `physically_measured: false`.
- Classification rules: UNKNOWN values must be `null`/`"UNKNOWN"` and cannot authorize anything; INFERRED cannot authorize anything and cannot hold a concrete hex or `CONFIG_...=` value; only VERIFIED may set `safe_for_implementation=true`, and only with a concrete value plus explicit `implementation_tokens`.
- Registered prohibitions: exact substring match of each registered `token` inside a scanned non-comment line, and exact match against an evidence record's `value`/`implementation_tokens`.
- Unregistered literals in `--scan` files: hex literals matching `0[xX][0-9A-Fa-f]+`, plus `CONFIG_...=...` assignments whose value contains a hex literal. Boolean and plain-text framework selections are not treated as memory values; they are still checked against registered prohibitions. Blank lines and lines starting with `#`, `//`, `/*`, or `*` are skipped.

It does **not** understand C macros, DTS expressions, computed addresses, bitfields, clock-tree relationships, pinctrl states, regulator constraints, or whether a value is architecturally valid. It does not fetch source or compare a value with the real phone. A value that is syntactically clean can still be wrong; a value absent from the manifest is not necessarily false — it is simply unevidenced for this port.

## What still requires human engineering review

- Whether S-Boot on SM-M305F accepts any no-write RAM handoff, and the exact image format, load address, signature policy, and DTB/initramfs handoff.
- Whether any Exynos78x0 upstream clock, pinctrl, PMU, or PHY driver is genuinely compatible with Exynos7904.
- DRAM banks, reserved regions, relocation window, and payload overlap after S-Boot.
- UART selection, clocks, pinmux, baud rate, and physical console availability.
- eMMC tuning, SMU/FMP quirks, USB device-mode power/reset/pinctrl, panel init, GIC security state, PSCI version, and `CNTFRQ_EL0`.
- Resolution of the `hw_rev=3` versus "rev02" model string and the Exynos7904 versus `model_info-chip=7885` labels.

Passing this tool only means the manifest is well formed and that scanned files contain no prohibited or unregistered literal tokens. It is not proof that any driver initializes, that U-Boot executes, that Fastboot works, or that iOS boots on M30 hardware.

<!-- EVIDENCE_DATA_BEGIN -->```json
{
  "schema_version": 1,
  "pins": {
    "u_boot": "ece349ade2973e220f524ce59e59711cc919263f",
    "vendor": "095206579f69121278ed1dd5fd0d7975c0705c6a",
    "hakios_uefi": "93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c"
  },
  "prohibited": [
    {
      "id": "PROHIBIT_EXYNOS7870_A2CORELTE",
      "token": "exynos7870-a2corelte",
      "reason": "Upstream Exynos7870 board DTB default; not an M30 board."
    },
    {
      "id": "PROHIBIT_JACKPOTLTE_DTB",
      "token": "exynos7885-jackpotlte",
      "reason": "Upstream Exynos7885 board DTB; not SM-M305F."
    },
    {
      "id": "PROHIBIT_CLK_EXYNOS7870",
      "token": "CONFIG_CLK_EXYNOS7870=y",
      "reason": "Exynos7870 clock selection from an upstream example defconfig; no verified Exynos7904 clock driver exists."
    },
    {
      "id": "PROHIBIT_PINCTRL_EXYNOS78X0",
      "token": "CONFIG_PINCTRL_EXYNOS78x0=y",
      "reason": "Upstream example defconfig selection; M30 pin-controller compatibility is unverified."
    },
    {
      "id": "PROHIBIT_CLK_EXYNOS850",
      "token": "CONFIG_CLK_EXYNOS850=y",
      "reason": "Exynos850 clock driver; unrelated SoC."
    },
    {
      "id": "PROHIBIT_FASTBOOT_BUF_DEAD",
      "token": "CONFIG_FASTBOOT_BUF_ADDR=0xdead0000",
      "reason": "Upstream example placeholder fastboot buffer; not an M30 memory reservation."
    },
    {
      "id": "PROHIBIT_LEGACY_BOOT_HEADER_ADDR",
      "token": "0x10008000",
      "reason": "Historical Android boot-image header value; not verified as a U-Boot entry address on M30."
    }
  ],
  "evidence": [
    {
      "id": "PIN_UBOOT_SOURCE",
      "description": "Pinned U-Boot source revision used for this audit (build metadata, not hardware).",
      "classification": "VERIFIED",
      "source_ref": "uboot-m30lte/shared/u-boot/BASE_COMMIT (v2026.07)",
      "value": "ece349ade2973e220f524ce59e59711cc919263f",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "ece349ade2973e220f524ce59e59711cc919263f"
      ],
      "verification_requirements": "Reproduce acquire-by-hash when a build is ever authorized.",
      "physically_measured": false
    },
    {
      "id": "PIN_VENDOR_SOURCE",
      "description": "Pinned exact-model vendor kernel revision used as M30 source evidence (build metadata).",
      "classification": "VERIFIED",
      "source_ref": "akhil1999/android_kernel_samsung_m30lte @ 095206579f69121278ed1dd5fd0d7975c0705c6a",
      "value": "095206579f69121278ed1dd5fd0d7975c0705c6a",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "095206579f69121278ed1dd5fd0d7975c0705c6a"
      ],
      "verification_requirements": "Confirm exact-model revision before deriving further DTS evidence.",
      "physically_measured": false
    },
    {
      "id": "PIN_HAKIOS_SOURCE",
      "description": "Pinned HakiOS UEFI source revision for shared U-Boot infrastructure (build metadata).",
      "classification": "VERIFIED",
      "source_ref": "uboot-m30lte/UPSTREAM.md",
      "value": "93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c"
      ],
      "verification_requirements": "Keep shared copy pinned; no M30 value may be added to shared infrastructure.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_SOC_COMPATIBLE",
      "description": "Vendor board DTSI declares Exynos7904/Universal7904 compatible strings.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi: compatible = \"samsung,exynos7904\", \"samsung,Universal7904\"",
      "value": "samsung,exynos7904",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No U-Boot binding for Exynos7904 exists upstream; board detection and compatibility mapping unverified.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_CHIP_ID",
      "description": "Vendor board DTSI also declares model_info-chip 7885 alongside the Exynos7904 label.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi: model_info-chip",
      "value": "7885",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Resolve the Exynos7904 versus 7885 label discrepancy from exact-model evidence.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_BOARD_REV",
      "description": "Vendor board file sets hardware revision 3 while its model string says rev02.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_swa_open_03.dts: model_info-hw_rev and model string",
      "value": "3",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Resolve the rev03/rev02 discrepancy; do not guess which label is authoritative.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_CPU_TOPOLOGY",
      "description": "Vendor SoC DTSI declares six Cortex-A53 and two Cortex-A73 CPUs with PSCI enable method.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi: CPU nodes, compatible and enable-method",
      "value": "6x arm,cortex-a53 and 2x arm,cortex-a73, enable-method = psci",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Physical CPU state and firmware enablement are unknown.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_PSCI_METHOD",
      "description": "Vendor SoC DTSI declares PSCI SMC method.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi: arm,psci, method = smc",
      "value": "smc",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Determine actual PSCI version and implemented functions on hardware.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_PSCI_FUNCTION_IDS",
      "description": "Vendor SoC DTSI declares CPU suspend, off and on function IDs.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi: cpu-suspend/off/on function IDs",
      "value": "suspend 0xC4000001, off 0x84000002, on 0xC4000003",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Confirm firmware actually implements these IDs before any reset or secondary-CPU path.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_GIC_COMPATIBLE",
      "description": "Vendor SoC DTSI declares GICv2 compatible strings.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi: gic compatible",
      "value": "arm,cortex-a15-gic, arm,cortex-a9-gic",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Upstream GICv2 DT binding matches; security/group state from S-Boot is unknown.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_GIC_REGS",
      "description": "Vendor SoC DTSI declares four GIC register tuples.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi: gic reg tuples",
      "value": "0x12301000/0x1000, 0x12302000/0x1000, 0x12304000/0x2000, 0x12306000/0x2000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x0",
        "0x12301000",
        "0x1000",
        "0x12302000",
        "0x12304000",
        "0x2000",
        "0x12306000",
        "0xf04"
      ],
      "verification_requirements": "Confirm GIC is in a usable state after S-Boot; no interrupt assumption on hardware. Literals are source-level transcriptions only; runtime state remains UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_TIMER_DECLARATION",
      "description": "Vendor SoC DTSI declares ARMv8 timer PPIs and a clock-frequency property.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi: arm,armv8-timer, PPIs 13 14 11 10, clock-frequency",
      "value": "PPIs 13, 14, 11, 10; declared clock-frequency 26000000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0xff01"
      ],
      "verification_requirements": "A DTS declaration is not a CNTFRQ_EL0 register read; runtime value is unknown. Literals are source-level transcriptions only; runtime state remains UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_DRAM_BANKS",
      "description": "Vendor board DTSI declares two DRAM banks and zero-size high-bank nodes.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi: memory nodes",
      "value": "0x80000000 size 0x3DA00000; 0xC0000000 size 0x40000000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x0",
        "0x80000000",
        "0x3DA00000",
        "0xC0000000",
        "0x40000000",
        "CONFIG_SYS_LOAD_ADDR=0x80000000"
      ],
      "verification_requirements": "Historical M30 ADT conflicts around 0x3D900000 versus 0x3DA00000; post-S-Boot map unverified. Literals are source-level transcriptions only; runtime state remains UNKNOWN. CONFIG_SYS_LOAD_ADDR is a build default only; the S-Boot U-Boot entry address remains UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "DRAM_POST_SBOOT_MAP",
      "description": "Actual DRAM banks, usable top and reservations after S-Boot.",
      "classification": "UNKNOWN",
      "source_ref": "exynos7904-m30lte_common.dtsi DRAM banks; vendor kernel DRAM config; conflicting ADT records around first bank size; no U-Boot-safe memory map established",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No verified DRAM runtime map after S-Boot; vendor kernel config exists but U-Boot reservations UNKNOWN; requires read-only memory-map capture from authorized hardware",
      "physically_measured": false
    },
    {
      "id": "VENDOR_RESERVED_MEMORY",
      "description": "Vendor DTSI declares reserved memory regions including a framebuffer region.",
      "classification": "VERIFIED",
      "source_ref": "exynos7884-rmem.dtsi: reserved-memory nodes",
      "value": "framebuffer at 0xEC000000 size 0x1400000 plus modem, CP log, GNSS, security and audio regions",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "U-Boot-safe reservation set and overlap with payload/firmware are unknown.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_RAMOOPS_REGION",
      "description": "TWRP kernel ramoops region hard-coded in the stock kernel (no DTB node): mem_address 2453667840 (0x92400000), mem_size 32768 (0x8000), record_size 16384 (0x4000), pmsg_size 16384, console_size 0. Read from /sys/module/ramoops/parameters/* on the physical SM-M305F in TWRP on 2026-12-11; stock DTB reserved-memory contains no ramoops node (verified by parsing /sys/firmware/fdt). Region is clear of sec_avc_log (0x9240a000), framebuffer (0xEC000000) and the HakiOS payload window (0xF0000000).",
      "classification": "VERIFIED",
      "source_ref": "SM-M305F TWRP /sys/module/ramoops/parameters (device read 2026-12-11); /proc/config.gz CONFIG_PSTORE_RAM/PMSG=y; stock DTB /sys/firmware/fdt parsed locally",
      "value": "ramoops mem_address=0x92400000 mem_size=0x8000 record_size=0x4000 pmsg_size=0x4000 dmesg slot at +0x4000",
      "safe_for_implementation": true,
      "implementation_tokens": ["0x92400000", "0x8000", "0x4000"],
      "verification_requirements": "U-Boot writer must touch only the dmesg slot (region+0x4000), never the pmsg area, and must LMB-reserve the whole region before payload staging so heap/LMB allocations cannot alias it. Kernel-side record format interpretation on next boot is the consumer contract (kernmsg header, see m30lte_pstore.c).",
      "physically_measured": false
    },
    {
      "id": "VENDOR_WATCHDOG_BASE",
      "description": "Stock DTB watchdog node watchdog@10060000 compatible samsung,exynos8-wdt reg size 0x100, read from the physical SM-M305F /sys/firmware/fdt in TWRP on 2026-12-11. Standard Exynos WDT register offsets WTCON+0 WTDAT+4 WTCNT+8.",
      "classification": "VERIFIED",
      "source_ref": "SM-M305F stock DTB /sys/firmware/fdt watchdog@10060000 (device read 2026-12-11)",
      "value": "watchdog base 0x10060000 size 0x100",
      "safe_for_implementation": true,
      "implementation_tokens": ["0x10060000"],
      "verification_requirements": "Diagnostic entry watchdog only: arm reset after the pstore entry write on the primary CPU; timeout approximate (source clock unverified). Disable for non-diagnostic builds.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_UART_NODES",
      "description": "Vendor board DTSI disables serial_1 and marks serial_2 with uart-logging and okay.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi: serial_1@13810000 and serial_2@13820000",
      "value": "serial_1@13810000 disabled; serial_2@13820000 okay",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x13820000",
        "0x100",
        "CONFIG_DEBUG_UART_BASE=0x13820000"
      ],
      "verification_requirements": "Clock, pinctrl, baud rate and physical console access are unverified. Literals are source-level transcriptions only; runtime state remains UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_EMMC_CONTROLLER",
      "description": "Vendor board DTSI enables the Exynos DWMMC controller.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi: dwmmc0@13500000, samsung,exynos-dw-mshc",
      "value": "dwmmc0@13500000 okay, HS200/HS400 and 8-bit properties declared",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x13500000",
        "0x200",
        "0x13508000",
        "0x2000",
        "0x40"
      ],
      "verification_requirements": "U-Boot timing, SMU/FMP quirks, clock source, pinctrl and boot media path unverified. Literals are source-level transcriptions only; runtime state remains UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_NODE",
      "description": "M30 board enables verified USB device controller and PHY; source-level only.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi disabled base + exynos7904-m30lte_common.dtsi usb@13600000 / phy@135D0000",
      "value": "usb@13600000 okay; phy@135D0000 okay; samsung,exynos-dwusb; samsung,exynos-usbdrd-phy; dwc3",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x13600000",
        "0x10000"
      ],
      "verification_requirements": "Matching M30 USB PHY operations are fail-closed; runtime requires verified clocks, resets, pinctrl, regulators, PMU sequence and PHY register variant.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_DISPLAY_PANEL",
      "description": "Vendor display DTSI declares M30 panel geometry and refresh rate.",
      "classification": "VERIFIED",
      "source_ref": "display-lcd_m30_common.dtsi: resolution and refresh",
      "value": "1080x2340 at 60 Hz",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "U-Boot simple-framebuffer/panel init and usable framebuffer address unverified.",
      "physically_measured": false
    },
    {
      "id": "UPSTREAM_NO_M30_TARGET",
      "description": "Pinned U-Boot has no Exynos7904, S5E7904 or m30lte board, DTS or defconfig.",
      "classification": "VERIFIED",
      "source_ref": "u-boot @ ece349ade2973e220f524ce59e59711cc919263f: configs/, arch/arm/dts/, board/samsung/",
      "value": "no Exynos7904/S5E7904/m30lte DTS or defconfig at pinned revision",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Any M30 board target must be newly derived from exact-model evidence.",
      "physically_measured": false
    },
    {
      "id": "UPSTREAM_EXYNOS_MOBILE_HANDOFF",
      "description": "Upstream docs expect Exynos mobile boards to boot from a primary S-Boot or S-LK.",
      "classification": "VERIFIED",
      "source_ref": "doc/board/samsung/exynos-mobile.rst at pinned U-Boot revision",
      "value": "S-Boot/S-LK handoff expected by upstream documentation",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Generic documentation does not establish M30 acceptance or a no-write route.",
      "physically_measured": false
    },
    {
      "id": "SBOOT_CUSTOM_IMAGE_LOG",
      "description": "Preserved log reports a custom boot image load, a kernel start message, and verification failures.",
      "classification": "VERIFIED",
      "source_ref": "preserved M30 physical log in retired workspace NOTES.md (read-only)",
      "value": "loaded boot image; Starting kernel at 0x80080000; signature/PIT verification failures",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Conflicting screen transcription exists; reproduction and interpretation unresolved.",
      "physically_measured": false
    },
    {
      "id": "INFER_SBOOT_LOADING",
      "description": "S-Boot appears able to load an Android-style image into RAM in at least one preserved attempt.",
      "classification": "INFERRED",
      "source_ref": "derived from SBOOT_CUSTOM_IMAGE_LOG",
      "value": "custom image loading attempted in one preserved case",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Does not establish repeatability, unsigned acceptance, or a U-Boot entry protocol.",
      "physically_measured": false
    },
    {
      "id": "INFER_EXYNOS_MOBILE_REUSE",
      "description": "Generic Exynos mobile U-Boot infrastructure may be a starting point for M30.",
      "classification": "INFERRED",
      "source_ref": "derived from UPSTREAM_EXYNOS_MOBILE_HANDOFF and pinned driver inventory",
      "value": "generic Exynos framework is a candidate base",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Driver compatibility and S-Boot handoff remain unverified.",
      "physically_measured": false
    },
    {
      "id": "SBOOT_RAM_BOOT_ROUTE",
      "description": "Any supported no-write RAM-boot command or protocol for SM-M305F.",
      "classification": "UNKNOWN",
      "source_ref": "preserved log: S-Boot loaded custom boot image via partition; no verified no-write RAM boot route; mechanism was partition-based",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No verified S-Boot no-write RAM boot route; preserved logs show partition-based image loading; kexec would require already-booted custom kernel; unrelated to S-Boot acceptance",
      "physically_measured": false
    },
    {
      "id": "SBOOT_IMAGE_FORMAT",
      "description": "Accepted boot image version, header and signature policy on SM-M305F.",
      "classification": "UNKNOWN",
      "source_ref": "preserved log: \"Starting kernel at 0x80080000...\"; signature/PIT verification failures; INFER_SBOOT_LOADING: custom image loading attempted in one preserved case; SBOOT_CUSTOM_IMAGE_LOG: loaded boot image; Starting kernel at 0x80080000; signature/PIT verification failures",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Image format not verified; preserved log shows kernel at 0x80080000 but format (ANDROID boot.img, raw kernel, etc.) not identified; does not authorize implementation tokens",
      "physically_measured": false
    },
    {
      "id": "UBOOT_ENTRY_ADDRESS",
      "description": "A reliable load and jump address for U-Boot on SM-M305F.",
      "classification": "UNKNOWN",
      "source_ref": "not established by available evidence",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Historical log and boot-header addresses are not a verified U-Boot entry contract.",
      "physically_measured": false
    },
    {
      "id": "PAYLOAD_BASE_DESIGN",
      "description": "HakiOS design constant for payload placement, not an M30 memory-map fact.",
      "classification": "VERIFIED",
      "source_ref": "uboot-m30lte/README.md and shared/docs/porting-a-board.md design notes",
      "value": "PAYLOAD_BASE design value 0xF0000000, maximum 64 MiB",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Must be re-derived and checked against the real M30 reserved map before use.",
      "physically_measured": false
    },
    {
      "id": "PAYLOAD_NON_OVERLAP",
      "description": "Non-overlap of the payload window with firmware, DTB, U-Boot, framebuffer and reserved regions.",
      "classification": "UNKNOWN",
      "source_ref": "not established by available evidence",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Full post-S-Boot memory map required before any reservation is accepted.",
      "physically_measured": false
    },
    {
      "id": "ENTRY_EL_CACHE_STATE",
      "description": "Exception level, security state, MMU and cache state at U-Boot entry.",
      "classification": "UNKNOWN",
      "source_ref": "no verified exception level, MMU state, cache state at U-Boot entry from S-Boot; preserved logs conflict (EL1/MMU-off vs EL1+EL2 shim handling vs MMU-on observation)",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No verified entry state; does not authorize any implementation of clock init, MMU setup, or cache configuration",
      "physically_measured": false
    },
    {
      "id": "CNTFRQ_EL0_RUNTIME",
      "description": "Runtime CNTFRQ_EL0 value left by S-Boot.",
      "classification": "UNKNOWN",
      "source_ref": "not established by available evidence",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "DTS clock-frequency declaration is not a register read.",
      "physically_measured": false
    },
    {
      "id": "SECURE_BOOT_POLICY",
      "description": "Whether SM-M305F accepts unsigned images or requires a signed/shared-boot route.",
      "classification": "UNKNOWN",
      "source_ref": "no verified signature or integrity policy for U-Boot images on SM-M305F; preserved log shows \"signature/PIT verification failures\" but policy not identified; whether S-Boot enforces signed images is UNKNOWN",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No verified secure-boot policy; does not authorize any signature bypass, key installation, or policy configuration",
      "physically_measured": false
    },
    {
      "id": "UBOOT_FRAMEWORK_BUILD_VALUES",
      "description": "Generic U-Boot framework build constants (malloc area and bootm buffer); not M30 hardware facts.",
      "classification": "VERIFIED",
      "source_ref": "u-boot @ ece349ade2973e220f524ce59e59711cc919263f: configs/exynos-mobile_defconfig and Kconfig defaults",
      "value": "0x2000000 and 0x16000 malloc/bootm sizes",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x2000000",
        "0x16000",
        "CONFIG_SYS_MALLOC_LEN=0x2000000",
        "CONFIG_SYS_MALLOC_F_LEN=0x16000",
        "CONFIG_SYS_BOOTM_LEN=0x2000000"
      ],
      "verification_requirements": "Framework sizing only; must be reviewed against the real post-S-Boot RAM layout before hardware use.",
      "physically_measured": false
    },
    {
      "id": "UBOOT_FASTBOOT_BUF_PLACEHOLDER",
      "description": "Build-only placeholder for Kconfig; runtime Fastboot uses `-l $fastboot_addr_r`, allocated by LMB; no hardware address.",
      "classification": "VERIFIED",
      "source_ref": "u-boot cmd/fastboot.c and board/samsung/exynos-mobile/exynos-mobile.c runtime address path",
      "value": "CONFIG_FASTBOOT_BUF_ADDR placeholder 0x0",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "CONFIG_FASTBOOT_BUF_ADDR=0x0"
      ],
      "verification_requirements": "Runtime address comes from LMB; CONFIG value is only a Kconfig-required fallback; verify no hardware uses it.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_PMU_CONTROLLER",
      "description": "Vendor PMU controller registered through syscon; no reset/power-domain sequencing values added.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi pmu_system_controller; matching pinned vendor pinctrl-exynos bindings",
      "value": "samsung,exynos7885-pmu at 0x11C80000 size 0x10000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x11C80000",
        "0x10000"
      ],
      "verification_requirements": "PMU syscon registration only; reset IDs, register writes and power domains require exact-model verification.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_PINCTRL_CONTROLLER",
      "description": "Vendor pin-controller instance 0 (ALIVE).",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi pinctrl_0",
      "value": "samsung,exynos7885-pinctrl at 0x11CB0000 size 0x1000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x11CB0000",
        "0x1000"
      ],
      "verification_requirements": "Only controller inventory + verified uart2-bus are implemented; other banks/states remain unsupported.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_UART2_BUS_PINMUX",
      "description": "Verified UART2 pinmux group from exact-model vendor DTS.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885-pinctrl.dtsi uart2-bus",
      "value": "gpq0-3 and gpq0-4, samsung,pin-function=2, samsung,pin-pud=0",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "gpq0-3",
        "gpq0-4"
      ],
      "verification_requirements": "Driver accepts only this group; physical pin access on hardware remains untested.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_UART2_BUS_REGISTER_LAYOUT",
      "description": "Vendor pinctrl register layout for gpq0 and UART2 pinmux fields.",
      "classification": "VERIFIED",
      "source_ref": "pinned vendor pinctrl-exynos.c exynos7885_pin_banks0; pinctrl-samsung.c",
      "value": "gpq0 offset 0x0a0; CON +0x00; PUD +0x08; 4-bit fields; pins 3 and 4",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x0a0",
        "0x00",
        "0x08",
        "0x00",
        "gpq0-3",
        "gpq0-4"
      ],
      "verification_requirements": "Source-level transcription; no physical pinmux test; invalid fields are rejected.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_OSCCLK_26MHZ",
      "description": "Exact-model source-level 26 MHz external oscillator declaration.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi fixed-rate-clocks/oscclk clock-frequency",
      "value": "26000000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "CONFIG_DEBUG_UART_CLOCK=26000000",
        "CONFIG_COUNTER_FREQUENCY=26000000"
      ],
      "verification_requirements": "DTS fixed-rate source declaration; actual oscillator state and peripheral-derived UART/MMC clocks remain UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_PINCTRL_CONTROLLER_2",
      "description": "Vendor pin-controller instance 2 (FSYS), containing verified eMMC pinmux groups.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi pinctrl_2; exynos7885-pinctrl.dtsi sd0_*",
      "value": "samsung,exynos7885-pinctrl at 0x13430000 size 0x1000",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x13430000",
        "0x1000"
      ],
      "verification_requirements": "Only verified sd0 default groups are implemented; physical pin electrical verification remains UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_CLOCK_CONTROLLER",
      "description": "Vendor clock-controller declaration; no Exynos7904 U-Boot clock driver or reset table is inferred.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi clock-controller@0x12060000",
      "value": "samsung,exynos7885-clock at 0x12060000 size 0x1000, one clock cell, acpm-ipc-channel=0",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Source-level phandle registration only; provider not implemented and clk IDs runtime semantics remain UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_EMMC_CLOCKS",
      "description": "Vendor eMMC clock references and names.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi dwmmc_0 clocks/clock-names + dt-bindings/clock/exynos7885.h",
      "value": "MMC_EMBD, GATE_MMC_EMBD; ciu, ciu_gate",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "DTS reference only; actual clock gating/source rate and reset require verified CMU; U-Boot requests ciu only.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_EMMC_SDR_DDR_TIMING",
      "description": "Exact-model source-level SDR/DDR Samsung 4-cell timing properties.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi dwmmc0 samsung,dw-mshc-{sdr,ddr}-timing + dw_mmc-exynos.c",
      "value": "SDR 3 0 4 0; DDR 3 0 4 2; CIU divider 3; order div f_drv drv sample",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "samsung,dw-mshc-sdr-timing",
        "samsung,dw-mshc-ddr-timing",
        "samsung,dw-mshc-ciu-div"
      ],
      "verification_requirements": "Source-level timing transcription only; no physical tuning; FINE_DRIVE must be rejected if nonzero; HS200/HS400 not implemented.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_EMMC_PINMUX",
      "description": "Verified M30 eMMC default pinmux groups and fields.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885-pinctrl.dtsi sd0_clk/sd0_cmd/sd0_rdqs/sd0_bus1/sd0_bus4/sd0_bus8",
      "value": "gpf0/gpf2; function=2; group-specific pud; drv=3; sd0_clk gpf0-0 pud0; sd0_cmd gpf0-1 pud3; sd0_rdqs gpf0-2 pud1; bus pins pud3",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "sd0_clk",
        "sd0_cmd",
        "sd0_rdqs",
        "sd0_bus1",
        "sd0_bus4",
        "sd0_bus8"
      ],
      "verification_requirements": "Default groups only; fast-slew-rate variants, pin-val, sleep states, regulator setup unimplemented; physical verification UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_EMMC_CONTROLLER_CONFIG",
      "description": "Vendor eMMC controller properties recorded as source evidence; only U-Boot-consumed verified fields are wired.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi dwmmc0 + pinned U-Boot exynos_dw_mmc.c",
      "value": "num-slots=1; non-removable; broken-cd; 8-bit; fifo-depth 64; desc-size=4; card-detect-delay=200; verified vendor capability flags",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "num-slots",
        "non-removable",
        "broken-cd",
        "supports-8bit",
        "fifo-depth",
        "desc-size"
      ],
      "verification_requirements": "Source-level capability flags are not proof of runtime HS200/HS400/CMDQ support; unconsumed timing fields remain blocked.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_EMMC_REGULATORS",
      "description": "Exact-model PMIC regulators named vmmc/vqmmc; controller inventory recorded without adding supplies.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi LDO35(vmmc), LDO2(vqmmc); dwmmc0 (no vmmc-supply/vqmmc-supply phandles)",
      "value": "vmmc source-level range 1.8-3.0 V; vqmmc source-level range 1.8-3.375 V; no controller supply reference",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Cannot connect regulators: controller has no verified vmmc-supply/vqmmc-supply phandle; actual voltage, ordering and fixed_voltage behavior UNKNOWN.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_DWC3_CONFIG",
      "description": "M30 verified DWC3 source-level controller configuration.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi dwc3 overrides; exynos7885.dtsi dwc3",
      "value": "dr_mode=otg; maximum-speed=high-speed; snps,quirk-frame-length-adjustment=0x20; phys 0+1; usb2-phy/usb3-phy; interrupts 135",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x20"
      ],
      "verification_requirements": "Runtime USB speed/mode requires verified PHY + board testing; source-level property transcription only.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_PHY",
      "description": "Exact-model USBDRD PHY inventory.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi usbdrd_phy + exynos7904-m30lte_common.dtsi phy@135D0000",
      "value": "reg 0x135D0000/0x200, 0x135E0000/0x1000, 0x135F0000/0x800; PMU syscon; pmu_mask=0; pmu_offset=0x674; pmu_offset_dp=0x66c; phy_version=0x300; has_combo_phy=1; sub_phy_version=0x300; phyclk_mux=none; phy_refclk=out_usb",
      "safe_for_implementation": true,
      "implementation_tokens": [
        "0x135D0000",
        "0x200",
        "0x135E0000",
        "0x1000",
        "0x135F0000",
        "0x800",
        "0x674",
        "0x66c",
        "0x300",
        "0x0"
      ],
      "verification_requirements": "Inventory only; no register programming is inferred. Requires verified M30 PHY variant and exact clock/PMU setup.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_CLOCKS",
      "description": "USB controller/PHY clock references inventory.",
      "classification": "VERIFIED",
      "source_ref": "exynos7885.dtsi clocks/clock-names for udc + usbdrd_phy",
      "value": "USB controller GATE_USB30DRD_HSDRD/hsdrd; PHY GATE_USB30DRD_HSDRD, GATE_USB30DRD_USB20, GATE_USB30DRD_USB30_0, GATE_USB30DRD_USB30_1, PLL_OUT_USB; PHY clock-names hsdrd, usb20, usb30_0, usb30_1, out_usb; U-Boot PHY also queries phy/ref",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No CMU provider, clock IDs for U-Boot, rates, parents or enable sequence are verified.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_RESETS",
      "description": "USB reset source check.",
      "classification": "UNKNOWN",
      "source_ref": "pinned vendor USB controller/PHY DTS inspected",
      "value": null,
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "No verified reset phandles, reset IDs or reset sequence found; do not reuse m30lte_reset.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_PINCTRL",
      "description": "USB pinctrl source check.",
      "classification": "VERIFIED",
      "source_ref": "pinned vendor exynos7885-pinctrl.dtsi and M30 pinctrl checked",
      "value": "no USB-specific pinctrl phandle/group in verified M30 USB controller/PHY source",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Confirm board pinmux, OTG pin function, USB ID/VBUS wiring and power pins from exact-model evidence.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_REGULATORS",
      "description": "USB regulator source check.",
      "classification": "VERIFIED",
      "source_ref": "pinned vendor M30 + SoC USB node checked for vbus-supply/regulator references",
      "value": "no verified vbus-supply, VBUS/VDDUSB supply phandle or power sequence on M30 USB controller/PHY",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Verified PMIC selection, voltage constraints, VBUS source and sequencing are required; no regulator value added.",
      "physically_measured": false
    },
    {
      "id": "VENDOR_USB_HS_TUNE",
      "description": "Vendor USB2 PHY high-speed tuning records.",
      "classification": "VERIFIED",
      "source_ref": "exynos7904-m30lte_common.dtsi usb_hs_tune hs_tune1..12",
      "value": "hs_tune_cnt=12; tx_vref=0xd,0xa; tx_pre_emp=0x3,0x3; tx_pre_emp_plus=0x0,0x0; tx_res=0x3,0x3; tx_rise=0x3,0x3; tx_hsxv=0x3,0x3; tx_fsls=0x3,0x3; rx_sqrx=0x7,0x7; compdis=0x7,0x7; otg=0x2,0x2; enable_user_imp=0x0,0x0; is_phyclock=0x1,0x1",
      "safe_for_implementation": false,
      "implementation_tokens": [],
      "verification_requirements": "Full exact pinned values require line-by-line transcription before any driver support; currently not implemented.",
      "physically_measured": false
    }
  ]
}
```
<!-- EVIDENCE_DATA_END -->

## 2026-12 Independent S-Boot Re-Verification Note (forensic, offline)

- **Architecture (corrected):** `sboot.bin` from `BL_M305FDDU8CVK1...` (SHA-256 verified) is **AArch64 (A64)** raw binary, not ARM32/Thumb-2. Evidence: coherent AArch64 B/BL/RET/CBZ/TBZ opcode distribution and valid A64 decoding at entry (e.g. `0x14000002` B, `0xD2B00015` MOVZ, `0xB9400294` LDR). Prior ARM32 classification was a decoding artifact.
- **Address claim (corrected):** Reported kernel/ramdisk values `0xffffff80f8e00000` / `0xffffff80fa000000` are **ASCII command-line strings** in sboot.bin (offsets `0xedda8`/`0xeddd8`), not parsed Android boot-header fields and not an S-Boot->U-Boot entry contract. Legacy Android header offsets `0x0C/0x14` are 32-bit fields and cannot encode these 64-bit values; no 8-byte LE instances found. Prior claim is unsupported.
- **Control-flow:** `ANDROID!`/boot/recovery/DTB/size/signature-related strings are present (VERIFIED as strings), but call order/enforcement/entry state remain unproven at instruction level.
- **Impact on UNKNOWNs:** `SBOOT_IMAGE_FORMAT`, `SBOOT_RAM_BOOT_ROUTE`, `DRAM_POST_SBOOT_MAP`, `ENTRY_EL_CACHE_STATE`, `SECURE_BOOT_POLICY`, `PAYLOAD_NON_OVERLAP`, `UBOOT_ENTRY_ADDRESS` remain **UNKNOWN** with value `null`. No safe U-Boot handoff/entry/address/memory/signature contract is established.
