#!/usr/bin/env bash
# Fetch, verify, and extract the exact M30 S-Boot from an authorized BL ZIP.
#
# Security properties:
#   - Never prints the source URL, auth header, or release token.
#   - Fails closed on any ZIP/inner/S-Boot hash or size mismatch.
#   - Accepts only HTTPS URLs in production. Localhost HTTP is allowed only
#     when M30_CI_TEST_MODE=1 (used by the GitHub Actions test workflow).
#   - Removes the downloaded ZIP, inner TAR.MD5, and LZ4 member after the
#     verified sboot.bin and metadata have been produced.
#
# Supported modes:
#   url        - FIRMWARE_URL (HTTPS), optional FIRMWARE_AUTH_HEADER
#   release    - RELEASE_REPO, RELEASE_TAG, RELEASE_ASSET, RELEASE_TOKEN (secret)
#   test-file  - TEST_INPUT_FILE, only with M30_CI_TEST_MODE=1
#   auto       - url if FIRMWARE_URL is set, else release if any release
#                variable is set, else fail with an explicit message.
set -euo pipefail
umask 077

MODE="auto"
OUT_DIR="/tmp/fw"

usage() {
  cat <<'EOF'
usage: fetch_verify_sboot.sh [--mode auto|url|release|test-file] [--out-dir DIR]

Required environment:
  EXPECTED_ZIP_SHA256
  EXPECTED_INNER_SHA256
  EXPECTED_SBOOT_SHA256
  EXPECTED_SBOOT_SIZE

Mode-specific environment:
  url:       FIRMWARE_URL [FIRMWARE_AUTH_HEADER]
  release:   RELEASE_REPO RELEASE_TAG RELEASE_ASSET RELEASE_TOKEN
  test-file: TEST_INPUT_FILE M30_CI_TEST_MODE=1
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --mode)
      [ "$#" -ge 2 ] || { echo "ERROR: --mode needs a value" >&2; exit 2; }
      MODE="$2"
      shift 2
      ;;
    --out-dir)
      [ "$#" -ge 2 ] || { echo "ERROR: --out-dir needs a value" >&2; exit 2; }
      OUT_DIR="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

EXPECTED_ZIP_SHA256="${EXPECTED_ZIP_SHA256:?EXPECTED_ZIP_SHA256 is required}"
EXPECTED_INNER_SHA256="${EXPECTED_INNER_SHA256:?EXPECTED_INNER_SHA256 is required}"
EXPECTED_SBOOT_SHA256="${EXPECTED_SBOOT_SHA256:?EXPECTED_SBOOT_SHA256 is required}"
EXPECTED_SBOOT_SIZE="${EXPECTED_SBOOT_SIZE:?EXPECTED_SBOOT_SIZE is required}"

INNER_NAME="${INNER_NAME:-BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5}"
ZIP_NAME="${ZIP_NAME:-BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip}"
SBOOT_MEMBER="${SBOOT_MEMBER:-sboot.bin.lz4}"
TEST_MODE="${M30_CI_TEST_MODE:-0}"

case "$EXPECTED_SBOOT_SIZE" in
  ''|*[!0-9]*)
    echo "ERROR: EXPECTED_SBOOT_SIZE must be numeric" >&2
    exit 2
    ;;
esac

mkdir -p "$OUT_DIR"
ZIP_PATH="$OUT_DIR/bl.zip"
INNER_PATH="$OUT_DIR/inner.tar.md5"
LZ4_PATH="$OUT_DIR/sboot.bin.lz4"
SBOOT_PATH="$OUT_DIR/sboot.bin"
HDR_FILE=""
GH_LOG="$OUT_DIR/gh-download.log"
CURL_ERR="$OUT_DIR/curl.err"
TAR_ERR="$OUT_DIR/tar.err"
LZ4_ERR="$OUT_DIR/lz4.err"
SOURCE_KIND=""
SUCCESS=0

