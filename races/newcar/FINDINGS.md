# S14y12: new car WL_FPV_CAR_99477506, lap of 2026-12-21 11:15 (s14y10, trim -11, cap 30 %)

Data (local): `20261221_111534/lap_s14y10`, phone `races/20261221_111545.mp4`. Video time v = telemetry time + ~1.85 s (by the first motion, ~0.2 s).
Only this lap was driven; `s14y10_hold19` was skipped.

| v (s) | where | what happened |
|---|---|---|
| 3-15 | lap 1 | U1 exit touches the outer line (10.0-10.4), then left bend 1 is overshot: across the right line, stops beside the lane (13.1), put back by hand |
| 22-25 | lap 1, U2 | passes without a stop, runs wide over the outer line at the board edge (24.2-24.8), comes back by itself |
| 27-49 | lap 2 | a whole lap by itself, ~21 s, no stop |
| 56-59 | lap 3 | after U1 it goes straight on at left bend 1, across the next lane and off the board (58.9) |

**Common cause of exits 1 and 3: the detector gives a solid line the wrong side** (replay, `hold_why.py`; `side_swap.jpg`).
- Exit 1: f204-f213 the lane's thick LEFT line is read as RIGHT although the dashes are in view on its right. The centre is put on the wrong side, the
  read is not trusted, the right hold runs on to f221. The car is turned well past the lane's direction; then full left (R ~16 cm) for 2 s cannot make it.
- Exit 3: f1342-f1347 the lane's RIGHT line is read correctly; the last dash leaves the picture, and from f1348 the same line is read as LEFT.
  The "centre" is then the neighbour lane, live e_far ~0 -> wheel ~50, then a right hold: straight across.
- **Not the cause:** the s14y10 reach guards (`reach_ab.py`: same release frame without them in exits 1 and 3; in exit 1 they stopped an early wrong left).
  Trim not proven either way: left bend 1 passed 2 of 2 without it (block 3), 1 of 3 with it; same detector error possible in both.
- Replay is open loop and matches the live wheel within 5 in 1053 of 1401 frames; the live log shows the same releases (f221, f1354) and the same wrong lane (lat +1.1).

