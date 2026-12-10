# M30 hardware facts — evidence ledger

## Classification rules

- **VERIFIED** — supported by authoritative M30 evidence (this target request,
  preserved M30 source documentation, live M30 device tree + vendor kernel +
  bootloader evidence, or actual inspection), not inferred from another phone.
- **UNVERIFIED** — plausible, but not proven for this exact SM-M305F revision.
- **UNKNOWN** — evidence is insufficient.

No value below invents an address, register, interrupt, clock, pin, memory map,
framebuffer format, CPU detail, controller, or driver. No unverified hardware
value is enabled. Physical hardware testing was not performed.

## Target identity

| Fact | Classification | Evidence / notes |
|---|---|---|
| Device: Samsung Galaxy M30 LTE | VERIFIED | User target + `old-main/README.md`; no physical revision check in Phase 4. |
| Model: SM-M305F | VERIFIED | User target + `old-main/README.md`. |
| Codename: `m30lte` | VERIFIED | User target + `old-main/README.md`. |
| SoC: Exynos 7904 | VERIFIED | User target + `old-main/README.md`; exact physical revision unverified. |
| SoC identifier: S5E7904 | VERIFIED | User target + `old-main/README.md`. |
| Platform identifier: `Universal7904` | UNVERIFIED | `old-main/README.md` claim; not required by this skeleton. |
| Architecture: ARM64 | VERIFIED | User target + `old-main/README.md`. |
| Bootloader: Samsung bootloader | UNVERIFIED | `old-main/README.md`; no bootloader contract verified. |
| Physical display: 1080 × 2340 | UNVERIFIED | `old-main/README.md` claim; no active display node. |
| Stock kernel / Android restoration details | UNKNOWN | Not needed; no physical operations. |

## CPU, interrupts, and boot

| Fact | Classification | Evidence / notes |
|---|---|---|
| CPU cluster model: 6× Cortex-A53 + 2× Cortex-A73 | UNVERIFIED | `old-main/README.md`; not verified against authoritative M30 live/vendor DT. |
| Specific CPU `reg` / MPIDR values | UNKNOWN | No verified live M30 CPU topology in `new-m30`. |
| CPU `enable-method` (`psci`, `smc`, `hvc`, other) | UNKNOWN | No verified bootloader + PSCI contract. |
| PSCI firmware calling convention + implementation + version | UNKNOWN | No verified source. |
| Secondary CPU startup + reset vector + context + cache + GIC state | UNKNOWN | Not attempted. |
| Boot CPU MPIDR + selected boot cluster + cluster power state | UNKNOWN | No verified bootloader evidence. |
| CPU frequency + voltage + idle + power-domain initialization | UNKNOWN | Not needed; no drivers. |
| GIC version (GICv2 / GICv3 / other) | UNKNOWN | Conflicting inherited `old-main` research; no M30 hardware evidence. |
| GIC distributor + CPU-interface + redistributor addresses/sizes | UNKNOWN | No verified M30 register map; inherited addresses excluded. |
| GIC register semantics + security state + groups + priorities + EOI mode | UNKNOWN | No verified source. |
| Interrupt-controller match string + ADT `reg` layout | UNKNOWN | No verified source. |
| Virtual/physical timer INTIDs + frequency + firmware state + counter epoch | UNKNOWN | No verified source. |
| SGI / IPI number + targeting + per-CPU interrupt setup + source CPU bits | UNKNOWN | No verified source. |
| IRQ / FIQ routing + exception group + secure-world ownership | UNKNOWN | No verified source. |

## Memory and loader

| Fact | Classification | Evidence / notes |
|---|---|---|
| Physical RAM base + size + bank layout | UNKNOWN | `old-main` has Bank-0-only research; not verified for `new-m30`. |
| Total RAM + variant-specific memory size | UNKNOWN | No physical check. |
| Reserved memory + bootloader + firmware + display + trust + kernel + rootfs ranges | UNKNOWN | No verified M30 map. |
| Kernel physical + virtual load addresses + `boot_args` revision + handoff | UNKNOWN | No verified loader. |
| Page size + kernel VA + TTBR + cache + MMU + PAC + endianness state at handoff | UNKNOWN | No verified bootloader + XNU integration. |
| ADT / FDT source + Apple Device Tree conversion + `/chosen/darwin-board` | UNKNOWN | No active board generated. |
| `/chosen/darwin-board = "m30lte"` | UNVERIFIED | Skeleton `name`; actual loader must supply it. |
| Random seed + nvram + product + platform + firmware-version requirements | UNKNOWN | No verified loader. |
| Kernel + root image payload packaging + checksums + size limits | UNKNOWN | No active loader. |

