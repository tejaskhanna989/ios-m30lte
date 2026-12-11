#!/usr/bin/env python3
import json
import sys
from pathlib import Path

REQUIRED_ANCHORS = {
    "ANDROID!",
    "boot.img",
    "recovery.img",
    "kernel size = 0x%x, ramdisk size = 0x%x",
    "Invalid DTB length",
    "loading boot image from %d..",
    "Starting kernel",
    "Verify_Signature_With_Signingtype",
    "pit_check_signature",
    "pit_check_system_signature",
}
REQUIRED_SIG = {
    "Verify_Signature_With_Signingtype",
    "pit_check_signature",
    "pit_check_system_signature",
}


def main():
    if len(sys.argv) != 2:
        print("usage: validate_evidence.py <sboot_evidence.json>", file=sys.stderr)
        return 2
    p = Path(sys.argv[1])
    data = json.loads(p.read_text())
    assert data.get("schema") == "m30-sboot-ghidra-evidence-v1"
    assert data.get("language") == "AARCH64:LE:64:v8A"
    anchors = {a["string"]: a for a in data.get("anchors", [])}
    missing = REQUIRED_ANCHORS - set(anchors)
    assert not missing, f"missing anchors: {missing}"
    for name in REQUIRED_ANCHORS:
        a = anchors[name]
        assert a.get("found") is True, f"anchor not found: {name}"
        assert isinstance(a.get("fileOffset"), str) and a["fileOffset"].startswith("0x")
    sigs = {s["nameHint"]: s for s in data.get("signatureFunctions", [])}
    missing = REQUIRED_SIG - set(sigs)
    assert not missing, f"missing signature functions: {missing}"
    # must be present as symbols/strings; function resolution may be partial but must be reported
    for name in REQUIRED_SIG:
        s = sigs[name]
        assert "found" in s
        assert s.get("stringOffset", "0x0").startswith("0x")
    handoff = data.get("handoffAnchor")
    assert handoff and handoff.get("nameHint") == "Starting kernel"
    icf = data.get("indirectControlFlow")
    assert isinstance(icf.get("blrCount"), int)
    assert isinstance(icf.get("brCount"), int)
    print("evidence json valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
