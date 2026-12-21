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
