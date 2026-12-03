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

- **PD** (the real-car controller) has no pose predictor; its tuned feedforward `kf` at 0.18 s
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
