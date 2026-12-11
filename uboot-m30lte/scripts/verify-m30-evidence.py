#!/usr/bin/env python3
"""Host-only hardware evidence gate for the M30LTE U-Boot port.

Python 3 standard library only. Runs offline: no source is fetched, no phone
is contacted, and nothing is written outside the process.

Two modes:

1. Manifest integrity (default): validate the machine-readable evidence block
   embedded in Documentation/M30_EVIDENCE_MANIFEST.md.
2. Candidate scan (--scan FILE, repeatable): additionally check literal values
   in proposed board-code files against the manifest.

The scanner is deliberately literal. See the manifest for its exact detection
scope and limitations; it does not parse C or DTS semantics.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

UBOOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = UBOOT / "Documentation" / "M30_EVIDENCE_MANIFEST.md"

BEGIN_MARKER = "<!-- EVIDENCE_DATA_BEGIN -->"
END_MARKER = "<!-- EVIDENCE_DATA_END -->"
JSON_FENCE = re.compile(r"```json\s*\n(.*?)\n\s*```", re.IGNORECASE | re.DOTALL)

ID_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
CLASSIFICATIONS = ("VERIFIED", "INFERRED", "UNKNOWN")
EXPECTED_PINS = {
    "u_boot": "ece349ade2973e220f524ce59e59711cc919263f",
    "vendor": "095206579f69121278ed1dd5fd0d7975c0705c6a",
}
SCHEMA_VERSION = 1

RECORD_FIELDS = (
    "id",
    "description",
    "classification",
    "source_ref",
    "value",
    "safe_for_implementation",
    "implementation_tokens",
    "verification_requirements",
)

# Literal forms that the candidate scanner extracts. This is a lexical scan,
# not a C/DTS parser: see the manifest's "Detection scope and limitations".
HEX_RE = re.compile(r"0[xX][0-9A-Fa-f]+")
CONFIG_RE = re.compile(r"^\s*(CONFIG_[A-Za-z0-9_]+)\s*=\s*(.+?)\s*$")
COMMENT_PREFIXES = ("#", "//", "/*", "*")


class GateError(Exception):
    """One or more actionable validation errors."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _is_nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def load_manifest(path):
    """Extract and JSON-decode the evidence block from the manifest."""
    errors = []
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise GateError([f"manifest not found: {path}"])
    except (OSError, UnicodeDecodeError) as exc:
        raise GateError([f"cannot read manifest {path}: {exc}"])

    if text.count(BEGIN_MARKER) != 1 or text.count(END_MARKER) != 1:
        errors.append(
            f"{path}: expected exactly one {BEGIN_MARKER} and one {END_MARKER} marker"
        )
    else:
        start = text.index(BEGIN_MARKER) + len(BEGIN_MARKER)
        end = text.index(END_MARKER)
        if start > end:
            errors.append(f"{path}: {END_MARKER} appears before {BEGIN_MARKER}")
        else:
            block = text[start:end]
            fences = JSON_FENCE.findall(block)
            if len(fences) != 1:
                errors.append(
                    f"{path}: expected exactly one fenced ```json block between the evidence markers, found {len(fences)}"
                )
            else:
                try:
                    data = json.loads(fences[0])
                except json.JSONDecodeError as exc:
                    errors.append(
                        f"{path}: malformed evidence JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
                    )
                else:
                    if not isinstance(data, dict):
                        errors.append(f"{path}: evidence JSON must be an object")
                    else:
                        return data
    raise GateError(errors)


