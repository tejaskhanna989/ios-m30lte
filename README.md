# iOS-M30LTE

**A native iOS bring-up project for the Samsung Galaxy M30 (SM-M305F).**

iOS-M30LTE is an experimental project bringing Apple's XNU kernel and iOS userland to the Samsung Galaxy M30, powered by the Exynos 7904.

The goal is to run a genuine, native iOS environment on the device — not an Android application, emulator, or simulated iOS interface.

> [!WARNING]
> **This project is experimental and is not a usable daily-driver operating system.**
>
> Hardware support, kernel integration, and iOS services are still under development. A successful CI build does not guarantee a successful physical boot. Replacing the device's USERDATA partition is destructive and can erase existing Android data. Do not install this project on a device containing data you need.

---

## Project status

**Development is active.**

The project has progressed through kernel bring-up, storage integration, and early iOS userland startup. Work is now focused on getting a genuine native iOS lockscreen running reliably on the physical Galaxy M30.

The immediate milestone is:

1. A genuine, dynamically updating iOS lockscreen.
2. Working touchscreen input.
3. A successful unlock interaction.
4. Basic native SpringBoard navigation.

For the current boot package layout, validated artifacts, recovery steps,
remaining hardware blockers, and pstore diagnostics, see
[`docs/M30_BOOT_PACKAGE.md`](docs/M30_BOOT_PACKAGE.md).

Applications, App Store support, and additional hardware services come later.

### Current development snapshot

| Component | Status |
|---|---|
| XNU kernel port | Active bring-up |
| HFSX root filesystem | Built and validated in CI |
| iOS userland | Early startup demonstrated in physical bring-up |
| `launchd` | Reached in physical bring-up |
| SpringBoard | Startup investigated; stable UI not yet established |
| Dynamic lockscreen | Not yet verified |
| Touchscreen input | Not yet verified as functional in iOS |
| Unlock interaction | Not yet verified |
| Basic SpringBoard navigation | Not yet verified |
| GPU acceleration | Not yet verified |
| Wi-Fi, Bluetooth and cellular | Not yet functional |
| Camera, audio and sensors | Not yet functional |
| App Store and Apple services | Future work |

These statuses distinguish development progress from confirmed functionality. Starting a process does not mean its corresponding user-facing feature works.

---

## Latest root filesystem candidate

The current development candidate is based on **iOS 16.7.16 (20H392)**.

A pruned, case-sensitive HFSX root image was built and validated through GitHub Actions.

| Property | Value |
|---|---|
| iOS version | 16.7.16 |
| Build | 20H392 |
| Filesystem | HFSX (case-sensitive HFS+) |
| Image size | 20 GiB |
| CI run | `46154340258` |
| Handoff commit | `dfb0d09d` |
| SHA-256 | `96a87cf0d0c1e818ab35d529587f35f5fac1486688f3d661b4024c71fdfdee4c` |

The CI validation covered the required launchd dependency closure, filesystem consistency, and the presence of important userland components such as `launchd` and the dyld shared cache.

Optional components were pruned to create a smaller development image while retaining the required dependencies.

**Important:** this image has passed CI validation, but its physical USERDATA test has not yet been completed. It must not be described as a confirmed bootable lockscreen build.

---

## Platform and hardware

The target device is the Samsung Galaxy M30 LTE.

| Property | Hardware |
|---|---|
| Device | Samsung Galaxy M30 |
| Model | SM-M305F |
| Codename | `m30lte` |
| SoC | Samsung Exynos 7904 |
| SoC identifier | S5E7904 |
| Platform | `Universal7904` |
| CPU topology | 6× Cortex-A53 + 2× Cortex-A73 |
| Physical display | 1080 × 2340 |
| Bootloader | Samsung bootloader |
| Kernel architecture | ARM64 |

The iOS environment may use an iPhone X software identity for compatibility with parts of the iOS userland. This does not mean the physical device is an iPhone X.

### Kernel and operating system

The project uses Apple's open-source XNU kernel.

| Component | Version |
|---|---|
| XNU baseline | `xnu-8796.141.3` |
| Darwin generation | Darwin 22.6.0 |
| Target operating system | iOS |
| Userland generation | iOS 16 |
| Current root filesystem | iOS 16.7.16 (20H392) |

The project adapts the kernel and supporting components for the Galaxy M30's hardware. It is not a stock Apple kernel running without modification.

---

## Architecture

At a high level, the project consists of:

- **Boot integration:** prepares the environment required to load the ARM64 kernel on the Samsung platform.
- **XNU:** Apple's kernel, adapted for the target hardware.
- **Hardware integration:** platform-specific support and interfaces required by the kernel.
- **Root filesystem:** an iOS HFSX system image containing the required operating-system files.
- **iOS userland:** Apple's user-space components, including `launchd` and other system services.
- **Graphics and input integration:** work required to connect iOS's display and input systems to the M30 hardware.

### High-level boot flow

The intended boot sequence is:

```text
Samsung bootloader
        |
        v
Boot integration / loader
        |
        v
XNU kernel
        |
        v
Platform and storage initialization
        |
        v
HFSX iOS root filesystem
        |
        v
dyld shared cache and system libraries
        |
        v
launchd
        |
        v
iOS system services
        |
        v
backboardd / SpringBoard
        |
        v
Native iOS interface
```

This represents the intended system architecture, not a guarantee that every stage completes successfully on every candidate.

---

## Current blockers and development goals

### Lock screen and SpringBoard

The main priority is establishing a reliable native iOS graphical session.

The project has investigated SpringBoard startup and related services, but a stable, dynamically updating lockscreen has not yet been confirmed on the current physical candidate.

A visible Apple boot logo, kernel console, or static framebuffer image is not considered proof of a working lockscreen.

### Touchscreen and unlocking

The physical touchscreen must be integrated into the iOS input stack.

The goal is to receive real digitizer input, interact with the lockscreen, and complete an unlock action. These are not considered complete until tested on the actual device.

### Hardware acceleration and services

Additional hardware integration remains future work, including:

- GPU acceleration
- Wi-Fi and Bluetooth
- Cellular connectivity and calling
- Camera
- Audio
- Sensors and location services
- Battery reporting and power management

### Applications and Apple services

App Store support, Apple ID, iCloud, and other Apple services are not current milestones. They depend on the underlying operating system and hardware integration becoming stable first.

---

## Building and testing

Development builds and large filesystem artifacts are handled through GitHub Actions wherever possible.

The repository contains the kernel sources, platform integration, patches, scripts, and build workflows used by the project.

Build success and physical-device success are tracked separately:

- A successful CI build confirms that the relevant build jobs completed.
- Filesystem validation confirms the image passed the checks performed by CI.
- Physical boot testing is required to establish whether a candidate works on the Galaxy M30.
- User-facing functionality requires actual interaction and runtime evidence.

There is currently no supported, general-purpose installation guide. Do not follow old instructions or commands from earlier development notes without checking that they match the current workflow.

### Physical device testing

The physical target is a Samsung Galaxy M30 SM-M305F.

The current Samsung device workflow uses **Download Mode and Heimdall**, not Fastboot.

The USERDATA partition is separate from BOOT, SYSTEM, and RECOVERY. Replacing USERDATA is destructive and can make its existing contents unrecoverable.

Do not assume that an image intended for USERDATA is a boot image or can be flashed to another partition.

---

## Repository structure

The repository contains the project implementation and development resources, including:

- XNU integration and kernel patches.
- Platform-specific hardware support.
- Boot integration and device-tree work.
- iOS root filesystem build and preparation tools.
- GitHub Actions workflows.
- Runtime diagnostics and development notes.

For implementation details, refer to the relevant source files, workflow definitions, and engineering notes in the repository. The source and CI configuration are the authoritative references for the current implementation.

---

## Project philosophy

The objective is a **native iOS system**, not an imitation.

That means the project must bring up the actual kernel, system libraries, services, and graphical environment required by iOS on the M30 hardware.

A screenshot that resembles iOS is not enough. A process appearing in a log is not enough. A successful build is not enough.

The goal is to make the real operating system work, one verified milestone at a time.

---

## Credits and acknowledgements

iOS-M30LTE builds upon Apple's open-source software releases, including XNU and other relevant open-source components.

Thanks to the developers and maintainers of the tools, documentation, and projects that make this work possible, including:

- Apple open-source releases.
- Samsung's published platform and kernel sources.
- The XNU and Darwin development community.
- The maintainers of the build tools and supporting open-source utilities used by the project.

iOS and Apple's proprietary software remain the property of Apple Inc. This project is an independent experimental development effort and is not affiliated with or endorsed by Apple or Samsung.

---

**Project:** [iOS-M30LTE](https://github.com/tejaskhanna989/ios-m30lte)  
**Target:** Samsung Galaxy M30 (SM-M305F / `m30lte`)  
**Status:** Experimental — active development
# Force fresh checkout Fri Dec  4 08:17:29 PM IST 2026
