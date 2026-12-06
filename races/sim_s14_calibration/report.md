# S14: sim calibrated to the real micro car, retuning, latency compensation

All numbers are from the **bypass** sim (no rendering; the Optuna mode) with the new real-car profile
`--car real`. The full render is not yet calibrated to the micro car's scale (card S14b).

## 1. The calibrated profile (`--car real`)

| item | value | source |
|---|---|---|
| wheelbase / track | 0.044 m / 0.027 m | ruler (S13) |
| max steer / R_min | 18.7 deg / **0.130 m** (draws 17.0-19.0 deg = 0.128-0.144 m) | sysid run 2 (S13) |
| latency (command -> wheel, incl. camera) | 0.18 s (0.155-0.22) | glass -> loop 157.5 / 194 ms (S13b) + command 22.5 ms (S13a) |
| frame timing | 33.3 ms x 4 + 66.7 ms (25 fps, step every 5 frames), jitter 2 ms | live stream (S13a / S13c-a); IDR not modelled (S13d: no effect) |
| camera | height 3.2 cm, horizon proc row 192, 98 deg pinhole stand-in for 113 deg + k1 -0.17 | S13b |
| look-ahead | scan rows see 5.4 cm .. 0.69 m ahead | S13b: row 205 ~0.73 m |
| speed | 0.16 / 0.37 / 0.47 m/s at 25 / 58 / 100 %, battery x0.8-1.2 | sysid run 2 |
| lane | 0.05 m centre line to edge (road 10 cm; 9 cm min) | S13b tape |

Files: `app/sim/config/car_real.yaml`, `app/sim/config/noise_real.yaml`; micro tracks in
`app/sim/track_gen.py` (`m_oval`, `m_tight` = the home board's 0.115 m S-section, `m_uturn` =
0.115 m hairpin, `m_hairpin` 0.14 m, `m_chicane` 0.16 m, `mrand<seed>`, hold-out `m_holdout`).
A wrap-around bug for tracks shorter than 2.56 m was fixed on the way (the start pose projected
0.3 m off the road).

## 2. Steering radius vs. tight bends (oracle, `python -m app.tools.bend_check`)

Oracle = true pose, known track, no perception noise, Pure Pursuit on the centre line, perfect
prediction of the commands in flight. Its result is an upper bound for any controller on this car.

| m_tight (0.115 m S), speed 58 % | R_min 0.144 | 0.137 | 0.132 | **0.130 (nominal)** | 0.128 | 0.121 |
|---|---|---|---|---|---|---|
| exits / 30 s | 9 | 9 | 9 | **6** | 0 | 0 |

- `m_uturn` (0.115 m hairpin): clean for R_min <= 0.137, 11 exits at 0.144.
- Speed hardly matters (the kinematic model's lock radius does not depend on speed; tyre slip
  at full lock, seen on the floor at +64 / +127, is not modelled).
- **A constant 1 cm offset to the outside makes `m_tight` worse** (0 / 4 cars clean vs 1 / 4): on
  an S the "outside" flips with only 6 cm of straight between the bends. An out-in-out line is
  the candidate (card S14w).
- **Latency:** with the short look-ahead tight bends need (6.5 cm), the oracle **without** pose
  prediction leaves every micro track 13-23 times / 30 s at 0.18-0.22 s; **with** prediction it
  is clean wherever R_min allows. Predictive compensation is therefore worth building (card S14c).

## 3. Retuning (PD)

`tune --controller pd --car real --start tuned.yaml --trials 80 --seeds 6` (8 micro training tracks
x 6 cars, randomised car + noise, real-video guard): training p10 **8.59 -> 12.42 m** (trial 61).
Hold-out cars 100-139 (never seen), per-car latency (`car`) and fixed 0.155 / 0.22 s:

| config | m_holdout p10 (m) | m_holdout exits | tight exits (80 runs) car / 0.155 / 0.22 | other tracks exits (120 runs) | speed (m/s) |
|---|---|---|---|---|---|
| S9 `tuned.yaml` | 9.59 | 0 | 357 / 190 / 465 | 0 / 0 / 0 | 0.18 |
| t61 | 13.63 | 0 | 299 / 157 / 406 | 1 / 0 / 2 | 0.26 |
| t58 | 13.42 | 1 | 306 / 189 / 425 | 1 / 0 / 2 | 0.26 |
| **t70 (shipped)** | **13.07** | **0** | **263 / 146 / 354** | **0 / 0 / 1** | 0.25 |

Shipped: `app/control/config/tuned_real.yaml` (t70: fewest exits everywhere). The tight-bend
tracks still exit: R_min itself is the limit there (section 2), not the gains.

## 4. Latency compensation

- **PD** (the real-car controller) had no pose predictor in S14 (S14c adds one, section 7); its tuned feedforward `kf` at 0.18 s
  is the only compensation. A command-history predictor is a controller change, not done in S14
  (card S14c).