## Framebuffer and display

| Fact | Classification | Evidence / notes |
|---|---|---|
| Framebuffer presence at XNU handoff | UNVERIFIED | `old-main` research suggests possible panel output; not verified in `new-m30`. |
| Framebuffer physical address + size + reserved region | UNKNOWN | No verified source. |
| Width + height + stride + pixel format + byte order + pixel size | UNKNOWN | `old-main` has UNVERIFIED 1080×2340 / stride claims; not activated. |
| Cache attributes + scanout + panel power + clocks + reset + pinctrl + display engine + timing | UNKNOWN | No verified source. |
| Framebuffer console ADT node + matching `reg` + output path | UNKNOWN | No active `sweet-fbcon`, `m30lte-fbcon`, or M30 display node. |
| Apple logo preservation + replacement + console output + progress evidence | UNKNOWN | No physical test; logo alone is not XNU progress. |

## eMMC / storage and rootfs

| Fact | Classification | Evidence / notes |
|---|---|---|
| Storage controller type + address + size + register map + version | UNKNOWN | `old-main` has conflicting eMMC research; no verified M30 map. |
| eMMC base + FIFO + bus width + DMA + timing + clocks + pads + power + reset | UNKNOWN | No verified source. |
| eMMC commands + block size + read-only / read-write + error handling | UNKNOWN | No testing. |
| Storage ADT node + `reg` + `compatible` + `darwin-board` match | UNKNOWN | No active eMMC node. |
| eMMC vs UFS + controller setup left by Samsung bootloader | UNKNOWN | No verified bootloader. |
| GPT + partition name + offsets + size + read-only partition + rootfs location | UNKNOWN | No physical inspection. |
| Boot / system / recovery / userdata partition safety | UNKNOWN | No physical operation; none will be touched. |
| Root filesystem type + case sensitivity + volume + image + sealing + authentication | UNKNOWN | No verified rootfs. |
| Matching Darwin `12377.121.6` userland + launchd + dyld + caches + signatures + AMFI + entitlements + trust | UNKNOWN | Old iOS 16.7.16 XNU `8796.141.3` userland is not assumed compatible. |

## ALIVE keys, touchscreen, and other hardware

| Fact | Classification | Evidence / notes |
|---|---|---|
| ALIVE register base + offsets + GPIO bank + pins + active polarity + pinmux + power + keycodes | UNKNOWN | `old-main` has UNVERIFIED claims; no authoritative M30 evidence in `new-m30`. |
| Power / volume / home key wiring + interrupt + reset + PMIC details | UNKNOWN | No active key driver. |
| Touchscreen controller + HX83112A / other controller identity | UNVERIFIED | `old-main` names HX83112A as not ported; not verified on physical M30. |
| Touchscreen bus + address + pins + interrupt + reset + power + pinmux + firmware + geometry + driver | UNKNOWN | No active touchscreen. |
| GPU + display acceleration + framebuffer scanout acceleration | UNKNOWN | No active GPU. |
| Wi-Fi + Bluetooth + cellular + modem + audio + speaker + mic + camera + sensors + battery + charger + PMIC + regulators + USB | UNKNOWN | No active drivers; no hardware values. |
| Samsung secure boot + signed firmware + recovery + RAM-boot permissions + bootloader unlock + trust chain | UNKNOWN | No physical testing; no flashing. |
| iOS version + Darwin ABI + userspace build + matching Apple files + licenses | UNKNOWN | No iOS 16 XNU8796 rootfs reuse; no Apple files added. |

## Facts deliberately not inherited

No address, register offset, INTID, pin, clock, memory range, CPU map, framebuffer
value, eMMC value, ALIVE value, Qualcomm value, MediaTek value, A5XELTE value,
HEROLTE value, SWEET value, SM7325 value, BCM2837 value, or other-device value
is copied into this M30 skeleton. Facts in `old-main` are **UNVERIFIED research
claims** unless separately marked above; this ledger does not convert them into
authoritative M30 evidence.
