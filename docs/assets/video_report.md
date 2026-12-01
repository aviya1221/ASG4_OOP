# Sample FPV Video Report

Analysis of `data/raw/sample_fpv.mp4`, the only real camera footage we have before the car arrives. All numbers come from `app/vision/inspect_video.py`. The full output is in [`video_stats.json`](video_stats.json), and the derived detector settings are in `app/vision/config/real.yaml`.

Rerun: `python -m app.vision.inspect_video` (about 20 s).

## 1. File and timing

| Property | Value |
|---|---|
| Resolution | 1920 × 1080 |
| Codec | H.264 |
| Frames decoded | 712 |
| Duration | 28.4 s |
| FPS in header | 24.96 |
| Mean FPS (frames / duration) | **25.0** |
| Frame interval (timestamps) | median 33.3 ms, p95 73.3 ms, max 86.7 ms |
| Near-duplicate consecutive frames | 14 |

**Finding: the video has a variable frame rate.** Most frames are 33 ms apart (30 fps), but there are regular gaps of 67–87 ms (dropped frames). Anything that integrates over time (PD derivative term, telemetry `t`, the latency model) must use per-frame timestamps, not `1/fps`.

## 2. Scene

- The track is a printed play mat on a lecture-hall floor: dark blue-grey asphalt, a **dashed white centre line**, **solid white edge lines**, red-and-white curbs on some bends, and yellow/green decorations beside the road.
- The camera sits very low and has a wide lens, so the horizon sits in the middle of the frame. Everything above the mat (walls, ceiling lights, people) is useless to the detector and is the main source of glare.
- The camera rolls and pitches noticeably while driving, so the horizon line moves from frame to frame (see §4).

Annotated examples (everything above the mat is blurred for privacy). Yellow line = this frame's mat top, magenta line = median mat top, green = detected white segments, red cross = median vanishing point, blue circle = this frame's vanishing point:

| Straight | Turn |
|---|---|
| ![straight](video/straight_0000.png) | ![turn](video/turn_0068.png) |
| **Glare** | **Motion blur** |
| ![glare](video/glare_0040.png) | ![blur](video/blur_0051.png) |

## 3. Color ranges

Measured inside seed masks, below the mat top, on every 5th frame. OpenCV scale: H 0–179, S/V/L/a/b 0–255. Values are p5 / p50 / p95.

| Class | H | S | V | L | a | b |
|---|---|---|---|---|---|---|
| White lines | (any) | 3 / 19 / 51 | 151 / 171 / 215 | 151 / 172 / 215 | 122 / 128 / 131 | 120 / 126 / 141 |
| Asphalt | 101 / 113 / 126 | 33 / 74 / 121 | 32 / 53 / 84 | 20 / 43 / 76 | 126 / 130 / 132 | 115 / 120 / 125 |
| Red curb | wraps 0/179 (1 … 178) | 121 / 191 / 235 | 96 / 138 / 186 | 55 / 82 / 121 | 151 / 169 / 186 | 131 / 146 / 161 |
| Yellow | 18 / 22 / 30 | 104 / 146 / 195 | 124 / 156 / 198 | 117 / 144 / 182 | 116 / 129 / 135 | 153 / 166 / 186 |

Takeaways:
- White and asphalt are separated by a wide V gap (asphalt p95 = 84, white p5 = 151). A simple `S ≤ 56, V ≥ 146` threshold is a sound starting point.
- Motion blur turns dashes grey (V around 150). A higher V threshold (170) missed many dashes, so S4 should keep the lower bound near 150 or use an adaptive threshold.
- Yellow decorations (yellow `b` ≈ 166 vs white ≈ 126) are well separated from white in LAB, so the `b` channel can reject them cheaply.

## 4. ROI and horizon

The mat top (the first row, going up from the bottom, where asphalt nearly disappears) at 640 × 360:

| | p5 | p50 | p95 |
|---|---|---|---|
| Mat top row (fraction of height) | 0.517 | 0.567 | 0.650 |

