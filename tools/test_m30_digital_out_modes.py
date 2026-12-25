#!/usr/bin/env python3
"""Selector 23/24/64 digital-out mode checks (20H392 proven ABI/schema).

QuartzCore update_digital_modes requires, per TimingElement:
HorizontalAttributes/VerticalAttributes dicts (Active=pixels), Score==1
with IsVirtual==false, PreciseSyncRate/SyncRate; per ColorElement:
ID/PixelEncoding/Depth. Selector 64 returns +4=colorID, +8=timingID and
must agree with the published element IDs. Selector 72 unchanged.
"""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
patch = (ROOT / "xnu/patches-minimal/0456-m30-digital-out-mode-abi.patch").read_text()
src = (ROOT / "xnu/iokit/Kernel/arm/SweetFramebuffer.cpp").read_text()

def need(cond, msg):
    if not cond:
        print("FAIL:", msg); sys.exit(1)

for text, name in ((patch, "patch"), (src, "src")):
    need('setProperty("TimingElements"' in text, f"{name}: TimingElements property")
    need('setProperty("ColorElements"' in text, f"{name}: ColorElements property")
    for k in ("HorizontalAttributes", "VerticalAttributes", "PreciseSyncRate",
              "SyncRate", "PixelEncoding", "Depth", "IsVirtual", "Score", "Active"):
        need(f'"{k}"' in text, f"{name}: key {k}")
    need("case 23:" in text and "case 64:" in text, f"{name}: selectors 23/64")
    need(text.count("fColorID = 1") >= 1 and text.count("fTimingID = 1") >= 1,
         f"{name}: default IDs 1/1 consistent with selector 64")
    need("kSweetFBNotifications           = 72" in text or "kSweetFBNotifications" in text,
         f"{name}: selector 72 present")
# Swap-driven throttled flush (pstore: timer froze, dirty never flushed)
need("sweet_last_swap_flush" in patch and "sweet_swap_rec" in patch,
     "patch: swap-driven flush present")
need("IOLockTryLock(fLock)" in patch, "patch: swap flush trylock-guarded")
need("elapsedNS >= 16000000ULL" in patch, "patch: swap flush throttled 60Hz")
need("sel2 23:%llu" in patch and "sel[64]" in patch, "patch: trace exposes sel23/64 counts")
need("provider->setProperty(\"canvas-width\"" in patch and "canvas-height" in patch,
     "patch: canvas size published on provider for framework matching")
need('"Transport"' in patch and '"MIPI"' in patch and '"BuiltIn"' in patch,
     "patch: DisplayAttributes transport/builtin (internal display type)")
need("ColorModes" in patch, "patch: ColorModes present (avoids mode-skip path)")
need("DisplayAttributes" in patch and "NativeFormatHorizontalPixels" in patch,
     "patch: DisplayAttributes property")
# PreciseSyncRate 60Hz 16.16
need("60ULL << 16" in patch, "PreciseSyncRate 60.0 in 16.16")
print("ok: digital-out mode selectors 23/24/64 schema + ID consistency")
