# Pink track, friend's car (received 2026-12-13)

- `original.mp4`: 640x360, 25 fps, 1274 frames (~51 s). Car camera of a slightly different car, driven by hand.
- Use the view only (board, ink, floor, light). Do NOT learn from the steering, speed or path driven.
- Not the race lighting. No telemetry.
- Track photos: `races/boards/pink_track_top_1.jpg`, `pink_track_top_2.jpg`; straightened with section numbers:
  `races/boards/pink_track_mark_direction.jpg` (aspect ratio assumed, not measured).
- Driving direction: **B** (user, 2026-12-13) = clockwise in the straightened photo: up the long left side, 1-8-7-6-5-4-3-2 (`races/boards/pink_track_choose_A_or_B.png`).
- People are visible in the video and in `contact_sheet.jpg`: keep local, do not commit.

## First pass, race_default config (_s14y2g), 2026-12-13 (by eye, every 26th frame: 49 drawn, 48 viewed; not labels)

- Detector tier 0 on 1065 / 1274 frames, no lane on 62. `_s14y4`: 1056 / 80. Learnt board hue 160. Pink H / S / V median 159 / 127 / 144.
- Full pipeline modes (manual path, so only indicative): pass 883, hold 311, stop 43, grace 37.
- On the board the centre mostly sits on the dashed line. Clearly wrong centre curve: f39, f403, f1131 (few near dashes, the fit
  bends into a loop), f793 (motion blur, u -3.4 in mode pass).
- Off the board / at its edge: lanes locked on the wood floor at f143, f169, f195 (modes hold / hold / stop).
- Blue sign (f559, f585): not taken as a line. From f1209 the car stands in the infield; the track is correctly seen to its left.
- Drawn frames: `check_1.jpg`, `check_2.jpg` (local only, people visible).
