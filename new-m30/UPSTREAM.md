# Upstream foundation and attribution

## Apple XNU

- Source: `https://github.com/apple-oss-distributions/xnu.git`
- Tag: `xnu-12377.121.6`
- Commit: `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`
- Darwin generation: XNU `12377.121.6`; matching HakiOS **XNU `12377.121.6`**
- Original Apple license notices in XNU source + Apple public source licenses
  are retained; no Apple proprietary firmware, IPSW, SDK content, userland,
  system image, or private material is added.

## HakiOS

- Repository: `https://github.com/oosexgang/hakios-xnu-kernel.git`
- Reference checkout: `references/hakios-xnu-kernel`
- Pinned inspected commit: `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`
- XNU tag + commit: `xnu-12377.121.6` /
  `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`
- Reused as architectural/build reference. `LICENSES/` + `NOTICE.md` preserve
  upstream notices. Only new M30 skeleton content is original project content;
  no Qualcomm-specific hardware support is included.

## Excluded HakiOS components

- Qualcomm SWEET / SM7325 / SM7350 + Qualcomm drivers, addresses, registers,
  interrupts, clocks, pins, power, firmware, UEFI/Mu-Silicium profiles, Adreno,
  UFS, Wi-Fi, Bluetooth, modem, audio, camera, sensors, and board packages.
- MediaTek `xnu-kernel-mtk-helio`, `MT6768`, MSDC, Mali, CONNSYS, SCP, firmware,
  profiles, and addresses (references only; not imported).
- `hakios-sm7325`, `hakios-uefi` Qualcomm/U-Boot profiles, `hakios-uefi`
  shared infrastructure unless separately reviewed (references only; not
  imported), A5XELTE, HEROLTE, BCM2837 device values, or other-device support.
- `old-main` XNU `xnu-8796.141.3` patches + iOS 16.7.16 rootfs as direct
  XNU `12377.121.6` components; preserved separately, not overwritten.

## Preservation

`old-main/` at commit `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f` remains
read-only in this phase. Remote `main` + remote `old-main` remain unchanged.