def validate(data, path):
    """Validate manifest structure and evidence rules; return derived lookups."""
    errors = []

    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(
            f"{path}: schema_version must be {SCHEMA_VERSION}, got {data.get('schema_version')!r}"
        )

    pins = data.get("pins")
    if not isinstance(pins, dict):
        errors.append(f"{path}: 'pins' must be an object with the required revision pins")
        pins = {}
    for name, expected in EXPECTED_PINS.items():
        actual = pins.get(name)
        if not _is_nonempty_str(actual):
            errors.append(f"{path}: missing revision pin '{name}' (expected {expected})")
        elif actual != expected:
            errors.append(
                f"{path}: revision pin '{name}' is {actual!r}; expected pinned value {expected!r}"
            )

    prohibited = data.get("prohibited")
    if not isinstance(prohibited, list):
        errors.append(f"{path}: 'prohibited' must be a list of registered donor values")
        prohibited = []
    prohibited_tokens = {}
    prohibited_ids = set()
    for index, entry in enumerate(prohibited):
        if not isinstance(entry, dict):
            errors.append(f"{path}: prohibited[{index}] must be an object")
            continue
        pid = entry.get("id")
        token = entry.get("token")
        reason = entry.get("reason")
        if not _is_nonempty_str(pid) or not ID_RE.match(pid or ""):
            errors.append(f"{path}: prohibited[{index}] has a malformed id {pid!r}")
        elif pid in prohibited_ids:
            errors.append(f"{path}: duplicate prohibited id {pid!r} at prohibited[{index}]")
        else:
            prohibited_ids.add(pid)
        if not _is_nonempty_str(reason):
            errors.append(f"{path}: prohibited[{index}] ({pid!r}) needs a non-empty reason")
        if not _is_nonempty_str(token):
            errors.append(f"{path}: prohibited[{index}] ({pid!r}) needs a non-empty literal token")
        elif token in prohibited_tokens:
            errors.append(
                f"{path}: prohibited token {token!r} registered twice ({prohibited_tokens[token]!r} and {pid!r})"
            )
        else:
            prohibited_tokens[token] = pid

    records = data.get("evidence")
    if "evidence" not in data:
        errors.append(f"{path}: missing 'evidence' records")
        records = []
    elif not isinstance(records, list):
        errors.append(f"{path}: 'evidence' must be a list of records")
        records = []
    elif not records:
        errors.append(f"{path}: 'evidence' is empty; at least one record is required")

    seen_ids = {}
    authorized_tokens = {}
    for index, record in enumerate(records):
        label = f"{path}: evidence[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{label} must be an object")
            continue
        for field in RECORD_FIELDS:
            if field not in record:
                errors.append(f"{label}: missing required field '{field}'")

        rid = record.get("id")
        if not _is_nonempty_str(rid) or not ID_RE.match(rid or ""):
            errors.append(f"{label}: malformed evidence id {rid!r} (use uppercase A-Z0-9_ identifiers)")
        elif rid in seen_ids:
            errors.append(
                f"{path}: duplicate evidence id {rid!r} at evidence[{seen_ids[rid]}] and evidence[{index}]"
            )
        else:
            seen_ids[rid] = index
            label = f"{path}: evidence[{index}] ({rid})"

        for field in ("description", "source_ref", "verification_requirements"):
            if not _is_nonempty_str(record.get(field)):
                errors.append(f"{label}: '{field}' must be a non-empty string")

        classification = record.get("classification")
        if classification not in CLASSIFICATIONS:
            errors.append(
                f"{label}: invalid classification {classification!r}; allowed: {', '.join(CLASSIFICATIONS)}"
            )

        value = record.get("value")
        if value is not None and not isinstance(value, str):
            errors.append(f"{label}: 'value' must be a string or null")

        safe = record.get("safe_for_implementation")
        if not isinstance(safe, bool):
            errors.append(f"{label}: 'safe_for_implementation' must be a boolean")

        tokens = record.get("implementation_tokens")
        if not isinstance(tokens, list) or any(not _is_nonempty_str(t) for t in tokens):
            errors.append(f"{label}: 'implementation_tokens' must be a list of non-empty literal strings")
            tokens = []

        physically_measured = record.get("physically_measured", False)
        if not isinstance(physically_measured, bool) or physically_measured:
            errors.append(
                f"{label}: 'physically_measured' must be false in this host-only source-level manifest"
            )

        # Classification rules: evidence class decides what may enter board code.
        if classification == "UNKNOWN":
            if value is not None and value != "UNKNOWN":
                errors.append(
                    f"{label}: UNKNOWN record has concrete value {value!r}; UNKNOWN values must be null or \"UNKNOWN\""
                )
            if safe:
                errors.append(
                    f"{label}: UNKNOWN record cannot be marked safe_for_implementation=true"
                )
            if tokens:
                errors.append(f"{label}: UNKNOWN record cannot authorize implementation tokens")
        elif classification == "INFERRED":
            if safe:
                errors.append(
                    f"{label}: INFERRED record cannot be marked safe_for_implementation=true"
                )
            if tokens:
                errors.append(f"{label}: INFERRED record cannot authorize implementation tokens")
            if isinstance(value, str) and (HEX_RE.search(value) or CONFIG_RE.match(value)):
                errors.append(
                    f"{label}: INFERRED value {value!r} is a concrete register/config literal; inferred values cannot be implemented"
                )
        elif classification == "VERIFIED" and safe:
            if not _is_nonempty_str(value) or value == "UNKNOWN":
                errors.append(
                    f"{label}: safe_for_implementation=true needs a concrete verified 'value'"
                )
            if not tokens:
                errors.append(
                    f"{label}: safe_for_implementation=true must list the exact 'implementation_tokens' it authorizes"
                )

        # Registered donor values cannot be laundered through an evidence record.
        candidates = list(tokens)
        if isinstance(value, str):
            candidates.append(value)
        for token in candidates:
            if token in prohibited_tokens:
                errors.append(
                    f"{label}: value/token {token!r} is a registered prohibited donor value ({prohibited_tokens[token]})"
                )

        if safe and isinstance(rid, str) and rid in seen_ids and classification == "VERIFIED":
            for token in tokens:
                authorized_tokens[token] = rid

    if errors:
        raise GateError(errors)
    return {
        "evidence": {r["id"]: r for r in records},
        "prohibited_tokens": prohibited_tokens,
        "authorized_tokens": authorized_tokens,
    }


