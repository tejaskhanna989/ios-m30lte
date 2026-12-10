# Dependency acquisition and reproducibility

This repository does not commit generated dependencies or the assembled kernel build tree. `kernel/build.sh` obtains them in a fresh checkout; the local ignored directories are caches.

## Fresh-checkout flow

```text
kernel/build.sh
  source kernel/env.sh
    XNU_SRC   = $REPO/xnu
    XNUDEPS   = $REPO/xnu-deps
    THEOS     = $THEOS (default $HOME/theos), then $REPO/theos if that has a toolchain
    DARWIN_RENOIR = $REPO/darwin-renoir (optional; not committed)
  kernel/assemble.sh "$XNU_SRC"
    fetch XNU xnu-12377.121.6 at ac9718fb1af618d5ce8678d0dc6e8a58f252216f
    from kernel/UPSTREAM URL, verify pinned commit, apply kernel/overlay + kernel/patches
  kernel/deps/stage1.sh "$XNUDEPS/stage1"
    fetch Apple open sources + host tools (git/curl/tar/xz/make/cc/flex/bison/m4/perl/autoconf/automake needed)
  link stage1 + kernel/deps/hostinc + iig stubs into $XNUDEPS
  build exported headers, libfirehose_kernel.a, libpthread_kext.a, then the kernel
```

No path under `~/Projects/m30lte-ios/` is used. No absolute machine path is required; set `XNU_SRC`, `XNUDEPS`, `THEOS`, `DARWIN_SDK`, or `TOOLCHAIN` only to override defaults.

## Theos

Theos is **not fetched by this repository**. On Linux it must be installed at `$THEOS` (default `$HOME/theos`) with:

```text
$THEOS/toolchain/linux/iphone/bin/ld      cctools ld64
$THEOS/sdks/iPhoneOS16.5.sdk              iPhoneOS 16.5 SDK headers
```

The active workspace also has an ignored local `theos/` fallback copied from the pinned toolchain snapshot. A fresh clone without `~/theos` or `THEOS` needs either Theos installed or `TOOLCHAIN=llvm` with `ld64.lld` in `XNU_CLANG_DIR`; see `Documentation/building.md`. A full cctools-linked reproducible kernel requires the pinned Theos toolchain.

## Generated/ignored paths

Ignored by `.gitignore`:

```text
/xnu/BUILD/                  generated object tree and verified local kernel artifact
/xnu-deps/                   fetched Apple open sources + host tools + SDK links
/theos/                      local pinned toolchain/SDK fallback
/uboot-m30lte/build/         U-Boot scratch checkout and release outputs
arch/arm64/boot/loader.efi, loader.obj, identity.h
```

These are intentionally not source. The verified kernel artifact remains locally at:

```text
xnu/BUILD/obj/mach.development.m30lte
SHA-256 4279eb8f8ac8dc34e0109c48f59642ec5383483198e7f6d4cf9452baacdc4aa6
```

## Legacy script note

`kernel/deps/setup.sh` is retained upstream HakiOS documentation/tooling but is **not invoked by `kernel/build.sh`** in this layout and still sources a legacy `xnu-env.sh` path. Use `kernel/build.sh` and, when needed directly, `kernel/deps/stage1.sh DIR`. Do not rely on `kernel/deps/setup.sh` without separate review.

## Dependency check

```sh
bash -n scripts/setup-m30lte-deps.sh
scripts/setup-m30lte-deps.sh --check
```

`--check` is read-only: it prints resolved paths and what is present/missing without fetching, building, or modifying anything.
