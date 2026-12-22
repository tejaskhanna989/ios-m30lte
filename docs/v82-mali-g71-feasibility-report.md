# Mali-G71 integration feasibility (Exynos 7904 / Galaxy M30)

Status: read-only research. No device writes, no BOOT changes, no kernel patches.
Sources: Samsung Exynos 7904 kernel tree
(`samsungexynos7904/android_kernel_samsung_exynos7904`, branch `11`), this
project's own M30 port files, and the v80/v81 kernel evidence.

Labels: **VERIFIED** = read from source/artifact in this environment.
**ASSUMED** = public specification or inference, not proven here.

## 1. Hardware resources (from Samsung source)

VERIFIED, `arch/arm64/boot/dts/exynos/dtb/exynos7885-mali_common.dtsi`:

| resource | value |
|---|---|
| GPU register block | `0x11500000`, size `0x5000` |
| IRQs (SPI) | 159 JOB, 160 MMU, 158 GPU (GIC type 0) |
| Power domain | `pd_g3d` |
| Clock / DVFS | ACPM DVFS cal id `G3D`; QCH gate `AGPU_QCH` / `GATE_AGPU_G3D` |
| PMU status | register offset `0x40A4`, local power mask `0xF` |
| GPU min clock | 343 MHz |
| Default voltage | 800 mV |

VERIFIED, `exynos7885-pm-domains.dtsi`:
`pd_g3d` is `@11c840a0` (size `0x20`), cal_id `0xB1380004`.
`pd_dispaud` is `@11c84020`, cal_id `0xB1380000`.

VERIFIED, `exynos7904-mali.dtsi`:
GPU DVFS table up to 1300 MHz, `gpu_max_clock = 845000` (845 MHz),
temperature throttling steps down to 343 MHz.

VERIFIED, no GPU SMMU: the SoC DT contains `sysmmu_abox`, `sysmmu_cam`,
`sysmmu_dpu`, `sysmmu_isp0`, `sysmmu_isp1`, `sysmmu_mfcmscl` only, and the Mali
node has no `iommus` property (`gpu_bts_support = 0`). The Mali MMU is internal
to the GPU.

ASSUMED: Mali-G71 MP2 (2 shader cores) for Exynos 7904, from public
specification; the DT does not state the core count.

### Display path (for comparison)

VERIFIED, `exynos7885.dtsi`:

| block | address | irq | clock | power |
|---|---|---|---|---|
| DECON0 (`decon_f`) | `0x14860000`, `0x10000` | 112 extra, 113 frame done, 114 frame start, 115 underrun | `GATE_DPU_DECON0` | `pd_dispaud` |
| DSIM0 | `0x14870000`, `0x100` | 125 | - | `pd_dispaud` |
| DPP/IDMA (4) | `0x148B1000`..`0x148B4000` | - | - | - |
| sysmmu_dpu | `0x148C0000` | - | - | - |
| MIPI DSI PHY | `0x11c80000` | - | - | - |

VERIFIED in this port (`xnu/pexpert/pexpert/arm64/M30LTE.h`): framebuffer
at physical `0xec000000`, 1080x2340, stride 4320. Panel power/reset are GPIO
sequences (`display-lcd_m30_common.dtsi`).

## 2. Existing iOS graphics dependencies

VERIFIED from the v80 kernelcache and capture (`docs/v81-driver-inventory-report.md`):

- No `IOAccelerator`, `IOGPU`, `AGXAccelerator` or `AppleMobileGPU` class exists.
- `IOMobileFramebuffer` exists (backed by the custom `SweetFramebuffer`) and is
  the only display service published.
- `com.apple.iokit.IOSurface` is present, but the registered service is the
  custom `IOCoreSurfaceRoot` from `SweetSurface`, not Apple's `IOSurfaceRoot`.
- QuartzCore's WindowServer path constructs a Metal context
  (`CAMetalContextCreate`) and retries for ~30 s when it fails.
