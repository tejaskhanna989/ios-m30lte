# 2026-12-19 peer-sampling capture (10 s interval)

- BOOT `d3735784...` (a5log=1, sweetsample=lsd,SpringBoard,containermanager,usermanagerd,installd,launchd).
- 21 samples; containermanagerd and usermanagerd sampled alongside lsd/SpringBoard.
- Purpose: identify which peer daemon lsd's seeding depends on.
