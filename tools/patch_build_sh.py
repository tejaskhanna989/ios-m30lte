#!/usr/bin/env python3
"""
Patch darwin-xnu-build's build.sh for M30LTE:
- Set correct ARCHS/VALID_ARCHS/OTHER_CFLAGS for arm64 Cortex-A53
- Add SKIP_PATCHES support
- Enforce strict critical patch policy for M30LTE patches
"""
import sys
from pathlib import Path

path = Path(sys.argv[1])
config = sys.argv[2]

old = 'ARCHS="x86_64 arm64e" VALID_ARCHS="x86_64 arm64e"'
if config in ('A5XELTE', 'HEROLTE', 'M20LTE', 'M30LTE'):
    new = ('ARCHS="arm64" VALID_ARCHS="arm64" OTHER_CFLAGS="-mkernel -nostdinc '
           '-Wno-packed -mcpu=cortex-a53 -march=armv8-a+crypto"')
else:
    new = 'ARCHS="x86_64 arm64e arm64" VALID_ARCHS="x86_64 arm64e arm64"'

text = path.read_text()
assert text.count(old) == 1, 'darwin-xnu-build firehose line changed'
text = text.replace(old, new)

# Add SKIP_PATCHES support
old_patches = (
    'patches() {\n'
    '    running "PATCHING xnu files"\n'
)
new_patches = (
    'patches() {\n'
    '    if [ -n "${SKIP_PATCHES:-}" ]; then\n'
        '        running "Skipping patches (SKIP_PATCHES=1)"\n'
        '        return 0\n'
    '    fi\n'
    '    running "PATCHING xnu files"\n'
)
text = text.replace(old_patches, new_patches)

# Disable building dtrace/CTF tools - they fail on macOS 26+ and we can use Xcode's built-in tools
# Locate the function by markers to avoid backslash-escaping issues
dtrace_start = text.find('build_dtrace() {')
dtrace_end = text.find('build_availabilityversions()', dtrace_start)
assert dtrace_start >= 0 and dtrace_end > dtrace_start, 'build_dtrace function markers not found'
new_dtrace = ('build_dtrace() {\n'
              '    # Skip building dtrace/CTF tools - use Xcode\'s built-in tools instead\n'
              '    # The build will use xcrun -find to locate them\n'
              '    running "📦 Skipping dtrace build (using Xcode ctf tools)"\n'
              '    return 0\n'
              '}\n\n')
text = text[:dtrace_start] + new_dtrace + text[dtrace_end:]

# Make ctf_tool_overrides tolerant when fakeroot ctf tools are absent (dtrace build skipped).
# xnu falls back to `xcrun -find`, which disables CTF generation if unavailable. CTF is debug
# metadata only and does not affect whether the kernel links.
ctf_start = text.find('ctf_tool_overrides() {')
ctf_end = text.find('kernel_version_env()', ctf_start)
assert ctf_start >= 0 and ctf_end > ctf_start, 'ctf_tool_overrides function markers not found'
new_ctf_fn = ('ctf_tool_overrides() {\n'
              '    local all_present=1\n'
              '    local tool\n'
              '    for tool in ctfconvert ctfmerge ctfdump; do\n'
              '        if [ ! -x "${FAKEROOT_DIR}/usr/local/bin/${tool}" ]; then\n'
              '            all_present=0\n'
              '        fi\n'
              '    done\n'
              '    if [ "$all_present" -eq 1 ]; then\n'
              '        CTF_TOOL_OVERRIDES=(\n'
              '            "CTFCONVERT=${FAKEROOT_DIR}/usr/local/bin/ctfconvert"\n'
              '            "CTFMERGE=${FAKEROOT_DIR}/usr/local/bin/ctfmerge"\n'
              '            "CTFDUMP=${FAKEROOT_DIR}/usr/local/bin/ctfdump"\n'
              '        )\n'
              '    else\n'
              '        info "CTF tools not in fakeroot; letting xnu use xcrun -find fallback (CTF disabled)"\n'
              '        CTF_TOOL_OVERRIDES=()\n'
              '    fi\n'
              '}\n\n')
text = text[:ctf_start] + new_ctf_fn + text[ctf_end:]

# Strict critical patch policy
old_loop = (
    '        for PATCH in "${PATCH_DIR}"/*.patch; do\n'
    '            if APPLY_CHECK=$(git apply --check "$PATCH" 2>&1); then\n'
    '                running "Applying patch: ${PATCH}"\n'
    '                git apply "$PATCH"\n'
    '            else\n'
    '                warning "Skipping patch ${PATCH} (already upstream, previously applied, or malformed): ${APPLY_CHECK}"\n'
    '            fi\n'
    '        done\n'
)
new_loop = (
    '        for PATCH in "${PATCH_DIR}"/*.patch; do\n'
    '            PATCH_NAME="$(basename "$PATCH")"\n'
    '            case "$PATCH_NAME" in\n'
    '        0085-a5xelte-board-target.patch|0096-m30lte-a5xelte-h-overrides.patch|0400-m30lte-board-target.patch|0402-m30lte-board-config-header.patch|0403-m30lte-hardware-overrides.patch|9998b-m30-adt-restore.patch|9998c-m30-adt-restore-call.patch|9998e-m30-adt-export.patch)\n'
    '            if ! APPLY_CHECK=$(git apply --check "$PATCH" 2>&1); then\n'
    '                echo "ERROR: critical M30LTE patch failed preflight: $PATCH_NAME" >&2\n'
    '                echo "$APPLY_CHECK" >&2\n'
    '                exit 1\n'
    '            fi\n'
    '            running "Applying critical M30LTE patch: ${PATCH}"\n'
    '            if ! git apply "$PATCH"; then\n'
    '                echo "ERROR: critical M30LTE patch failed to apply: $PATCH_NAME" >&2\n'
    '                exit 1\n'
    '            fi\n'
    '            ;;\n'
    '        *)\n'
    '            if APPLY_CHECK=$(git apply --check "$PATCH" 2>&1); then\n'
    '                running "Applying patch: ${PATCH}"\n'
    '                git apply "$PATCH"\n'
    '            else\n'
    '                warning "Skipping patch ${PATCH} (already upstream, previously applied, or malformed): ${APPLY_CHECK}"\n'
    '            fi\n'
    '            ;;\n'
    '        esac\n'
    '    done\n'
)
assert text.count(old_loop) == 1, 'darwin-xnu-build patch loop changed'
text = text.replace(old_loop, new_loop)
text = text.replace(old_patches, new_patches)

path.write_text(text)
print('firehose:', new)
print('critical patch policy: strict')