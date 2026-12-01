# FPV Video Report

Analysis of the three FPV recordings we have before our car arrives. All three show the same track, filmed from the same car. All numbers come from `app/vision/inspect_video.py`. The full output (per video and pooled) is in [`video_stats.json`](video_stats.json), and the derived detector settings are in `app/vision/config/real.yaml`.

Rerun: `python -m app.vision.inspect_video` (about 45 s for all videos in `data/raw/`).

| Video | Role | Frames | Duration |
|---|---|---|---|
| `sample_fpv.mp4` | calibration | 712 | 28.4 s |
| `2026110811243200.mp4` | calibration | 893 | 35.7 s |
| `2026110811270800.mp4` | **hold-out** | 736 | 29.4 s |

**Why a hold-out video.** `real.yaml` is computed only from the two calibration videos. The hold-out video is measured the same way and its frames are extracted, but it never feeds the config. This lets S4 test the detector on a video it was not tuned on, and it already lets us check here whether the calibration transfers (§9).

## 1. File and timing

All three are 1920 × 1080 H.264.

| | sample_fpv | …243200 | …270800 (hold-out) |
|---|---|---|---|
| FPS in header | 24.96 | 25.02 | 24.81 |
| Mean FPS (frames / duration) | 25.0 | 25.0 | 25.0 |
| Frame interval p50 / p95 | 33.3 / 73.3 ms | 33.3 / 70.0 ms | 33.3 / 70.0 ms |
| Largest frame interval | 86.7 ms | **188.3 ms** | 121.7 ms |
| Near-duplicate consecutive frames | 14 | 55 | 9 |

**Finding: all three videos have a variable frame rate, so it's a property of the camera, not a one-off.** Most frames are 33 ms apart (30 fps), with frequent gaps of 67–73 ms and occasional drops of up to 188 ms. The mean works out to exactly 25 fps in every video. Anything that integrates over time (PD derivative term, telemetry `t`, the latency model in the simulator) must use per-frame timestamps, not `1/fps`. The header frame count also can't be trusted for seeking: reading the last frames by index fails.

## 2. Scene

- The track is a printed play mat on a lecture-hall floor: dark blue-grey asphalt, a **dashed white centre line**, **solid white edge lines**, red-and-white curbs on some bends, and yellow/green decorations beside the road. All three runs start on the same straight.
- The camera sits very low and has a wide lens, so the horizon sits in the middle of the frame. Everything above the mat (walls, ceiling lights, people) is useless to the detector and is the main source of glare.
- The camera rolls and pitches noticeably while driving, so the horizon moves from frame to frame (§4). The hold-out run has the most roll.

Annotated examples, one row per video. Everything above the mat is blurred for privacy. Yellow line = this frame's mat top, magenta line = median mat top, green = detected white segments, red cross = that video's median vanishing point, blue circle = this frame's vanishing point.

| | Straight | Turn | Glare | Motion blur |
|---|---|---|---|---|
| sample_fpv | ![](video/sample_fpv_straight_0000.jpg) | ![](video/sample_fpv_turn_0030.jpg) | ![](video/sample_fpv_glare_0040.jpg) | ![](video/sample_fpv_blur_0336.jpg) |
| …243200 | ![](video/2026110811243200_straight_0000.jpg) | ![](video/2026110811243200_turn_0012.jpg) | ![](video/2026110811243200_glare_0021.jpg) | ![](video/2026110811243200_blur_0136.jpg) |
| …270800 (hold-out) | ![](video/2026110811270800_straight_0006.jpg) | ![](video/2026110811270800_turn_0164.jpg) | ![](video/2026110811270800_glare_0036.jpg) | ![](video/2026110811270800_blur_0044.jpg) |

## 3. Color ranges

Measured inside seed masks, below the mat top, on every 5th frame of the two calibration videos (pooled). OpenCV scale: H 0–179, S/V/L/a/b 0–255. Values are p5 / p50 / p95.

