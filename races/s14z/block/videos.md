# S14z sanity block, friend's board (blue lines), 2026-12-08 evening

Config `tuned_real_comp_crawl_s14z.yaml`, cap 30 %. Phone videos are portrait (1080x1920), so they do not register
with `phone_path`; read by eye. Sync from the file timestamps (checked: the exit frames match within ~0.6 s).
Contact sheets: `phone/seg*_*.png` (4 phone frames: exit - 3 s, - 1.5 s, exit, + 1.5 s).

| Segment | Car recording | Phone video | Phone t = rec t - | What |
|---|---|---|---|---|
| 1 | `races/web_manual_20261208_231411` (race from f394) | `races/20261208_231426.mp4` (26 s) | 15 s | start top-left, down the S's, the U at the bottom right, up the diagonal into the acute hairpin (phone view: upper-left corner of the lower loop) -> exit there; then the camera was unplugged by mistake |
| 2 | `races/web_race_20261208_231738` (60 s) | **not filmed** | - | car put back after the hairpin, drove to the end of the minute |
| 3 | `races/web_manual_20261208_231913` (race from f150) | `races/20261208_231920.mp4` (68 s; phone at the other end of the board, view rotated ~180 deg vs segment 1) | 7 s | from the hairpin to just after the last turn |

## Exits / long holds (phone 2 orientation for segment 3)

| # | Rec frame (t) | Phone t | Spot | Cause (my reading) |
|---|---|---|---|---|
| 1-x1 | 231411 f762 (30.7 s) | 15.5 | acute hairpin (upper-left of the lower loop, phone 1) | **track**: the centre line turns ~150 deg on a radius well below the car's R_min; the car went straight over the outer line |
| 2 | 231738 f682 (27.3 s) | - | not filmed | **perception**: dash chain linked across the blue outer line to a nearby section, wheel 95 -> 100 (f670 dump) |
| 2 | 231738 f872 (34.9 s) | - | not filmed | **perception**: same, chain onto neighbouring dashes, wheel 80 -> 0 flip (f860 dump) |
| 3-a | 231913 f721 (29.0 s) | 22 | top-left 90 deg corner after the top straight | **track**: tight corner, car over the outer (left) line at the corner exit |
| 3-b | 231913 f891 (35.8 s) | 28.6-30 | the pinch by the pin mark, where the diagonal and the S's run close together | probably **perception** (car ends in the neighbouring section; the same pattern as segment 2); phone shaken 25-27 s |
| 3-c | 231913 f1120 (45.0 s) | 37.8 | left bend of the S's (lower middle) | **track**: S bend radius ~ one lane width |
| 3-d | 231913 f1333 (53.9 s) | 46.3 | lower right S bend | hold, the car stays inside the lines on the phone (no exit) |
| 3-e | 231913 f1516 (61.3 s) | 53.6-55 | bottom-left U of the S's | **track**: U tighter than R_min, car onto the outer line |
