#!/bin/bash
# Fail-closed M30LTE U-Boot build wrapper. Scaffold only; no physical or flashing operation.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
PROFILE=samsung/m30lte
PROFILE_DIR="$ROOT/uboot-m30lte/profiles/$PROFILE"
CONFIGS="$PROFILE_DIR/u-boot/files/configs"
# Attributed, pinned HakiOS U-Boot infrastructure is integrated locally in this repository.
HAKIOS_UEFI="${HAKIOS_UEFI_ROOT:-$ROOT/uboot-m30lte/shared}"
SCRATCH="$ROOT/uboot-m30lte/build"
U_BOOT="${U_BOOT:-$SCRATCH/u-boot-m30lte-src}"
U_BOOT_OUT="${U_BOOT_OUT:-$SCRATCH/u-boot-m30lte}"
RELEASE="$SCRATCH/release"

fail() {
	echo "build-m30lte: $*" >&2
	exit 2
}

[ -x "$HAKIOS_UEFI/u-boot/build.sh" ] || fail "shared HakiOS U-Boot build.sh not found at $HAKIOS_UEFI/u-boot/build.sh"
[ -x "$HAKIOS_UEFI/u-boot/apply.sh" ] || fail "shared HakiOS U-Boot apply.sh not found"
[ -f "$PROFILE_DIR/profile.env" ] || fail "no verified profile at $PROFILE_DIR/profile.env; profile.env.template is not enough"
[ -f "$CONFIGS/m30lte_defconfig" ] || fail "no verified M30 target at $CONFIGS/m30lte_defconfig; m30lte_defconfig.template is not enough"
[ -f "$PROFILE_DIR/u-boot/files/README.md" ] || fail "M30 overlay missing"

# Do not let scratch output or source checkouts touch read-only shared references.
case "$U_BOOT" in
	"$ROOT"/references/*|"$ROOT"/uboot-m30lte/shared/*) fail "U_BOOT must not point inside shared source/" ;;
esac
case "$U_BOOT_OUT" in
	"$ROOT"/references/*|"$ROOT"/uboot-m30lte/shared/*) fail "U_BOOT_OUT must not point inside shared source/" ;;
esac

export HAKIOS_PROFILE_ROOT="$ROOT/uboot-m30lte/profiles"
export U_BOOT U_BOOT_OUT

"$HAKIOS_UEFI/u-boot/build.sh" "$PROFILE"

[ -s "$U_BOOT_OUT/u-boot.bin" ] || fail "U-Boot did not produce $U_BOOT_OUT/u-boot.bin"
mkdir -p "$RELEASE"
cp "$U_BOOT_OUT/u-boot.bin" "$RELEASE/u-boot-m30lte.bin"
(
	cd "$RELEASE"
	sha256sum u-boot-m30lte.bin > SHA256SUMS
)
echo "build-m30lte: $RELEASE/u-boot-m30lte.bin"
echo "build-m30lte: $RELEASE/SHA256SUMS"