| Class | H | S | V | L | a | b |
|---|---|---|---|---|---|---|
| White lines | (any) | 4 / 20 / 52 | 152 / 173 / 219 | 151 / 173 / 217 | 121 / 128 / 132 | 119 / 125 / 141 |
| Asphalt | 100 / 113 / 126 | 35 / 76 / 124 | 32 / 54 / 85 | 20 / 44 / 77 | 125 / 130 / 133 | 115 / 120 / 125 |
| Red curb | wraps 0/179 | 121 / 194 / 239 | 97 / 142 / 197 | 56 / 85 / 123 | 151 / 170 / 190 | 131 / 146 / 164 |
| Yellow | 18 / 22 / 30 | 104 / 148 / 196 | 125 / 158 / 203 | 117 / 146 / 187 | 116 / 129 / 136 | 153 / 167 / 188 |

The three videos differ by at most a few units on any percentile (the hold-out white V p5 is 151 against the pooled 152), so the lighting was effectively the same in all three.

Takeaways:
- White and asphalt are separated by a wide V gap (asphalt p95 = 85, white p5 = 152). A simple `S ≤ 57, V ≥ 147` threshold is a sound starting point.
- Motion blur turns dashes grey (V around 150). A higher V threshold (170) missed many dashes, so S4 should keep the lower bound near 150 or use an adaptive threshold.
- Yellow decorations (yellow `b` ≈ 167 vs white ≈ 125) are well separated from white in LAB, so the `b` channel can reject them cheaply.

## 4. ROI and horizon

The mat top (the first row, going up from the bottom, where asphalt nearly disappears) as a fraction of frame height:

| | p5 | p50 | p95 |
|---|---|---|---|
| sample_fpv | 0.517 | 0.567 | 0.650 |
| …243200 | 0.511 | 0.558 | 0.651 |
| …270800 (hold-out) | 0.514 | 0.578 | 0.661 |
| **Calibration, pooled** | **0.514** | 0.558 | 0.650 |

**ROI:** from 0.51 H to the bottom. The p5 value keeps the mat inside the ROI in 95% of frames, in the hold-out video too. The 0.51–0.66 spread comes from camera pitch and roll in motion, so a fixed ROI can't be tight.

## 5. Vanishing point

Found by intersecting the longest left-leaning and right-leaning white segment in each frame (found in 46–54% of frames). "Straight" frames are those whose VP lies within 8% of width of the video's median.

| | x (fraction of W) | y (fraction of H) | Spread (std px at 640 × 360) | Straight frames |
|---|---|---|---|---|
| sample_fpv | 0.455 | 0.508 | 25 / 24 | 189 |
| …243200 | 0.533 | 0.491 | 24 / 23 | 254 |
| …270800 (hold-out) | 0.480 | 0.518 | 26 / 23 | 209 |
| **Calibration, pooled** | **0.524** | **0.498** | 27 / 23 | 401 |

- **The VP height is stable** (0.49–0.52 across all three videos). It reflects the camera pitch, so BEV can use it.
- **The VP x position is not a camera constant.** It moves by 0.08 W (about 50 px) between runs. For parallel lines, the VP depends only on the camera's yaw relative to the road, so this x value mixes the mount angle with the car's average heading error during that run's straights. The detector should estimate heading per frame, and S7's BEV should take the yaw from the real car's calibration (S13), not from these videos. Until then, `x_frac` in `real.yaml` is only a starting value.
- The ±23 px vertical spread within a video is the pitch wobble. Treat it as calibration noise.

## 6. Lane width per height

On a flat floor, the lane width in the image grows linearly from zero at the vanishing row: `w(y) = k · (y − y_vp)`. For each straight frame and each row, the script measures the white-to-white gap around the image centre and divides it by `(y − y_vp)`. The histogram of that ratio has a sharp peak (one lane) and a secondary peak at about twice that (the whole two-lane road, where a centre dash is missing: 11–14% of gaps).

| | k | One lane at the bottom row |
|---|---|---|
| sample_fpv | 2.65 | 73% of W |
| …243200 | 2.40 | 69% of W |
| …270800 (hold-out) | 2.50 | 68% of W |
| **Calibration, pooled** | **2.47** | 70% of W |

Pooled calibration at 640 × 360, y_vp = 179:

