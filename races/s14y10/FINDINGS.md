# S14y10: offline results and the car block of 2026-12-14 evening (pink board, direction B)

State: keys frozen, profiles `s14y10` and `s14y10_hold19` made. **Nothing committed.** `race_default`, `s14y7`, `s14y9`, `s14g8` unchanged.

## Offline
- **Cause 1 of the wrong-side lock (drive 1 at 17.30 s, drive 3 at 38.23 s):** the outer line is worn at U2. Its specks (half length
  0.01-0.04 lane widths) lie level in the image and s14y9's `dash_turn` read them as a hard turn to a random side. New detector key
  `dash_tail_half` (off by default), 0.12 in the profile; 0.10-0.16 give the same result.
- **Cause 2 (drive 1 at 46.36 s, likely):** the number written by hand outside the outer line is read as dashes. Seen in disturbed replays with
  values like the live log's, not proven. Existing guards switched on with board #2's values: `reach_ef` 1.4 / 0.5, `hold_reach_*` 1.0 / 0.2 / 0.4 s.
- **`v_min` 16 -> 19:** crawl at 16-17 % near straight (median 3.5-5.8 cm/s), none at 19-20 % (`speed.txt`, 6-18 samples per drive).
- **U2 passes with a wrong-side run >= 8 frames, 80 disturbed replays (`jitter*.txt`):** s14y7 43, s14y9 29, + tail key 17, + guards 2
  (last one measured with `v_min` 18). A plain replay is too optimistic: it did not reproduce 46.36 s.
- **Hold-out 131926, once, after the freeze:** no hold to the wrong side, like s14y9. It was already scored once in S14y9.
- **Pink sim, 24 seeds (200-223):** exits 7 (s14y9) -> 8, stops 0 -> 3, median clean lap 18.6 -> 16.6 s. No gain in exits.
- **Sim gate:** 7 / 6 / 47 (s14y9 7 / 6 / 38, race_default 7 / 3 / 39).
- **White matrix exceptions (`matrix_y10.txt`, `matrix_y10_board2.txt`; cause not found), s14y9 -> s14y10:** 225805 hold 166 -> 180; board #2
  212528 stop 0 -> 34, 113432 stop 43 -> 93; friend's blue board (report only) 231738 stop 104 -> 181, 094344 hold 453 -> 483.
  Not known which key causes them, nor whether the car is on the board there.
- **Why white worked and pink did not (`white_pink.txt`), 164301 against the three noon drives:** time below 17 % command 19 against 36-41 %,
  hold 9 against 19-27 %, longest hold 0.8 against 1.9-2.0 s, smallest radius 6.1 against 4.4 cm. A correlation, not a proof.

## Car block, evening
Phone videos (not in git): `races/20261214_201923.mp4`, `_203252`, `_203753`, `_205435`. Paths: `block_2019/c1..c4.npz`.
Tables: `evening.txt`, `evening_left.txt`, `bias.txt`. Bundles in `races/s14y6/20261214_<time>/lap`.

| Start | Car | Profile | Speed near straight at 20-22 % | Result |
|---|---|---|---|---|
| 20:19 | own | s14y10 | 14.3 cm/s | laps 24.5 s, one tracker stop in U2, U2 up to 8 cm outside; user: almost no exits |
| 20:31 | own | hold19 | - | stopped by key after 38 s, no phone video |
| 20:32 | own | hold19 | 13.2 cm/s (full lock ~5) | laps 32-34 s, exits; ended by `video_lost` |
| 20:37 | own | s14y10 | **1.1 cm/s** | below 4 cm/s for 62 % of the time; exits in U2 |
| 20:54 | second car | s14y10 | **25.4 cm/s** | **5 laps of 13.4-15.0 s, no stop, never > 8 cm from the centre line** |
| 21:07 | own | s14y10 | - | after a manual drive, slow (user), no phone video |
| 21:34 | own, charged | s14y10 | ~18 (car camera, rough) | ~50 s of Race, still slow (user); `races/web_manual_20261214_213444` |

- **Slow = the car, not the algorithm:** same command, 1 to 25 cm/s. The drop to 1 cm/s was probably the battery (gone after charging); what
  is left is a difference between the two cars. `fpv_speed.py` agrees poorly with the phone (r 0.40): use it for the direction only.
- **Pull to one side:** own car drives straight at wheel 49-52, so no real pull. The second car pulls RIGHT (straight at 43).
  The user saw the own car pull left when driven from the second car's own web page; perhaps a left trim in that code. Not checked.
- **The wrong-side lock is NOT fully solved:** three times on the own car: 20:32 at 22.2 and 56.6 s, 20:37 at 23.5 s (log times). None in the
  three U2 passes of 20:19 or the five of the second car.
- **The 16 against 19 hold test is void:** the car got weaker between the drives.
