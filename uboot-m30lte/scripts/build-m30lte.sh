#!/bin/bash
# Fail-closed SOURCE-LEVEL M30LTE U-Boot build wrapper.
# No phone access, flashing, partition operation or hardware verification.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
PROFILE=samsung/m30lte
PROFILE_DIR="$ROOT/uboot-m30lte/profiles/$PROFILE"
CONFIGS="$PROFILE_DIR/u-boot/files/configs"
DTS="$PROFILE_DIR/u-boot/files/dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
BOARD_DIR="$PROFILE_DIR/u-boot/files/board/samsung/m30lte"
BOARD_C="$BOARD_DIR/m30lte.c"
M30_PATCH="$ROOT/uboot-m30lte/patches/m30lte/0001-m30lte-board.patch"
MANIFEST="$ROOT/uboot-m30lte/Documentation/M30_EVIDENCE_MANIFEST.md"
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
[ -f "$PROFILE_DIR/profile.env" ] || fail "missing verified source-level profile.env; profile.env.template is not enough"
[ -f "$CONFIGS/m30lte_defconfig" ] || fail "missing M30 defconfig; m30lte_defconfig.template is not enough"
[ -f "$DTS" ] || fail "missing M30 DTS"
[ -f "$BOARD_C" ] || fail "missing M30 board source"
[ -f "$M30_PATCH" ] || fail "missing M30 board-hook patch"

# Do not let scratch output or source checkouts touch read-only shared references.
case "$U_BOOT" in
	"$ROOT"/references/*|"$ROOT"/uboot-m30lte/shared/*) fail "U_BOOT must not point inside shared source/" ;;
esac
case "$U_BOOT_OUT" in
	"$ROOT"/references/*|"$ROOT"/uboot-m30lte/shared/*) fail "U_BOOT_OUT must not point inside shared source/" ;;
esac

# Quality gate: manifest + every M30 board file, then structural overlay checks.
GATE_SCAN_ARGS=(
	--manifest "$MANIFEST"
	--scan "$CONFIGS/m30lte_defconfig"
	--scan "$DTS"
)
for source in "$BOARD_DIR"/*.c; do
	GATE_SCAN_ARGS+=(--scan "$source")
done
PYTHONDONTWRITEBYTECODE=1 python3 "$HERE/verify-m30-evidence.py" \
	"${GATE_SCAN_ARGS[@]}" || fail "evidence gate rejected M30 board files"
PYTHONDONTWRITEBYTECODE=1 python3 "$HERE/validate-m30-board.py" || fail "M30 overlay validation failed"

echo "build-m30lte: SOURCE-LEVEL build only; no hardware, boot, USB or payload claim"
export HAKIOS_PROFILE_ROOT="$ROOT/uboot-m30lte/profiles"
export U_BOOT U_BOOT_OUT

# Prepare pinned source with shared HakiOS changes + M30 overlay, then add the
# small M30 board hook before shared build.sh runs its own build steps.
"$HAKIOS_UEFI/u-boot/apply.sh" "$PROFILE"
if git -C "$U_BOOT" apply --check "$M30_PATCH" 2>/dev/null; then
	git -C "$U_BOOT" apply --whitespace=nowarn "$M30_PATCH"
elif ! grep -q 'source "board/samsung/m30lte/Kconfig"' "$U_BOOT/arch/arm/mach-exynos/Kconfig"; then
	fail "M30 board patch does not apply to the pinned source"
fi

"$HAKIOS_UEFI/u-boot/build.sh" "$PROFILE"

[ -s "$U_BOOT_OUT/u-boot.bin" ] || fail "U-Boot did not produce $U_BOOT_OUT/u-boot.bin"
mkdir -p "$RELEASE"
cp "$U_BOOT_OUT/u-boot.bin" "$RELEASE/u-boot-m30lte.bin"
(
	cd "$RELEASE"
	sha256sum u-boot-m30lte.bin > SHA256SUMS
)
echo "build-m30lte: $RELEASE/u-boot-m30lte.bin (source-level build only)"
echo "build-m30lte: $RELEASE/SHA256SUMS"
