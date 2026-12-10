#!/bin/bash
# Read-only dependency checker for a fresh iOS-M30LTE checkout.
# It does not fetch or build. See docs/DEPENDENCIES.md for the acquisition flow.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
# shellcheck source=../kernel/env.sh
source "$ROOT/kernel/env.sh"

case "${1:---check}" in
	--check) ;;
	-h|--help)
		sed -n '2,6p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
		exit 0
		;;
	*) echo "setup-m30lte-deps: usage: $0 [--check]" >&2; exit 2 ;;
esac

say() { printf '%s\n' "$*"; }
present() { [ -e "$1" ] && echo PRESENT || echo MISSING; }

say "repo:       $ROOT"
say "branch/HEAD: $(git -C "$ROOT" branch --show-current 2>/dev/null) $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null)"
say ""
say "XNU_SRC:    $XNU_SRC  ($(present "$XNU_SRC/Makefile"))"
say "XNUDEPS:    $XNUDEPS  ($(present "$XNUDEPS"))"
say "stage1:     $XNUDEPS/stage1  ($(present "$XNUDEPS/stage1"))"
SDK=${DARWIN_SDK:-$THEOS/sdks/iPhoneOS16.5.sdk}
say "THEOS:      $THEOS  ($(present "$THEOS/toolchain/linux/iphone/bin/ld"))"
say "SDK:        $SDK  ($(present "$SDK/usr/include"))"
say ""
say "assembler:  kernel/assemble.sh  ($(present "$ROOT/kernel/assemble.sh"))"
say "stage1.sh:  kernel/deps/stage1.sh  ($(present "$ROOT/kernel/deps/stage1.sh"))"
say "build.sh:   kernel/build.sh  ($(present "$ROOT/kernel/build.sh"))"
say ""
say "Missing XNU_SRC/XNUDEPS/THEOS/SDK is expected in a fresh clone."
say "kernel/build.sh fetches XNU+XNUDEPS; Theos must be installed or TOOLCHAIN=llvm set."