| Row y | 210 | 220 | 230 | 240 | 250 | 260 | 270 | 280 | 290 | 300 | 310 | 320 | 330 | 340 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Measured (px) | 78 | 96 | 130 | 152 | 175 | 207 | 231 | 245 | 274 | 299 | 322 | 351 | 422 | 293 |
| Model k·(y−y_vp) | 76 | 101 | 126 | 150 | 175 | 200 | 225 | 249 | 274 | 299 | 323 | 348 | 373 | 397 |

- Rows 210–320 match the model within 5%.
- Rows 330 and below are unreliable: the gaps there mix one-lane and two-lane widths, and the lane edges leave the frame. S4 should not use the bottom 10% of the frame for width-based checks.
- At the bottom row one lane is about 70% of the image width, so in a straight lane both lines are only just in view. On bends one of them often leaves the frame (§7).

## 7. Visibility and image quality

Share of frames:

| Condition | sample_fpv | …243200 | …270800 (hold-out) |
|---|---|---|---|
| White line left of centre | 62% | 68% | 61% |
| White line right of centre | 74% | 77% | 73% |
| Both sides | 48% | 56% | 48% |
| Neither side | 12% | 11% | 14% |
| Red curb (> 1% of ROI) | 16% | 18% | 15% |
| Yellow (> 1% of ROI) | 69% | 71% | 69% |

| Sharpness (Laplacian variance below the mat top) | p5 | p10 | p50 |
|---|---|---|---|
| sample_fpv | 55 | 110 | 407 |
| …243200 | 78 | 133 | 434 |
| …270800 (hold-out) | 61 | 104 | 415 |

- **Single-line frames are common in every run** (only about half show both sides). The detector must be able to steer from one line plus the known lane width (§6). This is the key requirement these videos set for S4.
- 11–14% of frames show no usable line (sharp turns, the camera looking off the mat). The filter must hold the last estimate for a short timeout instead of jumping.
- About 10% of frames in each video are clearly motion-blurred (Laplacian variance below ~100–130).
- Glare comes almost entirely from the ceiling lights and the door (median about 2% of the frame saturated, p99 at most 5.9%). The ROI cuts it off, so it barely affects the mat itself. One exception: when the mat top is detected too high, bright floor next to the mat passes the white threshold (frame …243200 #136). S4 should reject white blobs that touch the ROI's top edge.

## 8. Extracted frames

There are 45 frames in `data/frames/`, 15 per video, at least 8 frames apart, named `<video>_<frame>.png`. `data/frames/index.csv` lists each frame's video, split (calibration / hold-out), category and quality:

| | Straight | Turn | Glare | Blur | Other |
|---|---|---|---|---|---|
| Calibration (30) | 9 | 13 | 5 | 3 | 0 |
| Hold-out (15) | 5 | 3 | 3 | 2 | 2 |

The PNGs are gitignored: they are full-resolution and show people in the room. Rerunning the script regenerates them exactly. S4 labels all 45 frames and reports detector error separately for calibration and hold-out frames.

The category labels are heuristics (blur = bottom 10% sharpness, glare = top 10% saturated share, straight = VP near the median), good enough to spread the sample. They are not ground truth: some frames marked "turn" are near-straight.

## 9. Does the calibration transfer?

Compared with the pooled calibration, the hold-out video gives:

| | Calibration | Hold-out | Difference |
|---|---|---|---|
| ROI top (p5) | 0.514 | 0.514 | 0 |
| VP height | 0.498 | 0.518 | +0.02 H (7 px) |
| Lane width k | 2.47 | 2.50 | +1% |
| White V p5 | 152 | 151 | −1 |

Everything except the VP x position (§5) carries over to an unseen run of the same car. This is the first evidence that `real.yaml` is not overfitted to one video.

## 10. Limits

- Three videos, but one track, one room, one lighting setup and one car, which may not be the same model as ours. Every number here is an **initial** value: S4 retunes the colors on labelled frames, and S13 recalibrates on the real car.
- The VP and lane-width model assume a flat floor. The mat has ripples (visible in the turn frames), which add some of the measured spread.
- Lens distortion is not corrected. If S7's BEV needs better than about 10% accuracy at the image edges, it needs a checkerboard calibration of the real camera.
