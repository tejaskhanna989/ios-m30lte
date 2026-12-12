#!/usr/bin/env python3
"""Validate bounded evidence exported by ExportSbootEvidence.java.

This validator is intentionally strict about the known-required anchors and
the pinned architecture, but tolerant of unresolved function boundaries. It
does not promote any evidence record; promotion is a separate, human-reviewed
step against the evidence manifest.
"""
import json
import sys
from pathlib import Path

REQUIRED_ANCHORS = {
    "ANDROID!",
    "boot.img",
    "recovery.img",
    "kernel size = 0x%x, ramdisk size = 0x%x",
    "Invalid DT LENGTH!",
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
    assert data.get("schema") == "m30-sboot-ghidra-evidence-v1", "unexpected evidence schema"
    assert data.get("language") == "AARCH64:LE:64:v8A", f"unexpected language: {data.get('language')}"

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
    for name in REQUIRED_SIG:
        s = sigs[name]
        assert "found" in s
        assert isinstance(s.get("stringOffset"), str) and s["stringOffset"].startswith("0x")

    entry = data.get("entryInstructions")
    assert isinstance(entry, list) and entry, "entryInstructions missing or empty"
    for ins in entry[:3]:
        assert isinstance(ins, dict)
        assert isinstance(ins.get("offset"), str) and ins["offset"].startswith("0x")
        assert isinstance(ins.get("instruction"), str) and ins["instruction"]

    assert isinstance(data.get("handoffWindow"), list), "handoffWindow missing"
    assert isinstance(data.get("optionalAnchors"), list), "optionalAnchors missing"
    assert "handoffLastInstruction" in data, "handoffLastInstruction missing"
    assert "handoffFunction" in data, "handoffFunction missing"

    aw = data.get("anchorWindows")
    assert isinstance(aw, dict) and "ANDROID!" in aw, "anchorWindows missing ANDROID! entry"
    assert aw["ANDROID!"].get("found") is True, "anchorWindows ANDROID! not found"

    assert isinstance(data.get("cryptoConstantSites"), dict), "cryptoConstantSites missing"

    assert isinstance(data.get("cryptoTableXrefs"), dict), "cryptoTableXrefs missing"
    hcd = data.get("handoffCalleesDeep")
    assert isinstance(hcd, dict) and isinstance(hcd.get("functions"), list), "handoffCalleesDeep missing"

    assert isinstance(data.get("gotSlotXrefs"), dict), "gotSlotXrefs missing"

    assert isinstance(data.get("tablePageSites"), dict), "tablePageSites missing"
    assert isinstance(data.get("gotPageSites"), dict), "gotPageSites missing"

    assert isinstance(data.get("gotRelativeReconstruction"), dict), "gotRelativeReconstruction missing"

    assert isinstance(data.get("pointerTableScan"), dict), "pointerTableScan missing"

    assert isinstance(data.get("entryRefScan"), dict), "entryRefScan missing"

    assert isinstance(data.get("slotRelativeScan"), dict), "slotRelativeScan missing"

    icf = data.get("indirectControlFlow")
    assert isinstance(icf, dict), "indirectControlFlow missing"
    assert isinstance(icf.get("blrCount"), int)
    assert isinstance(icf.get("brCount"), int)
    assert isinstance(icf.get("retCount"), int)

    found_optional = [a["string"] for a in data["optionalAnchors"] if a.get("found") is True]
    print("evidence json valid")
    print(f"entryInstructions={len(entry)}")
    print(f"handoffWindow={len(data['handoffWindow'])}")
    print(f"signatureFunctions={len(sigs)}")
    print(f"optionalAnchorsFound={len(found_optional)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
