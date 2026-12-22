# Read-only GPU / display driver inventory

Source: the v80 kernelcache Mach-O (`mach.development.m30lte`, CI artifact;
our patches do not add or remove drivers) and the ADT embedded in the v80 BOOT.
No device operations, no flashing.

## Method

- Mach-O symbols with `llvm-nm -a`, strings with `llvm-strings -a`.
- ADT extracted from the BOOT payload (`tools/pack_boot.py` → `tools/adt.py dump`).
- Runtime cross-check: the v80 `M30 DISP` summary (class matching at boot).

## 1. GPU driver binaries, classes, personalities

| probe | symbol hits | string hits | kext identifier |
|---|---|---|---|
| AGXAccelerator | 0 | only our own inventory literal | none |
| AppleMobileGPU | 0 | only our own inventory literal | none |
| IOGPU | 0 | only our own inventory literal | none |
| IOAccelerator | 0 | only our own inventory literal | none |
| IOAccelerator2 / IOAccel | 0 | 0 | none |
| Mali | 0 | 0 | none (Mali is a Linux driver; this is an Apple ARM64 XNU) |
| IOSurface | - | IOSurfaceRoot 37, IOSurface 59 | `com.apple.iokit.IOSurface` |
| IOMobileFramebuffer | many (10 gMetaClass etc.) | 54 | in-kernel code |
| AppleCLCD | symbols present (`AppleCLCD_ktv`) | 32 | no separate kext id |

Custom shims present in this kernel (not Apple drivers):
`SweetFramebuffer` (SWEET FB), `SweetSurface` / `IOCoreSurfaceRoot`
(SWEET SURF), `SweetHID`, `SweetAMFI`, `SweetCPU`, `SweetEntitlements`,
plus Sweet AKS/HFS/PRNG/WDT.

Embedded kext identifiers seen: AppleARMPlatform, AppleInterruptController,
AppleNMI, KextExcludeList, ApplePlatformFamily, IONVRAMFamily, IOSurface,
IOSystemManagementFamily. `__PRELINK_INFO` is empty in this kernelcache.

## 2. Absent, unloaded, or failing registration?

- **GPU accelerator**: absent from this kernel build. There is no
  AGX/AppleMobileGPU/IOGPU/IOAccelerator class and no kext identifier for
  one, so it cannot be "present but unloaded" or "loaded but failing".
- **IOSurface**: present, but the published core service is the custom
  `IOCoreSurfaceRoot` ("SWEET SURF: IOCoreSurfaceRoot registered"), not
  Apple's `IOSurfaceRoot`. The v80 inventory matched the literal class
  `IOSurfaceRoot` and saw 0; that is a naming result, not absence of the
  IOSurface kext.
- **IOMobileFramebuffer**: present and registered (1 service), backed by
  `SweetFramebuffer` against the custom `m30lte` display nodes.

## 3. Missing IOSurfaceRoot / IOAccelerator dependencies

Apple's `IOSurfaceRoot` is an `IOService` that an accelerator provider
publishes against; with no IOAccelerator/IOGPU class in the kernel there is
nothing here for it to attach to. This port instead registers the custom
`IOCoreSurfaceRoot` from `SweetSurface`, which does not require a GPU.

## 4. Why IOMobileFramebuffer is the only detected display service

The ADT contains only:

```
arm-io/disp0        device_type 'display-subsystem', compatible 'm30lte,display'
                    canvas 1080x2340
m30lte-fbcon        reg 0xec000000+0x1400000, 1080x2340, stride 4320
```

There is no GPU/decon/Mali/accelerator node, and the root compatible is a
hand-built shim (`samsung,m30lte|D22AP|iPhone10,3|samsung,exynos7904|AppleARM`)
impersonating iPhone10,3. `SweetFramebuffer` matches the `m30lte` nodes, so a
framebuffer service exists; nothing in the tree can produce a GPU service.

## Most likely initialization failure

`CAMetalContextCreate` cannot find any accelerator service to open, because
the kernel exposes none for Mali-G71. backboardd's CAWindowServer/Metal
initialization therefore cannot complete, independently of Mach IPC.
Confidence: high for "no accelerator service exists in this kernel/ADT";
medium for it being the sole cause of the missing lockscreen, since the
SystemShell check-in wait is a separate, still-unproven link.

## Corrections / cautions

- Mach port names are task-local; BackBoard's port-set member names are not
  comparable with SpringBoard's receive-port name. The set membership does not
  prove whether BackBoard sent anything.
- Missing IPC records in the ring are not proof that no message was sent.
