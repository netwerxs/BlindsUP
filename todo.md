# BlindsUP — todo

## Payout / tournament structure

- [x] Define the rebuy cutoff (level or clock time) and record it in `PAYOUT.md` — _added 2026-09-09, done 2026-09-09: rebuy period is levels 1–5 + the break; freezeout from level 6 (600/1200)_

## Look and feel

- [x] Review current CSS and propose concrete modernization changes (within or challenging the existing dark/high-contrast/no-blur-on-numerals constraint from CLAUDE.md), then implement in `index.html` — _added 2026-09-12, done 2026-09-12: felt/announce depth, button/card press feedback, cherrywood highlight, richer accent/danger colors_

## Sync (device handoff)

- [x] Decide whether to restore or remove Sync — _added 2026-09-12, done 2026-09-18: removed `pendingSync`/`startSynced()` entirely (dead code — nothing generated the `?lv=&t=` link since the old Lock-button/QR mechanism was removed)_

## Music volume slider

- [x] Install the helper on UBNT-NUC — _added 2026-12-12, done 2026-12-12_
- [ ] With music playing, check `blindsup-volume.py --list` shows it as `music` and the slider leaves timer sounds full — _added 2026-12-12_

- [x] UBNT-NUC: update the helper for the half-volume fade (v1.316) — _added and done 2026-12-13_

- [x] Remove all music ducking/fading around level changes, for a flat level baseline — _added and done 2026-12-14_
- [ ] Tune the sound and fade timing from that baseline — _added 2026-12-14; so far: clacks 20% quieter; fade to 60% from 3s before the jingle, 5s down, 8s up_
- [x] UBNT-NUC: update the helper to drop the unused fade code — _added and done 2026-12-14_

- [x] Pick one of the 50 jingles in `jingles/jingles.mp3` (rebuild: `python jingles/build.py`, needs `pip install lameenc`) and put it in `playAlarm()` in place of the lick + bells, with its gain from `jingles/gains.json` — _added 2026-12-14_ — superseded 2026-12-17: level changes play the Santa video instead

- [ ] Like button: run Game > Update on both machines and check the heart shows and fills (the like itself was tested on murray) — _added 2026-12-21_

## Reliability (from the 2026-10-31 council review)

- [x] Persist game state to localStorage and restore it paused on load — _added 2026-10-31, done 2026-10-31_
- [ ] Global error guard (`onerror`/`unhandledrejection`) so a sound failure can never stop `scheduleTick` — _added 2026-10-31_
- [ ] Fuzz-test the payout math (payouts + house = gross, multiples of $5, percentages sum to 100, break plans cover shortfalls, bad/tiny inputs) — _added 2026-10-31_
- [ ] Show a "payouts + house = pool" check line on the Payout screen — _added 2026-10-31_
- [ ] Create RUNBOOK.md: pre-game checklist, host instructions, don't update mid-game — _added 2026-10-31_

- [ ] Song/level alignment (2026-12-18): new rules (jump at 25%, hold next song when under 45s left, lock colours yellow/green/blue) tested with a simulated player and `Pause`/`Next` on murray; still to watch at a real level change. blindsup needs the helper update (background watcher was started; re-run the RUNBOOK helper update if it did not finish).

- [x] (2026-12-19) blindsup + murray: screen blanking restored to 5 min (undid "never sleep").
- [ ] Level-change fade (30% over 9s across level up, then skip): update the helper on both Ubuntu machines and listen at a real level change — _added 2026-12-22_
