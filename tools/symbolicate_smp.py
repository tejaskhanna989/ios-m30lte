#!/usr/bin/env python3
"""Symbolicate archived M30 SMP traces with the matching 20H392 dyld cache.

Each SMP process header carries its own shared-region slide.  This parser
associates that slide with subsequent per-thread traces and rebases PC/LR/BT
addresses before asking ipsw to resolve them.  It deliberately does not infer
an image owner from nearby addresses or use a hard-coded slide.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

HEADER_RE = re.compile(
    r"\bSMP\s+([^\[\s]+)\[\d+\]\s+slide\s+(0x[0-9a-fA-F]+)\b"
)
THREAD_RE = re.compile(r"\bSMP\s+([^\s]+)\s+t(\d+)\s+")
PC_LR_RE = re.compile(r"\b(pc|lr)\s+(0x[0-9a-fA-F]+)\b")
BT_RE = re.compile(r"\bbt\s+(.*)$")
HEX_RE = re.compile(r"0x([0-9a-fA-F]+)")


def extract_frames(decoded: str) -> list[dict[str, str | int]]:
    """Return sampled code addresses rebased by the owning process slide."""
    slides: dict[str, int] = {}
    frames: list[dict[str, str | int]] = []
    for line in decoded.splitlines():
        header = HEADER_RE.search(line)
        if header:
            slides[header.group(1)] = int(header.group(2), 16)
            continue

        thread = THREAD_RE.search(line)
        if not thread:
            continue
        process, thread_id = thread.group(1), int(thread.group(2))
        slide = slides.get(process)
        if slide is None:
            continue

        values: list[tuple[str, int]] = [
            (match.group(1), int(match.group(2), 16))
            for match in PC_LR_RE.finditer(line)
        ]
        bt = BT_RE.search(line)
        if bt:
            values.extend(
                (f"bt{index}", int(value, 16))
                for index, value in enumerate(HEX_RE.findall(bt.group(1)))
            )

        for frame, address in values:
            # Ignore null/truncated records and stack pointers; only code
            # addresses in the user address space are useful to dyld a2s.
            if address < 0x100000000 or address < slide:
                continue
            frames.append({
                "process": process,
                "thread": thread_id,
                "frame": frame,
                "address": address,
                "slide": slide,
                "unslid": address - slide,
            })
    return frames


def critical_frames(frames: list[dict[str, str | int]]) -> list[dict[str, str | int]]:
    """Keep every sampled lsd thread and SpringBoard's primary thread."""
    return [
        frame
        for frame in frames
        if frame["process"] == "lsd"
        or (frame["process"] == "SpringBoard" and frame["thread"] == 0)
    ]


def symbolicate(frames: list[dict], ipsw: str, cache: str) -> list[dict]:
    """Resolve each unique unslid address with ipsw dyld a2s."""
    results: dict[int, dict[str, str | int]] = {}
    for address in sorted({int(frame["unslid"]) for frame in frames}):
        proc = subprocess.run(
            [
                ipsw,
                "dyld",
                "a2s",
                "--image",
                cache,
                hex(address),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        results[address] = {
            "unslid": hex(address),
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        }
    return [
        {**frame, "symbolication": results[int(frame["unslid"])]}
        for frame in frames
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path)
    parser.add_argument("--ipsw", required=True, help="path to pinned ipsw CLI")
    parser.add_argument("--cache", required=True, help="20H392 arm64 dyld cache base")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--critical-threads",
        action="store_true",
        help="include all lsd threads and SpringBoard t0",
    )
    args = parser.parse_args()

    frames = extract_frames(args.decoded.read_text(errors="replace"))
    if args.critical_threads:
        frames = critical_frames(frames)
    if not frames:
        parser.error("no matching SMP code frames with process slides found")
    result = {
        "source": str(args.decoded),
        "cache": str(args.cache),
        "address_count": len({int(frame["unslid"]) for frame in frames}),
        "frames": symbolicate(frames, args.ipsw, args.cache),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        f"frames={len(frames)} unique_unslid={result['address_count']} "
        f"critical_threads={args.critical_threads}"
    )
    print(f"output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
