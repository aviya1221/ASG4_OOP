# S14y9 car block, 2026-12-14 (pink board, direction B)

Drives: 1 = `s14y9` (`races/s14y6/20261214_134620/lap`), 2 = `s14y7` (`..._135125`), 3 = `s14y9` (`..._135457`).
Videos (phone beside overlay, player time = log time, not in git): `drive1_s14y9.mp4`, `drive2_s14y7.mp4`, `drive3_s14y9.mp4`,
made by `../block_video.py` with phone = log + 12.9 / 0.9 / 1.2 s (good to ~0.3 s). Paths: `b1..b3.npz` (`../block_path.py`).
Wheel, speed, mode in the videos are live; the lines are a replay. "lines differ from live" = the replay was in another mode.
U1 = top-right U, U2 = bottom-right U. Offset from the centre line: + inside, - outside.

## Result: block failed, `s14y9` is not better than `s14y7` on the car
| Drive | Lap 1 U1 | Lap 1 U2 | Lap 2 U1 | Lap 2 U2 |
|---|---|---|---|---|
| 1 s14y9 | stop of ~0.5 s at 9.4, went on alone, -5.5 cm ("borderline, passes") | wrong-side lock, exit | pass | wrong-side lock, exit |
| 2 s14y7 | hold ran out, stop 10.4, hand | wide to -8 cm, came back ("borderline, not an exit") | wide to -5.5 cm, pass ("slow, unsteady, good") | wide to -8 cm, stop 60.4 |
| 3 s14y9 | stops 13.3 and 22.4, hand twice | wrong-side lock, hand | pass | stop 85.4, went on, off and stop 88.6 |

Drive 2 at 60.4 is the tracker's stop (2.0 s hold ran out); the drive ended ~1 s later. The user expects it would have gone
on, since the lane was seen again by then. Drive 3: the user touched the car only after it had left the track.

## Confirmed cause: U2 full LEFT lock in a right U (s14y9, 3 of 4 passes)
Live log, drive 1 at 17.30 and 46.36, drive 3 at 38.23: during a correct full-right hold the filter keeps accepting tier-0 reads
(filter conf 0.5-0.6). The detector then reads a centre far LEFT (e_far -2.5, -3.6, -1.5). Three such frames count as
trusted (`trust_frames` 3), the hold ends in `pass`, the wheel goes 100 -> 50 -> 0 in ~0.07 s, `turn` becomes left
(`turn_confirm` 3), and the next dropout holds full left for 2 s. The only line in view there is the outer line.
Not checked: which of the s14y9 detector keys produce the read (s14y7 did not do it in drive 2).

## Other findings
- **U entry, stale left side:** U2 comes after a left bend, `turn` is still left. Drive 2 at 54.46-54.56 a dropout right after the
  far row went to ~0 gave ~0.13 s of full left before the flip votes turned it right (same at 21.93, drive 1 at 44.16, drive 3 at 34.96: a short full-left kick at the entry of every U2 pass checked).
- **U1 is entered inside, not outside:** +0.9..+3.4 cm inside before the U, then -4..-6 cm outside at full lock. `wide_entry`
  did not give the outside line on the real car.
- **Drive 2, lap 1 against lap 2 at U1:** full right lock both times, but 4-6 cm/s against 7-8 cm/s, so lap 1 turned less within the
  2.0 s hold. Why the speed differed is not known.
- **Slow:** at commands of 16-18 % the car sometimes does 15-19 cm/s and sometimes 3-5 cm/s (drive 3: 45-52, 56-60, 73-80).
  S14k noted standstill at ~18 %, so the command sits at the stall limit.
  Battery: not charged between the drives (user, 2026-12-14); the user notes the crawl was there from the start, and it was.
  Median real speed, wheel near straight (25-75), cm/s, drive 1 / 2 / 3, by mean command over the last 0.5 s:
  16-17 %: **3.9 / 8.4 / 3.9**; 17-18 %: 13.7 / 11.6 / 8.4; 18-20 %: 12.8 / 11.6 / 6.7; 20-23 %: 17.0 / 16.4 / 11.8.
  So the main cause is the command: at 16-17 % the car crawls already in drive 1. It happens at the same places in every drive,
  where the controller slows before a corner: before top-left (s 0.42-0.55) 6.4 / 9.1 / 3.6, before bottom-left (s 2.73-2.86)
  3.7 / 5.6 / 3.2. Drive 3 is also slower than drive 1 at the same command above 17 %; a weaker battery may add to it, not shown.
- **Edges are not followed when the dashed line is lost:** `edge_track.track_s` is 0 in all profiles since S14q3, so every dropout
  goes to a full-lock hold. It was turned off because the tracked edge gave a nearly straight target in the home U-turns.

## The user's remarks, with the check against the live log
| Drive, time | User | Check |
|---|---|---|
| 1, 7.4 | entered too late, outer edge not picked up | live = hold, lane rejected; the replay did see it |
| 1, 15 | steers right for no clear reason before U2 | yes: wheel 23 -> 56 within 0.3 s while lat stays -0.30 and e_far about -0.7; cause not found |
| 1, 17.0 | neither the edge nor the dashed line seen | yes, 0.3 s before the wrong-side lock |
| 1, 35.6 | no detection at the moment of the turn, so it starts late | live was `pass` (lat +0.21); the missing line is the replay's |
| 1, 43.8 | dashed line read as straight, not as a bend | yes |
| 1, 45.6 and just before | neither turn nor edge seen | yes, hold |
| 2, 7.9 / 11.4 | turn not seen, U not completed | yes, hold then stop |
| 2, 21.1 | lane read as a LEFT bend before a sharp right one | yes, same at 53.9 |
| 2, 21.9 / 40.8 / 44.5 | bend not seen although dashes and the left edge are in view | yes, grace / hold |
| 2, 53.9 | read as left, steers very late | yes, see "stale left side" |
| 3, U1 twice | enters late, not enough lock in time | late yes; the wheel was at 100 for ~2 s, the car was slow |
