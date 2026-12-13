# S14y6 block 1 (2026-12-13, our car, pink track, classroom lamps)

`pink_block.ps1`, race_default, lap cap 20 %. Bundle `20261213_115904/` (videos local only). Circles: **not driven**
(both stages skipped by a fault of the still test: the car stood, people moved behind it; now only the board is judged). Numbers: `compare.py`, `races/s14y2/measure_hue.py`,
`races/s14q/yaw.py`, `python -m app.tools.board_check`.

| question | measured on the car | S14y3 expectation |
|---|---|---|
| Q1 board colour | H 160-164 near, S 141-156 near (125-133 further out), V 199-209; board check "pink", S 144 (>= 60: ok) | H 176-1, S 80-110: the car camera reads it more violet and more saturated |
| Q1 blue ink | board S ~145 + 30 = 175 needed: S 122 / 150 ink would be lost | S 140 = lost; black unaffected |
| Q2 flutes | high-pass V p1 -0.7 to -2 % near, -7 % at the far rows | false ink only from 45 %: no problem |
| Q3 ink | black, V 0.05-0.30 x board (median per row; limit 0.55) | ok; but a wall lamp mirrored on a thick line turns it to light stripes (lap t 16-17 s) |
| Q5 grip | no circles. In the lap at full right lock (wheel 100, 16 %): yaw 7-10 deg/s for t 26.7-34 s, 17 at t 12.6-14.6, 48 at 14.6-16.4; full left 28 at 17.9-19.5 | S14q paper: left 49-57 at 16 % |

**Lap:** correct lane on the straights and the first bends. At t 26.7-36 s the detector still followed the centre (mode
pass until ~30 s, centre right) with the wheel at 100, but the car barely turned and crept (floor flow 3 px / frame vs
5-6 before), ran wide, lost the lane and left the board at ~38 s; put back by hand at 42 s and drove on. So this exit
is **steering / traction, not vision**. Slip and a near-stall at lock cannot be told apart without the phone circles.
The yaw jump at 14.6-16.4 s has no explanation yet (no outside video).

**s14y4 vs race_default (same frames, open loop):** learnt hue 159 (inside 140 .. 16). On the board the same centre
(difference p50 0.000, p95 0.006, max 0.28 lane widths). Facing the wooden floor after the exit (f930-1010): lane found
0.34 -> **0.04**, modes hold 71 / stop 6 / pass 3 -> stop 66 / hold 14. No board frame lost before f865 (car already at
the edge). The floor stage was hand-moved with board in view: 0.37 -> 0.31, not usable as a verdict. One room, one
light: candidate **supported, not yet race_default**.

# Block 2 (2026-12-13 13:11): full-lock circles, 16 %, 20 s each

Bundle `20261213_131059/`, `circles.py` -> `circles.txt`. From the car's own camera (lap period, no phone video yet):

| side | lap | mean yaw | S14q paper, 16 % |
|---|---|---|---|
| left (wheel 0) | 9.2 s | 39 deg/s | 49-57 (53-61 in the S14y3 report) |
| right (wheel 100) | 7.4 s | 48 deg/s | no 16 % value (71-76 at 28 %) |

Yaw swings 27-55 (left) and 38-60 (right) within a lap. No stall: the 7-10 deg/s of the block 1 lap did not come back,
so that near-stall is not a constant property of the board at full lock; its cause is open. The yaw alone
cannot separate a larger radius (slip) from a lower speed: R left / right vs 0.146 / 0.125 m needs the phone video.