**Ideas:** (a) dashes right of a solid line make it the left edge, and the other way round; (b) a line followed from frame to frame keeps its side
(the user's edge rule, S14y10 step 3). (a) fits exit 1, (b) exit 3. Do not raise the hold speed first: in exit 1 a faster hold turns further past the lane.

## Second review, 2026-12-21 (corrects the cause above; prototype `side_proto.py`, open-loop replay)
- **The wrong side alone does not separate the exits from the good lap.** In the good lap (f816-f831) the same thick LEFT line is read as RIGHT too. What differs is
  how long the right hold runs on after the dashes are read again (live): good 0.20 s, exit 1 0.33 s, exit 3 0.47 s.
- **Exit 1:** the detector finds the right dashes from f204, but `dash_solid_guard` (S14v, `_cut_solid_links`) refuses them as a chain start until f212, because the solid
  line lies between the car and them. Same in the good lap (f824-f829) and before exit 3 (f1328-f1331).
- **Exit 3:** live, f1348-f1353 is a LEFT hold, the correct way (the "right hold" above was the replay). It ends at f1354 on the neighbour lane: lat -0.42 -> +1.19,
  filter width 296 -> 468 px. The dash rule alone would confirm the wrong side there (8 frames in a row): a piece of the neighbour's solid line passes as a dash.
- **An edge-only centre is tier 1 and never ends a hold** (`EdgeTracker._trusted`), so a remembered side alone cannot steer the car.
- Prototype, release frame old -> new in the replay: exit 1 f221 -> f212, good lap f840 -> f830, exit 3 f1336 -> f1333 (live f1343), and no re-lock on the neighbour lane.
  Drives 134620 / 135125: 7 / 15 frames differ; 135457, 164301, 225805: none. **Open: 233935 f1600-f1639 holds left where the old replay turns right.**
- Rejected: a width gate on every frame (135457 stop 235 -> 324, 135125 hold 330 -> 399, white 164301 hold 45 -> 62).

## Implemented, 2026-12-21 evening: the end of a hold (two keys, off by default, on in `s14y10` only)
- **`hold_start_votes` 2** (detector, `_hold_starts`): during a hold a dash refused by `dash_solid_guard` may start a chain when it lies on the turn side of the
  nearest solid line, 0.6-1.4 lanes from it, parallel (cos >= 0.8), half length 0.10-0.40 lanes, Z <= 1.5, on 2 of the last 3 frames.
- **`hold_width_ratio` 1.33** (edge tracker, `_beyond_reach`): during a hold a read with |lat| >= 0.8 on the side opposite the turn and a lane > 1.33 x the stable
  width neither ends the hold nor votes. It is for holds only: a STOPPED car may still re-lock on the neighbour lane, as before.
- **Stable width** = median of the last 60 trusted frames, without those < 0.75 or > 1.33 x it. A plain median went from 235 to 390 px in this drive.
  Checked on 8 drives: 12-26 % of the frames are left out, at most 72 in a row, and it never stuck on a wrong value.
- **Replay (open loop), hold end old -> new:** exit 1 f221 -> **f212**, good lap f840 -> **f830**, exit 3 f1336 -> **f1333**, no re-lock on the neighbour lane after f1348.

| hold in a U (`u_table.py`) | whole hold, old -> new | first dash after | from the dash to the end, old -> new | live: whole / after the dash |
|---|---|---|---|---|
| U1 lap 1 (exit 1), f181 | 1.60 -> 1.27 s | 0.97 s | 0.63 -> 0.30 s | 1.53 / 0.63 s |
| U2 lap 1, f525 | 2.00 (stop) -> 1.93 s (no stop) | 1.70 s | 0.30 -> 0.23 s | another hold live |
| U1 lap 2 (good lap), f801 | 1.57 -> 1.17 s | 0.94 s | 0.63 -> 0.23 s | 1.33 / 0.43 s |
| U2 lap 2, f990 / f1034 / f1054 | 0.90 / 0.50 / 0.93 s, unchanged | none seen | - | 0.83 / 0.43 / 0.20 s |
| U1 lap 3 (exit 3), f1306 | 1.20 -> 1.10 s | 0.90 s | 0.30 -> 0.20 s | 1.50 / 0.60 s |

- What is left after the first dash is the 2-of-3 vote plus the 3 trusted frames; the ~0.9 s before it is the dashes being out of the picture.
- **Drives of 2026-12-14:** 134620 hold 301 -> 298, stop 99 -> 95 (a 4-frame stop in a U gone); 135125 hold 330 -> 323; 135457 identical. No hold is longer.
- **Keys off:** 40 replays (5 profiles x 8 drives, 64 645 frames) are identical to the code before the change, every number.
- **233935 f1600-f1639, cause found, not changed:** at f1577 rule 1 lets in the lane's TRUE dashes one frame earlier, so the filter width becomes 291 instead of
  317 px (stable: 269). The old right turn at f1600 came from a WRONG read: the lane's solid black line, broken up by motion blur, taken for the dashes; it
  happened to run to the right. With the other width two of those reads fail the detector and the vote is missed. Live, the car held LEFT there as well
  (f1583-f1614). Same hold / stop counts (203 / 47). Width +-5 % at f1570: old turns right in 27 of 31 replays, new in 0 of 31. Frames: `races/s14y10/ex_233935/`.
- **White matrix (`races/s14y10/matrix_hold_rules/`), s14y10 before -> after:** within the tolerance on all 15 recordings; hold down or equal on 14. Against the best of
  s14y2g / s14y9 there are two NEW exceptions, both just over the limit: 174552 stop 69 (limit 68.7; the car is in the hand, camera sideways) and 113432 tier 0 915
  (limit 918.7; rule 2 blocks locks on the floor beside the board, f1042, and on handwriting on the board, f1459). In 113432 the S14g6 / S14g8 cards had found both false.
  The five older ones stay: 225805 hold 180, 231738 stop 181, 094344 hold 478, 212528 stop 34 come from `dash_tail_half` (one key at a time,
  `older_exceptions.txt`), 113432 stop 94 from the reach guards + that key. In the frames looked at (212528, 231738) the car faces the floor.
- **S bends:** a hold got longer only off the board or on a false lock (094344 f788 a foot and the floor, 174552 f896 in the hand, 113432 f1042 / f1459 as above, f1835 at the
  board's edge, S14g7), and by one frame in 212528 and 204940. 152920, 164301, 175621, 225805: the same commands as before.
- **Sim gate 7 / 5 / 47** (before 7 / 6 / 47). **Pink sim, 24 seeds (200-223), first 60 s: exits 8 -> 9, stops 3 -> 5: no gain, perhaps slightly worse**; not paired
  seed by seed, so noise is not ruled out. Over 90 s: 13 exits, 6 stops, 100 of 114 laps clean, median 16.4 s.
- Cost: +1 ms per frame on average (21.4 -> 22.4 ms). Full pytest 683 passed.
- **Next: block 5** on the car (`newcar_block.ps1 -Block5`): does the car hold left bend 1 after U1, 3 passes or more, without an exit?

## Block 5, 2026-12-21 21:59: `s14y10` with the hold rules, 4 exits; the centre dashes are not seen on the top side
Data (local): `20261221_215836/lap_s14y10` (94.8 s, trim -11, full charge), phone `races/20261221_215858.mp4`; video time v = telemetry time + ~2 s.
**Another room** than the noon laps: a hall with rows of ceiling lamps, not the classroom.

| exit | telemetry | place | what happened |
|---|---|---|---|
| 1 | 5.5-12 s | top side, before U1 | dashes missed, the solid line on the right taken as the centre, hold right too early: cut across U1, then the side flipped to left; off at the right edge |
| 2 | 33.6-36 s | top side | same start; at 34.4 s the outer solid line on the left is taken as the centre, side flips to left; off at the top edge |
| 3 | 68.2-70 s | top side | the chain runs from a dash to a piece of the outer line, side flips to left; off at the top edge |
| 4 | 86.1-88 s | U2 entry | side left / right / left within 0.6 s; off at the right edge |

- **U turns:** U1 3 of 4, U2 2 of 3 (exits 1 and 4 are the misses); U2 at 58-60 s ran on the outer line. **Top side after the top-left corner: 0 of 3.**
- **Dashes missed** (`dash_ink.py`: clearly visible dashes with < 30 % of their pixels in the line mask), evening: 24 % of all; **top-left corner + top side 78 %**,
  left side 9 %, U1 to U2 17 %, U2 to the bottom-left corner 11 %. Noon: 0-1 %, and 0 % on the same top side.
- **Why:** there the dashes look grey, not black: 0.67 of the paper around them (noon 0.38). The ink threshold is 0.55 of the brightness of the whole picture. The car faces
  the lamps there and the same dashes look dark from other angles, so a reflection on the ink is the likely cause; not tested with the lamps off.
- **Not the hold rules:** the replay with both keys off gives the same mode and wheel in every frame.
- **On the board only, replay:** tier 0 83 % (noon 85 / 91 %), pass 62 % (67 / 81 %). Tier 0 hides the fault: a false centre on a solid line is tier 0 too.
- **A higher threshold for the whole picture is not the fix** (replay, `line_v_rel`): 0.62 helps on the top side (|lat| > 0.8 at exit 2: 42 -> 9 % of the frames) but the side still
  flips; 0.68 costs the noon lap 111534 tier 0 84 -> 72 %.

## Local ink threshold, 2026-12-21 evening (`line_local_rel` 0.75, on in `s14y10` only)
On a board of learnt hue a pixel is also line where V <= 0.75 x the median V of the paper around it (~84 px window). Replay (`dash_hit.py`,
the centre on a real dash): block 5 top-left corner + top side 65 -> 97 % of 186 frames; noon 111534 72 -> 75 %, 104548 87 -> 89 %, 14.12 laps
134620 89 -> 90 %, 135125 89 -> 88 %. White and blue boards: 0 frames differ (15 recordings; the rule needs a learnt board hue). +1.1 ms per frame.

## Block 6, 2026-12-21 22:56: `s14y10` with the local threshold, no exit that needed a hand
Data (local, never committed: people in the frames): `20261221_225601/lap_s14y10` (81.7 s, new car, trim -11, full charge, same hall as
block 5), phone `20261221_225601/overhead_20261221_225610.mp4` (copy of `races/20261221_225610.mp4`), images in `20261221_225601/problem_points/`.
**Common zero:** overhead time = telemetry time + 2.65 s, the same in every 15 s window (the car's heading in the overhead video against the
camera's yaw from image shift); a second review found the same 2.65 s by another method. 4 laps of about 18.5-20 s (overhead 4.9 / 23.4 / 43.5 / 62.2 / 79.0 s).

- **The top side is fixed:** the purple centre follows the real dashes there (block 5: 0 of 3 passes).
- **Two departures between the two U's, the car came back by itself.** Lap 2, overhead 30.2-31.4 s: on the inner solid line after the bottom-left U.
  Lap 3, overhead 52.6-53.4 s: on the right solid line of the vertical middle part. Both happen in holds of about 1 s at full lock (f666-689, f712-737,
  f1194-1220, f1228-1254) in which the lane is seen on many frames, but three trusted frames in a row never come.
  - Second review: lap 3 starts with a false lane that was trusted (f1180: dashes chained into a rising line, e_far -0.09 -> +3.42). The turn side is still
    right from the U before it, so the hold goes full right just before a left bend, the car leaves the bend pointing NE and the next left hold reaches the
    right line. In that hold 15 frames in a row (f1233-1247) are one-edge reads (tier 1, confidence 0.63-0.85), rejected only for being tier 1.
  - Lap 2 comes after 2.9 s of almost continuous right lock (f617-659, f666-689) out of the U; during f666-689 the confidence stays at 0.42.
  - Speed is not the cause: at full lock the turning radius does not depend on speed (16 only makes it take longer).
- **Zig-zag** (overhead 22-27 s): at 22-23 s a mild PD swing in pass (wheel 84 -> 32 -> 57). In the bottom-right corner (24-26 s) there are 6 holds of 3 frames
  (f530-579). Each started because one frame was not trusted (filter confidence just under 0.5, or filter tier 3 while the detector had tier 0) inside a
  bend, where the grace does not apply (last |e_far| >= `grace_ef_max` 0.8), so the hold went to full lock at once and needed 3 trusted frames to end.
  - The wheel was mostly near full lock already, so these holds mostly switch the speed between 28 and 16.
  - The visible left-right-left is f567-569: a full-right hold against a trusted lane on the left, then full left.
  - In the whole drive, 21 such holds of <= 4 frames (15 a minute; block 5: 22, noon 111534: 13).

### One fix tried overnight: `s14y10b` = `s14y10` + `grace_ef_max` 3.0 + `grace_side` (config only, no code change)
The S14x grace (keep the last trusted centre up to 3 frames; one trusted frame ends it) now also covers bends. `grace_side` makes a grace whose
last far centre lies opposite the turn steer straight, never the wrong way, which is the f567 case.
`s14y10` is unchanged, exactly as driven in block 6, so to undo it just use `s14y10`. Test: `app/tests/test_s14y10b_bend_grace.py`.

| check (open loop unless sim) | `s14y10` | `s14y10b` |
|---|---|---|
| replay 225601: holds / of them <= 4 frames / full-lock frames | 581 / 21 / 876 | 436 / 2 / 796 |
| replay, 7 other pink recordings: holds <= 4 frames | 99 | 17 |
| replay 225601: wheel jumps > 30 a minute | 39.2 | 36.3 |
| departure holds f712-737, f1194-1254 | full | 3 frames shorter |
| pink sim, 24 seeds x 60 s: exits / stops / clean laps | 20 / 6 / 91 | 17 / 1 / 99 |
| white / blue matrix (15 recordings, s14y10 vs s14y10b) | | 42-236 frames differ per recording; holds fewer in all 15, stops fewer or equal in 14, 204940 stops 102 -> 110 |
| pytest | | 698 passed |

- **Zig-zag:** the short full-lock holds are almost gone in replay, and the sim has fewer exits and stops. Whether the car stops zig-zagging can only be
  decided on the car: replay is open loop.
- **Departures: not fixed.** The fix shortens their holds by 3 frames only.
- **Sim against the car:** in the sim the local threshold itself costs exits (before it, `y10_off`: 13 exits / 6 stops / 100 clean laps; `s14y10`: 20 / 6 / 91,
  18 of them in the bottom-right U), while on the car block 6 had no exit that needed a hand. The sim's board has no lamp reflections.
- **Next hypothesis for the departures (not tried):**
  - (a) A trusted frame whose far centre jumps by more than ~2 lane widths from the last trusted frame is not trusted (f1180, maybe f660; a time-jump gate,
    not a per-frame width gate).
  - (b) During a hold, one-edge reads (tier 1) with confidence >= 0.7 and a steady lateral sign count toward ending it (f1228: about 0.6 s sooner).
  - (c) At the start of a hold, scale `hold_e` by the last trusted e_far when the sides agree, instead of always full lock.
  - And a separate question: why the local threshold costs exits in the sim's bottom-right U.

## S14y10c, 2026-12-22: three hypotheses for the two block 6 departures, one attempt, departures not fixed
Base `s14y10b`. Three edge_track keys, each off by default. **Removed again on 2026-12-22 (code, profile `s14y10c`, test, `-Block8`): no gain; only these numbers are kept.**
(a) `ef_jump` 2.0 (+ `ef_jump_s` 0.25): a read whose far centre jumps by more than 2 lane widths from a trusted frame at most 0.25 s old is not trusted;
(b) `hold_t1_conf` 0.7: in a hold, a one-edge read (filter and detector tier 1) with confidence >= 0.7 and the same lateral sign as the frame before counts as trusted;
(c) `hold_scale`: a hold on the same side as the last trusted far centre steers to that centre (at most `hold_e`), not full lock.
With the keys off, the replays are the same as before in every frame (225601: 2026 frames).

**Replay does not reproduce the trigger frames.** The replay reads the lossy `original.mp4`. In s14y10 the replay mode matches live in 1788 of 2026 frames, but at f1180
the replay filter rejects the read that live trusted. In f1233-1247 the replay filter confidence is 0.34-0.50 (live 0.67-0.85). So each rule was checked against the live log too:

| check | (a) `ef_jump` | (b) `hold_t1_conf` | (c) `hold_scale` | all three |
|---|---|---|---|---|
| live log, would fire at | f1180 (+0.20 -> +3.42), and on 13 jumps > 2 in 225601 alone (most are real U entries, e.g. f83 +0.08 -> +3.89, f533 +0.55 -> +3.67); 0-9 per drive in the other 13 pink logs | ends a hold at f1236 (0.6 s earlier), f1241, f1247; elsewhere 134620 f474, 135457 f2181, 203248 f1028 | f666 (last e_far +0.22: near-straight hold, not 0.9 s full right), f1228 (last e_far -0.15) | |
| replay 225601 / 215836, frames that differ from s14y10b | 57 / 40; holds 436 -> 469 / 506 -> 523: after a short dropout the next real read jumps, is refused, and a 4-5 frame hold follows | 0 / 0 | 17 / 84; full-lock frames 796 -> 750 / 932 -> 851 | |
| **pink sim, 24 seeds (200-223), exits / stops / clean laps** (s14y10b: 17 / 1 / 99) | 23 / 2 / 91 | 17 / 1 / 99 (identical) | 23 / 3 / 89 | 26 / 6 / 81 |

- **(a) does not separate the f1180 false lane from a real U entry**: a jump of the same size happens at most U entries. Rejected.
- **(c) costs exits in the sim** (top-right U 0 -> 5). At lap 3 a milder hold would also have been the wrong cure: in f1228-1254 the car pointed NE and full left lock was not enough. Rejected.
- **(b) is neutral where it can be measured** (sim, pink replays) and fires only on live frames like f1236. Tried as trial profile `s14y10c` = `s14y10b` + `hold_t1_conf` 0.7 (not driven, removed).
  It does not explain or fix the departures: ending the lap 3 hold 0.6 s earlier gives a pass on a lane read at lat about -1.5, which steers left like the hold.
- **Replays of s14y10b vs s14y10c** (dump, 21 recordings): pink noon 111534, 104548, 134620, 135125 and evening 225601, 215836: identical.
  White / blue (15): identical in 13. Two differ, both false locks on the floor beside the board that (b) lets in:
  212528 f2540-2543 (car faces the board edge, one-edge read on the edge / floor: 3 frames wheel 39-73 to the right inside a left hold; holds 196 -> 192);
  113432 f1049-1073 (car off the board, the centre on a floor-tile seam: a left hold that ran out to a stop now passes on the floor; holds 330 -> 320, stops 94 -> 88).
  `s14y10c` was a pink-only profile, but the pink board has floor beyond its edges too (lap 2 of block 6 faced the room).
- Full pytest 709 passed.

### Separate question: the local threshold and the sim's bottom-right U
Paired by seed (24 seeds, s14y10b with and without `line_local_rel`): exits 17 vs 12, stops 1 vs 6, **exits + stops 18 vs 18**. The threshold moves trouble from
the top-right U to the bottom-right U (seed 208: 0 -> 5 exits at the bottom right; seed 211: 4 top-right exits -> 0). Per frame, seeds 203 and 208, first lap: with and
without the threshold the wheel is at full lock (100) from the U entry to its end and the car drifts to 5-7 cm off the centre line. For some drawn cars the sim's
bottom-right U is at the limit of full lock, and a small change in when the hold starts decides exit or no exit (seed 203: 5 exits both ways).
The threshold does not steer the wrong way there. So the sim's bottom-right exit count is no reason against the threshold, and the car block 6 had no exit at that U.

### The overhead video of the two departures (overhead = telemetry + 2.65 s; wheel 0 = full left, 100 = full right, from telemetry.csv)
Both happen at the same place: the bottom-left U (a right U), then straight after it the left bend that the sim calls "left bend 1" (69 deg, centre line R 7.5 cm).
- **Lap 3, the car cannot make the bend at full left lock.** Wheel 0 (full left) from f1189 to f1254 (2.6 s), apart from f1221-1227 (wheel 12-41). In the overhead
  (ov 50.9-53.4) the car goes wide through the bend and onto the right (outer) line, then comes back. The new car's full-lock radius is **15.8 cm to the left** and 10.9 to the
  right (S14y12 block 2). Following a 7.5 cm arc over 69 deg with a 15.8 cm arc goes (15.8 - 7.5) x (1 - cos 69 deg) = **~5 cm to the outside**, which is about the lane's half width.
  Before the bend, f1180-1187 (wheel 100, the false lane) turned the car a few degrees to the right, which made it worse.
- **Lap 2, a release in the middle of the U, then the same bend.** Wheel 100 f617-659, then **f660-665 wheel 72 / 58 / 45 / 36 / 66 / 68** (0.25 s, 3 trusted frames + grace),
  then 100 again f666-689. In the overhead (ov 29.1-30.1) the car leaves the U wide and is on its outer line (the inner line of the left bend) at ov 30.1. Then
  left bend 1 begins, the car steers left from there (wheel 14 at f697, full left f712-737) and rides that line until ov ~32.
- **Corrected by the lap comparison below: the left lock alone is not the cause.**

### Laps 1 and 4 (clean) against laps 2 and 3, measured from the overhead (car tracked, board registered to x_pink, median 2 px; lat + = left of travel, +-1 cm)
| | lap 1 | lap 2 | lap 3 | lap 4 |
|---|---|---|---|---|
| full right lock in the U from | s 0.99 (hold) | **s 1.02 (pass, PD)** | s 0.95 (hold) | s 0.95 (hold) |
| lat in the U, s 1.10-1.27 | -1.9..-2.3 | **-1.5..+2.3** | -2.3..-3.3 | -3.8..-4.2 |
| lat at the U exit, s 1.36-1.45 | +2.7..+3.4 | **+5.4..+7.7** (release f660-665) | +3.2..+4.1 | +1.0..+3.0 |
| full right in the last frames before left bend 1 | none | - | **f1180-1187 (0.3 s)** | f1621 (1 frame) |
| heading when the full left lock starts | about +8 | (on the line) | **about -10..-20** | about +10 |
| full left lock from | s 1.56 | s 1.48 | s 1.53 | s 1.50 |
| worst lat in left bend 1 | -1.5 | +9.1 (inner line) | **-9.2 (outer line)** | -1.7 |

- **Lap 3:** same entry place and line as lap 4 (+4 cm on the inside); the difference is 0.3 s of full right at the bend entry (f1180 trusted the false lane, +3.42).
  In lap 4 the old right side also lasted to the bend, but it flipped after one frame (f1622). Code: f1180 was a strong read for the current side, so `_vote` cleared the votes and
  the mid flag; the flip then had to wait for a new mid read and two votes (f1188). The nose entered the bend ~25 deg more to the right. Lap 4 also reached -43 deg
  heading error mid-bend and -1.7 cm: the margin is a few cm.
- **Lap 2:** not the left bend. The right U was entered ~3 cm farther out: the car still had the lane (pass, wheel 46-73) up to s 1.02, while laps 3 / 4 were already in a
  full-lock hold from s 0.95. The U's tight corners (heading -100 -> -164 deg within 5 cm) are tighter than the right lock (R ~11 cm), so the car drifts outward through the U.
  It was +3.8 cm out by s 1.30, the release f660-665 added the rest (+7.7, the outer line). Then it steered left from there and ran on the inner line of left bend 1.
- **Radius at full lock (circle fits, wheel at lock for the 0.15 s before each sample, residual <= 1.2 mm):** left 15.8 (lap 2, 106 deg), 16.9 (lap 3, 59 deg), 15.8 (lap 3,
  49 deg); right 10.7-11.3 (9 stretches, 50-190 deg). The same as block 2 (trim 0): with trim -11 and `steer_left_sat` 116 / `steer_right_sat` 107, CH1 = 128 - 11 - 116 = 1 and
  128 - 11 + 107 = 224, the same CH1 as -127 / +96 without the trim; no clamp at 0 / 255 is reached. Left is 1 unit from the channel's end: software has no more left throw.
  Note: knee 0.9, so wheel 8 / 17 gives only 54 / 42 CH1 units left (lap 4, f1625-1631, wheel 15-31).
- **The sim's car** turns left at R ~12.2 cm (19.8 deg, wheelbase 4.4 cm): 3.6-4.7 cm tighter than this car.
- **Next:** the departures stay open (decision with the user). Car block: `newcar_block.ps1 -Block7` (s14y10b, zig-zag fix). The sim gets the new car's measured lock radii before any fix (decided with the user 2026-12-22).

### S14y13: the new car in the sim (`--car real_pink_new`), no driving change

- **Profile:** `app/sim/config/car_real_pink_new.yaml`, a copy of `car_real_pink.yaml` with the measured lock angles only: left 15.3 deg (R 16.2 cm, range 14.7-15.7),
  right 22.2 deg (R 11.0 cm, range 21.65-22.8). Speed and its dynamics stay the old car's (not measured on the board for this car). `x_pink` still defaults to `real_pink`,
  so the old car and the sim gate are unchanged (test `test_s14y13_new_car_sim.py`).
- **Knee 0.9 is not modelled:** `CarParams.steer_rad` maps the wheel linearly to the angle after the deadzone. The real CH1 per wheel near the lock is known
  (wheel 8 / 17 = 54 / 42 units left), the angle it gives is not.
- **s14y10b, 24 seeds (seed0 200):**

| car | exits | stops | clean laps | clean lap median | where |
|---|---|---|---|---|---|
| real_pink (old) | 17 | 1 | 99 / 116 | 16.2 s | all bottom-right U |
| real_pink_new | 9 | 4 | 101 / 113 | 16.7 s | 8 + 2 stops bottom-right U, 1 + 2 stops top-right U |

- **Left bend 1 (s 1.48-1.68), 4 seeds per-frame, lateral per lap:** old car -5.5..-0.1 cm (on the inner side, ~1 cm left at worst); new car -4.1..+4.5 cm (it swings wider,
  as on the board). The lane is 5.6-6.8 cm a side there. **No exit between the two U's in the sim, with either car:** the lap 2 / 3 departures of 225601 are not
  reproduced. They came from the camera (lap 3: the false strong read f1180 that cleared `_vote`; lap 2: late lock into the U and the release f660-665), which the sim's
  clean picture does not make. The narrow margin is the new car's: the bend itself is not at the limit of the left lock in the sim.

- **Scope (user, 2026-12-22):** with the left lock at R ~16.2 cm this car cannot take the white boards' sharp left bends without exits, and that is not a goal: `real_pink_new` is run on the pink board only. The white / blue recording matrix stays a vision sanity check, not a target for this car.

### S14y13: the 13 sim events taken apart (s14y10b, `real_pink_new`, seeds 200-223, per-frame `on_step` hook; no driving change)
Track (x_pink, right = negative kappa): **bottom-right U** s 2.16-2.56 with two corners of centre-line **R 6.2 cm** (s ~2.24 and ~2.44), R 10-14 between;
**top-right U** s 1.02-1.42: corner 1 R 8.0 (s 1.08), a short middle at R ~50 (s 1.20), corner 2 **R 5.0-6.5** (s 1.24-1.28). The new car's right lock is R 11.0 cm:
all four corners are tighter than full lock, so the car cannot follow the centre line and drifts outward in each, but the U is passable inside the lane: most passes are clean (real board: laps 1 and 4 of 225601, no bottom-right exit in block 6). `out` = cm to the outside of the U (lane 5.6-6.8 cm a side), wheel 100 = full right, hold_s 2.0.

| # | seed | t s | s m | event | full right from s (mode) | lowest wheel mid-U | hold s (s from-to) | v at corner 2 cm/s | out at corner 2 / max | turn, votes | class |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 200 | 52.98 | 2.49 | exit | 2.13 (pass) | 100 | 1.37 (2.33-2.49) | 12.7 | 5.1 / 5.4 | right; 1 normal flip at entry | U at the limit of the right lock, exit in the hold |
| 2 | 203 | 13.76 | 2.45 | exit | 2.16 (pass) | 100 | 1.36 (2.30-2.45) | 11.6 | 5.6 / 5.6 | same | U at the limit of the right lock, exit in the hold |
| 3 | 203 | 31.21 | 2.44 | exit | 2.19 (pass) | 100 | 1.39 (2.30-2.44) | 10.1 | 5.7 / 5.7 | right | U at the limit of the right lock, exit in the hold |
| 4 | 203 | 49.61 | 2.46 | exit | 2.17 (pass) | 100 | 1.93 (2.26-2.44) -> stop | 6.1 | 5.7 / 5.7 | same | U at the limit of the right lock + hold ran out, rolled over the line |
| 5 | 203 | 83.71 | 2.46 | exit | 2.16 (pass) | 100 | 1.42 (2.30-2.45) | 11.1 | 5.7 / 5.7 | same | U at the limit of the right lock, exit in the hold |
| 6 | 205 | 16.33 | 2.44 | stop | 2.17 (hold) | 100 | 1.82 (2.29-2.43) -> stop | 5.4 | 4.9 / 4.9 | same | U at the limit of the right lock + hold ran out |
| 7 | 216 | 15.91 | 2.49 | exit | 2.17 (pass) | 100 | 1.97 (2.30-2.48) -> stop | 8.1 | 5.4 / 6.0 | right | U at the limit of the right lock + hold ran out, rolled over the line |
| 8 | 216 | 54.68 | 2.49 | stop | 2.16 (pass) | 100 | 1.90 (2.29-2.47) -> stop | 7.2 | 5.4 / 5.7 | same | U at the limit of the right lock + hold ran out |
| 9 | 220 | 41.63 | 2.46 | exit | 2.18 (pass) | 100 | 1.92 (2.22-2.43) -> stop | 7.8 | 6.6 / 6.6 | same | U at the limit of the right lock + hold ran out, rolled over the line |
| 10 | 220 | 71.93 | 2.45 | exit | 2.16 (pass) | 100 | 1.93 (2.19-2.43) -> stop | 7.8 | 5.9 / 5.9 | same | U at the limit of the right lock + hold ran out, rolled over the line |
| 11 | 211 | 28.37 | 1.37 | exit | 1.00 (pass) | **29** (s 1.19-1.23, pass / grace) | 1.52 (1.25-1.37) | 13.0 | 1.9 / 6.3 | right, no votes | early release mid-U -> late lock into corner 2 (heading error 75 deg) |
| 12 | 211 | 49.91 | 1.42 | stop | 1.06 (pass) | **40** | 1.81 (1.23-1.40) -> stop | 14.3 | 1.0 / 5.9 | right, no votes | early release mid-U + hold ran out |
| 13 | 211 | 89.90 | 1.41 | stop | 1.02 (pass) | **16** | 1.80 (1.23-1.39) -> stop | 13.4 | 0.4 / 5.5 | right, no votes | early release mid-U + hold ran out |

Clean passes of the same U's in the same six seeds (200, 203, 205, 211, 216, 220): bottom-right, 18 passes: full right from s 2.12-2.18 (the same place), out at corner 2
1.5-5.6 cm, holds 0.67-1.92 s (one of them, 220 t 83, was in `stop` for 4 frames and re-locked while still rolling). Top-right, 28 passes: lowest wheel mid-U 75-100, max heading
error after it 38-63 deg (events: 71-75).

**Per class (13 events):**
- **U at the limit of the right lock: passable, margin about 1 cm (wheel already at full lock): 10 / 10 at the bottom-right U.** Lock comes on time (pass, at the U's entry, as in the clean passes), no release,
  no wrong side. The second half of the U is a full-right hold (filter tier 1, confidence < 0.5: one edge seen), and at corner 2 (R 6.2 < R 11.0) the car drifts 4.9-6.6 cm
  outward. Clean passes drift 1.5-5.6 cm the same way: the U is at the limit, decided by a cm, as found for the old car (whose right lock R 12.1 gave 17 exits there).
  - 4 exits while still rolling in the hold (#1, 2, 3, 5; v 10-13 cm/s, hold 1.4 s).
  - 6 where the hold ran out (hold_s 2.0 from the last trusted frame) while crawling at lock, 5-8 cm/s, at corner 2 -> `stop`: 4 rolled over the line with the motor off
    (counted as exits, #4, 7, 9, 10), 2 stayed inside (#6, 8). In these holds the car covered only 14-21 cm (s 2.19-2.30 -> 2.43-2.48), less than the U's second half.
- **Early release mid-U -> late lock (not the U's limit: 28 of 31 passes clean): 3 / 3 at the top-right U (seed 211 only, 3 of its 5 passes).** Trusted pass frames read the U's short middle (e_far +0.16..+0.66) and
  release the wheel to 16-40 at s 1.19-1.23; full lock comes back only at the R 5.0 corner (s 1.25), the wheel angle reaches it ~0.25 s later (latency + rate), the heading error grows
  to 71-75 deg and the car goes 5.5-6.3 cm wide at the U's end (s 1.36-1.42). Then 1 exit in the hold, 2 stops when the hold ran out (1.8 s + grace). It is the same pattern as lap 2 of
  225601 (release mid-U, f660-665).
- **Wrong side (`_vote`): 0 / 13.** `turn` stays right through every event; the only flip is the normal left -> right one at the bottom-right U's entry (clean passes have it too), votes <= 1.
- **Stop from a hold longer than `hold_s`: 8 / 13** (the 6 above + #12, 13), always the second stage of one of the two causes above, never on its own.
- **The top-right U stops and the new car's wider left swing:** no. At the U's exit (s 1.36-1.42) the wheel is at full RIGHT in a hold and `turn` is right; left bend 1 starts at s 1.48,
  after the events. The left lock is not used: the mid-U release reaches wheel 16 at its lowest, short of the knee (`steer_ext_knee` 0.9: the last 10 % of the throw, wheel < 5).

**Ranked fix list (for the user, after `-Block7`; nothing implemented):**
1. Lock latch in a U: once at full lock, keep it until e_far stays below ~0.3 lane widths for 2-3 trusted frames, then release (the 3 top-right events here + lap 2 of 225601, sim and real evidence).
2. Hold length by distance, not time, while at full lock (the car crawls at 5-8 cm/s, so 2.0 s ends inside the U): 8 of 13 events end in a run-out hold. Risk: a longer hold on a wrong side drives further off the board.
3. Inner line into the bottom-right U (target offset to the inside of the coming bend when |e_far| is large): the only fix that adds margin at corner 2 for all 10 bottom-right events. It changes the path in every bend: test on the pink board only.
4. The `_vote` fix (S14y10, strong read for the current side clears the votes only after a trusted streak): 0 of 13 sim events, only real lap 3 of 225601; test on its live log f1180-1188.

### S14y14: Block 7 review (2026-12-22, s14y10b, new car, pink board; 125648 strong light, 130923 weaker light; no driving change)
Method: live `debug.csv` / `telemetry.csv` per frame (the live log decides); in-car motion = mean frame difference of `original.mp4`; replay overlays (`app.tools.replay_race`
pipeline + the live centre from lat / e_far drawn on the same frame) for the last ~1 s of each hold; the overhead car tracked by colour + background subtraction (99.6 % of frames).
**Overhead = telemetry + 0.98 s (125648) and - 0.15 s (130923)**, measured on the stop onsets (the car stops in both videos: +1.01 / +0.96 and -0.14 / -0.17 s).
Wheel 0 = full left, 100 = full right; lat / e_far + = lane centre right of the camera = car left of centre; lane width = between the two solid lines (half-road ~6.2 cm).
Images stay local (not in git).

**1. The stops near the end of U2 (bottom-right U): hold ran out (hold_s 2.0 from the last trusted frame) while the car was still rolling; one edge seen, never trusted.**

| drive | stop f | t s | last trusted (pass) f / t | hold s | speed cmd in hold | car moving until | last 1 s: det tier 0 / 1 / none | filter conf of kept frames | trusted frames | overhead at the stop |
|---|---|---|---|---|---|---|---|---|---|---|
| 125648 lap 2 | 755 | 30.20 | 704 / 28.17 | 2.03 (no grace) | 16 | stop + 5 frames | 4 / 8 / 12 of 24 | 0.14-0.35 | 0 | corner 2, ~30-45 deg short of the exit, on the outer line (line under the car's outer side at rest) |
| 125648 lap 3 | 1292 | 51.77 | 1242 / 49.77 | 2.00 (grace 2 frames before) | 16 | stop + 5 frames | 5 / 5 / 14 of 24 | 0.27-0.31 | 0 | same spot, on the outer line |
| 130923 lap 2 | 815 | 32.80 | 765 / 30.76 | 2.03 (grace 3) | 16-17 | stop + 5-8 frames | 1 / 12 / 12 of 25 | 0.32-0.41 | 0 | corner 2, inside the lane, outer side touching the line |
| 130923 lap 3 | 1401 | 56.33 | 1350 / 54.30 | 2.03 (grace 3) | 16-17 | stop + 5 frames | 7 / 6 / 12 of 25 | 0.22-0.33 | 0 | same spot, inside, touching the line |

- **Class: edge seen but not trusted (4 / 4)**, not a physical stall: telemetry speed stays 16 to the last hold frame and the in-car image keeps moving (motion 6-11 against ~0.5 at rest) until ~5 frames after the stop command; in the overhead the car stops ~0.2 s after the command.
- What the camera sees in the last ~1 s: mostly floor; the board only in the bottom-right corner with **one line, the U's outer line**, running diagonally (the car points out of the board, the lane exit is to its right).
  The detector labels it as the right edge (it is the lane's left / outer edge); one-edge reads (det tier 1) and rejected tier-0 reads, filter confidence 0.14-0.41 < `conf_trust` 0.5, so `n_trusted` stays 0.
  Any centre built from that line would also say "full right", so the line adds nothing the hold does not already do: what is missing is time / distance, not a better read.
- Replay = live on 3 of 4 windows (0-3 of 33 frames differ); 130923 f785-817 differs (30 / 33, the replay ends the hold earlier); the table uses the live log.
- U2 passes in all: 125648: 5 (1 clean, 1 re-lock at exactly 2.00 s of hold (f2344-2393), 2 stops, 1 exit, see below); 130923: 4 (2 clean, 2 stops). Same picture as sim events #4, 6-10 of S14y13.

**1b. An exit at the U2 entry that the block note missed (125648 lap 4, t 69.5-71.6, overhead 70.5-72.6 s): wrong side.** `turn` was still left from the previous left bend; the U2 entry
gave only 2 right reads (f1734 e_far +0.22, f1736 +0.74) between grace frames: under `flip_ef` 1.0 (no vote) and short of `turn_confirm` 3 (no new side). The hold f1740 ran full LEFT
(wheel 0) for 1.84 s: in the overhead the car turns left at the U entry, crosses the outer line at ov 71.7 and stops against the sign / bottle off the board (in-car motion 0 from f1778, 8 frames
before the stop command = a physical stop at the obstacle). Re-lock f1794 read the board side (e_far -2.4), a second full-left hold with the car stuck (motion ~0.5), stop f1846, then picked up.
Lap 1 at the same spot had 3 trusted right reads (f698-700) and set `turn` right in time.

**2. The left drift on the straight: the car pulls left (trim / mechanics), not the camera.** Long straight only (x_pink straight, overhead heading +-35 deg, pass frames), 4 bins along it:

| | overhead offset (cm, + = left of the dashes) start -> end | lat (mean) | e_far (mean) | wheel (mean, 50 = straight) |
|---|---|---|---|---|
| 125648 (4 full laps) | +0.4 / +2.1 / +2.1 / +3.2, mean +2.1 | +0.28 (~3.5 cm) | +0.16 | 55.8 |
| 130923 (4 laps) | +2.0 / +2.6 / +3.5 / +2.5, mean +2.7 | +0.38 (~4.7 cm) | +0.27 | 60.1 |
| block 6, 225601 (trim -11, in-car only, same selector) | - | +0.41 | +0.26 | 59.0 |

- Overhead and lat agree: the car is left of the centre. The wheel is on average 6-10 points right of 50 in all three drives, and the car still stays left: the PD (no integral term) holds a
  steady left error to produce the right command a pull to the left needs. That is the trim / mechanical signature. Lap by lap the left offset grows along the straight in 125648 (drift), no saw-tooth:
  the wheel weaves (std 16-20, 25-100) around its right-biased mean and lat stays +0.2..+0.5.
- Camera tests: not a camera offset hiding the car (lat is not ~0, the wheel is not ~50). Vision reads the car even a bit MORE to the left than the overhead (3.5-4.7 against 2.1-2.7 cm, within the
  error of the overhead (parallax ~1 cm) and of the near row lying ahead of the car); a bias in that direction makes the PD steer right, so it cannot cause a left drift.
  e_far - lat = -0.08 / -0.11, the same in both lights (a small yaw is possible), but the car heads slightly left on average there, so it does not explain the drift either.
- Block 6 (trim -11 too) shows the same numbers. The ROADMAP note of block 6 reads "trim -11 = the same CH1 as trim 0": if so, the trim does not reach the car (to check).

**3. Light (strong 125648 against weaker 130923):** the same causes in both: U2 stops 2 and 2 with no trusted frame in the last second (weaker light: a few more one-edge reads, 12 against 5-8 of ~25);
the straight offset +2.1 against +2.7 cm, wheel 55.8 against 60.1; tier counts centre 74 % / 76 %, held 22 % / 18 %. Nothing in these drives depends on light.

**4. Zig-zag and the side votes.** s14y10b's bend grace did its job: holds of <= 5 frames 24 (block 6, s14y10) -> 6 and 7, grace runs 67 and 88; no zig-zag cluster in the bottom-right corner
(two short holds 0.2 s apart at 93.5 s and 24.9-25.6 s, isolated). Flips (`et_flip`): 125648 f203, 1157, 1657 (into left bends, e_far -1.7..-2.0), f1244 (into U2, +4.0), f2331 (+3.2);
130923 f210, 675, 1782 (left), f1342 (U2). All in place; 130923 f1782 is a rescue (a stale right hold at a left bend's entry, flipped after 3 hold frames by 2 votes, e_far -5.0).
No flip in the wrong place; the one miss is the flip that did not fire, 1b (reads +0.22 / +0.74 under `flip_ef`).

**Fix choice (for the user; nothing implemented):**
1. U2 stops: make the hold at full lock last by distance (S14y13 fix 2), or longer only while the wheel is at lock and `turn` is unchanged: 4 / 4 stops ran out while rolling, one pass re-locked at exactly 2.00 s. Risk: a longer hold on a wrong side (1b) goes further off the board, so pair it with 2.
2. Wrong side at the U2 entry (1b): a new side from fewer trusted reads when they agree and the far read is clearly on the other side (e.g. 2 reads with e_far >= 0.6), behind a key, test on the live log 125648 f1730-1740 (the `_vote` fix line of S14y10).
3. Left pull: first check that `steer_trim` changes CH1 at all (block 6 note: "trim -11 = the same CH1 as trim 0"), then trim right by the equivalent of ~6-10 wheel points on a short straight run; only if the trim cannot do it, a small bias / integral term in PD (driving change).
4. Inner line into U2 (S14y13 fix 3) stays the only fix that adds margin at corner 2 (the car stood on the outer line in 125648).

### P1 trim check: s14y10b with steer_trim 0 (2026-12-22, drive 135411, 50 s, charge partial, new car; trim 0 by a local edit of real_car.yaml, restored)
Overhead `20261222_135411/overhead_20261222_135434.mp4` = telemetry + 0.65 s (three stop onsets: +0.73 / +0.62 / ~+0.7). 24.9 fps as in block 7 (no frame loss). block.json: `steer_trim` 0, `rc_ch` [128, 128].

**Trim:** on the straights (pass, tier 0, |e_far| < 0.8, >= 1.2 s): 4 segments, 229 frames (2 on the long straight: 79 + 79, 2 on the top straight: 34 + 37); overhead offset on 67 good frames only.

| | trim -11 (block 7: 125648 / 130923; block 6) | trim 0 (135411) |
|---|---|---|
| wheel mean on the straights | 55.8 / 60.1 / 59.0 | **51.4** (segment halves 50.5 -> 47.1, 56.9 -> 50.7, 55.7 -> 45.7, 57.7 -> 44.4) |
| lat | +0.28 / +0.38 / +0.41 | **-0.09** (halves -0.12 -> -0.02 on the first long straight) |
| overhead, long straight | +2.1 / +2.7 cm left | **+0.6 cm** (40 frames), +0.7 top (11) |

The left drift of block 7 is gone with trim 0. Short run: a small residual (+0.6 cm, wheel 51.4, lat drifting -0.12 -> -0.02 along one straight) is not settled; servo hysteresis after a bend (wheel high in the first half of each segment, then lower) is possible.

**Events (all not the trim):**

| # | tel s | where | what | cause |
|---|---|---|---|---|
| E1 | 13.2-16.9 | U2 | normal full-right hold mid-U; f356 flip to LEFT (2 votes, f354 and f356; f355 was rejected; e_far -5.5 is no read but the hold's constant after the flip, inflated by PD's lat_comp, corrected 2026-12-23; lane width 272 -> 316 -> 400 px), off the board into the bottle | **the bottle stood at U2's outer corner** (board moved): its base + the board edge gave left reads, a false flip. Replay did not flip (lossy video); live decides |
| E2 | 19.0-21.5 (after a hand restart) | U2 entry | sudden read e_far +6.1 (f490), turn right, full-right holds f500-536: cut across U2's inner tongue straight into the bottom lane | lock on the U's other leg (the return lane) |
| E3 | 29.4-32.5 | U1 | mid-U pass frames read e_far ~0 and release the wheel (f760 wheel 80), late full-right hold f765 (1.8 s, one-edge reads), went wide over the exit's outer line into the board's empty middle, stop f810 | **early release mid-U** = S14y13 #11-13 (sim seed 211) |
| E4 | 37.9-40.8 | U1 | the same (f965 wheel 35, lowest 29 at f964), stop f1017 | **an object / scene read** (corrected 2026-12-23): the f960-967 chains = a worn piece of the outer line, a mark next to the bottle and the floor's edge, no real dash |
| E5 | 44.5-47.3 | after U1 (no overhead) | left reads -1.5..-2.8, flip to left f1116, full-left hold 1.8 s, stop f1178 | not checked (overhead ended) |

Light: no sign it caused these; the board move changed where the bottle stands (E1).
Common pattern with 225601 f1180 (+3.42): extreme |e_far| jumps (E1 -5.5, E2 +6.1) go with false flips / early locks. Corrected 2026-12-23: PD's calculation inflates them
("Why PD's e_far is inflated" below); the E1 flip itself comes from the bottle, for E2 and f1180 no object was found.

### P1a exact trim check (2026-12-22, offline, no driving change; `races/newcar/trim_half.py`, `races/newcar/yawlock.py`)
Method: on the straights (same selector as above), d(lat)/dt against the CH1 of the wheel 3 frames earlier (r -0.78 at trim 0; lag 0 gives r ~0); the zero crossing
is the CH1 at which the car drives straight. Bootstrap over segments. CH1 = 128 + trim + wheel offset (below the knee: 61 right / 64 left per 50 wheel points).

| drive | trim | segments / frames | straight CH1 (10-90 %) | trim that drives straight | first half -> second half of the segments |
|---|---|---|---|---|---|
| 135411 | 0 | 4 / 227 | **129.5** (127.9-131.0) | +1.5 | 134.7 -> 125.2 |
| 125648 | -11 | 13 / 677 | 131.6 (129.7-133.9) | +3.6 | 135.4 -> 128.5 |
| 130923 | -11 | 11 / 557 | 133.7 (130.0-140.5) | +5.7 | 131.0 -> 135.9 |
| 225601 (block 6) | -11 | 12 | 127.4 (125.1-130.6) | -0.6 | 124.7 -> 129.4 |

- **The trim reaches the car:** with -11 and with 0 the car drives straight at the same CH1 (127-134, mean ~130.5), so the PD of the -11 drives had to add ~+14 CH1
  (wheel ~60): the left drift. The note in `real_car.yaml` (zero open-loop drift at -11..-12) is contradicted by all four closed-loop drives.
- **Residual drift at trim 0:** d(lat)/dt per segment +0.05 / -0.06 / +0.06 / -0.05 per s: no steady drift. 0 lies inside the 10-90 % band of the trim-0 drive; +2 would be
  the pooled best but is within the error (2 CH1 = 1.6 wheel points).
- **Servo hysteresis:** not settled. In 135411 the first half of each segment (all after a right bend) needs ~9 CH1 more to the right than the second half, but the -11 drives
  give +7 / -5 / -5: no repeatable sign, so it is the bend-exit transient, not a servo effect that a trim can fix.
- **Left lock (a cost of trim 0 as driven):** `steer_left_sat` 116 / `steer_right_sat` 107 were chosen for trim -11. At trim 0 they give full left CH1 **12** (not 1) and full
  right 235 (not 224): 135411 drove left bend 1 with 11 units less left throw. Not measurable here: the overhead tracker (`webcam_track.py`) does not hold the car in this
  video (67 % found, stuck on a still blob 6-11 s); the in-car yaw proxy at full left, speed 28: 150 px/s (135411, CH1 12) against 178 / 139 (125648 / 130923, CH1 1),
  inside the spread between drives. Right at speed 28: -246 against -220 / -205.
- **Result:** trim 0 with the per-car sats put back to the measured locks: `steer_right_sat` 96, `steer_left_sat` 127 (= CH1 224 / 1, where the circles 10.9-11.2 / 15.8-15.9 cm
  were measured). A positive trim (+2) is not worth it: with `steer_left_sat` capped at 127 it would cost 2 CH1 of the left lock bend 1 needs, for a gain inside the error.
  **Applied 2026-12-22 (approved by the user):** `real_car.yaml`, new car only; the borrowed car keeps the common mapping (the same values).

### S14y14 (b): lock latch in a U, two trials, both rejected (2026-12-22, offline, no driving change)
Code + trial profile `s14y10b_latch` (PD keys `latch_frames` / `latch_ef` / `latch_out_ef`, off by default) are kept in a local git stash
("S14y14b lock latch v1/v2"), not committed. Once the wheel is at full lock (any source) it stays there until a release rule fires; a read
>= `latch_out_ef` 1.0 lane widths on the other side, or a stop, releases at once.
- **v1** (S14y13 form): release after 3 trusted frames in a row with e_far * side < 0.3 (an untrusted frame starts the count over).
- **v2**: release after 3 trusted frames in a row on which the PD's own wheel is below full lock (by design 2 frames later than without it).

**All replays are open loop** (`app.tools.replay_race` on the lossy `original.mp4`, the trial's lat_comp history is its own): the replay of
225601 does not match the live log at f660-665 (lap 2's mid-U release): the replay holds full lock there, so that window cannot be tested this way.

| sim, x_pink, `--car real_pink_new`, seed 211, 90 s | s14y10b | v1 | v2 |
|---|---|---|---|
| exits / stops | 1 / 2 | 0 / 0 | 0 / 0 |
| clean laps of 4 / median lap | 2 / 19.7 s | 4 / 18.2 s | 4 / 19.1 s |

Main risk = a late release at a lock exit (U exit into left bend 1). Every lock episode of s14y10b in the replay (lock frames on one side, gaps
<= 30 frames, no lock on the other side between), its release frame against the trial's, limit 2 frames:

| replay | lock exits | v1: > 2 frames / worst | v2: > 2 frames / worst | lock frames s14y10b / v1 / v2 |
|---|---|---|---|---|
| 225601 (block 6) | 27 | 20 / 66 | 6 / 7 | 782 / 1284 / 942 |
| 125648 (block 7) | 32 | 26 / 26 | 1 / 3 | 837 / 1316 / 945 |
| 130923 (block 7) | 22 | 18 / 17 | 3 / 3 | 625 / 1136 / 781 |
| 135411 (P1) | 14 | 7 / 11 | 2 / 4 | 467 / 618 / 531 |

- **v1 fails:** in ordinary bends the PD asks for part lock at e_far 0.5-1.0 (wheel 70-90); v1 keeps full lock until e_far < 0.3, 5-12 frames per bend.
- **v2 fails on exactly the main risk:** 225601 f701 (lap 2, the U exit into the left bend): trusted frames alternate with grace frames, every grace frame
  starts the count over, so full right stays on to f708 (7 frames late) and is released only by the far left read (e_far -2.4) while the PD already asks full left.
  The reset on grace frames, which is what bridges a mid-U release, is also what delays the exit: 2 frames by design, up to 7 with grace frames between.
- **E3 / E4 (135411, replay):** v1 bridges E3 (f745-755, 11 frames) and E4 only in part: lock to f964, then released at f965 to wheel 14 (s14y10b: 32),
  wheel 14-43 for 4 frames before the hold. v2 does not bridge E3 (3 trusted frames f745-747 release it at f747, wheel 30-40, lower than s14y10b's 41-55);
  E4 as v1.
- **Next design (its own session):** e_far alone cannot tell a mid-U read of the U's short middle from a U exit. Try a second signal: how long the lock has
  lasted, or the heading turned since the lock started (integrated from the commands, as lat_comp does), so a U is held until it has turned ~150-180 deg; check E4
  (f965 -> wheel 14 in the v1 / v2 replays; **live it was 35**, note added 2026-12-23) and the exit table above.

### Drive 20261222_171110: s14y10b, trim 0 + sats 96 / 127 (first drive with the full locks back), a step back (2026-12-22 evening)
Run `races/newcar/20261222_171110/lap_s14y10b` (74 s, stopped by key, charge full, new car, `main` 37dfd8b, no latch code); block.json mapping: trim 0,
`steer_right_sat` 96, `steer_left_sat` 127 (full locks CH1 224 / 1 as in block 7). Overhead `races/20261222_171117.mp4` (not `20261222_130929.mp4`, which is
block 7's): overhead = telemetry + 9.5 s (+-0.2; lap start 17:11:25.96 on the laptop, the car moves at ov ~10.6 s). The phone moved and zoomed several times.
The wrapper script's exit code 1 came after the drive (its `ErrorActionPreference Stop` turned car_hop's internet ping after the WiFi return into an error);
nothing was lost (python exit 0, all files written).
Board: the pink board curls; it was weighed down with **a water bottle standing on the board** next to U1 (green cap in the overhead) and a bag on the
bottom-right corner past U2's outer line; a sign beside the right edge. Evening, hall lamps.

| | block 7 (125648 / 130923, trim -11) | 135411 (trim 0) | 171110 (trim 0) |
|---|---|---|---|
| detector tier 0 | 83 / 84 % | 63 % | 78 % |
| tracker in hold | 14 / 10 % | 24 % | 19 % |
| stops per minute | 2.3 / 1.4 | 4.8 | 4.9 |
| U2 entries with the side still LEFT | 1 of 9 (125648 lap 4) | E2 | **2 of 3** |

| tel s | where | what | cause |
|---|---|---|---|
| 6.6-8.5 | U1 exit, lap 1 | f163 one read e_far -18 (raw -1.28; full left 1 frame; a real dash joined to a piece of U1's outer line, not the bottle, corrected 2026-12-23), then from f172 trusted left reads (-0.74..-1.19) confirmed `turn` left (f177), full-left hold f181-199 (0.8 s), the car went for the bottle | **the bottle on the board**: its base and the board's edge read as a lane |
| 16.2-18.0 (+20.4) | U2 entry, lap 1 | `turn` still left from the bend before, e_far ~0 at the entry (f392-400), left hold f401-402, vote flip f403, 1.8 s blind full-right hold into the bag at the corner, stop; re-lock on left reads, left hold, second stop | **wrong side at the U2 entry** (as S14y14 1b) |
| 36.7-40.9 | U2 entry, lap 2 | one right read (f915 +0.55), `turn` never right: full-LEFT hold f919-937, left reads, full-left hold, off the board by the sign, stop | wrong side at the U2 entry |
| 53-56.6 | U1, lap 2 | lock f1307, release mid-U f1325-1329 (e_far +0.1..+0.3, lat +0.6), hold ran out, stop on the inner tongue | early release mid-U (E3 / E4, S14y13 #11-13) |
| 64.6-69.6 | U2, lap 3 | `turn` right in time (f1591), 1.8 s blind full-right hold, stop at the U's end; re-lock on straight reads, hold, second stop at the bottom edge | hold ran out in U2 (block 7, P2) |

**The U2 entries:** in block 7 the camera sees the U's dashes curving right ahead at the entry (125648 f690-700, 130923 f752-763); in 171110 (f393-403) it looks at the
board's bottom-right corner (the bag): the car comes out of the left bend before U2 wide and pointing outward, and sees 0 / 1 / 2 right reads in the second before the entry.
Camera pitch is not the cause (the board's far edge sits at the same image row in all five drives).

Lane position on trusted pass frames (lat, + = car left of centre; left bend = `turn` left and wheel < 40, right bend = `turn` right and wheel > 60):

| | 225601 / 125648 / 130923 (trim -11) | 135411 / 171110 (trim 0) |
|---|---|---|
| straight (\|e_far\| < 0.3) | +0.25 / +0.26 / +0.26 (pulled left) | -0.11 / **+0.03** (centred: the trim fix works) |
| right bends | +0.36 / +0.32 / +0.35 (wide) | +0.09 / +0.11 (less wide) |
| left bends | -0.23 / -0.13 / -0.22 | -0.25 / **-0.37** (wider) |
| last 1.5 s before the U2 entry | -0.25..-0.58 / -0.13..-0.29 / -0.18..-0.21 | -0.40 / -0.42, -0.47 |

**Hypothesis (supported, not proven):** trim -11 was wrong on straights but gave every part-lock left command 11 CH1 more left, and the s14y10 profile was tuned
on top of it; it also puts the target up to 2 cm to the outside of every bend (`wide_entry`), and left is the weak lock (R 16 cm). Trim 0 fixed the straights and the
right bends and made the left bend before U2 wider, so U2 is entered at an angle with few right reads. Against it: 2 of 3 against 1 of 9 is not significant
(Fisher p ~ 0.13), 225601 (trim -11) also reached U2 at -0.58 once without an exit, and 135411 and 171110 differ in the left bends (-0.25 against -0.37) under the
same trim 0. Objects: the bottle caused the lap 1 U1 event; the bag stood where the car was already pointing (an effect, not the cause). Light: tier 0 83 -> 78 %, a small share.

New test cases: **U2 entry with a stale side**: 171110 f392-403 and f905-919 (with 125648 f1730-1740). **Extreme |e_far| jumps from objects** (backlog guard):
171110 f163 (e_far -18; not the bottle, see the correction above), with 135411 E1 (-5.5), E2 (+6.1) and 225601 f1180 (+3.42).

**Next, in this order:**
1. Next time at the board: a clean A/B, nothing on the board (weights under it or outside its edge), same light, one battery: 60 s s14y10b at trim 0 (as now), then
   60 s at trim -11 by a local edit of `real_car.yaml` that also sets `steer_right_sat` 107 and `steer_left_sat` 116 for the new car (full locks CH1 224 / 1 as in
   block 7; with 96 / 127 trim -11 would give 213 and a clipped left), restored to 0 / 96 / 127 by `git checkout` right after. Measure: lat in left bends, lat before
   U2, wrong-side U2 entries.
2. If the trim is confirmed: first a narrower `wide_entry` in left bends only. That needs a new PD key (off by default) in `pd_image.py` and its own trial profile
   (the `we_*` keys act on both sides, and the right bends got better); only then consider `steer_left_max` in `real_car.yaml`.
3. Keep the U2 entry fix at the top of the queue (S14y14 option 2: a new side from 2 agreeing trusted reads at a U entry, behind a key), tested on the cases above.

### S14y14 option 2: a hold on a stale side at the U2 entry (2026-12-22, offline; trial profile `s14y10b_side`, not driven)
debug.csv `e_far` is PD's (after lat_comp / wide entry). The filter's own far centre ("raw") is rebuilt here from `lateral_err`, `heading_err`,
`kappa_near`, `lane_width` (pass frames only; |raw - PD| median ~0.25, p99 1.1-1.5). + = right.

| case (`turn` still left) | last trusted raw reads before the hold | rule B |
|---|---|---|
| 125648 f1740 | -0.20, +0.20 (f1734), +0.69 (f1736), 3 grace frames | caught |
| 171110 f919 | +0.12, +0.22 (f913), +0.39 (f915), 3 grace frames | caught |
| 171110 f401 | +0.02, +0.16, +0.02 (f397), 3 grace frames: no real right read | not caught; the votes flip it 2 frames later (f403), then a blind right hold runs out (P2) |

- **Rule B** (`edge_track` `stale_last_ef` 0.3, `stale_first_ef` 0.1, `stale_window_s` 0.3, `stale_stop_s` 0.5; off by default, on in `s14y10b_side` only): when a hold is about
  to start, the last trusted read lies opposite `turn` with |raw| >= 0.3, and >= 2 trusted reads of the last 0.3 s lie there with |raw| >= 0.1 -> the hold takes that side.
  Not within 0.5 s after a STOP (135411 f450, car just put back by hand: the one false flip without this guard). "2 reads in a row >= 0.6" catches 0 of 3.
- **Live logs of 5 drives fed into the tracker:** fires at f1740, f919 and 125648 f1243 (right side, 1 frame before the vote flip); with `s14y10`, as 225601 was driven, also at
  its f321 and f567 (right side). No false flip on straights, bends or in the zig-zag. The extreme jumps do not fire it, and it does not fix them. Keys off = the
  live modes and sides on every frame but one: **135411 f810** (tracker hold, live stop). The hold ends 2.0 s after the last trusted frame (f761, 30.501 s); f810 is logged at
  32.501 s, exactly on the limit after rounding to 1 ms. Replays of 171110 and 125648 with s14y10b: identical to the code before the change.
- **Sim, `real_pink_new`, seeds 200-223, 90 s:** s14y10b and s14y10b_side identical in every seed (9 exits, 4 stops, 101 / 113 clean laps); the rule fired 0 times. This confirms no
  regression there, it says nothing about a benefit: the thresholds were chosen on the same 5 drives they were tested on (0.39 must fire, 0.24 at 135411 f1133 has an
  unknown side), so there is no out-of-sample evidence yet.
- **Frame rate:** the drives run at 25 fps. Below ~20 fps the first right read falls out of the 0.3 s window, the rule does not fire on either case and the behaviour is s14y10b's.
- **Log:** debug.csv has `filt_ef` / `det_ef` (raw far centre of the filter / of the detector before the filter) and `et_stale` (1 = rule B set the side this frame). telemetry.csv unchanged.
- **Next:** the trim A/B first and on its own; then a drive with `s14y10b_side`: at each U2 entry, did `et_stale` fire and to which side. The hold can still run out in U2 (P2).

**PD's e_far is inflated against the raw read (investigated 2026-12-23, see "Why PD's e_far is inflated" below):** 171110 f163 raw -1.28 -> PD -18 (full left for 1 frame), 135411 E2 (f490) raw +2.82 -> +6.1,
225601 f1180 raw +2.51 -> +3.42. So these jumps come partly from PD's calculation, not only from the objects seen. To check: `predicted_errors` (lat_comp) and wide entry in `pd_image.py`.

### S14y14 P2: a longer hold in U2 (2026-12-22, offline; trial profile `s14y10b_u2hold`, not driven)
17 holds of the five drives (225601, 125648, 130923, 135411, 171110) ended in a stop at 2.0 s. "Full lock + a confirmed side" does not separate them: every hold is at full
lock, and f1740 (an old side) and E1 (a false flip, then 7 left reads) had a confirmed side too. e_far = the filter's raw far centre, + = to the hold's side; side age = from `turn`
taking the side to the last trusted read.

| stops | side, last read, side age | rule |
|---|---|---|
| U2: 125648 f755, f1292; 130923 f815, f1401 | right, +1.64..+3.60, 0.33 s at most | longer (good: 2 on the outer line, 2 inside the lane) |
| U2: 171110 f1647 | right, +2.30, 0.33 s | longer, **risky: already on the outer line and at an angle at 2.0 s** |
| wrong side: 125648 f1786 (hold f1740), f1846; 135411 f422 (E1); 171110 f509, f1011 (after f919) | left | no |
| 135411 f1178 (E5, side not checked) | left, -0.24 | no |
| 171110 f447 (hold f401), f1710; 135411 f810, f1017 (E3, E4) | right, -0.13..+0.14 | no |
| 171110 f1392 (U1, out of the lane); 225601 f2018 (car in the hand) | right, +2.08 / +2.75, 5.2 / 3.4 s | no (side age only) |

- **Rule** (`edge_track`, off by default, on in `s14y10b_u2hold` only): a hold that runs out at `hold_s` goes on to `hold_ext_s` 2.8 when its side is `hold_ext_side` 1 (right), the last
  trusted read is >= `hold_ext_ef` 1.4 on that side, the side is at most `hold_ext_age_s` 0.75 old (or taken during the hold), and no STOP within `hold_ext_stop_s` 0.5.
  2.8: by the in-car image shift the U2 stops lacked up to ~0.6 s of turning, + 3 trusted frames to end the hold.
- **PD `hold_floor_s` 2.0 -> 2.8** in the same profile: without it the speed falls from 16 to ~7 % at 2.0 s and the car stands anyway.
- **Live logs fed into the tracker:** exactly the five U2 stops go on; every other hold ends as before. The car stood after 2.0 s in the drives, so the logs cannot show the gain.
- **Drives not used for the thresholds** (104548, 111534, 215836): 215836 f1475 goes on (a valid U2 stop). **104548 f1468 is sensitive to the 0.75 s:** live side age 0.90 s (no), but in the
  fed log the side flips a few frames later and it goes on. Without the right-only key two left holds would go on too (215836 f2206 = the exit at the U2 entry, 111534 f282).
- **Sim, `real_pink_new`, seeds 200-223, 90 s** (s14y10b -> s14y10b_u2hold): exits 9 -> 6, stops 4 -> 3, clean laps 101 / 113 -> 106 / 114, 6 longer holds; no seed has more exits.
  The 18 seeds without a longer hold are identical.

| seed | exits | stops | clean laps | the longer hold |
|---|---|---|---|---|
| 201, 219 | 0 -> 0 | 0 -> 0 | 5 -> 5 | re-lock after 1-2 frames |
| 203 | 4 -> 4 | 0 -> 0 | 1 -> 1 | the exit at 49.6 s does not happen |
| 205 | 0 -> 0 | 1 -> 1 | 3 -> 3 | still a stop, 0.8 s later |
| 216 | 1 -> 0 | 1 -> 0 | 2 -> 4 | the exit at 15.9 s does not happen |
| 220 | 2 -> 0 | 0 -> 0 | 3 -> 6 | the exit at 41.6 s does not happen |

- **Seed 203, accepted by the user:** after the avoided exit the run goes on differently, with exits at 67.5 and 85.3 s against one at 83.7 s. The one at 67.5 s has no counterpart, but it is not in
  a longer hold and lies in the same corner where this seed exits without the rule. Directly avoided: 3 exits; the later gains in 216 / 220 are the run developing differently.
- **Thin margin:** the car reached up to 6.2 cm from the centre line around the longer holds; half the lane is 5.6-6.8 cm.
- **Log:** debug.csv adds `et_ext` (1 = a hold past `hold_s`). telemetry.csv unchanged.
- **Open, only a drive can tell:** whether a hold like 171110 f1647 becomes an exit instead of a stop. Drive `s14y10b_u2hold` on its own, apart from the trim A/B and from `s14y10b_side`: at each
  U2, did `et_ext` fire, and did it end in pass, stop or exit. Do not tune the thresholds before it.

### S14y14: why PD's e_far is inflated, and object reads in the dash chain (2026-12-23, offline)
PD's e_far was rebuilt from the live logs of 225601, 125648, 130923, 135411 and 171110 (median error <= 0.0005).

**Cause of the inflation:** `predicted_errors` (`pd_image.py`, lat_comp) moves and turns the centre curve by the motion expected in 0.18 s and reads it at a fixed distance.
When the curve bends against the expected turn, the read slides past `far_row` 245, where the parabola is only extrapolated. `wide_entry` adds 0.06-0.14 at most.

| event | raw -> PD | expected turn | read at | wheel live / with the raw value |
|---|---|---|---|---|
| 171110 f163 | -1.28 -> -18.1 | +11.3 deg | the curve folds, never reaches the distance, its end point is taken | 0 / 12 |
| 135411 E2 (f490) | +2.82 -> +6.1 | -8.9 deg | row 224 | 100 / 100 |
| 225601 f1180 | +2.51 -> +3.42 | +1.6 deg | row 239 (mostly the way ahead) | 100 / 100 |

The inflation did not decide these three events. > 1.5 lane widths in 11 of 6693 pass frames; at right U entries it mostly lowers e_far (+5 -> +3.3). Mid-U releases: E4 no
(raw ~0; without `wide_entry` the wheel at f965 is 55, not 35), E3 partly (f747 raw +0.58 -> -0.10, wheel 42 instead of 75), 171110 f1325-1329 little (57 for 63), 225601 f660-665 no.

**Four corrections to the sections above (marked there):** (1) E4's wheel 14 is the latch replay, live 35; (2) E1's -5.5 is a hold constant, the votes were f354 and f356;
(3) 171110 f163 is not the bottle, the chains on the bottle start at f167; (4) E4 is an object / scene read too.

**What separates an object read:** not lane width, confidence, number of rows or the existing paper guard, but the share of board-coloured pixels around each dash of the chain:
floor 0.0, foot of the bottle 0.4-0.64, good frames median 1.0. Hence `chain_pink`:

**Trial 1, rejected: the chain ends at its first dash under 0.7** (fewer than 2 left = no detection). Letting the detector fall back to the edge lines there gave reads of +1.9 to +5.8 at
tier 0 in E1, built from the same specks, so a dropped chain gives no detection. Sim `real_pink_new`, seeds 200-223, 90 s: 1584 chains shortened, 6 dropped; exits 9 -> 8, stops 4 -> 8,
clean laps 101 / 113 -> 96 / 111, **10 of 24 seeds with more exits or stops**, all exits and stops with the rule in the bottom-right U. Likely cause, not checked: shortening removes far
dashes at the board's edge that show the bend early.

**Trial 2, kept: profile `s14y10b_pink`** (detector `chain_pink` 0.7, off by default, not driven): a chain with a dash under 0.7 and fewer than 2 dashes >= 0.7 in the whole chain gives no
detection this frame; any other chain stays whole. Needs the learnt board hue: nothing changes on white boards.
- **Live logs fed into the tracker:** E1 no flip (the right hold runs on, stop after 2.0 s), 171110 f177 no left side, E4 no release (hold at full lock; the same in free replays from
  3 start frames; a free replay does not reproduce the E1 flip even without the rule). Not caught: f163, E2, E3, 225601 f1180 (the dashes lie on the board).
- **Dropped live pass frames** (of those with a chain): 225601 4 / 1322, 125648 2 / 1696, 130923 4 / 1525; not used to choose the 0.7: 215836 13 / 1016, 111534 5 / 904, 104548 0 / 933.
  Seen in the frames: mostly floor seams, the outer line, a hand; **5 of the 7396 are clearly wrong** (real dashes at the image's border: 225601 f783, 215836 f436-437, 111534 f862-863).
- **Possible price, a drop can keep a hold from starting over:** 225601 f666: a stop of ~0.9 s that the drive did not have (its re-lock used a read of the bottle itself). 111534: ~0.7 s more
  stop in total. 215836 f2152: the side stays left instead of going right (that log has no votes, its feed is less reliable).
- **Sim, 30 seeds (200-223 and new 224-229), 90 s:** exits 11 -> 11, stops 8 -> 8, clean laps 122 -> 122, 6 drops, no seed worse, 28 identical. No objects in the sim: this shows no
  regression, not a benefit.
- **The sim's exit** (`referee.py`) = both front or both rear wheels past the same edge line, so none is a one-wheel exit; at every exit the farthest wheel was 2.0-2.6 cm out and the second
  front wheel <= 0.1 cm, and the car is put back at once, so whether it would have come back is unknown. One wheel out and back, seeds 200-223: 56 -> 53 times, up to 1.6 cm.
- **Time per frame:** the rule p50 0.6 ms, p95 1.0 ms; whole frame p95 26-27 ms, 0 of 500 over 40 ms. Key off: identical to 803b2a2 on 700 frames.
- **Log:** debug.csv adds `det_drop` (1 = chain dropped). telemetry.csv unchanged.
- **Next:** a drive with `s14y10b_pink` and a bottle or weight near the edge, on its own, after the trim A/B: did `det_drop` fire on the object, and what did the hold do then. No tuning of the
  0.7 before it.

**Backlog, separate (option B, not implemented):** in `predicted_errors` read the curve only up to `far_row` and only while it does not fold. f163 -18 -> -1.6, E3's wheel at f747 42 -> 56; moves the
wheel by > 10 points in ~2 % of the pass frames. A cleaner calculation, no protection against objects.

### S14y14 latch v3: full right lock kept through a mid-U collapse of e_far (2026-12-23, offline; trial profile `s14y10b_latch3`, not driven)
Follows "S14y14 (b)" (v1 / v2 rejected). Code `app/control/lock_guard.py`, PD keys `lock_guard` / `lg_*`, off by default. Worked on the live debug.csv logs, not on original.mp4.

**Finding: the heading turned does not tell a false release from a real exit.** Estimated from the commands, false releases come 25-86 deg after the lock began, ordinary right bends
end at 30-85 deg. What differs is how e_far falls: a real exit falls gradually, a mid-U misread collapses in 2-3 frames (E3 1.31 -> 0.58 -> -0.01). So the heading only sets the window
and the end, the collapse is the trigger.

**Rule (right lock only; the PD alone otherwise):** the guard starts on a trusted frame asking for less than full lock when the last full lock was <= 0.12 s ago, the turn is 20-100 deg, e_far
is in -1.0..0.55 and fell >= 0.8 in the last 0.12 s. It holds wheel 100 until the turn reaches 150 deg, or 2 trusted reads <= -1.0 (untrusted frames between do not reset the count; one
such read alone was a misread, 171110 f1335), or a stop. The heading estimate models the new car (`real_pink_new`: right 22.2 / left 15.3 deg, speed loss at lock); lat_comp keeps its old model.

**Live logs, open loop (the car in the log does not react):**

| false release mid-U | s14y10b: frames at lock (lowest wheel) | v1 | v2 | v3 |
|---|---|---|---|---|
| 135411 E3 f746-752 | 0 / 7 (42) | 7 / 7 | 7 / 7 | 6 / 7 (75) |
| 135411 E3 f760-764 | 0 / 5 (42) | 5 / 5 | 5 / 5 | 5 / 5 |
| 135411 E4 f950-970 | 0 / 21 (29) | 12 / 21 (22) | 12 / 21 (22) | 20 / 21 (81) |
| 171110 f1325-1329 | 0 / 5 (56) | 5 / 5 | 5 / 5 | 5 / 5 |
| 171110 f1335-1338 | 0 / 4 (39) | 0 / 4 (0) | 0 / 4 (0) | 4 / 4 |
| 225601 f660-665 | 0 / 6 (36) | 6 / 6 | 2 / 6 (31) | **0 / 6 (36), not caught** |

| lock exits late by > 2 frames | 225601 | 125648 | 130923 | 135411 | 171110 | all | worst (frames) |
|---|---|---|---|---|---|---|---|
| exits | 25 | 31 | 22 | 15 | 20 | 113 | |
| v1 | 17 | 25 | 17 | 8 | 10 | 77 | 94 |
| v2 | 2 | 2 | 2 | 4 | 1 | 11 | 49 |
| v3 | 0 | 0 | 0 | 0 | 0 | **0** | 0 |

- (These counts differ from the v1 / v2 table above, which replayed the lossy video.) Three drives not used to choose the thresholds (215836, 111534, 104548): 52 exits, 0 late, 2 starts, both mid-U.
  A stricter count (any extra lock in the 30 frames after an exit) also gives 0 of 165.
- **225601 f660 is not caught:** it comes right after a hold, at ~145 deg turned, with no e_far history. A special rule for it rested on this one case and bridged 4 of 6 frames: left out.
- **A car 20 % faster than the model (full charge, not a weak one):** one false start at a real U exit, 225601 f1765 (est. 93 deg; none at the nominal speed or with the car slower than the
  model). It lets go after 0.6 s on two left reads. A time limit does not help: <= 0.7 s lets go inside E3 / E4, a longer one does not shorten f1765. No limit added.
- **Key off:** wheel, speed and e_far identical to 6a00fb7 on all 8 drives.

**Sim, x_pink, `--car real_pink_new`, 90 s** (s14y10b -> s14y10b_latch3):

| seeds | exits | stops | clean laps | clean lap median | guard starts | seeds with a start / identical |
|---|---|---|---|---|---|---|
| 200-223 | 9 -> 8 | 4 -> 2 | 101 / 113 -> 103 / 113 | 16.7 -> 17.0 s | 6 | 4 / 20 |
| 224-247 | 5 -> 4 | 5 -> 5 | 102 / 109 -> 102 / 109 | 16.6 -> 16.6 s | 3 | 3 / 21 |
| **48 seeds** | **14 -> 12** | **9 -> 7** | **203 / 222 -> 205 / 222** | | **9** | **7 / 41** |

| seed with a start | exits | stops | clean laps | start(s) t, U | what happened |
|---|---|---|---|---|---|
| 200 | 1 -> 0 | 0 -> 0 | 3 / 4 -> 4 / 4 | 7.1, 82.3, top | the exit (53.0 s, bottom U) is gone long after the guard: probably chance |
| 205 | 0 -> 0 | 1 -> 1 | 3 / 4 -> 3 / 4 | 30.5, top | the stop (16.3 s) is before the start |
| 210 | **0 -> 1** | 0 -> 0 | 5 / 5 -> 4 / 5 | 21.2, top | **new exit** at 58.2 s in the bottom U, 36 s after the guard let go, guard off |
| 211 | 1 -> 0 | 2 -> 0 | 2 / 4 -> 4 / 4 | 26.5, 45.3, top | S14y13 #11-13 gone |
| 224 | 1 -> 0 | 0 -> 0 | 5 / 5 -> 5 / 5 | 85.5, top | exit at 86.6 s **prevented in the same pass**; both runs identical up to the start |
| 227 | 1 -> 1 | 0 -> 0 | 3 / 4 -> 3 / 4 | 80.5, top | the exit (26.6 s) is before the start |
| 237 | 0 -> 0 | 0 -> 0 | 5 / 5 -> 5 / 5 | 82.3, bottom | clean |

- **Order of the test:** the first limit (no seed may get a new exit) failed on seed 210, so work stopped. 224-247 were then run on the unchanged rule with limits set before the run: exits <= s14y10b,
  exits + stops <= s14y10b (10 -> 9), no exit or stop in a pass with a guard start. All met.
- **Seed 210:** the changed path of the car is the likely cause (the bottom U is at the limit of the right lock, 8 of s14y10b's 9 exits on 200-223 are there); not proven. The same goes for seed 200's gain.
- **Seed 200, passes with the wheel < 75 mid-U 0 -> 3:** none with the guard on. 82.2 s (wheel 66) is the one frame that started it; 50.8 s (70) and 88.6 s (72) are in passes without a start.
  Over 200-223: 31 of 256 passes -> 26 of 257; over 224-247: 45 of 256 -> 44 of 256.

**Limits:** only 9 starts in 48 seeds, a direct gain in two (211, 224). The 3 starts of 224-247 are in the last 10 s of their runs, so what follows them is hardly tested. Gradual falls mid-U stay as they
were (e.g. 225601 f1106, 125648 f2161). A false start would hold full right for up to 150 deg: the main risk. Right U-turns and the new car only. No harm found is not a proven benefit:
**the real proof is a drive.**
- **Checks:** pytest 791 passed; debug.csv adds `lg_on` / `lg_turn` in this profile only (4 of the tools that read it give the same output with and without them); telemetry.csv unchanged.
- **Next:** drive `s14y10b_latch3` on its own, after the trim A/B: did `lg_on` fire, was it inside a U, and how did that U end. **No tuning of the thresholds before it.**

### Clean trim A/B: trim 0 against -11 (2026-12-23 evening, s14y10b, 62 s each, nothing on the lane, same battery, A first)
A = `20261223_191142` (trim 0, sats 96 / 127; overhead `races/20261223_191149.mp4`), B = `20261223_192259` (trim -11, sats 107 / 116; `races/20261223_192329.mp4`).
Lane position on trusted pass frames, + = car left of centre. The board has slightly sloped parts (user).

| | A (trim 0) | B (trim -11) |
|---|---|---|
| stops / U2 entries on the right side | 0 / 4 of 4 | 0 / 4 of 4 |
| long straight, lat (from the log segments) | about -0.3 | about +0.05 |
| left bends / right bends, lat | -0.38 / +0.13 | -0.26 / +0.22 |
| wheel crossings of 50 per s, \|e_far\| < 0.8 | 4.3 | 4.0 |
| CH1 that drives straight (`trim_half.py`, 10-90 %) | 118.8 (117.2-120.3) | 122.4 (118.9-125.8) |

- **Near tie.** -11 was better centred on the long straight and in left bends, 0 in right bends. **Decision (user, 2026-12-23): trim 0 for all trial drives.**
- **Open, trim stays a suspect:** the CH1 that drives straight was 127-134 in the earlier drives and 119-122 today, with either trim. Cause unknown (slope, servo, battery, not checked).
  If the drift on the straights, wide left bends or wrong-side U2 entries come back, check the trim again (`trim_half.py` on that drive) before changing the algorithm.
- **With both trims** the car leaves U1 wide to the left, onto the outer line, in nearly every lap, and U2 in some. Worst: A lap 1, partly over the line for ~1 s after the wheel fell
  100 -> 74 -> 65 mid-U (t 5.8-6.2 s). Seen by eye in the overhead frames, not measured.

### Drive 20261223_193813: `s14y10b_side`, trim 0 (2026-12-23, 122 s, battery partly used, nothing on the lane)
Overhead `races/20261223_193821.mp4` = telemetry + ~0.5 s. No stop by the tracker, 8 entries into U2.
- **`et_stale` never fired.** In 3 of the 8 U2 entries (f572, f1625, f2695) the hold did start on the wrong side (left, wheel 0) for 0.1-0.2 s, until the votes turned it right; all 8 went on right.
- **Why the rule missed them:** it counts trusted reads only. The last trusted reads were still left (filt_ef -0.44, -0.68, -0.61); the right reads (+0.5..+0.9) came only in the 3 grace
  frames before the hold and in the hold. The same type as 171110 f401, which was known as not caught. No change made. The rule did no harm here and showed no benefit.
- **U1 at t 75-76.5 (overhead 76.5-77.5):** one trusted misread mid-U (f1868, filter -1.01, PD -3.42) took the wheel 95 -> 0 for one frame and 40-56 for three, then full right again; the car
  went almost wholly over the outer line and came back by itself. It looks like the case of `s14y10b_latch3`, but PD's -3.42 is outside the guard's start range (-1.0..0.55), so by its rule it
  would probably not have started here (not replayed).
- **Stuck after U2 at overhead ~39.5-41 (and slower at ~83-84):** the car stood ~1 s while the speed command was ~21. It was on the outer line just after U2, where the user sees a dent in
  the board. It gets there because it leaves U2 wide.
- Long-segment lat -0.19, straight CH1 122.7 (120.9-124.7), as in the two drives before.

### Drive 20261223_195123: `s14y10b_u2hold`, trim 0 (2026-12-23, 122 s, battery partly recharged)
Exits below are the user's, seen live; the overhead video was not in `races/` when this was written. 9 passes through U1, 8 through U2; no stop by the tracker.
- **`et_ext` never fired:** the longest right hold was 1.88 s, the longer hold starts at 2.0 s. So the profile drove as `s14y10b`; the U1 exits are not caused by it, and it is still untested.
- **U1, laps 1 and 2 (user: clear exits; also a slight exit in U2):** the wheel let go mid-U. Lap 1 f133-136 (wheel 30-82, filter e_far +1.3 -> +0.2), lap 2 f498-505 (54-88, +2.0 -> +0.3, gradual).
  Then full left, with a blind left hold of 0.93 s / 0.46 s, which fits the user's "out at the top and at the bottom between the U's".
- **U1, laps 3 and 4 (user: good):** no such release (wheel >= 87 / >= 79 up to the hold). Laps 5 and 6 have one (f1505-1508 wheel 58-64; f1853-1856 wheel 56-82); not checked against a video.
- **Latch v3 replayed open loop on today's four logs** (replay of s14y10b against the live wheel: p95 < 0.2): it would start at f1505 and f1855 (laps 5, 6), **not in laps 1 and 2**; in 193813 at f127 and
  f1185, not at f1868; in 192259 at f939; in 191142 never, so not in its lap 1 release either. One start outside U1, 195123 f2728-2736 (t 109.9), not explained yet.
- **Cause of the U1 releases (camera frames f126-135, f498-505): the car's own dashes slide out at the bottom of the picture mid-U** and only the U's outer line stays in view; the reads then come from that
  line and the last dash. No floor edge or object. The blind left holds after it (f199, f557) also start with the own dashes out of view, to the left.
- **`chain_pink` would not have helped in laps 1 and 2:** in a replay of the recorded (lossy) video, frames 0-584, base and pink give the same wheel in all frames checked (f122-204, f490-560). Every chain there
  lies on the board (shares mostly 0.8-1.0), and in the frames around the holds there is no chain to drop. The replay does not reproduce the lap 1 release itself (f133: wheel 99, live 30). The rule's 7 drops are at f287-307, in the lap 1 U2 hold.
- **Why latch v3 misses them:** lap 1 f133: PD e_far -1.39, below the start limit -1.0. Lap 2: f499 e_far 0.64 (limit 0.55), f500 0.45 but 0.13 s after the last full lock (limit 0.12): two near misses.
- **The start at t 109.9 is a false start:** the ordinary right bend after the top straight, PD e_far 1.65 -> 0.55 in 0.11 s, 23 deg turned (limit 20). It lets go after 0.6 s, on two left reads. The PD itself
  asked for 79-94 for most of it, so the real cost is ~0.1-0.2 s of extra full right. No threshold changed.

### Drive 20261223_201142: `s14y10b_latch3`, trim 0 (2026-12-23, 122 s, battery partly used)
Overhead `races/VID-20261223-WA0028.mp4` (sent through WhatsApp, 478 x 850) = telemetry + ~0.8 s. No stop by the tracker, 8 passes through U1, 8 through U2.
- **`lg_on` never fired**, so it drove as `s14y10b`: no benefit and no harm shown.
- **U1: 5 good (laps 2, 4, 5, 6, 7), 3 bad (laps 1, 3, 8). The bad ones are exactly the ones where the wheel let go mid-U before the hold:**

| lap | wheel just before the hold | overhead |
|---|---|---|
| 1 | f146-156: 84 -> 37 -> 12 -> 46 | whole car over the outer line for ~1.4 s, came back by itself: exit |
| 3 | f915-918: 100 -> 0 -> 33-58 | most of the car over the line for ~1 s: exit |
| 8 | f2816-2820: 82 -> 62-71 | car straddles the line for ~1 s, more than one wheel |
| 2, 4, 5, 6, 7 | >= 93 up to the hold | inside the lane |

- **Not a chance start of the U:** the good laps go from full lock straight into the hold; the bad ones have 4-11 frames in between in which a read near 0 or to the left is followed.
- **Why the guard did not start:** lap 3, one read of -2.2, below its limit -1.0 (as 195123 lap 1 and 193813 f1868); laps 1 and 8, the fall came in steps (see the frames), not as one drop of 0.8 within 0.12 s of a full lock.
- **U2:** all 8 passes went the right way, but the car leaves wide onto the outer line; in lap 5 it stood there for ~1.5 s or more (overhead 74.7-76.2, then the camera moved) at the spot of the dent.

---

## NEW TRACK (second pink board, simple loop): not the board of the sections above
Pink board, black lines, dashed centre; clockwise loop: long straight, right corner (C1), short straight, right corner (C2), a gentle left-right S, two right corners. No U-turn. Photo `races/20261223_203451.jpg`.

### Drive 20261223_203730: `s14y10b`, trim 0, 92 s (2026-12-23)
Overhead `races/20261223_203736.mp4` = telemetry + ~1 s. Counts by eye from the overhead: C1 failed in 4 of 7 passes (t 2.9, 30.1, 43.7, 80.6), the S entry in 2 of about 6 (t 51.1, 67.5).

**The run was at 14 fps, not 25:** time per frame p50 / p95 40 / 67 ms (18 / 22 ms in 201142), 1019 of 2485 decoded frames dropped, steady over the whole drive. Windows logged a power source change at
20:34:01, 3.5 min before the drive, and battery-drain standby at 20:40: the laptop ran on battery ("Battery Optimizer" plan). Very likely the cause of the slow frames; not tested by a second run.

**C1, full left off the board at a right corner:** the detector sees the corner (det_ef +1.3..+4.5, camera frames show the dashes bending right), but
1. `turn` is still LEFT: on the long straight, small left offsets (|e_far| > 0.05) count as a left bend and nothing clears them;
2. the jump to the right is refused by the filter for ~3 frames (grace), and the hold then starts on the old side: full left;
3. the two votes that should flip it do not come: 0-1 votes in each case; in t 80.6 the reach guard (`reach_ef` 1.4 / `reach_lat` 0.5) refuses the reads as out of reach. Then the board is out of view.

**S entry, a full right circle over the middle of the board:** the mirror case. `turn` is RIGHT from C2, the lane goes left (det -1..-4.4, filter -1.5..-3), and in a replay the reach guard refuses every such
read (lat -0.6..-1.5, "the lane lies beyond reach"), so no vote counts. Full right for 1.6-1.8 s, stop, then it finds the lane again further back.

- **Same weakness as on the first board:** a hold on a stale side (U2 entry). In 193813, at 25 fps, 3 of 8 holds started on the wrong side and the votes corrected each in 0.1-0.2 s. At 14 fps there are about
  half the frames for that. So the slow run probably made it much worse, but the logic fault is there at 25 fps too. How much each contributes is not known without a run at 25 fps.
- `s14y10b_side` would not have helped: replayed on this video, its rule never fires (it needs trusted reads). The replay itself is not exact (it flips at f35 and f613, live did not).
- No code or threshold changed.

### S14y14 start reads: a hold starts on the side the detector sees (2026-12-24, offline; trial profile `s14y10b_start`, not driven)
`edge_track.start_reads` (0 = off, 2 in the trial profile), only at the moment a hold starts: from the detector's own reads of the grace frames before it and of this frame, take the side opposite `turn` when
at least 2 tier-0 reads lie there with |e_far| >= `flip_ef` (1.0), none lies on `turn`'s side, and this frame's read lies there too. The same for left and right; the reach guard is unchanged. It replaces the
`stale_*` rule of `s14y10b_side` (both on = config error). Not caught: a hold that starts without a grace (one read only).

- **Low frame rate alone makes the fault worse** (four logged drives thinned to 14 fps, open-loop replay): holds on the wrong side 4.6 s in total at the full rate, 21.5 / 15.2 s thinned (the two thinning
  phases); episodes over 0.6 s: 0 -> 9 / 6.
- **Live logs, every hold through the real tracker code:** it fires on all 6 failures of 203730 (f34, f420, f610, f715, f937, f1123); on 4 of 105 holds in the other drives of 2026-12-23 (193813 f572, f1625,
  f2695; 195123 f2293) and 5 of 102 in the older ones (171110 f401, f919; 125648 f1740; 135411 f500; 130923 f1779). No wrong firing found. 135411 f500 is right: the dashes are on the left and the car
  went right, over the inner tongue. In the firings whose pictures were looked at the reads come from dashes on the board, not from an object or the floor; not every firing was looked at.
- **Key off:** the same wheel, mode and side as 5603ed7 on 5 replayed drives (difference 0.0).
- **Sim** (`real_pink_new`, 90 s; criterion set before each run: exits, and exits + stops, not above s14y10b; no exit or stop in a pass where the rule fired):

| sim | s14y10b exits / stops | s14y10b_start exits / stops | firings | result |
|---|---|---|---|---|
| 25 fps, seeds 200-223 | 9 / 4 | 10 / 4 | 1 | **failed** by one exit |
| 25 fps, seeds 224-247 | 5 / 5 | 5 / 4 | 1 | passed |
| 14 fps, seeds 200-223 (report only) | 13 / 39 | 16 / 38 | 5, in 2 seeds | the preset stop rule (a firing to the wrong side, or 2 first firings that turn a clean pass bad) not met |

- **25 fps:** 23 against 23 events over the 48 seeds. Both firings (seed 205 t 13.2, seed 225 t 66.3, entry to the bottom-right U) took the right side, and the pass was clean where s14y10b stopped. The extra exit of
  200-223 is in seed 205, 44 s after the firing with the rule not active: probably chance (the runs differ from the firing on), not proven. The second set was run after the first one failed, with the rule unchanged.
- **14 fps:** all 5 firings took the right side, but 4 of the 5 passes still ended in an exit or a stop. In the two first firings (seeds 215, 223) s14y10b failed in the same pass too; the later ones have no
  counterpart. All 3 extra exits are in seed 215 (1 -> 4), two of them in a pass where the rule fired. The bottom-right U fails in about half of the entries with either profile (50 of 100, 53 of 106; at 25 fps
  10 and 11 of 126). **So 14 fps itself is the bigger problem, and the right side at the start of the hold does not save it.**
- **Conclusion:** no harm shown at 25 fps, **no benefit proven**; the case for the rule is the live logs. Off by default. **The proof is a drive at 25 fps:** laptop on mains power (battery is the very likely
  cause of the 14 fps in 203730, see the laptop test below), and the frame rate checked right after each drive. No tuning of the thresholds before it.
- **Checks:** pytest 831 passed; debug.csv adds `et_start` in this profile only; telemetry.csv unchanged.

### Laptop speed on battery and on mains (2026-12-24, offline, no car)
`Pipeline.step` with s14y10b on 300 recorded frames of 201142, fed at 25 fps, with and without a second thread that decodes video; 2 rounds each, so 4 runs per row. Ranges are over the runs.

| | p50 ms | p95 ms | frames over 40 ms | fps reached |
|---|---|---|---|---|
| battery, plan "Battery Optimizer" | 40-46 | 55-66 | 53-78 % | 20.9-23.4 |
| mains, "Battery Optimizer", first runs | 29-32 | 56-66 | 18-24 % | 24.9-25.0 |
| mains, "Balanced" | 26-31 | 56-65 | 22-33 % | 24.8-25.0 |
| mains, "Battery Optimizer", again right after | 25-31 | 33-66 | 0-30 % | 25.0 |
| live 201142 (mains by the Windows log) | 18 | 22 | | about 25 |
| live 203730 (battery) | 40 | 67 | | 14 |

- **Battery halves the speed:** fed without pauses, p50 is 40-41 ms on battery and 17-20 ms on mains (CPU at 60-66 % of its base speed against 123-139 %). The battery times match 203730, and the user confirmed that the
  laptop was not plugged in on that drive. A first test on frames of both drives gave the same times, so the new track is not slower to process.
- **Not reproduced:** the 14 fps itself (21-23 here). The test has no car WiFi, live video or recording; that this load explains the rest is an assumption.
- **The power plan makes no clear difference on mains.** The margin on mains is small in most runs (p95 above 40 ms) and slower than live 201142; cause unknown, maybe background programs.
- **Rule for drives:** charger connected from before the command to the end of the drive, heavy programs closed, frame rate checked after the first drive.

### Drives of 2026-12-24 at 25 fps: `s14y10b` clean, `s14y10b_start` one exit at C1, the rule never fired
New pink track, new car, trim 0, cap 30 %, 90 s each, laptop on mains. A = `20261224_112618` (`s14y10b`, overhead `races/20261224_112636.mp4`), B = `20261224_112930` (`s14y10b_start`, overhead
`races/20261224_112936.mp4`). Overhead = telemetry + ~1 s. Passes counted by eye from the overhead. B started about 3 min after A, so the car was probably not recharged (the log says `full`).

| | A s14y10b | B s14y10b_start | 203730 (s14y10b, 14 fps) |
|---|---|---|---|
| fps (slowest 10 s) | 24.8 (24.4) | 24.6 (24.4) | 14.1 (13.5) |
| ms per frame p50 / p95 | 17.0 / 24.5 | 17.3 / 26.9 | 40.5 / 67.0 |
| dropped frames | 47 of 2802 (1.7 %) | 62 of 2535 (2.4 %) | 1019 of 2485 (41 %) |
| C1 failed | 0 of 7 | 1 of 7 (one pass is the restart by hand) | 4 of 7 |
| S entry failed | 0 of 7 | 0 of 6 | 2 of about 6 |
| holds, started on the wrong side | 3, 2 wrong | 4, 1 wrong | |
| `et_start` firings | not in this profile | 0 | |

No wheel past the line was seen in the overhead apart from the exit itself.

**The exit (B, f1128, t 45.9, C1):** the car left the board at the corner, stopped at t 47.8 and was put back by hand.
1. `turn` was LEFT on the long straight, from small left offsets (|e_far| > 0.05); there is no left bend there.
2. The camera frames show the dashes bending right. The detector read +2.13 / +2.49 (f1125-1126), then **two false left reads, -1.24 / -1.98 (f1127-1128)**, then +2.98 / +3.20 (f1129-1130).
3. The start rule refused: it allows no read on `turn`'s side. The same two reads were accepted by the filter and cleared `et_mid`, and without it no vote counts: 0 votes for the rest of the hold, although the
   filter was at +2.3..+3.5 from f1131. The reach guard may have refused some of these reads too (not logged). Full left for 1.9 s, then stop.

**The other wrong holds (A, both LEFT for a lane to the right, both recovered):** f390 (t 15.7, start of the long straight, 0.4 s, the car swung left inside the lane; edge-only reads, so the start rule would not
fire) and f1776 (t 71.7, C1, flipped after 0.2 s; four tier-0 reads +1.1..+2.0, so by its definition the start rule would have fired; not replayed).

- **The frame rate was probably the main cause on 2026-12-23:** C1 failed 4 of 7 at 14 fps, 1 of 14 at 25 fps (A + B). The logic fault remains at 25 fps.
- **No benefit of `start_reads` shown:** it never fired; it did not cause the exit either.
- One drive of each kind: too few to compare the profiles.
- **Cause of the two false left reads: open.**
- **Next (decided with the user):** fix the root, `turn` must not become a bend side from small offsets on a straight. Offline first, off by default, own trial profile; one drive to check it; only then more speed (the
  user saw room for it in A).
- No code or threshold changed.

### Trim -11 for the new car (2026-12-24; set in `real_car.yaml` with sats 107 / 116, approved by the user)
**Open loop on the floor** (`app/tools/straight_check.py`, wheel fixed, 7 s runs there and back; mean turning rate from the car's camera, + = right). Bundles `20261224_114830` (trim 0), `20261224_120246` (-6, -11).

| trim | speed | there | back | mean |
|---|---|---|---|---|
| 0 | 20 % | +2.6 | +4.5 | +3.6 |
| 0 | 23 % | +2.8 | +4.6 | +3.7 |
| 0 | 26 % | +3.7 | not driven | |
| -6 | 23 % | +2.6 | +4.5 | +3.5 |
| **-11** | 23 % | +1.7 | -0.4 | **+0.7** deg/s |

- The car pulls right at trim 0, both ways, so it is the car; the there / back difference is probably the floor. No clear effect of speed. -6 does nothing (as 5 units on 2026-12-21): the steering seems not to
  react to small steps. An aborted first run (`20261224_114628`) is left out, not explained.
- Driven by hand at -11 (`races/web_manual_20261224_120813`, wheel 50 throughout): the one long clean run (9 s) turned +0.1 deg/s. No bends in it, so whether the wheel comes back to the same middle after a bend is not tested.

**On the new pink track:** `20261224_122038`, `s14y10b`, trim -11, 90 s, overhead `races/20261224_122050.mp4`, against drive A (`20261224_112618`, the same but trim 0).

| | A, trim 0 | trim -11 |
|---|---|---|
| exits; C1 / S entry failed | 0; 0 of 7 / 0 of 7 | 0; 0 of 8 / 0 of 8 |
| lap time from the overhead, about | 13.9 s | 11.6 s |
| fps, ms per frame p50 / p95, dropped | 24.8, 17.0 / 24.5, 1.7 % | 24.6, 17.3 / 24.3, 2.3 % |
| holds started on the wrong side | 2 of 3 | 0 of 4 |
| `turn` still LEFT when C1 begins (filter e_far reaches 1 after a straight of >= 1.5 s) | 6 of 6 found | 2 of 8 |
| lat on straights (+ = left of centre), lane widths | -0.08 | +0.06 |
| straight CH1 (`trim_half.py`, 10-90 %) | 117.9 (114.8-121.5) | 130.1 (126.6-133.2) |

- Drive B (trim 0) also came to C1 with `turn` LEFT in 6 of 6. So the right pull at trim 0 probably feeds the stale side; -11 makes it rarer, it does not remove it (2 of 8).
- **Open:** the straight CH1 moved with the trim (118 -> 130), as if -11 were too much on the board, against the open-loop result. The car runs a little left of the dashes on the short straight between C1 and C2 in
  every lap, well inside the lane. Cause unknown (wheel return after bends?).
- One drive; the car was charged before it, so part of the faster lap may be the battery.

**What holds the speed down on straights** (pass frames, |e_far| < 0.5; the PD speed rule recomputed from the log gives 21.8 %, live 21.9 %): the curvature term is 3.9, the bend term 0.5, the offset term 0.3. Perfectly
centred the rule would give 22.1 %, without the curvature term 25.2 %. So the small left offset does not cost speed. `kappa` there has median 0.77, p90 3.0: part is the next bend seen early, part probably noise,
not separated. `v_max` is 30, `v_min` 19.

### S14y14 weak side (2026-12-24, offline; trial profile `s14y10b_weak`, not driven)
**Why the detector read left at 112930 f1127-1128:** two small stains on the board near C1 were linked into a dash chain and the real dashes were skipped. The saved video does not show it as it is (lossy); with
light noise / brightness changes it comes back in 45 of 120 (f1127) and 62 of 120 tries (f1128), closest -1.33 / -1.93 against -1.24 / -1.98 live.

**Where the wrong `turn` was set** (filter e_far, lane widths; peak on that side before the hold):

| case | set at | e_far | peak |
|---|---|---|---|
| 112930 f1128 | f1088 | -0.43 | -1.04 (one frame) |
| 112618 f390 / f1776 | f367 / f1756 | -0.15 / -0.20 | -0.15 / -0.50 |
| 203730 f34 / f420 / f610 / f1123 | f3 / f386 / f582 / f1099 | -0.34 / -0.52 / -0.16 / -0.26 | -0.68 / -0.92 / -0.95 / -0.66 |
| 122038 t 14.9 / 26.3 (no hold) | f361 / f642 | -0.33 / -0.28 | the same, right again within 0.3 s |
| 203730 f715 / f937 (S entry) | f668 / f887 | +0.81 / +3.09 | +2.25 / +3.20: a real bend, another fault, not covered |

**Rule** (`edge_track.weak_ef` 1.0, 0 = off): `turn` is set as before, but it is weak until 2 trusted frames in a row reach 1.0 on its side, or votes took it. A hold on a weak side goes by the detector's reads of its
grace and first frame: 2 reads more on the other side, this frame's too -> it starts there; at least 2 there but some on `turn`'s side as well -> straight ahead until decided; else as before. debug.csv adds `et_weak` / `et_wside`.
- A first version (simple majority) turned 3 good holds in video replays (215836 f469, 130923 f312, 225601 f237 with noise added), so the two conditions were added after seeing them.
- **Logs through the real tracker, 17 drives, 35397 frames:** key off = the old code on every frame. Key on: the 7 cases above are right (f1128 after 2 frames straight), 215836 f1186 turns to the right side, 135411
  f1122 / f1133 also change (car in the hand). No good hold changed.
- **Trial profile on the videos:** the 3 holds stay good; f419, f610, f1123 (203730) and f390 are turned. f34, f1776 and f1128 do not appear as weak holds in the replay (lossy video), so they rest on the logs and unit tests.
- **Sim** (`real_pink_new`, 90 s, seeds 200-247): 14 exits / 9 stops with both profiles, every run identical: the rule never fired (8 weak holds of 539). **No harm, and no evidence of benefit.**
- pytest: all passed (3 speed tests failed while the sim ran in parallel and passed on a free CPU). **Next:** one 90 s drive against `20261224_122038`; if clean, the curvature term on straights.

### Drive 20261224_135933: `s14y10b_weak`, no exit, the rule fired once and was right
New pink track, trim -11, cap 30 %, 90 s, overhead `races/20261224_135949.mp4` = telemetry + ~1 s; against `20261224_122038` (`s14y10b`, the same settings).

| | 122038 s14y10b | 135933 s14y10b_weak |
|---|---|---|
| exits; C1 / S entry failed | 0; 0 of 8 / 0 of 8 | 0; 0 of 8 / 0 of 7 |
| fps, ms per frame p50 / p95 | 24.5, 17.3 / 24.3 | 24.8, 17.2 / 24.3 |
| C1 to C1, mean (telemetry) | 11.5 s | 12.3 s |
| mean speed command | 22.1 % | 22.0 % |
| `turn` LEFT when C1 begins | 2 of 8 | 4 of 8 |
| holds; on the wrong side; stops | 4; 0; 0 | 6; 0; 0 |
| lat on straights | +0.04 | +0.14 |

- **The rule at f1901 (t 76.6, C1):** `turn` LEFT since f1891 from small offsets (-0.35..-0.48), reads +5.1 / +3.2 / +2.7 / +4.6: the hold started at full right and the car took the corner inside the lane. Without it the hold would have
  started at full left (`turn` was LEFT, one vote only); the filter's right reads at f1900-1901 were already refused, so it would probably have gone on as in 203730 t 80.6. The other 5 holds were right without the rule.
- In the overhead no wheel is past the line in the 8 C1 passes (every 0.2 s); the rest of the lap was checked every 0.75 s only.
- The lap is ~7 % slower at the same speed command; cause unknown (battery?). The car runs further left on the straights than in 122038.
- One firing in one drive: supports the rule, does not prove it. The straight-ahead branch has not been seen live.

### S14y14 curvature on the straights: noise against the next bend, and a trial that was closed (2026-12-24, offline)
**Status: attempt closed. It failed in the sim and was not implemented: no key, profile or test of it is in the code, and it was not driven.** Drives: `20261224_122038` (`s14y10b`), `20261224_135933`
(`s14y10b_weak`). The car's place on the board comes from the overhead videos (board corners per frame, board taken as 50 x 70 cm). Matched to the steering, overhead = telemetry + ~0.1 s (122038) / ~0.45 s
(135933), +- 0.2 s, not the ~1 s written above.

**The motor gets the speed in steps of ~4 %.** CH2 = 128 + 14 + speed x 0.24, rounded: 18.8-22.9 % is one value (147), 22.9-27.1 % the next (148). So 22 % and 19 % drive the motor the same, and an average speed command hides it.
On the straights noise drops the car to the lower step in about 40-50 % of the time.

**What the curvature is on the straights** (|kappa|, largest of the three rows; ranges over the 3 straights and both drives):

| distance to the bend | median | what it is |
|---|---|---|
| > 20 cm | 0.14-0.33 (p90 0.7-1.0) | noise: the dashes are straight in the camera frames |
| 12-20 cm | 0.3-4.4 (before C1 0.5-0.8) | the bend comes into view |
| 4-12 cm | 1.2-5.4 | the bend |

- **Cost, from the speed rule on the logs:** the noise takes 1-2.6 points of the command more than 20 cm from a bend, the real bend ~1.5 points in the last 14 cm. Lap time (first-order speed model, so an estimate): no curvature term
  at all beyond 14 cm would save 3-5 %, the upper limit for any noise fix; the last 14 cm cost 1-2 %.

**Why the lap of 135933 is ~7 % slower** (overhead lap 12.29 s against 11.56 s): not the command (mean CH2 step 5.49 against 5.52); the path is ~1.5 % longer; the rest is the car itself, ~1 cm/s of 15 slower at the same command and
place. **Cause not known:** the battery voltage is not logged. Laps got longer within 135933 (12.1 -> 12.7 s) and not in 122038, which fits the battery; but the board lay on another part of the floor, and at the S exit
122038 was the slower one (10 against 15 cm/s, in every lap), which the battery does not explain.

**The trial (`s14y10b_weak` + a dead band):** |kappa| below 0.4 counts as 0, from 0.6 up in full, linear between; only the speed rule. Criteria set before the runs: no change from 0.6 up; the last slow-down at most 0.35 s later before
C1, C2 and the S entry; sim exits <= base and exits + stops <= base.

| replay of the saved videos, base -> trial | 122038 | 135933 |
|---|---|---|
| upper motor step on the straights (> 20 cm) | 54 % -> 74 % | 56 % -> 76 % |
| later slow-down: C1 / C2 | 0 of 7 / 0 of 8 | 1 of 7 (0.1 s) / 0 of 7 |
| later slow-down: S entry | **1 of 8 (0.7 s, over the limit)** | 0 of 7 |
| later slow-down: S exit | 3 of 8 (up to 0.6 s) | 0 of 7 |

- The 0.7 s is one frame (f445, kappa 0.28, command 22.5 -> 23.9 %), about +0.1-0.25 cm/s at the entry. From 0.6 up the rule itself changes nothing, but `lat_comp` uses the past commands: 49 of 2736 such frames moved, by at most 0.46 points.

| sim `real_pink_new`, first pink board, variable frame timing, 90 s, seeds 200-247 | `s14y10b_weak` | trial | |
|---|---|---|---|
| exits | 14 | **15** | **failed** |
| stops | 9 | 7 | |
| exits + stops | 23 | 22 | passed |
| clean lap, median | 16.68 s | 16.41 s | -1.6 % |
| upper motor step on the straights (from the command; the sim has no steps) | 52 % | 63 % | |
| speed into the top-left corner (after the long straight, like C1) | 19.0 cm/s | 21.2 cm/s | +12 % |
| left bend 2 -> bottom-right U (like the S exit): exits / stops | 11 / 7 | 11 / 7 | |

- One exit more is within the noise (7 seeds got more exits, 5 fewer): no proof of harm, and none of safety. The sim has no map of the new board.
- **Decision (user, 2026-12-24): closed.** ~0.27 s a lap is not worth a 12 % faster entry into C1 while one exit disqualifies the lap. The full pytest was not run on the trial, because the sim failed first.
- **For the next speed idea:** a change of the command matters only when it crosses a motor step (22.9 %, 27.1 %), and two drives differ by ~7 % on their own, so one drive cannot show a gain of 1-3 %.

### S14y14 S entry with a strong side: diagnosis, closed without a code change (2026-12-24, offline)
Cases: `20261223_203730` f715 and f937 (`s14y10b`, trim 0, 14 fps). S entry = C2 (right) and then the lane goes left.

**What happens (live log, camera frames, replay):**
- The side is not old: the last strong right read is 0.43 / 0.47 s before the hold. It is the real bend C2, so `weak_ef` does not cover it.
- The lane sweeps to the left (+0.5 to -0.5 lane widths in 0.20 s, 2 frames; in the other passes of that drive 0.20-0.36 s). The filter refuses the reads (jump 1.23 / 0.81 lane widths, gate 0.4).
- The grace keeps the last trusted centre for 3 frames (0.2-0.3 s at 14 fps), so the wheel stays right (u +0.8..+1.0 / +0.4..+0.5) while the car is still turning right. In the passes that went well the wheel was already back at the middle or left.
- The hold starts at full right, and the reach guard then refuses every left read (lat -0.6..-1.5) until the stop.

**At 25 fps:** `max jump` = the largest filter jump from 0.3 s before to 1.2 s after the entry.

| | S entries | holds on the wrong side | max jump, median / p90 |
|---|---|---|---|
| 203730, 14 fps, live | about 8 | 2 | |
| 112618, 112930, 122038, 135933, 25 fps, replay with `s14y10b` | 28 | 0 | 0.20 / 0.41 |
| the same videos thinned to 14 fps with the frame times of 203730, two shifts | 56 | 0 | 0.23-0.24 / 0.36-0.37 |

- The live logs of the four 25 fps drives show no hold at an S entry either.
- **Thinning alone does not bring the fault back.** Likely the late steering at 14 fps in the closed loop, maybe with trim 0 (the car pulls right); **not proven**.
- **On the old board the pattern does occur at 25 fps:** 5 of 134 holds on a strong side in the 10 drives at 25 fps with `det_ef` in the log (193813 f572, f1625, f2695; 195123 f2293; 163157 f1789). Each was corrected by itself in 0.13-0.27 s, no exit.

**Does `s14y10b_start` cover it?**
- Yes in both cases: it fires at f715 and f937 and takes left. After f937 the tracker is back in pass after 3 frames; after f715 the lane is almost out of the picture (last read 2 frames later), so it is open whether that would
  have saved the pass (open-loop replay).
- Not always: at 163157 f1789 it did not fire, because one read of +0.26 on the old side (f1786) blocks it (`min(new) >= 0`).
- If only reads of 1.0 and more on the old side block it, the rule fires at all 7 strong cases (the 5 above, f715, f937) and at no other of the 140 strong holds in the 11 logs. Only a check on the logs: not implemented, not run in the sim.
- It cannot be used with `weak_ef` (config error by design).

**Decision (user, 2026-12-24): closed, no code change.** 0 of 28 at 25 fps. The protection is the frame rate: laptop on mains, fps checked after every drive.

### Drive 20261224_163157: `s14y10b_start`, old pink board, trim -11, three stops at the same corner (2026-12-24)
First pink board (with the U-turns), new car, 122 s, cap 30 %, logged charge `full`. 24.8 fps, 16.9 / 23.3 ms per frame (p50 / p95). First drive on this board with trim -11 and sats 107 / 116. No overhead video in `races/`, so exits and
wheels over the line were not checked, and it is not known which U the stops belong to. The second stage of the block (a speed trial, v_max 33) was cancelled before it started; its profile was deleted.
- **`et_start` never fired** (20 holds; f1789 above is the one it missed). No benefit and no harm shown.
- **Three stops, all at the same right-hand corner by the background in the camera frames.** The car sees the outer line, then mostly floor:

| stop | hold | what happened |
|---|---|---|
| t 16.1 (f400) | right from f350, 2.00 s | ran out at `hold_s`; at f398 the lane is back in the picture, on the right |
| t 57.0 (f1414) | right from f1364, 2.00 s in all | **two false left votes (f1391 -2.03, f1395 -4.77) turned the hold to full left at t 56.3**; it ran out 0.7 s later |
| t 113.9 (f2829) | right from f2780, 1.97 s | ran out at `hold_s`; reads of about -2 at the end, not trusted |

- Four more right holds were long and ended by themselves: 1.20 s (f757), 1.80 s (f922), 1.47 s (f1904), 1.77 s (f2350).
- The two run-outs are the known U stop ("Block 7 review", "P2"); `s14y10b_u2hold` (2.8 s) is the trial for it and has not fired in a drive yet. The false flip is another fault: the longer hold would not fix it.
- **Next candidate:** these U stops, offline first. Not decided.

### S14y14 the three stops of 20261224_163157: two faults (2026-12-25, offline, no code change)
Method: the live debug.csv fed through the real tracker (as in `test_s14y14_u2_hold.py`), replays of original.mp4 with `_start`, `_u2hold`, `_pink`, `_latch3`, and the camera frames. The replay is lossy: it does not reproduce
the false flip by itself, so the live filter state before f1391 (2 rejects in a row, confidence 0.18, `et_mid` 1) was put into it.

| stop | cause | covered by an existing profile |
|---|---|---|
| t 16.1 (f400) | A: right hold ran out at 2.0 s | yes, `s14y10b_u2hold`; good chance |
| t 57.0 (f1414) | B: false flip to the left at f1395 | **no**; without the flip the hold would also have run out at t 57.0, unless `_u2hold` is on |
| t 113.9 (f2829) | A: right hold ran out at 2.0 s | yes, `s14y10b_u2hold`; borderline, risk of an exit |

**A. The run-outs against `s14y10b_u2hold` (live log):**

| condition | f400 | f2829 |
|---|---|---|
| side right | yes | yes |
| last trusted read >= 1.4 | +4.21 | +6.69 |
| side age <= 0.75 s | 0.53 (taken f335) | 0 (taken by a vote flip at f2779) |
| no STOP within 0.5 s before | yes | yes |
| hold goes on to | t 16.80 (f400-419) | t 114.73 (f2830-2848) |

- The four long right holds that ended by themselves (f757, f922, f1904, f2350) do not change, and no hold of the ten other drives of 2026-12-23 / 24 goes on.
- Video replay: `et_ext` fires at f400-419, **not at f2829**: the two trusted reads of the entry (f2776, f2779) are missing in the lossy video. The rule rests on one or two reads there.
- **Pose against the outer line** (ground points of the scan rows, width model; camera's distance inside the line, lw = lane widths; the car turns 50-80 deg/s). The holds that ended by themselves pass through the same poses:

| hold | pose at the stop, or at the same angle | from there to the re-lock |
|---|---|---|
| f400, stopped | 45 deg, 0.18 lw | - (0.73 s more with the profile) |
| f2350 at 43-53 deg | 0.19-0.26 lw | 0.2-0.4 s |
| f2829, stopped | 66 deg, 0.31 lw | - (0.8 s more with the profile) |
| f2350 / f922 / f1904 at 65-67 deg | 0.44 / 0.43-0.45 / 0.49 lw | 0.8 / 0.5-0.7 / 0.4 s |

- f400 would probably have re-locked. f2829 is ~0.1-0.2 lw further out than the good holds and may need all of the 0.8 s: a wheel over the line or an exit is possible.
- **Not proven:** the car stands after the stop, so neither the log nor the video shows what it would have seen. Only a drive can.

**B. The false flip (f1391 -2.03, f1395 -4.77):**
- **What was read:** at f1391 the board's OUTER line was taken as the centre line, from three points only (rows 329-351); the "left edge" was mostly shades of the floor. The fitted curve folds to the left and is read far beyond
  its points, at row 245. An edge line, not a dash chain. f1395 is not reproduced by the replay.
- **Why the votes passed:** f1391 was the filter's forced re-lock (third reject in a row) at confidence 0.301, `flip_conf` is 0.30; `et_mid` was still set from f1368 (+0.86, 0.93 s before); 0.17 s between the votes (window 0.6 s).
- **Why the reach guard let them:** it needs the near centre >= 0.2 lw on the left too; at f1391 it was 0.14 in the replay (the live value is not logged). At f2819-2828 (stop A) the reads of about -2 cast no vote.
- **Why the right reads did not clear them:** only a read the filter accepts clears votes. f1392 (+3.09) was rejected, because the filter had just locked to the left. The right reads from f1368 to f1391 were one-edge reads or rejected.
- **Existing profiles:** with the live filter state put in, the flip happens with `_pink`, `_latch3` and `_u2hold` as well (at f1392). `chain_pink` acts on dash chains only, the lock guard does not touch the side.
- **Other drives:** 63 flips in the 15 logs with vote columns. In 52 of them the detector's own read is logged, and f1395 is the only one with a strong tier-0 read for the current side between the votes. Votes in a hold older than
  0.4 s: only here and at E1 (135411 f356, the bottle, also false; its detector reads are not logged). The four logs of 2026-12-21 have no vote columns.

**Decision (user, 2026-12-25):** drive `s14y10b_u2hold` on its own next, no code. Check at each long right hold: did `et_ext` fire, and did it end in a pass, a stop or an exit (overhead video needed).
**Candidate for B, not implemented:** a key, off by default: a tier-0 detector read >= `flip_ef` for the current side clears the votes even when the filter rejected it. In the logs it would change f1395 only. **Superseded: it misses the false flip of the next drive (134126 f207); implemented in another form, see "S14y14 flip wait" below.**

### Drive 20261225_134126: `s14y10b_u2hold`, pink board 3 (no sign, red "start"), trim -11: one exit (U1) and one stop (U2), the longer hold never fired (2026-12-25)
New car, 122 s, cap 30 %, logged charge `full`, laptop on mains: 24.8 fps, 17.0 / 23.9 ms per frame (p50 / p95). Overhead `races/20261225_134137.mp4` (hand-held; about the telemetry clock, to ~0.5 s). User: an exit in the first U and a stop in the
second U, both in lap 1; the rest fine, with a slight pull to the left in some bends.
- **`et_ext` never fired**, so this drove as `s14y10b`: the longer hold is still untested. Eight other right holds of 0.7-1.9 s ended by themselves, the longest 1.93 s after the last trusted read (f1142-1190).

| event | what happened | fault |
|---|---|---|
| exit, U1, t 8.4 (f207) | mid-U, two false left votes (f205 -1.34, f207 -1.56) flipped `turn` from right to left; full left from there, blind left hold f212-257, stop f258 on the floor | **B, the false flip**, here in pass and not in a hold |
| stop, U2, t 23.3 (f578) | the hold started LEFT (old side), a vote turned it right one frame later (f532); it ran out at 2.03 s | **A, the run-out, not covered by `hold_ext`** |

- **B again, and the candidate of the section above would not have caught it:** between the two votes there was only a one-edge right read (f206 +1.04), no tier-0 one. The strong tier-0 right read came just before the first vote (f203 +4.00,
  rejected by the filter). The filter's lane width was 457 px there, against a median of 253: the reads were wrong from about f187 on. The replay does not reproduce the flip.
- **Better separator, all 56 flips of the 12 logs with detector reads:** a tier-0 detector read >= 1.0 for the current side at most 0.2 s before the flip, accepted by the filter or not. It holds for both false flips (0.13 s, 0.17 s)
  and for one good one (193813 f247, 0.16 s: there `turn_confirm` takes the side one frame later anyway). At 0.15 s it misses f207, at 0.25 s it also delays three more good flips: **the margin is thin and rests on two cases.** E1 cannot be checked (no detector reads in its log).
- **Existing profiles on f207, by their rules:** `_start`, `_side` and `_weak` act at the start of a hold and would see left reads or a side taken by votes; the lock guard of `_latch3` lets go after two left reads. `_pink` not known (no dash chain in the replay).
- **Why `hold_ext` did not fire at f578:** it looks at the last trusted read in PASS, f527 +0.25 (limit 1.4). The strong reads came inside the hold (f531 +4.86, f532 +2.98, f533 +2.05; two trusted frames, three are needed to end a hold) and do not count.
- **It would probably have helped there:** the car stood inside the lane, 74 deg from the outer line and 0.7 lane widths from it. f1142-1190 passed through the same pose (77 deg, 0.75) and re-locked 0.6 s later; the longer hold gives 0.8 s.
- **Candidate for A, not implemented:** a hold whose side was taken by a vote flip during that hold counts as taken on a strong read. In the logs it adds this stop and 171110 f447 (U2 too; whether the car was still on the lane there is not checked).
- **Pull to the left (after lap 1):** lat +0.30 on the straights and +0.32 in right bends (+ = car left of the centre); 163157 +0.25 / +0.40, block 7 +0.28 / +0.38 on the straights. The known picture at trim -11, not new.
- **At the time:** both candidates needed code (keys off by default, own trial profile). B was then approved and implemented (next section); A is still open.

### S14y14 flip wait: a false vote flip mid-U is held back (2026-12-25; trial profile `s14y10b_wait`)
`edge_track.flip_wait_s` (0 = off, 0.25 in the trial profile): a vote flip waits while the detector's last tier-0 read >= `flip_ef` on the current side is at most this old, accepted by the filter or not. debug.csv adds `et_wait` in profiles with the key only.
- **Live logs:** both false flips are held back (163157 f1395, 134126 f207). Four good flips come one frame later (193813 f247, 191142 f287, 201142 f1417 and f2561). Key off = the live drive.
- **Why 0.25 and not 0.2:** 0.2 held 134126 f208 by 1 ms only. The value still rests on two false flips.
- **Sim smoke test only, with 0.2** (`real_pink_new`, seeds 203-206, 90 s): the same as s14y10b (4 exits, 1 stop). No regression and no sign of a benefit. **0.25 has not been run in the sim.**

### Drive 20261225_140255: `s14y10b_wait`, pink board 3 (by the car camera only), trim -11: two exits in one lap, the flip wait never fired (2026-12-25)
New car, 92 s, cap 30 %, logged charge `full`, mains: 24.8 fps, 17.1 / 23.4 ms (p50 / p95). No overhead video: from the log and the car camera only. The user reported one exit, in the first U, and blamed a person walking by.

| event | what happened | fault |
|---|---|---|
| exit, U1, t 36 | the wheel eased mid-U (mean 61 over the last 13 frames before the hold, 78-93 in the four good passes) as the read fell to 0; then f891-894 read left (-1.3 to -1.9) and the wheel went to full left for two frames. Over the outer line, still on the board, stopped at t 37.9 and re-locked by itself | the outer line read as the centre line, in pass; the side did not flip, so `flip_wait_s` does not cover it. **No fix yet** |
| exit, U2, t 42.2 (f1052) | the hold started LEFT, the side of the bend before, although four detector reads in a row were right (+2.7 to +5.9); full left off the board, stopped on the floor, put back by hand | stale side. Fed through the tracker, `start_reads` 2 starts this hold on the right |

- **The person is probably not the cause:** they enter the picture at f906, about half a second after the false reads, and the reads lie on the outer line. A shadow cannot be ruled out.
- **The other nine right holds ended by themselves.** Lap about 14.5-14.9 s (U1 to U1), mean speed command 21.1 %.
- The feed of event 2 needed the near offset of f1051 and f1052 from the replay (not logged in a hold); with it the key-off run equals the live log. `s14y10b_weak` does not change this hold.

### Drive 20261225_142113: `s14y10b_sw33` (start + wait + v_max 33), pink board 4 (camel sign), trim -11: no full exit, one stop, wide out of U2 (2026-12-25)
New car, 91 s, cap 33 %, logged charge `full`, mains: 24.8 fps, 17.0 / 24.1 ms. Overhead `races/20261225_142126.mp4` (hand-held; = telemetry + ~0.3 s). Profile = `s14y10b_wait` + `start_reads` 2 + pd `v_max` 33. It had not been run in the sim.
The block tool refused a cap above 30, so its limit `MAX_CAP` is now 33 (the default cap stays 30), and `--check` tests the cap too.

| lap (overhead, start point to start point) | 1 (with the stop) | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| s | 18.7 | 13.6 | 14.1 | 14.3 | 14.8 | 14.3 |

- **3 full laps in the first 60 s from the first movement**; the 4th was complete at 60.7 s. The stop cost ~3.5 s.
- **`et_start` fired for the first time in a drive, and to the right side:** f252, U2, lap 1, the same situation as the U2 exit of 140255. The car stayed on the board, but the hold ran out at t 11.94 with the car on the outer line
  (fault A). By the video it was put back by hand: the lane came into view while the speed was 0. `et_wait` never fired.
- **Wide out of U2** (first look; **corrected by the measurement in the next section:** on the line in laps 2-5, clearly over it in lap 6 only)**:** in laps 3-6 the car runs along the outer line of the right-hand straight after U2, with both left wheels over it by the overhead frames (t 45, 58-59, 73.5, 88). More than the one wheel the user accepts, and it may
  not count in the race. The right holds there last 1.7-1.9 s, close to the 2.0 s limit.
- **v_max 33 was hardly used:** highest command 31.0 %, 13 of 2287 frames above 28 %. The most common command is 28 % (`lock_v_floor`), mean 21.6 %. Laps 2-6 average 14.2 s against 14.5-14.9 s in 140255: a small gain, few laps.
  More speed needs the slow-down rules, not the cap.
- **Decision (user, 2026-12-25):** first the wide exit from U2, then the slow-down rules / speed. Open besides: the U1 exit of 140255, fault A, and the full sim of `s14y10b_wait` / start + wait at 0.25.

### S14y14 wide out of U2 in 20261225_142113: diagnosis, closed without a code change (2026-12-26, offline)
Method: the overhead videos registered to the board (100 x 70 cm) and the car tracked, corrected for its height; about +-0.5 cm. Live debug.csv for the reads; the PD's parts from a replay of `original.mp4`.
**The boards differ:** 142113 is board 4 (number 4, camel sign), 134126 is board 3 (no sign, red "start"), 140255 most likely board 3 (car camera only). U2 is nearly the same on both (outer lines at x 67 and 97 cm).
Added for the comparison: 125648 and 130923 (board 4, cap 30, trim -11).

x = across U2, 20 cm from the board's edge on the way in: left line 67, lane centre ~74; on the way out the outer line is at 97. 90 deg = along the straight. Last column: outer edge of the left wheels past the outer line.

| lap | x in | angle | first strong right read t | wheel 100 at t | cm/s before / in U2 | hold s | x out | worst past the line, cm |
|---|---|---|---|---|---|---|---|---|
| 1 | 73.9 | 83 | 9.83 | 10.10 | 28 / 17 | 1.83, stop | - | on the line |
| 2 | 72.1 | 77 | 28.13 | 28.23 | 29 / 18 | 1.15 | 94.0 | +0.2 |
| 3 | 74.4 | 88 | 41.70 | 41.90 | 27 / 17 | 1.77 | 95.7 | +0.4 |
| 4 | 74.1 | 84 | 56.04 | 56.23 | 28 / 17 | 1.80 | 95.4 | +0.2 |
| 5 | 72.8 | 83 | 70.33 | 70.50 | 28 / 16 | 1.90 | 94.8 | 0.0 |
| 6 | 75.2 | 84 | 85.03 | 85.07 | 28 / 18 | 1.73 | 96.9 | +1.7 |

- **Cause 1, in the U: the way in sets the way out.** Radius at full right lock 10.4-10.6 cm in every lap; the car comes out 21.5 +- 0.6 cm to the right of where it went in (11 passes of 4 drives, r 0.89). In at the lane centre = out
  with the left wheels on the line. The wheel stayed at 100 through the whole U. Lap 2 went in 0.7-3 cm further left, because it was already closer to the inside in the left bend before U2. Lap 1: the lock started 2-3 cm later (three grace frames).
- **Cause 2, on the right-hand straight: the PD does not bring the car back.** `wide_entry` moves the target 2 cm to the left there, and `inside_hold` then drops the near term (43-96 % of the frames; laps 2, 4, 5, 6; the replay of
  lap 3 does not match the log). The car stays ~4 cm left of the centre at wheel 53-62. Laps 2 and 5 came out inside the line and drifted onto it; in laps 3, 4 and 6 the car was there already at the end of the U.
- **The cap of 33 did not cause it.** Worst past the line at cap 30: +1.7 / +1.2 (130923), +1.5 / +1.2 (125648), +0.4 / +0.4 / -0.4 / +0.9 (134126). 140255 has no overhead video; its log shows the same on the straight (lat 0.51-0.66).
  With 33 the car enters faster (28 against 18-23 cm/s) and the lock mostly starts 3-6 cm deeper, so there is less room at the top of the U.
- **Existing profiles do not cover it** (live log and their rules): `_latch3` no release mid-U; `_u2hold` only lap 1 reached 2.0 s, with a last trusted read of +0.53 against the limit 1.4; `_pink` acts on objects read as dashes.
- **`wide_entry` smaller or off instead of new code** (steering u without the D term, open loop, the same frames; + = right):

| `we_max_off_m` | straight after U2 (laps 2, 4, 5, 6) | way into U2 (laps 2-6) |
|---|---|---|
| 0.02 (now) | +0.05 to +0.21 | -0.31 to -0.05 |
| 0.01 | +0.19 to +0.39 | -0.25 to +0.06 |
| off | +0.39 to +0.61 | -0.18 to +0.19 |

- Off helps the straight but pulls the car right on the way into U2, which costs room on the way out; S14y9 had 8 exits without it and 4 with it (16 seeds, old car model). So it stays on.
- **Not proven:** why the way into the left bend differs from lap to lap, whether speed plays a part, and that the car would come back in a closed loop.
- **Decision (user, 2026-12-26): closed, moved to the backlog.** If it comes back: first a trial with `we_max_off_m` 0.01 (config only), sim before any drive. To ask the lecturer: do two wheels on or over the line void a lap? If so, it goes first again.

### S14y14 sim of start + wait (`start_reads` 2 + `flip_wait_s` 0.25, v_max 30) against `s14y10b`: failed by one exit (2026-12-26)
`real_pink_new` on x_pink, seeds 200-247, 90 s, 25 fps, a temporary profile (not in the repo). Criterion set before the run: exits not above s14y10b, and exits + stops not above s14y10b.

| seeds | s14y10b exits / stops | start + wait exits / stops | `et_start` | `et_wait` |
|---|---|---|---|---|
| 200-223 | 9 / 4 | 10 / 4 | 1 | 2 |
| 224-247 | 5 / 5 | 5 / 4 | 1 | 1 |
| all 48 | 14 / 9 | **15 / 8** | 2 | 3 |

- **Failed:** 15 exits against 14. Exits + stops are equal (23 / 23). The same totals as `start_reads` alone (2026-12-24): the wait rule changed no exit and no stop.
- **`et_start`** (seed 205 t 13.2, seed 225 t 66.3, way into the bottom-right U): both passes clean where s14y10b stopped. Seed 205 then has an exit at t 57.8 and another stop at t 35.1, with no rule active: maybe chance, not proven.
- **`et_wait`** (seeds 204, 210, 239, one frame each, same place): it held back a flip for one frame; no exit or stop in these runs with either profile. No sign of a benefit in the sim.
- Clean laps 204 of 224 against 203 of 222, median 16.68 s in both.
- s14y10b was run in the 5 seeds where a rule fired and in 200-202. In the other seeds it is taken as equal: without a firing the rules change nothing (200-202 identical in every field), and its totals match the runs of 2026-12-24.
- **Status:** start + wait stays a trial, not a default. No threshold was tuned. Decision (user, 2026-12-26): on to the slow-down rules with s14y10b as the base; `start_reads` is checked again on top of them later.

### S14y14 slow-down rules: what takes the speed, and a trial of `hold_v_floor` 19 that failed on lap time (2026-12-26, offline, no code or profile change)
Drives: 142113, 130923, 125648 (board 4), 134126, 140255 (board 3). PD's inputs were rebuilt from debug.csv, with the sent commands as the history: |rule - live speed| is 0.05 points at p95 in all five drives, so no
video replay is needed. Place and speed come from the overhead tracks (140255 has none). Seconds saved are from a first-order speed model along the same path: an estimate, not a measurement.

**Points taken off the command** (trusted frames, share of each term by Shapley, range over the four drives with an overhead video; `v_max` 33 in 142113, 30 in the others):

| part of the lap | kappa | abs(e_far - e) | abs(e) | the lock floor gives back |
|---|---|---|---|---|
| straights | 4.2-5.4 | 2.5-3.3 | 1.4-2.2 | 1.2-1.8 |
| C1, C2 (right corners) | 2.6-4.9 | 3.0-4.1 | 1.8-3.2 | 1.7-5.5 |
| S1, S2 (left bends) | 2.4-3.9 | 3.0-5.7 | 1.7-3.3 | 3.3-5.8 |
| U1 | 2.1-3.9 | 3.4-5.6 | 2.2-3.0 | 5.1-6.7 |
| U2 | 2.1-3.7 | 3.7-4.2 | 2.2-4.6 | 4.8-6.6 |

- **Holds:** 11-15 % of the moving frames, at 16 % where the rule alone gives ~20.5 %. Outside holds and grace the confidence takes nothing. The shift of `wide_entry` hardly changes the speed.

**Time per part of the lap** (142113; the last column is the gain if every moving frame were at 28 %, range over the four drives without the crawl below):

| part | s | command | cm/s | upper limit, s |
|---|---|---|---|---|
| bottom straight | 2.90 | 22.7 | 24 | 0.7-1.2 |
| U2 | 1.93 | 17.4 | 16.5 | 0.6-0.9 |
| right straight | 1.85 | 23.0 | 22 | 0.3-0.7 |
| middle straight | 1.57 | 22.9 | 20 | 0.3-0.5 |
| left straight | 1.56 | 23.6 | 25 | 0.4-0.9 |
| U1 | 1.18 | 24.5 | 20.5 | 0.3-0.7 |
| C1 + C2 | 1.15 | 26.1 | 21 | 0.3-0.5 |

- **Why the cap of 33 hardly matters:** the next motor step starts at 31.25 %, the highest command was 31.0 %: it was never used. The rules leave about a quarter of what the cap adds (3 points of cap = ~0.5 point of command).
  Against `v_max` 30, 33 lifts 8-10 % of the trusted frames by a motor step, 38 lifts 23-32 %.
- **The fast way into U2 in 142113 is the car, not the cap:** the command before U2 was 22.1 % against 22.6-23.7 % in the others, but at the same place and the same motor step the car was ~30 % faster. Cause not known; the battery voltage is not logged.
  The lock also began 2-6 cm deeper at C1 and C2, hardly at U1. U1 and U2 have no room left: the car already gets to the outer line there.
- **Slow-down on the straights = noise in kappa, not the constant offset.** More than 20 cm from a bend 27-41 % of the frames are on the upper motor step; without the constant offset 0-3 points more, without kappa 92-96 %.
  At most 0.6-1.1 s a lap, and that is what the closed dead band tried. In the last 12 cm the bend is real.
- **134126 lost 2-4 s in every lap to something else:** a crawl at 3.9 cm/s at the same spot (x 46, y 40, middle straight). The other drives pass there at 15-19 cm/s with a similar command and wheel. Suspected: the board or the floor under it; not proven.
- **Not chosen:** `v_max` 38 (0.6-1.4 s by the model) lifts the motor step in 10-53 % of the frames before C1 and 7-25 % before U1, the same kind of faster entry with which the dead band failed.

**Trial: s14y10b + `hold_v_floor` 16 -> 19** (one motor step up, only in holds and grace; a temporary profile, not in the repo). `real_pink_new` on x_pink, 90 s, 25 fps. Criteria set before the run:

| seeds 200-247 | s14y10b | hold 19 | criterion | |
|---|---|---|---|---|
| exits (of them in the bottom-right U, U2) | 14 (11) | 14 (14) | <= 14 | passed, on the limit |
| stops | 9 | 1 | - | |
| exits + stops | 23 | 15 | <= 23 | passed |
| clean lap, median | 16.68 s | 16.87 s | <= 16.4 s | **failed** |
| clean laps / laps | 203 / 222 | 215 / 228 | - | |

- **Failed as a speed change.** The first lap, clean in both runs of a seed, is 0.20 +- 0.06 s faster on average (42 seeds), about 1 %; the median over all clean laps also holds more laps, from other seeds.
- **The forecast (0.3-0.8 s) was wrong:** it took a faster hold to end sooner. In the sim the time in holds stays the same (2.10 -> 2.06 s a lap).
- **Exits:** 6 seeds have one more, 6 one fewer. **Stops:** fewer in 5 seeds, more in none. There was no criterion for stops, so these seeds cannot approve the change for that.
- The sim has no motor steps: 16 -> 19 % at steady lock is x1.8 there, against x1.5 measured on the car.
- s14y10b is the saved run of the same day; seeds 200 and 216 were run again and are identical.

**Second trial, against the stops only: failed on exits, closed** (new seeds 248-295, both profiles run, same sim; both criteria set by the user before the run):

| seeds 248-295 | s14y10b | hold 19 | criterion | |
|---|---|---|---|---|
| exits | 15 | 20 | <= 15 | **failed** |
| of them in the bottom-right U (U2) | 14 | 19 | reported apart | |
| stops (all in U2) | 10 | 3 | <= 5 | passed |
| clean laps / laps | 203 / 225 | 213 / 235 | - | |
| clean lap, median | 16.41 s | 16.27 s | - | |

- **The drop in stops repeats:** 19 -> 4 over all 96 seeds. In the 12 seeds whose first event with s14y10b was a stop, hold 19 passes that place clean in all 12.
- **The price is in the same U:** exits in U2 25 -> 33 over the 96 seeds, all exits 29 -> 34. More exits are not proven (12 seeds have more, 10 fewer; bootstrap 95 % of the difference -5 to +16), and neither is safety.
- **Decision rule:** one exit disqualifies the lap, a stop costs ~3.5 s, so `hold_v_floor` stays 16. No profile was added to the repo.

### S14y14 U2 exits in the sim: the lock radius, measured again on the car (2026-12-26, offline, no code, profile or calibration change)
Question: 25 of the 29 exits of s14y10b (`real_pink_new`, seeds 200-295) are in the bottom-right U (U2). Is that the car or the sim?
Method: 13 drives on the U-board with an overhead video, each registered to the sim's own board lines (local scale 0.99-1.00, 0.96 in 125648, removed); the car's middle at a height of 1.5 cm; circle fits while the wheel is at full right.
In the sim the 12 seeds with an exit were run again with a log per frame (identical to the saved runs). All lengths in cm. "Axle past the line" = the second wheel of an axle, the sim's exit rule.

**1. The two radii were not the same point.** The overhead follows the middle of the body, 2.0 ahead of the point that does not slide sideways; the sim's 10.27-11.28 is the rear axle, without `steer_bias_deg`. Both at the middle:

| lock radius to the right, middle of the body | mean | range |
|---|---|---|
| car, U2, 46 passes in 10 drives | **10.78** (+-0.06, and about +-0.15 for height, scale and settling) | drives 10.51-11.01, passes 5-95 % 10.43-11.06 |
| sim draws, seeds 200-295 | 11.01 | 10.27-11.53 |
| car, U1 (short arcs) | 11.0 | +-0.3 per pass, too noisy to use |

- The method itself, run on sim paths with a known radius, is off by +0.04 in U2. The 10.4-10.6 of the section "wide out of U2" was 142113 only.

**2. Between drives, speed, trim:**
- **Trim: no difference.** On the same day (2026-12-23) -11 gave 10.57 and 0 gave 10.51-10.76 (3 drives). Expected: both settings send CH1 224 at full right.
- **Speed: none seen.** Inside a drive -0.03 +- 0.02 per cm/s; the fastest drive (142113) has one of the smallest radii, 10.61.
- **Between days, maybe:** 10.96-11.01 in four drives of 2026-12-21/22, 10.51-10.76 in the six of 23-25, but the one good pass of 111534 (the 21st) is 10.76. Found after looking; the board or the registration is not ruled out.
- **Inside a pass** the first half is wider than the second, 11.2 against 10.6 (sim: 0.1). A slower way to the lock or the falling speed: not separated.

**3. The 25 exits are one kind: right side, wheel at full lock, the circle too wide by a few mm.** No wrong side, no release mid-U (three of them have 1-4 frames at wheel 75-80); in 4 the hold ran out first and the car rolled over the line.
- A circle from the point where the wheels reach the lock gives the axle +0.1 past the line in the exits (10-90 %: -0.15 to +0.35) and -0.6 in the other 32 passes of the same cars (AUC 0.94). The same 25 entries at radius 10.75: all inside, by 0.2-1.6.
- **Same car, exit against no exit:** the car goes into U2 0.48 +- 0.12 further right. Lock command 1.2 +- 0.6 deeper (not proven). Heading, speed and hold length: no difference.
- 1 cm of radius moves the car 1.9 outward, 1 cm of entry place 1.0.
- **Test of the cause (in memory only):** the 24 widest and the 24 tightest cars traded radii, everything else of each seed as drawn:

| 24 seeds each | U2 exits as drawn | radii traded |
|---|---|---|
| wide cars (11.21-11.53), given the tight radii | 21 in 9 seeds | **1 in 1** |
| tight cars (10.27-10.83), given the wide radii | 0 | **24 in 9** |

- 22 of the 25 exits come from the 30 seeds above 11.16; the 65 seeds between 10.43 and 11.16 have 3 exits in 301 laps.

**4. The real car fails in the same way, but for another reason.** 55 U2 passes on video, 53 to the right side:
- **The sim's kind** (right side, full lock, a whole axle past the line, +-0.5): 3 passes that drove on (193813 t 37, 201142 t 71, 225601 t 33) and 4 that stopped on the line when the hold ran out (125648 t 28, 142113 t 10, 171110 t 65,
  and t 16 after a short start to the wrong side). Seen on the video frames too, except 171110 t 16. 3 of 53 is about the sim's rate (21 exits without a stop in 447 laps): 2-15 % against 3-7 %.
- What decides it on the car is the place it goes in (r 0.76 with the axle), not the radius (r 0.0). It goes in 1.1 further left than the sim, but spreads more than twice as much (sd 0.97 against 0.41).
- **Other kinds, none among the sim's 25:** the wrong side (125648 t 70 on video; 171110 t 37, 140255 t 42 and 215836 t 87 from the logs), a side flipped mid-U by a bottle (135411 t 13), a release mid-U (111534 t 17: wheel 50 at t 22.0, then over the line).
- With a tight radius (10.27-10.83) the sim's median axle is -1.7, the car's -1.5; with a wide one -0.4. So the measured radius also gives the right margin (partly luck, see the next section), but the sim's spread stays too small (sd 0.56 against 1.33).

**Cause:** the sim draws right locks wider than any drive showed, and those cars make 22 of the 25 exits. An exit count in U2 on these draws mostly counts how many wide cars the seeds hold.

**Not proven:** why the real entry spreads so much; whether the car's radius really changed between the days; the radius off the pink board. Also seen, not studied: the sim goes into U2 slower than the car at about the same command (16 against 21.5 cm/s); its speed curve is the old car's.

**Recommendation (approved and done 2026-12-27, next section): correct the calibration.** `max_steer_right_deg` in `car_real_pink_new.yaml` from 22.2 [21.65, 22.8] to **22.65 [22.4, 22.9]**. With the drawn wheelbase and bias this gives 10.77, 5-95 % 10.42-11.14, which is the measured spread. It is set from the drives, not from the exits.
- Then a new base for s14y10b on seeds 296-391. Check set now: the median axle in U2 between -1.9 and -1.1 (car -1.5). The exit count is reported, not judged.
- **Warning:** there will be few exits in U2, fewer than on the car, because the sim's entries spread too little. After it, a trial must also report the axle margin per pass; "no exits in the sim" does not show U2 is safe.
- Decisions already taken (start + wait, `hold_v_floor` 19) are not reopened by this.

### S14y14 right lock corrected in the sim, new `s14y10b` base (2026-12-27, seeds 296-391; no profile or driving change)
Approved by the user. `max_steer_right_deg` in `car_real_pink_new.yaml`: 22.2 [21.65, 22.8] -> **22.65 [22.4, 22.9]**, nothing else. x_pink, 96 seeds, 90 s, 25 fps.
Check set before the run: the median axle in U2 between -1.9 and -1.1 cm (car -1.5; same measure as in the section above). Exits are reported, not judged.

| s14y10b | exits (U2) | stops (U2) | laps, clean | clean lap median / best | U2 axle, median |
|---|---|---|---|---|---|
| **new base, 296-391** | **6 (5)** | **19 (18)** | 460, 436 | **16.42 / 13.57 s** | **-1.48 cm** (460 passes) |
| 296-343 | 1 (1) | 8 (8) | 227, 218 | 16.62 / 13.57 s | -1.46 |
| 344-391 | 5 (4) | 11 (10) | 233, 218 | 16.21 / 13.71 s | -1.50 |
| old calibration, 200-295 | 29 (25) | 19 (17) | 447, 406 | 16.55 / 13.52 s | not logged for all seeds |

- **Passed:** -1.48, 95 % -1.61 to -1.35 (bootstrap over seeds). Drawn radii at the middle of the body: mean 10.76, 5-95 % 10.41-11.11, 10.29-11.23 (car 10.78, 10.43-11.06).
- **The match of -1.48 with the car's -1.5 is partly luck (second review, 2026-12-27).** The sim goes into U2 1.1 cm further right than the car (X at Y 20: 74.35 against 73.25). In the sim 1 cm of entry place moves the axle by 1.0 cm and 1 cm of radius by 1.8,
  so the car's own entries at R 10.78 should give -2.5; measured -1.48 (53 passes, 12 drives). From the same entry the real car ends ~1 cm wider than the sim; the two errors cancel, and the check was weaker than it looked.
  The corrected radius stands, it was measured directly. Limits: most real entries lie left of the sim's range (extrapolated), and heading (80 against 89 deg) and speed (21.5 against 16.4 cm/s) are not in the fit. Cause unknown.
- The seeds differ from the old base, so the lines are not paired. The lap time moves by 0.4 s between the two halves of the new base, so 16.42 against 16.55 is no difference.
- **Four of the 5 exits left in U2 are not the old kind** (a full lock that is too wide): in 330, 352, 374 and 382 e_far collapses mid-U (to between -0.3 and +0.3), the wheel command drops below 90 for 0.12-0.24 s (down to 27-42), the hold brings it back
  too late and the car goes over the outer line; a circle at the drawn radius would have stayed inside by 0.5-2.5 cm. In the fifth (350) the hold ran out at 2.08 s and the car rolled over the line, as in 4 of the old 25.
  The car has the same release: 111534 in U2 and the three bad U1 passes of 201142. That it alone decides these four was not tested.
- **How far the wheel lets go separates the exits, not that it lets go (second review, 2026-12-27).** 474 U2 passes (with the 14 that a hand ended), lowest wheel command in the first three quarters of the U:

| lowest wheel | passes | exits |
|---|---|---|
| below 50 (seeds 330, 352, 374, 382) | 4 | **4** |
| 50-60 | 0 | 0 |
| 60-90 | 88 | **0** |
| 90 and more | 382 | 1 (350, the hold ran out) |

- Only 4 cases, split after looking at the data; that the release causes the exit was not tested. By length alone (3 frames or more below 90) it is 24 passes with 4 exits, which hides the split.
- **Release and stop are two faults:** of the 38 passes in which the tracker stopped, none had a deep release.
- **Exits alone are too weak a criterion for a trial on this:** 4 -> 0 on 96 seeds can be chance. Count the deep releases too, judge the same pass, and check on the live logs of the car.
- **What the sim does not show:** a U2 entry to the wrong side, 4 recorded cases on the car (125648 t 70, 171110 t 37, 140255 t 42, 215836 t 87), as many as the recorded releases there (111534 in U2, three U1 passes of 201142).
  Fixing the release alone does not clear the way for more speed.
- The sixth exit is in U1 (360, t 7.4), not looked at.
- **Still wrong in the sim:** the axle spreads too little (sd 0.59 against the car's 1.33) and the sim's car enters U2 at 16.4 cm/s, the real one at 21.5. A whole axle over the line without a stop: 4 of 460 passes, on the car 3 of 53.
  So few exits here do not show that U2 is safe: every trial also reports the U2 axle margin.
- **Side effect:** the lock guard of the trial profile `s14y10b_latch3` (off by default; driven once, 201142, where the guard never fired) takes its car model from the same file, so its model moved too; the old latch v3
  sim numbers belong to the old calibration.
  `test_s14y14_lock_guard.py` had 22.2 written in it and now has 22.65. All 886 tests pass.
- **This is the base for the next trials** on `real_pink_new`: compare on seeds 296-391. Sim counts of `real_pink_new` from before 2026-12-27 are not comparable with it. Start + wait and `hold_v_floor` 19 stay closed.

### S14y15 the wheel lets go mid-U: cause tested, one trial proposed (2026-12-27, offline, no code, profile or calibration change)
Question: is the mid-U wheel release the cause of 4 of the 5 U2 exits left in the new base, and what sets it off? Base: s14y10b, seeds 296-391 (section above).
Heading: 90 = driving into the U, 0 = along its bottom. "Same pass" = the run is identical to the base up to the release. All sim tests were made in memory only.

**1. The 88 "shallow" releases are mostly something else.** 77 of them are at the way in (heading above 60, median 88), where the wheel is still settling. Only the middle of the U (heading 60 to -45) compares:

| lowest wheel, mid-U only | passes | exits |
|---|---|---|
| below 50 (330, 352, 374, 382) | 4 | 4 |
| 65-90 | 11 | 0 |
| 90 and more | 459 | 1 (350, the hold ran out) |

**2. What the detector reads there.** The car's own dashes leave the picture at the bottom right, and the far end of the centre curve then rests on the outer line:
- 330, 374: 3 points on the last dash, the rest computed from the outer line. They lie to the left of the dash, the parabola through both folds back, and the far row reads +0.34 / +0.10 (tier 0) with the U still turning right. 352: the same with 1 dash point (+0.48, tier 1).
- 382: no dash in view, the outer line itself is taken for the centre line (-0.13).
- PD makes it worse: its prediction turns the filter's +0.27 into -0.99 in 374 (wheel 41).
- **Why only these 4:** normally the hold (full lock) has started by then, at heading 23 in the median; at heading 10 to 0 only 63 of 473 passes are still without one. Low reads during a hold do nothing. In the 4 the low read was accepted
  before the hold, and the grace then kept that read for up to 3 more frames. Of the other accepted low reads, 355 had a good read on the next frame (wheel 65 for one frame) and in 335 the wheel stayed at 100.

**3. The release causes the exit (tested both ways).**

| same pass | 330 | 352 | 374 | 382 |
|---|---|---|---|---|
| base | exit | exit | exit | exit |
| wheel kept at lock until the hold | **no exit**, axle -0.45 | **no exit**, -2.04 | **no exit**, -2.21 | **no exit**, -1.65 |
| wheel not below 65 | exit | no exit, -0.22 | no exit, -0.03 | exit |

A 5-frame release put into the first U2 pass of 16 other seeds, at heading 15 (the first 16 seeds whose first pass was clean):

| 16 passes | exits | stops | axle, median |
|---|---|---|---|
| as they were | 0 | 0 | -1.73 cm |
| wheel down to 71 | 6 | 1 | -0.30 |
| wheel down to 41 | **14** | 1 | -0.10 |

- So "60-90 is harmless" was wrong: a shallow release in the middle of the U also costs more than 1 cm. The 88 were harmless because of where they were.

**4. The car: the same fault in 201142 and 135411, another one in 111534.** Live logs, and a replay of the (lossy) video for the points:

| release | what is read | same as the sim? |
|---|---|---|
| 201142 lap 1 f146, 135411 f746-747, f950 | a 10 px piece of the outer line is taken for a third dash; the curve folds back | same picture, another way in the code |
| 201142 lap 1 f150, lap 8 f2811-2812 | last dash + points computed from the outer line | yes |
| 201142 lap 8 f2816-2817, 135411 f961-964 | no own dash in view | as 382 |
| 201142 lap 3 f915 | -0.48 accepted after 3 refused reads; the replay does not show it | not known |
| 111534 f548 | the camera sees the floor beyond the outer line; a floor seam is read as the centre line and ends the hold | **no** |

**5. `s14y10b_latch3` starts in 1 of the 4 (330, exit gone).** What blocks it:

| case | blocked by |
|---|---|
| 352 | e_far fell 0.76 (limit 0.8) |
| 374 | last full lock 0.13 s ago (limit 0.12); on the two frames before, e_far was still above 0.55 |
| 382 | estimated turn 106 deg (limit 100) |
| 201142 lap 1 | fall 0.796 (limit 0.8), then the last lock was too long ago |
| 201142 lap 3 | e_far -2.23 (limit -1.0), and wheel 0 resets the guard |
| 201142 lap 8 | e_far 0.69 (limit 0.55) and fall 0.77 |
| 111534 | e_far -1.20; no e_far history after a hold; estimated turn 451 deg after 5 s at lock |
| 135411 E3, E4 | not blocked, starts at f747 and f951 |

**6. Tried in memory and not recommended:**
- **Looser limits for latch v3** (fall 0.7, windows 0.2 s, turn up to 120): all 4 sim exits gone, but on the 21 car logs it starts on 6 of the 15 known false releases (now 5) and holds back **39 real bend exits (now 2)**, most for 2-5 s.
- **Full lock during the grace only:** 330 still goes out; on the car logs 41 of 115 such graces would delay a wheel that really was leaving the lock (1-3 frames).
- **"The curve folds back" as the sign:** 4 of 9 false releases against 100 of 236 other lock exits: no use.

**Not proven:** how often this decides an exit on the car (no closed-loop test there); 201142 f915; what the proposed rule does to real bend exits. The sim is optimistic in U2 (from the same entry the car ends ~1 cm wider) and never enters on the wrong side.
The 15 known false releases come from the earlier sections, and "real bend exit" means here that the live wheel did not go back to lock.

**Recommendation (step 1 run 2026-12-27: failed, the rule is closed, see the next section): one trial, "the far end needs the car's own dashes"** (trial profile, off by default, s14y10b untouched). Only within 0.2 s of a full lock: with 3 or more points on the near dashes, points beyond them that come from the outer line
do not enter the fit; with fewer, the read is not trusted. On the bad frames the near dashes alone read +1.9 (330) and +3.2 (374) instead of +0.34 / +0.10, and +2.3 to +3.5 on the 6 car frames of 201142 and 135411 that have enough of them.
It does not cover 111534, and probably not 382. Criterion, set now:
1. **Car videos first** (corrected 2026-12-27, before any run): a replay of s14y10b with the rule against a replay without it, on the same 21 videos. Only the known false releases (of the 15) that also appear in the replay without the rule
   count: the videos are lossy, and in some of the 15 the replay stays at lock even without the rule, so the first version ("at least 8 of the 15 stay at lock") could count a success where the rule did nothing. The gate passes if all of:
   - at least 6 of the 15 appear in the replay without the rule (fewer = undecided, not passed);
   - the rule keeps more than half of those at lock;
   - no real bend exit is late by more than 2 frames against the replay without the rule.

   All limits of the rule are set before the run and not changed after it. If the gate fails: stop and report, no sim. The two parts of the rule (outer-line points left out of the fit; read not trusted) are also reported separately.
   The 15 (live frames): 135411 f746-752, f760-764, f950-970; 171110 f1325-1329, f1335-1338; 225601 f660-665; 195123 f133-136, f498-505, f1505-1508, f1853-1856; 201142 f146-156, f915-918, f2811-2820; 111534 f548-551; 193813 f1868-1871.
2. **Sim, seeds 296-391, all of:** deep mid-U releases <= 1 (base 4; 9 % by chance alone), exits <= 6 and none in a pass where the rule acted, stops <= 19, clean median <= 16.6 s (16.42), U2 axle median -1.3 cm or better (-1.48).
3. Passing both only allows a drive; it does not show that U2 is safe.

### S14y15 step 1: "the far end needs the car's own dashes" failed on the car videos, closed (2026-12-27; no sim, code not committed)
47 057 frames of the 21 drives, replayed open loop with s14y10b without the rule, with it, and with each part alone. All limits and the counting script were fixed before the run. With the rule off every frame was
identical to the committed code. The rule, its trial profile and its tests were removed from the working tree; nothing about the driving changed.

**The rule as run:** near dashes = direct centre points from the nearest one on, up to a gap of more than 30 image rows, at least 3 points over at least 15 rows. It acted for 0.2 s after a full lock that a trusted read asked for (a lock kept by a
grace or a hold did not count, or the rule would keep itself going). Part 1: rows computed from the outer line, and every direct point past the gap, stay out of the fit. Part 2: with too few near points the read is not trusted.

| criterion | result | |
|---|---|---|
| at least 6 of the 15 false releases appear without the rule | 6 (the minimum) | passed |
| the rule keeps more than half of them at lock | 5 of 6 (not 135411 f950) | passed |
| no real bend exit late by more than 2 frames | **23 of 605 late** | **failed** |

| part | kept at lock | exits late by > 2 frames | late by 1-2 | hold frames (6269 without the rule) |
|---|---|---|---|---|
| both | 5 of 6 | 23 | 52 | 6863 |
| part 1 only (points left out) | 5 of 6 | 17 | 39 | 6653 |
| part 2 only (read not trusted) | 1 of 6 | 7 | 19 | 6474 |

- **Part 1 does nearly all of the good and most of the harm; part 2 hardly helps.**
- The 6 that appear: 135411 f746, f950; 195123 f498, f1853; 201142 f146, f2811. The other 9 stay at lock in the replay without the rule.
- Late, frames (* = no such exit in the live log): 171110 f1604* 43; 201142 f2087* 26; 130923 f281, f1859 and 140255 f1179* 7; 112930 f1291, 122038 f2069, 135411 f802*, 195123 f1912* 6; 112930 f94, 130923 f1220 5;
  134126 f364, 135933 f693, 193813 f1731, f2824 4; 112618 f1811, 112930 f1391, f1654, 122038 f1220, 134126 f1930*, 171110 f855, 195123 f2401, 225601 f579 3.
- **The failure does not rest on the 6 marked ones:** 17 are left without them. In most the wheel differs little (80-90 against 100); in 5 it was below 70 without the rule (134126 f1930, 135411 f802, 171110 f1604, 201142 f2087, 225601 f579).
- The rule also made a release that was not there without it: 135411 f760, wheel 35 instead of 100.

**The 30-row gap does not tell the outer line from the car's own dashes** (looked at after the run, one picture per case, by eye):
- In 12 of the 17 exits that part 1 delayed it left points out around the exit (23 frames), always direct points past the gap. In 7 of the 12 pictures they lie on **the car's own next dashes** (112930 f93, f1292, f1653; 122038 f1219, f2068; 135933 f694;
  225601 f578): the chain had skipped a clearly visible dash in between, and that made the gap. In the other 5 they lie on the outer line, on the floor past the board or on bare board.
- In all 6 releases they lie on the outer line. So the gap finds the false points, but it throws away real far dashes too, and those show that the bend ends. Other limits would not repair that, and tuning them on these 21 drives would only fit these drives.
- In the other 5 delayed exits part 1 did nothing around the exit; the delay comes from earlier frames, not looked at.

**Left without the gap:** only the rows computed from the outer line, whose origin is known for sure. That can reach at most 330 and 374 of the 4 sim releases; 352 (1 dash point) and 382 (no own dash in view) stay, so it could not reach the limit
of step 2 (at most 1 deep release). Not opened.

**Not proven:** why the chain skips a clear dash (a detector question of its own); what the 9 releases that the replay does not show would have done. The mid-U release stays an open fault of s14y10b: 4 of 474 U2 passes in the sim, all 4 exits.

### S14y16 the stops in U2: cause tested, one trial proposed (2026-12-27, offline, no code, profile or calibration change)
Question: why does the car stop in U2 in 18 places of the base (s14y10b, seeds 296-391), is it the car's own stop, and would a longer hold finish the U or put the car out?
Heading: 90 = driving into the U, 0 = along its bottom, -90 = the U is done. Axle = second wheel of an axle past the outer line, cm; above 0 = exit. All sim tests in memory only.

**1. The 18 stops.** In all of them the wheel is at full right lock and the car still rolls (5-7 cm/s) when the 2.0 s end.

| seed, t | trust lost at heading | last read e_far | at 2.0 s: heading | axle | centre dashes in view | `hold_ext` of `_u2hold` | longer hold: trusted again at |
|---|---|---|---|---|---|---|---|
| 297, 27 | 87 | +3.89 | -31 | -3.11 | no | fires | 3.03 s |
| 302, 28 | 94 | +4.81 | -53 | -2.20 | yes | fires | 2.50 |
| 308, 30 | 84 | +4.73 | -57 | -1.13 | yes | fires | 2.52 |
| 319, 13 | 87 | +0.08 | +14 | -1.99 | no | no: last read | 4.0, rolling |
| 321, 16 | 25 | +1.77 | -59 | -0.92 | yes | no: side age 0.97 | 2.64 |
| 327, 33 | 56 | +4.39 | -61 | -1.13 | yes | fires | 2.64 |
| 334, 17 | 72 | +2.95 | -33 | -2.08 | at the edge | fires | 3.66 |
| 336, 66 | 71 | +2.99 | -63 | -1.33 | yes | fires | 2.34 |
| 345, 65 | 76 | +5.34 | -40 | -1.66 | at the edge | fires | 3.19 |
| 345, 87 | 73 | +3.60 | -43 | -2.03 | at the edge | fires | 3.09 |
| 347, 16 | 34 | +4.13 | -64 | -1.01 | yes | no: side age 0.85 | 2.35 |
| 347, 57 | 58 | +4.21 | -34 | -2.32 | at the edge | fires | 3.29 |
| 362, 14 | 59 | +4.50 | -56 | -1.28 | yes | fires | 2.69 |
| 371, 57 | 34 | +1.53 | -78 | -0.87 | yes | no: side age 0.88 | 2.38 |
| 373, 16 | 36 | +2.02 | -62 | -0.79 | yes | no: side age 0.80 | 2.47 |
| 378, 39 | 33 | +4.78 | -60 | -1.50 | yes | no: side age 0.99 | 2.43 |
| 378, 64 | 32 | +3.53 | -61 | -1.36 | yes | no: side age 0.98 | 2.45 |
| 381, 56 | 47 | +1.98 | -61 | -0.74 | yes | fires | 2.62 |

- **What the camera sees at 2.0 s** (one picture per case, by eye): floor, the board on the right, and the outer line at the bottom of the picture. The detector takes the outer line for the centre line, still bending right.
  Last second: 70 % tier 0, 20 % tier 1, 10 % nothing; filter confidence at most 0.31-0.47, under `conf_trust` 0.5. The own dashes are clear in 12 pictures, further right.
- **39 right holds ran out in U2, not 18** (474 passes): 18 came to rest, 20 found the lane again while still rolling, 1 rolled out (350, an exit).

**2. Cause: the clock starts at the last trusted read, wherever that is, and does not know how much of the U is left.** A hold that ends by itself ends at heading -79 in the median (10-90 %: -85 to -74; 437 holds).

| trust lost at heading | holds | ran out | slow half of the cars | fast half |
|---|---|---|---|---|
| above 60 (before the U really starts) | 35 | 13 | 5 of 6 | 8 of 29 |
| 25 to 60 | 280 | 24 | 21 of 141 | 3 of 139 |
| below 25 | 160 | 1 | 1 of 88 | 0 of 72 |

(The 39th is 319: its hold began to the left and was turned by the votes.) So two things add up: trust lost early, and a car drawn slow.
- **The stop itself pushes the car out.** On the stop command the wheel goes from 100 to near the middle (57 in the sim; 29-61 in three car stops) while the car rolls on: 0.49 s / 2.0 cm in the sim, 0.28 s on the car.

**3. The car: the same kind of stop, earlier in the U.** Live logs and overhead video, 9 stops in 53 passes to the right (17 %; sim 8 % run out, 4 % come to rest). Medians:

| | sim, 18 stops | car, 9 stops |
|---|---|---|
| trust lost at heading 69 or more | 8 of 18 | 8 of 9 |
| heading at 2.0 s | -58 | -33 |
| axle at 2.0 s | -1.35 | -2.40 |
| speed at 2.0 s, cm/s | 5-7 | 8.8 (4.2-12.1) |
| last second: tier 0 / 1 / none | 70 / 20 / 10 % | 22 / 42 / 36 % |
| weak last read, side turned to the right only inside the hold | 1 | 3 (171110 f447, 134126 f578, 142113 f298) |

- Same: right side, full lock, still rolling, the outer line in view and nothing trusted. Different: on the car trust is nearly always lost at the way in, so more of the U is left, and there is more often nothing to read.
- The car's own holds end by themselves at -63 in the median (10-90 %: -87 to -32; 39 holds). From the 6 stops the rule covers, the car needs 0-1.1 s more to -63 and 0.3-1.5 s to -79 at its speed at 2.0 s:
  2.8 s is enough for 5 of 6 and 1 of 6, 3.2 s for 6 of 6 and 5 of 6.

**4. Why `hold_ext` never fired on the car.** 195123: no right hold reached 2.0 s (longest 1.9 s). 134126 f578: the last trusted read in pass was +0.25 (limit 1.4); the strong reads came inside the hold and do not count.
- **In the sim it would fire in 11 of the 18:** 6 are blocked by the side age (0.80-0.99 s, limit 0.75), 1 by the last read (319, the same as f578). Of the 11, 8 finish the U and 3 still stop: 2.8 s is too short for 334, 345 and 347.

**5. Test of the cause, same pass.** At the frame where the hold runs out the whole run was copied and driven on with another limit (with 2.0 s the copy equals the base in every pass). ok = the U done and 1 s after it, no stop, no exit.
A stop shifts the car, so it was also moved outward by 0.5 and 1.0 cm at that frame (from the same entry the real car ends ~1 cm wider than the sim).

| the 18 stops | ok | stop | exit |
|---|---|---|---|
| as it is, 2.0 s | 0 | 18 | 0 |
| 2.8 s | 14 | 4 | 0 |
| 3.2 s | 16 | 2 | 0 |
| 4.0 s | **18** | 0 | **0** |
| moved out 0.5 cm: 2.0 s / 4.0 s | 0 / 18 | 16 / 0 | 2 / 0 |
| moved out 1.0 cm: 2.0 s / 4.0 s | 0 / 15 | 10 / 0 | 8 / 3 |

- **The longer hold finishes the U in all 18, and never made an exit that the stop did not make too** (all 41 run-outs, U1 included, all three positions). The 3 exits at 1.0 cm come within 0.1 s, the axle was at the line already.
- In the 21 other U2 run-outs no stop or exit is added, and the exit of 350 does not happen (axle -0.38).
- Worst axle of the pass, median of the 18: -1.10 with 4.0 s, -0.97 with the stop. The U ends 2.8 s earlier than with the stop (the sim's hand waits 2.5 s).

| rule (side right, last read >= 1.4) | fires in | ok | stop | exits, all U2 run-outs |
|---|---|---|---|---|
| side age 0.75, 2.8 s (`s14y10b_u2hold` now) | 11 of 18 | 8 | 10 | 0 |
| side age 1.2, 2.8 s | 17 | 14 | 4 | 0 |
| side age 0.75, 3.2 s | 11 | 10 | 8 | 0 |
| **side age 1.2, 3.2 s** | **17** | **16** | **2** | **0** |

- **On the car logs** (22 drives, by the logged values, not fed through the tracker) side age 1.2 adds one hold: 104548 f1468 (0.90 s, a real U2 stop). The next right run-out with a strong last read is 2.63 s old. No left hold is touched.

**Not proven:**
- **That the car does not go out.** A circle at R 10.78 from the pose at 2.0 s keeps the axle inside in all 6 covered stops, but in 125648 f755 by 0.14 only (-1.15 to +1.04 for a heading +-7 deg and R 10.43-11.06).
  In 171110 f447 it ends +0.78 outside: do not open the rule to weak last reads whose side was turned inside the hold.
- What the camera would see after 2.0 s on the car; the sim's detector reads the outer line much more often there.
- The rest of the run after the U; 1.2 and 3.2 were chosen on these seeds, so these seeds cannot approve them. Why the confidence falls under 0.5 at the way in was not studied.
- Lap time: a stop is in ~4 % of the laps, so the clean median will not get faster. The gain is ~3 s per stop.

**Recommendation: one trial, config only.** `s14y10b_u2hold` with `hold_ext_age_s` 0.75 -> 1.2, `hold_ext_s` 2.8 -> 3.2 and pd `hold_floor_s` 2.8 -> 3.2; `s14y10b` untouched. Sim on **new seeds 392-487**, both profiles, 90 s. Criterion, set now, all of:
1. **Exits:** not more than s14y10b on the same seeds, and none in a U pass in which the longer hold acted.
2. **Stops in U2:** at most a third of s14y10b's. If s14y10b has fewer than 9 there: undecided, not passed.
3. **Clean lap, median:** at most 0.2 s slower than s14y10b.
4. **U2 axle, median:** -1.3 cm or better over all passes (-1.48 now); in the passes with a longer hold at most 0.1 cm worse than the same passes of s14y10b.
   "The same passes" (made exact before the run): only the first pass with a longer hold in each seed, against that pass of s14y10b, since the two runs are the same up to there and not after it. Later ones are reported apart.

Passing allows a drive only (overhead video, every U2 with `et_ext` looked at); one exit in a longer hold there closes it. Scripts and results: `s14y16_u2stops` next to the memory folder.

#### S14y16 trial, seeds 392-487: failed on exits (6 against 5), promoted to a trial drive by the user (2026-12-27)
`s14y10b_u2hold` with side age 1.2 and 3.2 s against `s14y10b`, `real_pink_new`, 96 new seeds, 90 s. `s14y10b`, code and calibration unchanged.

| condition (set before the run) | `s14y10b` | `s14y10b_u2hold` | limit | result |
|---|---|---|---|---|
| 1a. exits, all | 5 | **6** | 5 | **failed** |
| 1b. exits in a U pass with a longer hold | - | 0 of 38 | 0 | passed |
| 2. stops in U2 | 16 | **1** | 5.3 | passed |
| 3. clean lap, median | 16.55 s | 16.63 s | +0.2 s | passed |
| 4a. U2 axle, median of all passes | -1.47 cm | -1.46 cm | -1.3 | passed |
| 4b. U2 axle, first longer-hold pass of each seed (23) | -0.93 cm | -1.21 cm | +0.1 | passed |

- **All conditions had to hold, so the trial failed.** Clean laps: 437 of 458 -> 452 of 459.
- **The extra exit:** seed 428, t 78.6, in U2, 49 s after the last longer hold of that run and in a pass without one. The wheel command fell from 100 to 30 in the middle of the U, as in the fault of S14y15.
  Probably chance, not proven: that the release caused this exit was not tested. The other 5 exits are the same in both profiles.
- **Condition 1a was badly chosen:** one exit more or less in 96 seeds cannot tell harm from chance. The limit was not changed after the result was seen.
- **0 of 38 does not show that the longer hold is safe:** it still fits a risk of up to ~8 % per longer hold (95 %), in the sim only. The car stops earlier in the U (heading -33 against -58 at 2.0 s), so it has more of the U left to drive at full lock.
- 4b means "not worse", not "better": the median difference inside the pairs is 0.00. The 15 later longer holds, apart: median -0.93, the worst -0.12 cm, so the margin can be thin.
- 4 of the 38 longer holds still ran out at 3.2 s; one of them came to rest (435, t 69.6), the other three found the lane again while rolling.
- **How it was run:** the base on all 96 seeds. The two profiles can only differ more than 2.0 s after a trusted read; this happened in 25 seeds, and the trial ran on these and on 8 others as a check (all 8 identical to the base, frame by frame).
  In the other 63 the base run was copied. Seed 302 of the old base was reproduced exactly first. Data and scripts: `s14y16_trial392` next to the memory folder.

**Decision (user, 2026-12-27):** no further sim seeds; `s14y10b_u2hold` goes to a trial drive in spite of 1a, because only a drive can show whether the car itself stays inside. **For the trial drive only:** not a default and not a race profile, `s14y10b` stays the profile to go back to.

**Trial drive, rules set before it:**
- Pink board, profile `s14y10b_u2hold`, full battery, blocks of 6 minutes at most, nothing else changed in the same block. Overhead video of the whole block, else the axle margin cannot be measured.
- **Exit** = a whole axle past the outer line. One wheel slightly past it is noted apart.
- **Stop the block after any exit in U2** and look at `et_ext` in `debug.csv`: during the drive nobody can see whether the longer hold was on. **One exit in a longer hold closes the rule.**
- **If the longer hold never fires, the drive decides nothing** (as in 195123 and 134126 with the first values). By the car logs it should fire about once in 9 U2 passes (6 of 53), so aim for about 25 passes.

#### S14y16 trial drive `20261227_134451`: 7 of 7 longer holds finished U2; one stop and one exit without it; slow (2026-12-27)
Block 8 (`newcar_block.ps1 -Block8`), `s14y10b_u2hold`, new car, board 4 (camel sign), trim -11, cap 30 %, one drive of 192 s, ended by Space. Overhead `races/20261227_134502.mp4` (= telemetry + ~1.4 s).
Battery: "relatively full" (user), but the car had been switched on for ~3 min before the drive. The "full" in `block.json` is only the script's default.

| longer hold starts, t | runs on past 2.0 s for | axle in this U2 pass, cm | outer wheel, cm |
|---|---|---|---|
| 16.0 | one frame | -0.8 | +1.4 |
| 34.0 | 0.63 s | -1.8 | +0.6 |
| 52.9 | 0.56 s | -0.8 | +1.4 |
| 93.2 | 0.24 s | -2.3 | +0.2 |
| 130.3 | 0.80 s | -1.4 | +0.8 |
| 149.9 | 0.80 s | -0.6 | +1.8 |
| 172.3 | 0.40 s | -0.6 | +0.9 |

Axle = the second wheel of an axle past the outer line, > 0 = exit; from the overhead video, about +-0.5 cm.
- **9 U2 passes; the longer hold was on in 7, and all 7 finished the U. No exit in U2.** Axle: median -0.8, worst -0.6 cm. One wheel was slightly past the line in all 7, which is allowed.
- One of the 7 lasted a single frame, so six really tested the rule. That one had a side age of 1.04 s: with the old limit (0.75 s) it would not have started. The other six: 0.04-0.63 s.
- **The stop in U2 (t 70.7) was without the longer hold:** last trusted read +0.57 (the rule needs 1.4), and the side turned 0.17 s after it, inside the hold. The rule leaves this case out on purpose. The car was put back by hand. The ninth pass (t 109) ended by itself, axle -0.9.
- **The exit was in U1 (t 160-163, axle +4.8 cm), also without the longer hold.** The car came back by itself. Not studied yet; in the other U1 passes the axle was at -3.8 to -4.3 cm.
- **The rule stays open:** 9 of the ~25 planned passes, and 0 exits in 7 longer holds still fits a risk of up to ~35 % per longer hold (95 %).
- At t ~185 the user picked the car up because nothing showed how long the drive would still take, not because of an exit.

**Slow, and not because of the profile.** Laps 18.6, 18.7, 18.9, 21.6 (stop), 18.3, 18.6, 19.3, 19.9, 22.2 (U1 exit); median without a stop 18.7 s, 3.2 a minute. Against `20261223_193813` (14.0 s), from the overhead videos:

| part of the lap | 134451: s / cm/s / command % | 193813: s / cm/s / command % |
|---|---|---|
| long straight + corners | 6.56 / 18.1 / 23.0 | 4.52 / 22.4 / 23.1 |
| into U1 | 1.72 / 17.7 / 23.9 | 1.20 / 24.0 / 24.0 |
| U1 | 3.28 / 13.0 / 23.0 | 1.94 / 21.0 / 20.3 |
| middle | 2.76 / 18.4 / 22.7 | 2.52 / 21.7 / 23.7 |
| U2 | 3.88 / 12.8 / 18.2 | 2.98 / 17.0 / 19.4 |
| after U2 | 0.64 / 20.8 / 21.8 | 0.92 / 18.1 / 21.5 |

- **The commands were the same, the real speed was not:** mean 22 % and 90th percentile 28 % in both, but 18 against 22 cm/s on the long straight. Only 0.9 of the 4.7 s more per lap are in U2, the only place where the longer hold was on.
- **The cause is open.** These two drives differ in board (4 against 2), trim (-11 against 0) and battery. On board 4 with trim -11 there are fast and slow drives: 142113 made 14.3 s a lap (mean command 22.7 %); 125648 and 130923 made 17.4 and 19.4 s without the standing time (22 %; one lap each, from the log, U2 stop to U2 stop).
  So neither the board nor the trim alone explains it. The battery is a candidate, but its charge was not measured in any drive. The same was seen in 142113 ("S14y14 slow-down rules": ~30 % faster at the same place and motor step, cause not known).
- 4-5 s a lap at almost the same commands is more than any change of the slow-down rules promised so far (1.4 s at most, by the model). So the speed stage starts here.

**Decision (user, 2026-12-27):** no track is available for now, so no more live blocks. `s14y10b_u2hold` stays a trial profile and the rest of the ~25 passes waits for a track; one exit in a longer hold still closes the rule.
**Next: an offline stage to raise the speed**, in a trial profile of its own, `s14y10b` unchanged. First the diagnosis: where the lap time goes (straights against bends and U-turns) and what limits the speed today. The criterion for exits, stops and the U2 margin is set before any run.

**The block script after this drive:** it asks for the car to be switched on only after all its checks, shows the length of the drive before Enter and the time left during it, and beeps when the drive ends by itself.
The on-screen count of U2 passes is gone (it said 13, the video has 9: a slow lap has three long right locks). Space on the summary was read again on the last screen, so this `block.json` says "aborted" although the trial ended normally; fixed.
Checked on the laptop (window, sound, WiFi list) and in the sim, not yet with the car.

### S14y17 speed on the pink board: where the lap time goes and what limits it (2026-12-27, offline, no code, profile or calibration change)
Car: overhead tracks + logs of 12 drives. Sim: the saved `s14y10b` runs, seeds 296-487 (192 seeds, 817 laps without a stop). Nothing new was simulated, and seeds 488-583 were not touched.

**1. Where the lap goes** (median of the laps without a stop; seconds, real cm/s)

| part | 134451 (7 laps) | 142113 (5) | 193813 (7) | sim |
|---|---|---|---|---|
| long straight | 3.84 / 17.9 | 2.76 / 24.4 | 2.92 / 22.4 | 3.25 / 20.8 |
| the other five straights | 8.76 / 16.7 | 6.92 / 21.5 | 7.20 / 20.8 | 8.53 / 17.2 |
| C1 + C2 | 1.32 / 15.9 | 1.16 / 21.4 | (0.36, tracking gaps) | 0.87 / 18.4 |
| S bends | 0.68 / 17.2 | 0.36 / 25.2 | 0.68 / 21.0 | 0.82 / 18.0 |
| U1 | 1.76 / 14.7 | 1.20 / 20.6 | 1.04 / 22.4 | 1.39 / 17.8 |
| U2 | 2.44 / 11.9 | 1.88 / 17.3 | 1.48 / 17.7 | 1.45 / 17.4 |
| **lap** | **18.8** | **14.2** | **14.0** | **16.3** |
| of it in hold + grace (mean) | 4.4 | 2.6 | 3.1 | 2.2 |

- About 70 % of the lap is on straights, in the car and in the sim. U1 + U2 are 18-22 %. A lap with a stop, an exit or the hand costs 3.9 s more in the sim (80 of 897 laps).

**2. Why 134451 was slow: the car itself, in every part of the lap.** Speed at the same place, motor step and wheel, % against the mean of the drives (fit, R2 0.51; 95 % about +-3 to 6):

| drive, in order | battery (user's label) | trim | board | speed | at full lock, from the car's camera, cm/s |
|---|---|---|---|---|---|
| 21.12 215836 / 225601 | full / full | -11 | - | -16 / -4 | 9.2 / 10.0 |
| 22.12 125648 / 130923 | full / full | -11 | 4 | -7 / -4 | 12.6 / 11.7 |
| 23.12 191142 / 192259 / 193813 | full / used / used more | 0 / -11 / 0 | 2 | +8 / +5 / **+20** | 14.4 / 14.5 / 17.4 |
| 23.12 195123 / 201142 | partly recharged / used | 0 | 2 | no overhead / +13 | 17.6 / 16.5 |
| 24.12 163157 | full | -11 | - | no overhead | 10.0 |
| 25.12 134126 / 140255 / 142113 | full / full / full | -11 | 3 / 3 / 4 | -14 / no overhead / **+21** | 11.2 / 15.9 / 16.7 |
| 27.12 134451 | "relatively full" | -11 | 4 | **-9** | 10.4 |

- The ratio 1.21 / 0.91 = 1.33 explains the whole difference: a car x1.3 faster at the same commands gives 4.3 s a lap in the model, 4.6-4.8 s were measured.
- **Not the floor's slope:** 134451 is 5-7 % slow in all four directions tested, 142113 18-24 % fast in all four.
- **Not the board:** board 4 has -9, -7, -4 and +21. **Not the trim:** -11 has -16 to +21.
- **Not simply "less charge = slower":** on 23.12 the third drive without a charge was the fastest, and a partial recharge after it changed nothing (17.4 -> 17.6). But 125648 and 134451 slow down in their last 30-60 s (-1 to -17 %, -1 to -13 %), as a falling battery would do.
- **A hint, not proven:** the first drive of a session is slow in 5 of 6 sessions, the later ones are mostly fast (exceptions 225601, 130923). It could be a cold motor or gears; found after looking.
- **Cannot be known from the logs:** the battery voltage (the car sends none), motor temperature, wheel grip and dirt, and whether "full" was full. It is the same car in all of these.

**3. What limits the speed today, seconds per lap** (first-order speed model along the driven path: an estimate. It was too optimistic before, for `hold_v_floor` 19)

| if changed | 134451 | 142113 | 193813 | sim |
|---|---|---|---|---|
| **real speed for the command:** car x1.1 / x1.2 / x1.3 | 1.7 / 3.1 / 4.3 | 1.3 / 2.3 / 3.2 | 1.1 / 2.0 / 2.8 | 1.8 / 3.2 / - |
| **slow-down rules:** all off, an upper limit that cannot be driven | 3.0 | 3.0 | 1.7 | 4.3 |
| of it on straights, more than 20 cm before a bend | 1.4 | 1.4 | 0.8 | 1.8 |
| **hold speed:** 16 -> 19 | 1.0 | 0.3 | 0.5 | 0.2 |
| **cap:** 30 -> 33 / 38 | 0.2 / 0.7 | (33 already) / 0.6 | 0.1 / 0.4 | 0.5 / 1.2 |

- The curvature term is the largest of the rules (0.5-1.6 s), then bend (0.1-0.5) and offset (0.1-0.3). The parts do not add up exactly.
- So the biggest item is the car's real speed: 4.6 s between a slow and a fast drive, and the controller does not know which one it has.

**4. Is a faster car less safe?**
- **Sim, by the drawn `speed_scale`:** below 1: 24 stops and 6 exits in 440 laps, U2 axle -1.59, 5.4 % of the passes nearer than -0.5 cm. 1 and above: 12 stops, 5 exits in 478 laps, -1.41, 4.9 %. Slow cars stop twice as often; the margin of the fast ones is 0.18 cm thinner.
- **Car, U2:** 30 passes in slow drives: axle -1.60, 3 over the line, 7 stops. 30 in fast drives: -1.39, 3 over the line, 1 stop.
- **Car, U1: not cleared.** Over the line 4 of 29 in slow drives, 3 of 8 in fast ones. Few passes, and 2 of the 3 are the wheel releases of 201142.

**5. The car can measure its own speed.** At full right lock the turning rate from the car's camera (`app/training/yaw.py`) times the lock radius gives the speed: against the overhead in 136 locks the error is 3 % in the median, 10 % at p90 (r 0.79). The scale was set on the same locks.
The first two locks of a drive can be off by 15-40 %, so several are needed: the correction would start after about 1.5-2 laps.

**Recommendation: one trial, "speed match".** Measure the speed at lock; if the median of the last 4 locks is below normal, add **one motor step (4.2 points) on trusted frames only**, never more than one, and never for a normal or fast car.
Holds stay at 16 % (`hold_v_floor` is not reopened) and the slow-down rules stay as they are. Off by default, in a profile of its own; `s14y10b` unchanged.
- **Expected in the sim,** from the existing seeds: bringing the cars below 1.05 up to 1.05 moves the clean median from 16.5 to 15.6 s. It will be less, because holds and the first laps get nothing. On a drive like 134451 about 2.5 s a lap by the model.
- **Where it can fail:** the U2 margin. The shift should be 0.05-0.1 cm and the limit is 0.1.
- **The sim makes no camera images,** so there the measured speed would be the true one plus the error found above. This has to be written in the result.
- **Not proven:** that a slow car with a higher command behaves like a normal car, and U1.
- **Not recommended:** a higher cap or weaker rules on the straights: they also speed up the fast cars, and a faster entry into the bends is how the dead band failed.
- **Criterion:** the user's, in the card S14y17, seeds 488-583, not changed after the result.

Scripts and tables: `s14y17_speed` next to the memory folder.