**ROI:** from 0.52 H to the bottom. The p5 value keeps the mat inside the ROI in 95% of frames. The 0.52–0.65 spread is the camera pitch and roll in motion, so a fixed ROI can't be tight.

## 5. Vanishing point

Found by intersecting the longest left-leaning and right-leaning white segment in each frame. It was found in 46% of frames. On straights (VP within 8% of width of the median, 189 frames):

| | x | y |
|---|---|---|
| Vanishing point (fraction of W, H) | **0.455** | **0.508** |
| Spread (std, px at 640 × 360) | 25 | 24 |

The VP is slightly left of centre (the camera points a little to the right of the direction of travel) and roughly at mid-height, just above the far edge of the mat. The ±24 px vertical spread is the pitch wobble. S7's BEV should take the median and treat this spread as calibration noise.

## 6. Lane width per height

On a flat floor, the lane width in the image grows linearly from zero at the vanishing row: `w(y) = k · (y − y_vp)`. For each straight frame and each row, the script measures the white-to-white gap around the image centre and divides it by `(y − y_vp)`. The histogram of that ratio has a sharp peak at **k ≈ 2.65** (one lane) and a secondary peak at about 2k (the whole two-lane road, where a centre dash is missing: 14% of gaps).

At 640 × 360, y_vp = 183:

| Row y | 210 | 220 | 230 | 240 | 250 | 260 | 270 | 280 | 290 | 300 | 310 | 320 | 330 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Measured (px) | 78 | 101 | 132 | 155 | 174 | 212 | 238 | 243 | 266 | 304 | 317 | 330 | 356 |
| Model k·(y−y_vp) | 72 | 99 | 125 | 152 | 178 | 205 | 231 | 258 | 284 | 311 | 337 | 364 | 390 |

- Rows 210–300 match the model within about 8%.
- Below row 300 the measured width falls short of the model (−6% to −9%). This fits the barrel distortion of the wide lens near the frame edges, and the lane edges partly leaving the frame. S4 should not use the bottom 15% of the frame for width-based checks.
- At the bottom row one lane is ~73% of the image width, so in a straight lane both lane lines are only just in view. On bends one of them often leaves the frame (next section).

## 7. Visibility and image quality

Share of all 712 frames:

| Condition | Share |
|---|---|
| White line left of centre | 62% |
| White line right of centre | 74% |
| Both sides | 48% |
| Neither side | 12% |
| Red curb (> 1% of ROI) | 16% |
| Yellow (> 1% of ROI) | 69% |

| Image quality | p5 | p10 | p50 | p95 |
|---|---|---|---|---|
| Sharpness (Laplacian variance below the mat top) | 55 | 110 | 407 | 1023 |

- **Single-line frames are common** (only 48% show both sides). The detector must be able to steer from one line plus the known lane width (§6). This is the key requirement this video sets for S4.
- 12% of frames show no usable line (sharp turns, the camera looking off the mat). The filter must hold the last estimate for a short timeout instead of jumping.
- The sharpest 90% of frames have a Laplacian variance above ~110. The 10% below that are clearly motion-blurred.
- Glare comes almost entirely from the ceiling lights and the door (median 1.8% of the frame saturated, p99 5.3%). The ROI cuts it off, so it barely affects the mat itself.

## 8. Extracted frames

There are 40 frames in `data/frames/` (13 straight, 14 turn, 7 glare, 6 blur), at least 8 frames apart, listed with their category and quality in `data/frames/index.csv`. The PNGs are gitignored: they are full-resolution and show people in the room. Rerunning the script regenerates them exactly. S4 labels these frames.

The category labels are heuristics (blur = bottom 10% sharpness, glare = top 10% saturated share, straight = VP near the median), good enough to spread the sample. They are not ground truth.

## 9. Limits

- One video, one lighting setup, a different camera from our car's. Every number here is an **initial** value: S4 retunes the colors on labelled frames, and S13 recalibrates on the real car.
- The VP and lane-width model assume a flat floor. The mat has ripples (visible in the turn frames), which add some of the measured spread.
- Lens distortion is not corrected. If S7's BEV needs better than about 10% accuracy at the image edges, it needs a checkerboard calibration of the real camera.