cleanup() {
  if [ -n "${HDR_FILE:-}" ]; then
    rm -f "$HDR_FILE" 2>/dev/null || true
  fi
  rm -f "$GH_LOG" "$CURL_ERR" "$TAR_ERR" "$LZ4_ERR" 2>/dev/null || true
  if [ "${SUCCESS:-0}" != "1" ]; then
    rm -f "$ZIP_PATH" "$INNER_PATH" "$LZ4_PATH" "$SBOOT_PATH" 2>/dev/null || true
    rm -f "$OUT_DIR/firmware_metadata.json" 2>/dev/null || true
  fi
}
trap cleanup EXIT

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

if [ "$MODE" = "auto" ]; then
  if [ -n "${FIRMWARE_URL:-}" ]; then
    MODE="url"
  elif [ -n "${RELEASE_TOKEN:-}${RELEASE_REPO:-}${RELEASE_TAG:-}${RELEASE_ASSET:-}" ]; then
    MODE="release"
  else
    fail "no authorized firmware input configured (set FIRMWARE_URL or the release asset variables)"
  fi
fi

case "$MODE" in
  url)
    [ -n "${FIRMWARE_URL:-}" ] || fail "missing FIRMWARE_URL for url mode"
    case "$FIRMWARE_URL" in
      https://*)
        ;;
      http://127.0.0.1:*|http://localhost:*)
        [ "$TEST_MODE" = "1" ] || fail "non-HTTPS firmware URL is only allowed with M30_CI_TEST_MODE=1"
        ;;
      *)
        fail "firmware URL must use HTTPS"
        ;;
    esac

    CURL_ARGS=(
      --fail
      --location
      --retry 3
      --retry-delay 2
      --silent
      --show-error
      --output "$ZIP_PATH"
    )
    if [ -n "${FIRMWARE_AUTH_HEADER:-}" ]; then
      HDR_FILE="$(mktemp "$OUT_DIR/auth-header.XXXXXX")"
      printf '%s\n' "$FIRMWARE_AUTH_HEADER" > "$HDR_FILE"
      CURL_ARGS+=(--header "@$HDR_FILE")
    fi
    if ! curl "${CURL_ARGS[@]}" "$FIRMWARE_URL" 2>"$CURL_ERR"; then
      fail "firmware download failed (URL/credentials withheld)"
    fi
    SOURCE_KIND="url"
    ;;
  release)
    [ -n "${RELEASE_TOKEN:-}" ] || fail "release mode requires RELEASE_TOKEN"
    [ -n "${RELEASE_REPO:-}" ] || fail "release mode requires RELEASE_REPO"
    [ -n "${RELEASE_TAG:-}" ] || fail "release mode requires RELEASE_TAG"
    [ -n "${RELEASE_ASSET:-}" ] || fail "release mode requires RELEASE_ASSET"
    case "$RELEASE_ASSET" in
      */*|*..*)
        fail "RELEASE_ASSET must be a plain file name"
        ;;
    esac

    rm -f "$OUT_DIR/$RELEASE_ASSET"
    if ! GH_TOKEN="$RELEASE_TOKEN" gh release download "$RELEASE_TAG" \
        --repo "$RELEASE_REPO" \
        --pattern "$RELEASE_ASSET" \
        --dir "$OUT_DIR" \
        --clobber \
        >"$GH_LOG" 2>&1; then
      fail "release asset download failed (token withheld)"
    fi
    [ -f "$OUT_DIR/$RELEASE_ASSET" ] || fail "release asset download did not produce the expected file"
    mv "$OUT_DIR/$RELEASE_ASSET" "$ZIP_PATH"
    SOURCE_KIND="release_asset"
    ;;
  test-file)
    [ "$TEST_MODE" = "1" ] || fail "test-file mode requires M30_CI_TEST_MODE=1"
    [ -n "${TEST_INPUT_FILE:-}" ] || fail "test-file mode requires TEST_INPUT_FILE"
    [ -f "$TEST_INPUT_FILE" ] || fail "TEST_INPUT_FILE does not exist"
    cp "$TEST_INPUT_FILE" "$ZIP_PATH"
    SOURCE_KIND="test-file"
    ;;
  *)
    fail "unsupported mode: $MODE (expected auto, url, release, or test-file)"
    ;;
esac

[ -s "$ZIP_PATH" ] || fail "downloaded firmware archive is empty"

check_hash() {
  local path="$1" expected="$2" label="$3" actual
  actual="$(sha256sum "$path" | awk '{print $1}')"
  [ "$actual" = "$expected" ] || fail "$label SHA-256 mismatch (expected $expected, got $actual)"
}

check_hash "$ZIP_PATH" "$EXPECTED_ZIP_SHA256" "ZIP"

if ! unzip -Z1 "$ZIP_PATH" | grep -Fxq -- "$INNER_NAME"; then
  fail "authorized ZIP does not contain the expected inner member: $INNER_NAME"
fi

unzip -p "$ZIP_PATH" "$INNER_NAME" > "$INNER_PATH"
[ -s "$INNER_PATH" ] || fail "extracted inner archive is empty"
check_hash "$INNER_PATH" "$EXPECTED_INNER_SHA256" "inner TAR.MD5"

if ! tar -xOf "$INNER_PATH" "$SBOOT_MEMBER" > "$LZ4_PATH" 2>"$TAR_ERR"; then
  fail "failed to extract $SBOOT_MEMBER from inner TAR.MD5"
fi
[ -s "$LZ4_PATH" ] || fail "extracted $SBOOT_MEMBER is empty"

if ! lz4 -dc "$LZ4_PATH" > "$SBOOT_PATH" 2>"$LZ4_ERR"; then
  fail "failed to decompress $SBOOT_MEMBER"
fi
[ -s "$SBOOT_PATH" ] || fail "decompressed sboot.bin is empty"

ACTUAL_SIZE="$(stat -c%s "$SBOOT_PATH")"
[ "$ACTUAL_SIZE" = "$EXPECTED_SBOOT_SIZE" ] || fail "SBOOT size mismatch (expected $EXPECTED_SBOOT_SIZE, got $ACTUAL_SIZE)"
check_hash "$SBOOT_PATH" "$EXPECTED_SBOOT_SHA256" "SBOOT"

python3 - "$OUT_DIR" "$SOURCE_KIND" "$ZIP_NAME" "$INNER_NAME" <<'PY'
import hashlib
import json
import os
import sys

out_dir, source_kind, zip_name, inner_name = sys.argv[1:5]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


zip_path = os.path.join(out_dir, "bl.zip")
inner_path = os.path.join(out_dir, "inner.tar.md5")
sboot_path = os.path.join(out_dir, "sboot.bin")
meta = {
    "schema": "m30-sboot-input-metadata-v1",
    "source_kind": source_kind,
    "zip": {
        "name": zip_name,
        "sha256": sha256(zip_path),
        "size": os.path.getsize(zip_path),
    },
    "inner": {
        "name": inner_name,
        "sha256": sha256(inner_path),
        "size": os.path.getsize(inner_path),
    },
    "sboot": {
        "name": "sboot.bin",
        "sha256": sha256(sboot_path),
        "size": os.path.getsize(sboot_path),
    },
}
with open(os.path.join(out_dir, "firmware_metadata.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=2, sort_keys=True)
    f.write("\n")
print("firmware input verified:", meta["sboot"]["sha256"], meta["sboot"]["size"])
PY

for f in "$ZIP_PATH" "$INNER_PATH" "$LZ4_PATH"; do
  shred -u "$f" 2>/dev/null || rm -f "$f"
done

SUCCESS=1
echo "sboot ready at $SBOOT_PATH"
