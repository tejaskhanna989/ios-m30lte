# v103 — read-only forensic comparison: accepted v68 boot vs v102 reproduction

No device write, flash, reboot or partition modification. Raw evidence and an
aligned machine-readable comparison are preserved in
`validation/physical-boot-test/20261130-v102-forensics/`.

## 1. Evidence and hashes

| capture | raw pmsg | decoded | records |
|---|---|---|---|
| accepted v68 lockscreen boot (2026-11-25) | `7918d7b8c59dbc51cc2f962e2a065e44122961b5056b6fc8a8098c65c0b26128` | `3da57fd2ef6d6669cfcb3b2805b8382d13aaa2a697179ecce31962a443c36b2a` | 151 |
| v102 pristine-repro boot (2026-11-30) | `076d7f125594c061f607b4713f94aa722e607e523a7401ef5f98a04f9cc950ca` | `21c423849d115467b2ce4c687968558db8a145e2f1a8ed5f36e273ab9a3db45c` | 162 |

Both raw rings are 16,372 B. `aligned-comparison.json` SHA-256
`b696629d586f8e4846322469c6c2ee13110ae9847c1ae497cac37450c4a9589b`.
Field meanings are from patch `0442-m30-framebuffer-commit-diag.patch`: `v` =
vsync count, `sw` = `fSwapCalls`, `pr` = `fPresentCalls`, `copied` =
`fPresentBytes`, `skip` = `fPresentSkips`, `ticks` = flush ticks.

## 2. Boot image and arguments — verified identical

Accepted boot: BOOT `629843b5...8c50`, read back after flash; kernel
`b5e3b704...16c163f83`, payload `5a4fc4b7...b060`. v102 reproduction: BOOT p12
read back before and after restore, both `629843b5...8c50`; the manifest is the
same file. Payload cmdline in both:
`debug=0xc serial=3 cpus=6 keepsyms=1 maxmem=292 rd=emmcroot0 emmcroot=USERDATA emmcprobe=1 emmcwrite=1 a5fb_noconsole=1 a5fb_keep_on=1`.
No runtime boot-argument line survived in either pstore. Both boots used the
same complete USERDATA image `5f2e2aa6...699b5` (v102 full readback verified).

## 3. Aligning by boot phase — earliest observable divergence

The accepted ring wrapped: it survives only from `done #4` onward, at
`v=15600..97800`. The reproduction ring survives from `v=3000..16200`.
The only overlapping telemetry is `v=15600` and `v=16200`:

| v | accepted sw/pr/copied/skip | repro sw/pr/copied/skip |
|---|---|---|
| 15600 | 6 / 4 / 30,326,400 / 13 | 5 / 4 / 40,435,200 / 12 |
| 16200 | 6 / 4 / 30,326,400 / 13 | 5 / 4 / 40,435,200 / 12 |

**Earliest observable divergence: by `v=15600`, the accepted boot had made one
more framebuffer swap call (6 vs 5), one fewer accumulated present-byte count
(30,326,400 vs 40,435,200) and one more skip (13 vs 12), with the same present
count (4).** Because the accepted ring lost earlier records, the true onset
cannot be determined; it is only bounded to `v <= 15600`.

Both boots' `done #4` records are identical (`copied=10,108,800`), so the
per-present copy size is **not** different. The difference is in swap/present
ordering and accumulation, not framebuffer geometry.

Final state: accepted `v=97800 sw=11 pr=8 copied=70,761,600 skip=25`;
reproduction `v=16200 sw=5 pr=4 copied=40,435,200 skip=12`, unchanged through
the end of the ring with `dirty=0`. (The prompt's 70,716,600 figure differs from
the preserved pstore value 70,761,600; the latter is authoritative.)

## 4. IRT and code-signing counters

Reproduction: six `M30 IRT: patched` records, `final state=3`,
`off=0xa432d84`, `sym=0x1e1d3ad84`, `ls=0x4000`, `sc=42 si=26`, counters
progressing `csblk 3006 -> 4086`, `csfail 4 -> 8`, `csvok 30960 -> 37853`,
`cfa 1 -> 3`, `cfi 3 -> 5`, `hb 1/2/4/5`; `nlist_cnt` alternates 8,705,811 and
0 (symbol table found on some validation paths). 28 `cs_invalid_page` records,
all `final status 0x22000000, allowing (remove VALID) page`.

Accepted boot: **zero** surviving IRT records and zero `cs_invalid_page`
records; its ring was overwritten by ~27 minutes of periodic heartbeats. No
earlier accepted capture with these counters exists. Therefore **IRT/CS
counters cannot be compared**; any claim that they diverged is unsupported.

## 5. Service/presentation records

Reproduction only: `M30 UI: sb=27 bb=57 reason=none`, `SWEET FB: display on`,
multiple `SWEET FB`/`SWEET SURF` backboardd calls, one surface create
`1080x2340 fmt 0x42475241 bpe 4 size 10186752`, `CRASH identityservices[53]`
and `[116]` (`sig 5 code 0x600000001`), `CRASH iconservicesagen[112]` (`sig 6`).
Accepted only: three `SBERR objc[27]` duplicate-class warnings at `v=24000`.
These are non-fatal, and their absence in the reproduction window is not proof
SpringBoard never launched. No fatal lock/FrontBoard record survives in either
capture, so the terminal owner remains unknown.

## 6. State outside BOOT and USERDATA — inventory

Verified from existing logs / read-only inspection:
- **pstore/ramoops:** same 16,372 B ring, different content/hash. Accepted was
  pulled after ~25 min and wrapped; reproduction after a stalled ~10 min boot.
  This is a consequence of runtime duration, not a proven cause.
- **MISC/BCB:** read-only 4,096 B dump SHA
  `ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca`, no
  strings (no recovery command). The 2026-11-29 assessment also recorded MISC
  BCB zero. No verified difference.
- **SYSTEM p20 / RECOVERY p13:** all recorded physical sessions wrote only
  BOOT p12 and USERDATA p28; no write to p20/p13 is recorded. No verified
  difference.
- **Bootloader/serial:** `M305FDDU8CVK1`, `320081735bb166a3` in both. Equal.

Unverified hypotheses (no direct evidence): NVRAM/bootloader runtime state,
panel/DDIC state, ASLR slide differences (repro CRASH records show slide
`0x2f778000`; no comparable accepted value), and any other partition content
not explicitly written.

## 7. Unresolved questions

1. When before `v=15600` the swap/present divergence began (accepted early
   records are gone).
2. Whether IRT/CS counters differed (no accepted records survive).
3. What causes the extra swap call in the accepted boot and whether it is a
   cause or a consequence of SpringBoard composing a layer.
4. Whether anything outside BOOT/USERDATA changed (NVRAM/panel state) — no
   preserved measurement.

## 8. One recommended next step (read-only, no device required)

Symbolicate the two surviving reproduction CRASH backtraces with the pinned
20H392 companion: `identityservices` pc `0x1bd8c6b7c` / lr `0x1bd8c6b7c` and
`iconservicesagen` pc `0x1f1d8f198` / lr `0x20131e5f8` (reported slide
`0x2f778000`). Determine whether either lies on the LaunchServices/activation
critical path. This uses existing evidence only and can reject or promote the
daemon-crash hypothesis without another physical boot or a kernel patch.
