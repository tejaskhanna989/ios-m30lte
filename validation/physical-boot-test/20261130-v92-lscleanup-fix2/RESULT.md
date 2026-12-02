# v92 LS first-boot cleanup fix — physical result: FAILED

Candidate BOOT SHA-256 `404fadd2b8c4adf0a023aacc9d72efabef59daf300957c07a53a2b881164f809`,
CI kernel run 46360216735, packaging run 46361806366. Patch 0432 was recorded
`applied` in the kernel manifest and build log. BOOT p12 flashed with Heimdall,
single reboot at 05:49:01Z. Device returned in TWRP after ~15 min; screen was
still Apple logo (operator report). No lockscreen.

Pstore SHA-256 `16ac6d99bf732453cc0df7775523f30092bc09db4e83e7f30b0fc5e47c1d0f2d`,
144 records. `M30 LSCLEANUP` count **0** — the correction never fired. Sampler
captured SpringBoard and lsd (no activation process). FB reached 4 presents /
40,435,200 B, all `dirty=0`; no SBERR/FrontBoard record.

Conclusion: the exact 12-byte signature was not present in any validated page
visible to `vm_page_validate_cs_mapped_slow()` — likely the live code is served
from the cryptex/clone path with different bytes or offset. The build is valid
but the correction did not apply at runtime. No further speculative patch will
be attempted from this evidence. Remaining blocker: runtime mapping of the
LaunchServices first-boot cleanup function in the live cache.
