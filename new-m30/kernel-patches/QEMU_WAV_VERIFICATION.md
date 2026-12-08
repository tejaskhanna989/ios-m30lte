# QEMU WAV output finalization

Pinned QEMU `wav` backend creates a valid RIFF/WAVE container + sample data but
can leave `RIFF` length at byte 4 + `data` length at byte 40 as zero when QEMU
is stopped. `hakios-qemu-wav-finalize.patch` applies to pinned HakiOS
`tools/qemu-kernel.sh`. On `EXIT`, after QEMU is stopped + waited + sample
output has been flushed, it fills **only** those two standard length fields for
an existing WAV `RIFF` + `WAVE` + `data` output. No samples + no audio test +
no kernel source are changed. `bash -n` passes + patch application + output
matching pass.

## Actual check

Pinned `qemu-kernel.sh`, QEMU `virtio-sound-device`, `virtio-sound`, QEMU WAV,
pinned `workbench/tone_in_wav.py`, real `tone 440 1`, QEMU 11.1.3:

- Before: valid samples + nonzero output + `RIFF`/`data` sizes zero;
  `tone_in_wav: not a WAVE file`.
- Kernel serial: `1.00 s written`, `1.00 s sound`, peak 24%; no panic.
- Copy diagnostic + correcting only `RIFF` + `data` fields lets pinned checker
  report `439.5 Hz for 1.00 s (asked: 440 Hz)`.
- With this QEMU patch, real custom `tone 440 1` + pinned checker reports
  **`439.5 Hz for 1.00 s (asked: 440 Hz)`, PASS**. `RIFF` size `176436`,
  `data` size `176400`, file size `176444`, output `439.5 Hz`, duration `1.00`.
- Pinned `workbench/qemu_helpers_test.py` checker tests PASS separately.
- Full QEMU test status is recorded separately + not rewritten.

QEMU-only generic `BCM2837` / `qemu-virt`; **not** Qualcomm-free kernel claim
+ **not** M30. No artifact committed + no physical testing.