- A CPU/software compositor (`CA::OGL::SWContext`) exists in QuartzCore but is a
  last-resort debug fallback; no defaults key, env var or option selects it
  (v70 verdict). No replaceable framework component was found.

Required IOService interfaces for the iOS side to composite normally:
an accelerator provider exposing the private `IOAccelerator` user-client ABI
that Metal.framework opens, an `IOSurfaceRoot` compatible with
IOSurface.framework, a framebuffer (present), and display/backlight services.

## 3. Can a minimal framebuffer / CoreAnimation path work without Metal?

Assessment: **no, not on the evidence we have.**

- The framebuffer already works (scanout service exists), yet SpringBoard shows
  no UI. Scanout is not the missing piece.
- CoreAnimation/WindowServer requires a renderer object; the supported one is
  Metal. The software renderer is not selectable and is labelled a simulated
  crash fallback.
- Providing a fake Metal device or patching signed frameworks is outside this
  project's rules and would not be a real solution.

ASSUMED (not proven): SpringBoard aborts its UI path rather than falling back
when no Metal device exists. The v75/v77 logs show SpringBoard blocked, not a
crash, so this remains an inference.

## 4. Smallest viable implementation path

Ordered by feasibility, with the real dependency chain:

### Path A - full Metal-compatible stack over Mali (highest ceiling, huge cost)

Dependencies, in order:

1. **Kernel GPU nub**: IOKit driver matching the GPU DT node, mapping
   `0x11500000`, claiming IRQs 158/159/160, integrating with Exynos PMU
   (`pd_g3d` at `0x11c840a0`) and CMU/ACPM DVFS. The current M30 port has no
   Exynos clock or power-domain driver, so this must be written first.
2. **Mali kernel driver**: port ARM's kbase (present in the Samsung tree as
   `drivers/gpu/arm/midgard/b_r2XpY`) from Linux to IOKit, or write a minimal
   job-submission driver. It needs the Mali GPU firmware blob.
3. **IOAccelerator/IOGPU-compatible provider**: expose the private ABI that
   Metal.framework's MTLCompiler expects. This ABI is undocumented and Metal is
   closed-source.
4. **Userspace Metal driver**: translate Metal commands to Mali. No source
   exists; this is the largest and least certain item.
5. **IOSurfaceRoot** backed by the accelerator, so WindowServer can allocate
   scanout surfaces through the normal path.

Risks: ARM kbase licensing and firmware redistribution, closed Metal ABI,
power/clock bring-up on a port with no PMU driver, and months of work with
unknown probability of success.

### Path B - make CoreAnimation's software renderer selectable

Prohibited: it would require patching signed QuartzCore/BackBoard binaries, and
v70 found no supported switch. Not viable under project rules.

### Path C - accept no native lockscreen

Keep the framebuffer console and the boot log, document the architectural limit.
Lowest risk, no UI.

### Recommended smallest viable spike (before any driver work)

1. Read-only: disassemble Metal.framework/MTLCompiler from the user's IPSW
   (not in this repo) to identify the exact IOAccelerator selectors it opens.
   This decides whether Path A is even ABI-feasible.
2. Read-only: from the Samsung sources, extract the Mali register map and
   firmware requirements to estimate the kbase port.
3. Only if 1 and 2 look tractable: implement the Exynos PMU/clock driver and a
   GPU nub that can power on the domain and read the GPU ID registers, still
   without a Metal claim.

## 5. Summary

VERIFIED: the hardware has a Mali GPU at `0x11500000` with `pd_g3d` power,
ACPM G3D DVFS and three IRQs; the iOS kernel has a framebuffer but no
accelerator; the iOS compositor requires Metal and its software path is not
selectable.

ASSUMED: that a Metal-compatible driver over Mali is feasible at all. It
depends on undocumented Metal ABIs and on porting a large Linux GPU driver to
XNU. The honest recommendation is Path C unless step 1 of the spike shows a
small, documented Metal interface.