- **PP** with the micro geometry (`data/tune/s14_pp_real_base.yaml`): hold-out p10 0.36 m with
  `latency_s` 0 vs 0.29 m with 0.18 (500+ exits either way). PP's BEV still uses `real.yaml`'s
  camera (big-car geometry, distances ~4x too short for the micro car), so no compensation gain
  is measurable: `latency_s` stays as it is, and PP waits for the measured BEV camera (S14b).
- **Upper bound** (oracle, section 2): pose prediction is the difference between 0 and 13-23
  exits / 30 s on the micro tracks.

## 5. Not modelled / open

- Smeared / corrupted frames: none seen live (0 lost frames in 60 s, S13a), so not modelled.
- `steer_mode`: not needed (S13a: wheel-angle steering).
- Steering servo rate and steering deadzone: not measured (wide ranges in `car_real.yaml`).
- Full render at micro scale, paper-mat texture, lens distortion: card S14b.
- `tuned_calibrated.yaml` re-test: needs the full render with the measured camera (S14b).

Raw data: `holdout.json`, `top.yaml` (this folder).

## 6. S14e: friend's track as hold-out + observed perception issues

**`x_friend`** (`app/sim/tracks/x_friend.csv`, traced from the operator's photo of a friend's board with
`python -m app.tools.trace_track`): the dashed centre line is chained along the loop. The perspective is
corrected from the board edges, and the remaining stretch is the one that makes the road width the same
in every direction. The scale comes from a median lane of 0.05 m (road 10 cm, S13b), because the photo
has no ruler. The loop is 8.39 m; the lane is measured along it (0.045-0.075 m). 9.5 % of the length is
tighter than R_min (0.13 m), down to a 3.6 cm centre-line radius (P tip, corners, hairpins). The top-left
corner was outside the photo (bridged). The track is hold-out only: `track_gen.HOLDOUT_IDS`, refused by
`tune.py`.

**Realism profile `--car real_hard`** (`noise_real_hard.yaml`; `--car real` is unchanged, and with the
new items off a run is bit-identical to `real`):

| item | model | calibration |
|---|---|---|
| dropouts | runs of 2-5 frames held, start p 0.01 per seen frame, on top of the visibility chain and the 25 fps gap cycle | S13d held stretches <= 5; held frames 15 % -> 18 % (board 8-14 %) |
| lane width along the track | 0.05 m x (1 + 0.15 z(s)), smooth, clipped to 0.045-0.075 m; `x_friend` uses its measured widths; the referee and the LaneState use the local width | S13b road 9-15 cm, mostly 10 |
| curvature error | per row, above \|k\| 2 /m: 0.02 lane widths per 1/m pulled to the **outside** of the bend + slow AR(1) 0.025 per 1/m, capped at 0.30 | S13d board labels (53 rows, filtered): \|k\| < 2: median 0.9 %; \|k\| 6-8 (R ~0.15 m): median 3.6 %, max 30 %, mean 10 % to the outside. Only 3 labelled rows at R < 0.2 m |

**Scores:** `tuned_real.yaml`, no tuning on `x_friend`, hold-out cars 100-139, each car with its own
latency, 60 s per run (`benchmark --seed0 100 --seeds 40`):

| track | profile | p10 to first exit (m) | exits / 40 runs | clean | exits / min |
|---|---|---|---|---|---|
| `x_friend` | real | 1.78 | 199 | 0/40 | 4.97 |
| `x_friend` | real_hard | 1.81 | 218 | 0/40 | 5.45 |
| `m_tight` | real | 1.02 | 101 | 24/40 | 2.52 |
| `m_tight` | real_hard | 0.92 | 204 | 9/40 | 5.10 |
| `m_uturn` | real | 0.81 | 170 | 17/40 | 4.25 |
| `m_uturn` | real_hard | 0.74 | 176 | 14/40 | 4.40 |
| `m_holdout` (reference) | real / real_hard | 13.07 / 13.01 | 0 / 0 | 40/40 | 0 |

Ablation, one item alone, exits on `x_friend` / `m_tight` / `m_uturn`: none 199 / 101 / 170; dropouts
214 / 117 / 179; lane width 213 / 108 / 170; curvature error 214 / 171 / 157; all 218 / 204 / 176. The
curvature error does most of the damage on `m_tight`, and the items compound. `m_holdout` (tightest
bend 0.15 m) does not change.

**Where `x_friend` fails:** about 85 % of the exits are at three bends (`x_friend_exits.png`): A, the
hook below the shared stretch (s 1.9 m, R 4.7 cm); B, the left hairpin of the wiggle (s 2.5 m, R 3.7 cm);
C, the P-loop tip (s 7.6 m, R 3.7 cm). Each turns roughly 90-135 deg. The first exit is always at A
(p10 = median, about 1.8-2.1 m). Even the oracle (`bend_check`: true pose, pose prediction, centre-line
PP, latency 0.18 s) leaves `x_friend` 2.5 / 6.2 times per minute at 25 / 58 % speed (1/4 cars clean).
The PD config is about twice as bad at the same speed; the rest is geometry.