def scan_files(paths, validated):
    """Literal token check for candidate files. Returns a list of errors."""
    errors = []
    prohibited_tokens = validated["prohibited_tokens"]
    authorized_tokens = validated["authorized_tokens"]

    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            errors.append(f"scan: file not found: {path}")
            continue
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"scan: cannot read {path}: {exc}")
            continue

        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith(COMMENT_PREFIXES):
                continue

            # Donor values are exact literal substrings of the raw line.
            for token, pid in sorted(prohibited_tokens.items()):
                if token in line:
                    errors.append(
                        f"{path}:{lineno}: prohibited donor value {token!r} ({pid}); no M30 evidence authorizes it"
                    )

            tokens = []
            match = CONFIG_RE.match(line)
            if match and HEX_RE.search(match.group(2)):
                # Only config assignments carrying a numeric/address literal
                # are treated as hardware values. Boolean and plain-text
                # framework selections are checked against prohibitions via
                # the literal substring rule above, not as memory values.
                tokens.append(f"{match.group(1)}={match.group(2).strip()}")
            tokens.extend(HEX_RE.findall(line))
            for token in dict.fromkeys(tokens):
                if token in prohibited_tokens:
                    continue  # already reported above
                if token in authorized_tokens:
                    continue
                errors.append(
                    f"{path}:{lineno}: unregistered value {token!r}: no evidence record with "
                    "safe_for_implementation=true authorizes this literal token"
                )
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Offline M30 hardware evidence gate (no phone, no network, no source fetch)."
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help=f"evidence manifest to validate (default: {DEFAULT_MANIFEST})",
    )
    parser.add_argument(
        "--scan",
        type=Path,
        action="append",
        default=[],
        metavar="FILE",
        help="candidate board-code file to scan for unregistered/prohibited literals (repeatable)",
    )
    args = parser.parse_args(argv)

    errors = []
    try:
        data = load_manifest(args.manifest)
        validated = validate(data, args.manifest)
    except GateError as exc:
        errors.extend(exc.errors)
    else:
        errors.extend(scan_files(args.scan, validated))

    if errors:
        for error in errors:
            print(f"verify-m30-evidence: ERROR: {error}", file=sys.stderr)
        print(
            f"verify-m30-evidence: FAIL ({len(errors)} error(s)); no value was promoted to verified",
            file=sys.stderr,
        )
        return 1

    count = len(validated["evidence"])
    print(
        f"verify-m30-evidence: PASS (manifest {args.manifest}: {count} evidence record(s), "
        f"{len(validated['prohibited_tokens'])} registered prohibition(s); "
        f"{len(args.scan)} candidate file(s) scanned; no hardware verification)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
