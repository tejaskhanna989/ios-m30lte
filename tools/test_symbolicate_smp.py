#!/usr/bin/env python3
"""Regression checks for per-process SMP slide parsing."""
from pathlib import Path

from symbolicate_smp import critical_frames, extract_frames


def main() -> None:
    decoded = """\
[1] XNU: SMP lsd[101] slide 0x49914000 mh 0x100e20000
[2] XNU: SMP lsd t0 pc 0x20bf24fac lr 0x1d744c508 sp 0x16efdda30 bt 0x1d744cb64 0x1e5e904bc
[3] XNU: SMP SpringBoard[26] slide 0x18ac8000 mh 0x1009e8000
[4] XNU: SMP SpringBoard t0 pc 0x1db0d9030 lr 0x1db0eab18 sp 0x16fa46b80 bt 0x1bb13fa4c 0x0
[5] XNU: SMP other t0 pc 0x1d0000000
"""
    frames = extract_frames(decoded)
    got = [(f["process"], f["frame"], f["unslid"]) for f in frames]
    expected = [
        ("lsd", "pc", 0x20BF24FAC - 0x49914000),
        ("lsd", "lr", 0x1D744C508 - 0x49914000),
        ("lsd", "bt0", 0x1D744CB64 - 0x49914000),
        ("lsd", "bt1", 0x1E5E904BC - 0x49914000),
        ("SpringBoard", "pc", 0x1DB0D9030 - 0x18AC8000),
        ("SpringBoard", "lr", 0x1DB0EAB18 - 0x18AC8000),
        ("SpringBoard", "bt0", 0x1BB13FA4C - 0x18AC8000),
    ]
    assert got == expected, (got, expected)
    assert all(frame["address"] >= frame["slide"] for frame in frames)
    print(f"PASS: {len(frames)} frames use their process-specific slides")

    root = Path(__file__).resolve().parent.parent
    archived = {
        "20261217-diag": 0x18AC8000,
        "20261217-logoonly": 0x49914000,
    }
    for capture, expected_slide in archived.items():
        path = root / "validation/physical-boot-test" / capture / "decoded.txt"
        capture_frames = extract_frames(path.read_text(errors="replace"))
        slides = {int(frame["slide"]) for frame in capture_frames}
        assert slides == {expected_slide}, (capture, slides)
        assert capture_frames, f"{capture}: no SMP frames parsed"
        selected = critical_frames(capture_frames)
        assert selected, f"{capture}: no lsd/SpringBoard t0 frames"
        assert all(
            frame["process"] == "lsd"
            or (frame["process"] == "SpringBoard" and frame["thread"] == 0)
            for frame in selected
        )
        print(
            f"PASS: {capture} parses {len(capture_frames)} frames and keeps "
            f"{len(selected)} lsd/SpringBoard diagnostic frames with slide "
            f"{expected_slide:#x}"
        )


if __name__ == "__main__":
    main()