**Verdict: S14w is needed.** On the centre line these bends cannot be followed by any controller. A
rough geometric estimate for an isolated corner with a sharp inside (circular out-in-out arc, 10 cm
road minus the 2.7 cm wheel track) gives the largest arc: about 0.20 m at 105 deg and 0.13 m (= R_min)
at 135 deg. So a wide entry can carry the car through A / B / C only up to about 130 deg of turn, and a
race-day corner sharper than that may be impassable for this car at any speed (kinematic limit).

**Not modelled, seen on `x_friend`:** side-by-side roads share one edge line (centre lines 0.10 m apart),
so the real detector can lock onto the neighbouring road's lines. The bypass only sees the car's own
road. This needs the full render (S14b) or a clutter / plausibility check (S13d-b).

## 7. S14c: command-history latency compensation in the controller

**What:** `app/control/latency_comp.py`. `CommandHistory` keeps every sent command (t, wheel, speed); the
selector pushes it after its blends. `predict(t)` replays the commands sent in the last `latency_s`
through the nominal car (`PredictModel.from_car`: bicycle model, deadzone, steer rate, speed lag /
coast; the steer angle and speed at the window start come from a shadow state, so no speed sensor is
needed). The result is the rear-axle pose when the command lands, relative to the pose in the frame.
It equals `bend_check`'s oracle prediction on the true vehicle up to the sim's 10 ms grid (test).
- **PD** (`lat_comp` in `PDImageConfig`): the image centre line goes to the ground in lane widths with
  the camera (a row's distance is f / w(y), w = the lane width in px there; lateral = (x - cam_x) / w),
  into the predicted pose, and `e_near` / `e_far` are read there at the same distances. At rest the
  errors are the uncompensated ones (test). The camera is the profile's (hfov 98, horizon row 192).
- **PP** (`lat_comp` in `PurePursuitConfig`): `_path` uses the predicted pose instead of the last arc.
  Not benchmarked: PP's BEV camera is still the big car's (section 4, S14b).
- `lat_comp` is the share of `latency_s` that is predicted (1 = all, 0 = off, the default). The model
  stays at the profile's nominal 0.18 s, so `--latency 0.155 / 0.22` tests a wrong delay estimate.
- Wiring: `benchmark` (bypass and full) and `Pipeline` attach the history when a config sets
  `lat_comp` (`Pipeline(comp_car="real")`). Config: `app/control/config/tuned_real_comp.yaml` =
  `tuned_real.yaml` + `lat_comp: 1`, gains not retuned.

**Benchmark:** bypass, hold-out cars 100-139, 60 s, the 7 micro tracks.

`--car real`: exits, and p10 (m) in brackets, `tuned_real.yaml` -> `+ lat_comp 1`

| track | drawn 0.155-0.22 | 0.155 s | 0.18 s | 0.22 s |
|---|---|---|---|---|
| `m_holdout` | 0 -> 0 (13.07 -> 13.32) | 0 -> 0 (13.09 -> 13.33) | 1 -> 0 (13.10 -> 13.35) | 0 -> 1 (13.06 -> 13.30) |
| `m_oval` | 0 -> 0 (13.33 -> 13.53) | 0 -> 0 (13.32 -> 13.52) | 0 -> 0 (13.35 -> 13.51) | 0 -> 0 (13.31 -> 13.52) |
| `m_chicane` | 0 -> 0 (12.57 -> 12.81) | 0 -> 0 (12.59 -> 12.78) | 0 -> 0 (12.56 -> 12.80) | 0 -> 0 (12.54 -> 12.71) |
| `m_hairpin` | 0 -> 1 (13.72 -> 13.79) | 0 -> 0 (13.72 -> 13.82) | 1 -> 0 (13.47 -> 13.84) | 2 -> 0 (13.47 -> 13.87) |
| `m_tight` | 101 -> 8 (1.02 -> 11.50) | 3 -> 6 (11.97 -> 11.91) | 23 -> 2 (3.84 -> 12.89) | 201 -> 15 (1.01 -> 5.97) |
| `m_uturn` | 170 -> 210 (0.81 -> 0.83) | 149 -> 240 (0.85 -> 0.82) | 154 -> 217 (0.85 -> 0.81) | 171 -> 218 (0.74 -> 0.83) |
| `x_friend` | 199 -> 245 (1.78 -> 1.80) | 207 -> 258 (1.79 -> 1.79) | 213 -> 246 (1.80 -> 1.79) | 189 -> 238 (1.78 -> 1.80) |

Mean speed (drawn latency), mean over the tracks: 0.245 -> 0.252 m/s.

`--car real_hard`: exits, and p10 (m) in brackets, `tuned_real.yaml` -> `+ lat_comp 1`

| track | drawn 0.155-0.22 | 0.155 s | 0.18 s | 0.22 s |
|---|---|---|---|---|
| `m_holdout` | 0 -> 0 (13.01 -> 13.26) | 0 -> 0 (13.04 -> 13.27) | 0 -> 0 (13.03 -> 13.26) | 0 -> 0 (12.99 -> 13.24) |
| `m_oval` | 0 -> 0 (13.31 -> 13.50) | 0 -> 0 (13.26 -> 13.46) | 0 -> 0 (13.28 -> 13.52) | 1 -> 0 (13.30 -> 13.51) |
| `m_chicane` | 1 -> 1 (12.18 -> 12.54) | 0 -> 0 (12.63 -> 12.79) | 0 -> 0 (12.58 -> 12.77) | 3 -> 1 (11.41 -> 12.57) |
| `m_hairpin` | 5 -> 1 (13.31 -> 13.86) | 1 -> 0 (13.54 -> 13.91) | 3 -> 0 (13.30 -> 13.93) | 12 -> 1 (10.14 -> 13.87) |
| `m_tight` | 204 -> 26 (0.92 -> 0.64) | 52 -> 9 (1.02 -> 0.64) | 118 -> 20 (0.92 -> 1.44) | 350 -> 62 (0.54 -> 0.53) |
| `m_uturn` | 176 -> 189 (0.74 -> 0.80) | 150 -> 179 (0.81 -> 0.80) | 156 -> 184 (0.80 -> 0.81) | 190 -> 202 (0.71 -> 0.75) |
| `x_friend` | 218 -> 256 (1.81 -> 1.79) | 203 -> 271 (1.81 -> 1.80) | 213 -> 219 (1.80 -> 1.80) | 195 -> 225 (1.82 -> 1.81) |

Mean speed (drawn latency), mean over the tracks: 0.240 -> 0.248 m/s.

Horizon (`lat_comp` = share of the 0.18 s predicted), exits `m_tight` / `m_uturn` / `x_friend`, `--car real`:

| `lat_comp` | drawn latency | 0.22 s |
|---|---|---|
| 0 (`tuned_real`) | 101 / 170 / 199 | 201 / 171 / 189 |
| 0.33 | 54 / 162 / 222 | 127 / 135 / 219 |
| 1 | 8 / 210 / 245 | 15 / 218 / 238 |

**Reading:**
- **Where the car can follow the line, compensation wins at every latency:** `m_tight` (0.115 m S, just
  under R_min) goes from 101 / 23 / 201 exits to 8 / 2 / 15 (drawn / 0.18 / 0.22 s, `real`; p10 1.0 ->
  11.5 m drawn). On `real_hard` it is 4-8x fewer exits, and clean runs go from 9 to 25 of 40. But p10
  stays about 0.6-1.4 m there, because the curvature error still causes an early first exit in a few
  runs. `m_hairpin` / `m_chicane` / `m_oval` under `real_hard` at 0.22 s: 16 -> 2 exits, `m_hairpin`
  p10 10.1 -> 13.9 m. On the easy tracks p10 is +0.2-0.3 m (+2 %) and mean speed +3 % with no slow-down
  (0.245 -> 0.252 m/s). The uncompensated config is brittle: `m_tight` swings from 3 to 201 exits
  between 0.155 and 0.22 s; the compensated one goes from 6 to 15.
- **Cost, on the bends far below R_min:** `m_uturn` (0.115 m hairpin) and `x_friend` (3.6-4.7 cm
  corners) get +10-60 % exits with the same p10 (first exit at the same corner) and no change in
  clean runs on `x_friend` (0/40 either way). These corners cannot be followed on the centre line by
  any controller (section 6): with the prediction, the car reaches the corner on the line and only
  then saturates, so it leaves sooner after each reset. A shorter horizon (`lat_comp` 0.33) avoids the
  `m_uturn` cost but keeps only about half of the `m_tight` gain (horizon table above).
- One extra exit appears on `m_holdout` (`real`, 0.22 s, 1 of 40 runs). At 0.18 s it goes the other way
  (1 -> 0).

**Verdict: GO, `lat_comp: 1`** (`tuned_real_comp.yaml`): a measurable p10 / exit gain on every track the
car can physically drive, robust to a +-0.03 s latency mis-estimate, and faster. The sub-R_min corners
are S14w's problem; S14w should use `tuned_real_comp.yaml` as its baseline (its oracle already
predicts the pose). Not done: retuning the gains with compensation on (they were tuned without it),
and checking it live (S13r: the calibrated `latency_s` sets the model's horizon).

## 8. S14w: wide entry / out-in-out before bends tighter than R_min

**Question:** does shifting the target line (outside before the bend, inside at the apex) help on the
corners the car cannot follow on the centre line (R < R_min ~0.13 m), without any cost elsewhere?
Baseline: `tuned_real_comp.yaml` (S14c). Hold-out cars 100-139, bypass, 60 s, `--car real` and
`real_hard`, latency drawn / 0.155 / 0.18 / 0.22 s (model fixed at 0.18). Data: `s14w/gate.json`
(`python -m app.training.s14w_gate`).

### 8.1 Oracle bound (`bend_check --line oio --max-off 0.0265 --hard`)

The oracle (true pose, perfect pose prediction, 6.5 cm look-ahead) follows an out-in-out line: the
minimum-peak-curvature lateral offset (`bend_check.oio_offsets`: Gauss-Newton box-bounded least
squares on the path curvature, IRLS towards the peak), allowed only within 0.25 m of a sample with
R < R_min and bounded by min(max offset, local lane width - half the wheel track - 1 cm). Line radius:
`m_tight` 0.115 -> 0.163 m, `m_uturn` 0.115 -> 0.118 m (the geometric limit for a 180 deg turn on this
road is R + offset ~0.14 m, so this line is close to the best but not optimal), `x_friend` 0.042 -> 0.078 m.
Exits per 30 s, 4 cars, 0.18 s, speed 25 / 40 / 58 %:

| track | centre line | out-in-out | clean runs |
|---|---|---|---|
| `m_tight` | 2.0 / 3.2 / 6.0 | 0 / 0 / 0 | 1-2/4 -> 4/4 |
| `m_uturn` | 1.2 / 2.0 / 2.8 | 1.2 / 2.0 / 3.0 | 3/4 -> 3/4 (the R_min 0.144 car) |
| `x_friend` | 1.8 / 2.0 / 3.0 | 0.2 / 0.5 / 0.8 | 1/4 -> 3/4 |

So with perfect knowledge of the bend ahead, a wide entry would remove most sub-R_min exits.

### 8.2 Controller (PD `wide_entry`, off by default)

The centre polynomial is put on the ground in metres with the camera model (`PredictModel.cam_height_m`,
true horizon), the lane width W comes from the near-row width (S14e varies it), and the offset is
min(0.02 m, W - 0.0135 - 0.01), 0 below W 0.045 m, rate-limited (0.15 m/s); steering and the slow-down
use the shifted line (no extra speed cut). The probe showed that the image quadratic **cannot place a
bend ahead**: the curve's far part is extrapolation, and a sub-R_min bend reads as one only at the near
row, ~0.10-0.15 m before it (rear axle). So the phases come from the near-row radius R: inside while
R < 0.13 (variant A), plus outside while 0.13 <= R < 0.30 (variant C). Gate, exits drawn / 0.155 / 0.18 / 0.22 s:

| profile, track | base | A (strict) | C (outside phase) |
|---|---|---|---|
| real `x_friend` | 245/258/246/238 | 267/270/262/247 | 229/246/246/220, speed 0.245 -> 0.233 |
| real `m_tight` | 8/6/2/15 | 7/0/1/7 | 7/3/4/13 |
| real `m_uturn` | 210/240/217/218 | 260/301/281/240 | 165/196/188/143 |
| real_hard `x_friend` | 256/271/219/225 | 259/264/262/236 | 238/265/237/229, speed 0.228 -> 0.220 |
| real_hard `m_tight` | 26/9/20/62 | 17/6/8/33 | 30/7/21/44 |
| real_hard `m_uturn` | 189/179/184/202 | 218/250/220/206 | 174/185/159/161 |
| false triggers, non-tight tracks | 0 | 30-43 % of frames | 43-72 % of frames |

`x_friend` p10 is unchanged in every variant (1.78-1.80 m, first exit at the same corner). The tracks with
no sub-R_min bend (`m_holdout`, `m_oval`, `m_chicane`, `m_hairpin`, `mrand1-3`) stay at 0-2 exits, but the
offset is active on a third or more of their frames.

**Why the trigger fails:** over 48k frames (`real_hard`, 8 tracks, 6 cars), the near-row radius from
the quadratic is below a threshold **more often with a normal bend ahead than with a sub-R_min one**:
at 0.13 m, 41.6 % of normal frames vs 20.9 % of tight-ahead frames; at 0.04 m, 4.9 % vs 1.7 %. No
threshold separates them. Even noise-free `m_oval` (tightest 0.20 m) fires on 44 % of frames: the
quadratic's near-row curvature is a fit artefact, not a bend measurement.

**Verdict: NO-GO.** It fails the card's gates: `x_friend` does not improve with mean speed held, the false
triggers are far above 1 %, and A makes `m_uturn` worse. The flag stays in `PDImageConfig` (off, not in
any tuned yaml) with the S14w referee stats (per-segment |CTE|, wheel-to-edge margin) and trigger counts
in the benchmark. The oracle shows the gain exists (8.1). Reaching it needs **perception that places the
bend ahead**: a centre line that can bend more than once (piecewise / spline over the scan rows) or a
track map from the previous lap. That is a new card, after which this gate (`s14w_gate`) re-runs unchanged.
No board drive (no-go).

## 9. S14b: full render at the real car's scale

**Question:** does the real pipeline (OpenCV detector + S13d-b `paper_guard` + S14c compensation,
`tuned_real_comp.yaml`) drive as well in the full render as in the bypass the S14 numbers come from, at
the micro car's scale? Is Pure Pursuit viable there with the real-car physical fields only (no tuning)?
Hold-out cars 100-139, `--car real`, 60 s, drawn latency. Data: `s14b/` (one folder per run set, the
benchmark's per-run JSON + `aggregate.json`).

### 9.1 What the full render now draws (`--car real`, i.e. a profile with `cam_height_m` > 0)

- **Mat:** `track_gen.render_paper`: neutral white paper (S < 6, so the guard keeps its warm test) on a warm
  floor 12 cm past the track, black marker lines 3-5 mm with thickness varying along the line, 1 mm
  wobble (15 cm wavelength), darkness varying along the stroke, irregular dashes 3-6 cm / gaps 2-5 cm,
  paper grain and slow +-6 % shading; 0.5 mm per texture px.
- **Camera:** the S13b measurement, not the detector's width model: height `cam_height_m`, horizon
  `cam_vp_y` (pitch 4.6 deg up), principal point and **fisheye lens** of the checkerboard calibration
  (`calib12_result.json`, 113 deg HFOV). The k1 -0.17 polynomial fit folds back before the bottom
  corners, so the fisheye fit is used. The drawn `hfov_deg` scales the focal length around the calibrated one.
  Pixels are sampled from a texture pyramid by ground footprint (the far rows are ~2.5 mm a pixel).
  The image effects (blur, gamma, gain, sensor noise, pitch jitter) are the S8 ones, unchanged.
- **Big car unchanged:** Gate 2b condition (nominal car, 100 ms, full, 5 tracks, seed 0) run on the
  pre-S14b commit and now: **identical** (0 exits, same distance and CTE on every track); golden test green.

### 9.2 Paper guard on the rendered paper (`python -m app.tools.s14b_render_check`, `s14b/render_check.json`)

Car on the true centre line (clean road frames), one lap, 3 tracks x cars 100-102, 3933 frames:
auto polarity = dark_on_light every time, warm test on. The paper test passes on 85-90 % of the pixels
around the true road centre (the rest is the dashed line's ink). **Guard drops 3 of 3933 (0.08 %)**,
detections 99.5-100 % with the guard on vs 100 % off. So the guard does not cost good detections here,
and the gap numbers below are not a guard artefact.

### 9.3 `bypass_vs_full_gap`, `tuned_real_comp.yaml` (`s14b/pd_comp_real`)

| track | bypass p10 / exits / clean / speed | full p10 / exits / clean / speed | gap (p10) |
|---|---|---|---|
| `m_holdout` | 13.32 m / 0 / 40 / 0.253 | 13.98 m / 0 / 40 / 0.269 | **+5.0 %** |
| `m_tight` | 11.50 m / 8 / 36 / 0.249 | 0.50 m / 322 / 0 / 0.252 | **-95.6 %** |
| `x_friend` | 1.80 m / 245 / 0 / 0.245 | 0.69 m / 372 / 0 / 0.198 | **-61.4 %** |

Laptop step p95 in full render: 31-56 ms under 7 parallel workers (single-process 14 ms, smoke run).

**On bends the car can clear (R >= 0.15 m, `m_holdout`) the full render agrees with the bypass:** 0 exits,
p10 +5 %, speed +6 %. **On the 0.115 m S (`m_tight`) it does not:** the first exit is in the first bend
(0.47-0.58 m) for every car. Diagnosis on `m_tight`, cars 100-104, 30 s (a one-off diagnosis run, not saved in `s14b/`):

| variant | exits |
|---|---|
| full render as above | 22 |
| `lat_comp` 0 | 36 (comp still helps) |
| lens distortion off | 26 (not the lens) |
| pitch jitter off | 24 |
| gamma + gain off / sensor noise off | 26 / 25 |
| blur off | 13 |
| all image effects off (stream noise on) | 3 |
| all noise off | 5 |

So the S-bend collapse is **image degradation of the far rows** (blur ~half, the rest only together),
not the camera geometry, the guard or the compensation. A 3-5 mm line at 0.3-0.7 m is 1-2 px wide and the
S8 blur (sigma 0.6-1.3 px, from the 1080p big-car videos) washes it out, so on the tight S the detector
keeps only near rows and the bend reads late. This agrees with S13d (up to 30 % of a lane width of error
on the real board's sharp bend) and S14e (curvature error doubles `m_tight` exits in the bypass): **the
bypass is optimistic on sub-R_min-ish bends, and the full render bounds it from the other side.** The S8
effect ranges are not measured on the micro camera; measuring line contrast / blur on the S13b frames
(and S13r) tells which end is right. The `x_friend` gap is the same mechanism on its 3.7-4.7 cm corners.

### 9.4 Pure Pursuit with the real-car fields only (`pp_real_base.yaml`, S13b BEV camera)

`app/control/config/pp_real_base.yaml`: wheelbase 0.88 lane widths (0.044 m), camera 0.72, max steer
18.7 deg, latency 0.18 s, deadzone 2, coast and speed curve from `car_real.yaml`; every tuned field at the
S9 defaults. PP's BEV camera = `CameraModel.from_car` (the S13b height / horizon / principal point, the
bypass's pinhole focal length), wired by `Pipeline(bev_car=...)` and the benchmark for `--car real` only.
Same cars and tracks as 9.3 (PD = `tuned_real_comp.yaml`):

| track | PD bypass | PP base bypass | PP + `lat_comp` 1 bypass | PD full | PP + comp full (PP share) |
|---|---|---|---|---|---|
| `m_holdout` p10 / exits / speed | 13.32 / 0 / 0.253 | 2.49 / 69 / 0.249 | **14.09 / 0 / 0.276** | 13.98 / 0 / 0.269 | 12.62 / 1 / 0.247 (56 %) |
| `m_tight` | 11.50 / 8 / 0.249 | 0.38 / 648 / 0.182 | 0.51 / 227 / 0.191 | 0.50 / 322 / 0.252 | 0.47 / 291 / 0.145 (28 %) |
| `x_friend` | 1.80 / 245 / 0.245 | 0.62 / 268 / 0.140 | 1.81 / 309 / 0.223 | 0.69 / 372 / 0.198 | 0.68 / 226 / 0.151 (67 %) |

PP base in full render (`s14b/pp_base_real`): `m_holdout` 0.47 m / 78 exits, `m_tight` 0.38 / 387, `x_friend` 0.59 / 334.

**Verdict: NO-GO for PP as the race controller now.** The physical fields alone (last-arc compensation)
leave `m_holdout` with 69 exits. With the S14c replay (`lat_comp` 1, a mode flag, not a gain) PP beats PD in
the bypass on the hold-out (+6 % p10, +9 % speed, 0 exits), but in the full render the selector lets PP
drive only 56 % of the frames and the mix is behind PD (p10 -10 %, 1 exit, speed -8 %). On the tight S PP
is far worse than PD in the bypass (227 vs 8 exits). PD (`tuned_real_comp.yaml`) stays the race controller.
PP is worth one tuning run (`tune.py --controller pp --pp-base pp_real_base.yaml`, with `lat_comp` 1) only
after S13r updates the physical fields, plus a look at why the BEV sanity check hands 44 % of hold-out
frames back to PD.

### 9.5 Open

`tuned_calibrated.yaml` re-test: not done (time). The S8 image-effect ranges at the micro scale (9.3) are
unmeasured: measure blur / line contrast on the S13b recordings before trusting either end on tight bends.
The web app's `Pipeline(controller="pp")` does not pass `bev_car` yet (PP is no-go, so not wired live).
`--car real_hard` not run in full render.

## 10. S14i: micro-camera image effects measured on the S13b frames

**Question:** the S8 image effects (from the 1080p big-car videos) make the full render collapse on the
0.115 m S (9.3). What do the micro camera's frames really look like at the scan rows, and which end
(bypass or full render) should set race speeds on tight bends? Offline, no car. Tool
`python -m app.tools.s14i_image_stats` (`s14i/image_stats.json`, log `s14i_image_stats.log`): proc size
(720p resized INTER_AREA as the detector does), V channel, fixed rows, so a row is the same ground distance
in the real frames and in the render (`--car real` nominal, `RenderEffects.none()`, car on the centre line of
`m_holdout` / `m_tight`). Real: `still1` (60 s, stationary, PNG + recorder mp4), `still2_jitter` (300 s,
stationary, lamp off), flat drives `web_manual_20261203_203512` (131 s) and `204940` (103 s).

### 10.1 Real vs rendered

Line profiles: every dark dip with paper on both sides, widths turned to the line normal (slope from rows
+-3 px). Edge rise = 10-90 % (a Gaussian-blurred step rises in 2.563 sigma).

| proc row (ahead) | real static rise / contrast (`still1`, `still2`) | real driving rise / contrast | render, no blur | render + sigma 0.3 / 0.6 / 0.9 (rise) |
|---|---|---|---|---|
| 210 (~0.5 m) | 0.60-0.80 px / 0.51-0.64 | 1.28-1.64 / 0.53-0.55 | 1.41 / 0.67 | 1.42 / 1.98 / 2.53 |
| 225 (~0.29 m) | 0.82-1.27 / 0.86-0.93 | 1.15-1.46 / 0.73 | 0.76 / 0.73 | 0.77 / 1.76 / 2.27 |
| 245 (~0.18 m) | 0.83-0.91 / 0.85-0.96 | 1.86-1.95 / 0.78-0.84 | 0.91 / 0.69 | 0.94 / 1.91 / 2.51 |
| 290 (~0.10 m) | 1.88-2.33 / 0.83-0.95 | 3.14-3.53 / 0.81-0.85 | 1.28 / 0.70 | 1.30 / 2.09 / 2.71 |
| 335 (~0.07 m) | 1.63-4.84 / 0.76-0.90 (dash ends) | 4.14-4.67 / 0.76-0.80 | 1.50 / 0.75 | 1.51 / 2.23 / 2.88 |

- **Static blur:** on the far rows (210-245, the ones that see a bend coming) the real lines are as sharp as
  the un-blurred render or sharper (row 210: 0.6-0.8 vs 1.4 px, where the render's far rows are limited by
  the texture pyramid); on the near rows they match an added sigma ~0.3-0.75. The S8 range 0.6-1.3 px is too
  much blur for this camera (ISP sharpening; the recorder re-encode changes nothing: `still1` PNG vs mp4
  rise 1.26 vs 1.27, 0.90 vs 0.91).
- **Contrast:** real lines are darker relative to the paper (0.85-0.96 static, 0.73-0.85 driving) than the
  render's (0.69-0.75): the render is on the pessimistic side; gamma < 1 (which lowers contrast) has no
  support.
- **Motion blur:** the edge rise on near-vertical lines grows with the frame's yaw shift (background phase
  correlation, |dx| p90 12-15 px a frame): a box smear like a **6-18 ms** shutter (two drives and a smoke run;
  the fit is noisy). The S8 default had no motion blur.
- **Noise** (V minus a 5x5 mean on flat paper): real 0.66-0.78 (lit), 1.42-1.68 (`still2`, dim), p90 < 1 in
  the drives; the render's paper grain alone is **2.30**, so no sensor noise needs adding.
- **Gain** (median V of flat white paper in the band, frames with >= 30 % paper): stationary log s.d.
  0.003-0.004; drives **0.115 / 0.126** (MAD 0.09), tau 0.9-1.0 s (auto-exposure with heading and the lamp);
  the render's own content variation 0.045.
- **Pitch** (vertical background shift between frames, integrated, high-passed at 1 s): stationary < 0.01 px;
  drives **0.84 / 1.69 px** (heavy-tailed: MAD 0.02-0.03). The S8 value is 6 px. The detector's per-frame width
  model is not a pitch measurement: its y0 moves 5-8 px s.d. with the car stationary (`still2`) and in the
  render with no jitter (11 px).

### 10.2 `RenderEffects.micro()` (default for a car with `cam_height_m` > 0; big car keeps S8)

| effect | S8 (big car) | micro (S14i) | from |
|---|---|---|---|
| blur sigma | 0.6-1.3 px | **0-0.6** | far rows = no blur, near rows +0.3-0.75 |
| gamma | 0.8-1.25 | **1.0-1.25** | real contrast >= render's |
| gain s.d. (tau 1 s) | 0.10 | **0.11** | sqrt(0.12^2 - 0.045^2) |
| sensor noise | 2-7 | **0** | real < render paper grain |
| pitch jitter s.d. | 6 px | **1.3 px** | drives 0.84 / 1.69 |
| exposure (motion blur) | 0 | **6-18 ms** | edge rise vs yaw shift |

No value was chosen from a benchmark score. Gate 2b condition (nominal big car, 100 ms, full, 5 tracks,
seed 0) before / after: identical on every track; golden and 338 tests green.

### 10.3 Gap with the micro effects (`tuned_real_comp.yaml` via `--config`, hash 291e436791 = 9.3, `s14i/pd_comp_real`)

| track | bypass p10 / exits / clean / speed (= 9.3, bit-identical) | full, S8 effects (9.3) | **full, micro effects** | gap |
|---|---|---|---|---|
| `m_holdout` | 13.32 m / 0 / 40 / 0.253 | 13.98 / 0 / 40 / 0.269 | **14.00 / 0 / 40 / 0.268** | +5.0 -> **+5.1 %** |
| `m_tight` | 11.50 m / 8 / 36 / 0.249 | 0.50 / 322 / 0 / 0.252 | **0.55 / 181 / 7 / 0.257** | -95.7 -> **-95.2 %** |
| `x_friend` | 1.80 m / 245 / 0 / 0.245 | 0.69 / 372 / 0 / 0.198 | **1.78 / 259 / 2 / 0.168** | -61.7 -> **-1.1 %** |

Paper guard on the rendered paper with the micro effects (`s14i/render_check.json`): 0 drops in 3933 clean
frames (S14b: 3), detections 100 %, `dark_on_light` every time.

`m_tight` ablation, cars 100-104, 30 s, full (`s14i/ablation/`; exits / p10): micro 17 / 0.74 m; without
exposure 10 / 0.52; without pitch 12 / 0.53; without gain 7 / 0.53; without blur + gamma 17 / 0.50; exposure
only 14 / 0.72; **all effects off 7 / 0.57** (9.3 had S8 22, all off 3). With 5 cars the spread is about +-5
exits, but the point stands: **even with no image effects at all the first 0.115 m bend fails** for some
cars, so the `m_tight` collapse is mostly not image degradation.

### 10.4 Verdict for S15

The measured effects remove the `x_friend` gap (-61 % -> -1 %), halve `m_tight` exits and leave the hold-out
unchanged. On bends the car can clear (R >= 0.15 m) bypass and full render agree, so those speeds stand. **On
sub-R_min bends trust the full render, not the bypass:** the bypass's 11.5 m on `m_tight` comes from
perfect perception, and the full render's first-bend failures remain with the image effects measured or
off. What is left is reading a 0.115 m bend through the real camera geometry (S13d: up to 30 % lane-width
error on the board's sharp bend), the S14p question, which S13r on the race mat decides. Open: the render's
line contrast is lower than real (pessimistic); the exposure fit is noisy (S13r can log the car's yaw rate to
fit it properly); `tuned_calibrated.yaml` and `real_hard` full render are still not run.
