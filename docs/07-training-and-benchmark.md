<!--
LECTURER GUIDELINES: TRAINING MECHANISM & BENCHMARK (Assignment Step 7)
(Hidden on GitHub, visible when editing.)

Assignment step 7:
"Define the training mechanism & benchmark for the car, both in simulation and
on real videos."

Guidelines 1 & 3:
- "The actual track may change, yet the minimal requirement in order to pass is
  to perform a full (single) loop on the given track in under 1 minute, without
  getting off the track (stay on lane)."
- "Your goal is to maximize the number of laps without getting off the track in
  1 minute."

FOR OUR PROJECT (Ex4: The Amazing Race)
Document both:
1. How the vision and control pipeline is trained/tuned in the FPV simulation
   and calibrated on real FPV videos (including manual driving recordings
   collected via the smartphone web app).
2. The standardized benchmark suite and metrics (Cross-Track Error [CTE],
   heading error, frame processing FPS/latency, lane-keeping survival rate,
   and loops completed per 60 seconds) used to evaluate performance across
   simulation and real RC car videos.
-->

# Training Mechanism & Benchmark Specification — Ex4: The Amazing Race

This document says how the lane-keeping pipeline is tuned in simulation, how it is calibrated on real FPV video, how the tuned result is carried to the real car, and how every configuration is scored. The design of the components named here is in [06-control-and-overlay-design.md](06-control-and-overlay-design.md) (`EDD-Vision`, `EDD-Control`, `EDD-Sim`); the choice of simulator is in [05-simulation-review.md](05-simulation-review.md) (ADR-1..8).

"Training" in this project means **parameter search**, not a learned model: a small set of controller parameters is optimised against a simulated benchmark, and every value that can be measured or derived from physics is fixed instead of tuned.

## Simulation Training Mechanism

### Two simulation modes

| Mode | What runs | Speed | Used for |
|------|-----------|-------|----------|
| **Bypass** (`EDD-Sim`, `bypass.py`) | Vehicle model + a synthetic `LaneState` built from the true track geometry, with noise fitted from real video. No rendering, no detector. PD gets an image-space state; PP gets a BEV state. | 110–150× real time on one core (5 tracks × 3 seeds × 60 s in 7–8 s) | The inner loop of the optimiser |
| **Full render** | Rendered FPV frames → the real detector → filter → controller → vehicle model | About real time | Hold-out selection and final checks; catches what the bypass cannot (perception failures, BEV sanity, selector switches) |

The bypass noise model is fitted from the Gate 2a debug log (`python -m app.sim.noise_model <debug.csv>` → `noise.yaml`): an 8-state line-visibility Markov chain (no line visible 15 %, both edges 36 %), frame gaps 5–87 ms, confidence per fallback tier, a slow bias (sd 0.037 lane widths), and line-coloured decoys that pull the centre by 50 % of their offset.

### Randomisation (PLAN row 3)

- **Car: narrow.** `app/sim/config/car.yaml` holds a nominal value and a range for every vehicle parameter (steering gain, deadzone, latency, speed curve, coast-down, camera). The benchmark samples a new car from those ranges for every run. The ranges are measurement uncertainty, not "any car": once the real car is measured (S13), the ranges shrink around the measured values.
- **Track: wide.** `track_gen.py` builds procedural tracks `rand<seed>` (straights and arcs of random radius, dashed centre line, curbs) with small occluders that hide lines and line-coloured decoys. Fixed tracks `video` (a copy of the sample video's rectangle, R 0.8 m), `oval`, `s_bend` and `chicane` are always in the set, and `holdout` (seed 9001) is never used for tuning.
- **One car per run, not per seed.** With one car per seed, p10 collapsed to "the seed-0 car"; S9 draws a different car for every run.

### Objective: p10 distance to first exit (PLAN row 4)

Each run lasts 60 s. Its score is the **distance driven until the first exit**, capped at the end of the 60 s. An exit is both front or both rear wheels over an edge line. The aggregate over tracks × runs is the **10th percentile (p10)**.

Why not laps, and why p10:

- Laps are integers, and "an exit zeroes the run" makes a cliff; Optuna's TPE sampler handles that poorly. Distance to the first exit is continuous, and a run that leaves the lane at 55 s is worth more than one that leaves at 5 s.
- The race is passed or failed on the worst case (one exit ends the attempt), so the score must reward the bad tail, not the mean. p10 is the worst ~10 % of track × car draws without being a single outlier.
- Laps and exit counts are still reported for every run, so the score never hides a configuration that is fast but crashes.

### Tuned and fixed parameters (PLAN row 9)

- **Tuned (≤ 8 per controller):** Optuna TPE in `app/training/tune.py`, 8 parameters for PD and 7 for Pure Pursuit (gains, lookahead `L0 + k_v·v`, lateral-acceleration and speed limits, confidence and error gains). The winning values are in `app/control/config/tuned.yaml` (`pd:` and `pp:` sections), which every runner takes via `--pd-config/--pp-config` or `--config`.
- **Fixed from measurement or physics, never tuned:** wheelbase, `latency_s` (0.1 s), steering deadzone (compensated by `compensate_deadzone`, 3 %), speed curve, coast-down, maximum wheel deflection. Tuning these would let the optimiser fit the simulator's errors.
- **Tried and kept off:** the PP integral term `k_i` (it hurt p10).

### Real-video guard during tuning

A configuration can win in simulation by steering harder than the real car tolerates. `app/training/real_guard.py` replays each candidate on the cached perception states of the Gate 2a real video and rejects it if it saturates the wheel more often, or makes more ≥ 50 % wheel steps between frames, than the default. Without it, the unguarded PD study pinned the wheel on 290 of 712 real frames and fell from p10 40 m (bypass) to 6.5 m (full render).

### Selection rule

The top-1 trial by bypass p10 overfits (it lost in full render for PD and PP). The rule is: take the **top-k** trials by bypass p10, run them in full render on hold-out cars, pick the best full-render p10. Hold-out car sets that were used for a selection are not reused for the report (cars 100–119 chose `tuned.yaml`; fresh cars 120–139 are used to compare later changes).

## Real Video Calibration Mechanism

Real FPV video is used three ways: to **measure** the camera and lane geometry, to **verify** perception against hand labels, and to **guard** controller output (above).

### Camera and lane geometry (`app/vision/config/real.yaml`)

- **Vanishing point and lane-width slope.** From the sample video: VP row at 0.498 H, lane width in pixels ≈ k · (y − y_vp) with k = 2.47. These seed the detector's priors and the camera model's pitch (`EDD-Vision`). On the race-style paper-mat clips the VP row matched (177–179 px vs 179.3) but the slope measured 1.3–1.9, so the slope is only a **wide prior**: the detector refines lane width per frame and the filter tracks it, because a hand-drawn track varies in width along its length (R-15).
- **Polarity.** `polarity: auto` decides once at start-up, and again after a reset, from the median brightness of the scan bands (dark mat ≤ 100, paper 143–233; votes from the first 5 frames, hysteresis 100/125). It is never decided per frame, so feet or the floor in view cannot flip it. It picked the right polarity on all 5 paper clips and 3 dark-mat videos.
- **Paper-relative masks.** On the white mat the line and road masks are set relative to the paper's own brightness level (p75 of the band), not to fixed HSV values, so lighting changes move the thresholds with them.

### Perception verification on hand labels

- Labels: 30 frames from `data/newData/` (white paper mat, black lines; 6 per clip, clip 8 kept aside as hold-out), tool `app/tools/label_paper.py`, file `data/frames_paper/labels.json`.
- Score: `python -m app.tools.eval_paper [--dark]` compares the detected lane centre with the labelled one at fixed rows, as a percentage of the lane width at that row. Labels are matched to frames by pixel content (seek-based frame numbers were 1–3 frames off on 19 of 30 labels).
- One configuration for every clip; no per-mat hand-tuned constants (hand-drawn track rule, R-15).

### Recalibration on the race day (planned, S13)

The race mat's layout may differ from the practice mat. The plan is a **30-second recalibration**: drive the real car manually from the phone web app for about 30 s on the race mat while recording a bundle, then re-estimate the VP row, the lane-width prior and the polarity from that recording and write them to `real.yaml`. The same recording is replayed through `real_guard` with the tuned controller, and its manual `wheel` / `speed` commands give the operator's reference steering on that mat. This step is **not built yet** (TODO Step 7, second item); it depends on the real car (S13).

## Sim-to-Real Transfer

| Simulation quantity | Real car quantity | How it is carried over |
|---------------------|-------------------|------------------------|
| Camera: flat-ground pinhole, k and VP from `real.yaml`, hfov guessed 120° | Real FPV camera | Same `real.yaml` in sim and on the car; hfov and pitch measured in S13–S14 |
| Units: lane widths (lane 0.35 m guess) | Hand-drawn lane ~30 cm, varying | Controllers work in lane-width units, so an unknown physical width does not change the steering law |
| `latency_s` 0.1 s, FIFO latency in the vehicle model | Camera + WiFi + servo delay | Controller predicts ahead by `latency_s`; value re-measured on the car (S13) |
| Steering deadzone in `car.yaml` | Servo deadband around `wheel` = 50 % | `compensate_deadzone` (3 %) adds the deadband outside the controller |
| Speed curve and coast-down | `speed` % → real speed, forward only | Measured on the car (S13); `car.yaml` ranges narrowed around it |
| Re-lock after lost lines | Servo hit by a large step | `selector.relock_frames: 2` ramps the wheel over 2 frames after a held run |
| Frame gaps 5–87 ms in noise model | Real VFR gaps up to ~230 ms (R-16) | Controllers use frame timestamps, not a fixed dt |

Known gaps: the renderer has only the dark mat, so full-render results do not yet include the white paper mat (R-14, S14); perception on the paper mat is verified on real clips instead (below). The BEV bypass still differs from full render for PP (−47 % to +25 %); PD's gap is about 0. `calibrate_bypass` keeps `kappa_gain` 0.666 until real data replaces it.

## Benchmark Metrics

Every benchmark run writes one `BenchmarkResult` JSON (`app/training/benchmark.py`, format in `EDD-Sim`): `config_hash, sim_mode (bypass | full | real), track_id, seed, duration_s, distance_to_first_exit_m, distance_total_m, laps, exits, first_exit_t, max_abs_cte, mean_abs_cte, lap_times[], proc_ms_p50, proc_ms_p95, fps`. The aggregate adds `p10_distance_to_first_exit`, `total_exits`, `holdout_p10` and `bypass_vs_full_gap`.

| Metric | Definition | Where measured |
|--------|-----------|----------------|
| **Survival (objective)** | p10 over tracks × runs of distance to first exit (m), capped at 60 s | Sim (bypass, full) |
| **Off-lane exits** | Count per 60 s run; must be 0 to pass | Sim; real car (S13) |
| **Loops per 60 s** | Laps counted by the sim referee | Sim; real car (S13) |
| **Cross-track error (CTE)** | Mean and max \|CTE\| against the true centre line | Sim |
| **Lane-centre label error** | Detected vs labelled centre, % of lane width; median and p95, single frame and filtered | Real video (paper mat) |
| **Held rate** | Share of frames where the detector holds the last state (tier 3) | Real video |
| **Control smoothness** | Frames with saturated wheel, and wheel steps ≥ 50 % between frames | Real video (`real_guard`, `run_video`); sim |
| **Selector stability** | PD/PP switches per minute and the largest wheel jump at a switch | Sim full render (`eval_sim`) |
| **Throughput** | Pipeline ms per frame p50 / p95 and FPS | Sim, real video, web app |

Heading error is part of `LaneState` and is logged, but it is not yet a reported aggregate; CTE covers the same failure in the sim, and the label error covers it on real video.

## Benchmark Datasets and Baselines

### Datasets

| Set | Content | Role |
|-----|---------|------|
| Sim tuning tracks | `rand<seed>` + `video`, `oval`, `s_bend`, `chicane`; 8 tracks × 6 runs per trial, a different car per run | Optuna objective (bypass) |
| Sim hold-out | `holdout` track; hold-out cars 100–119 (selection) and 120–139 (later comparisons) | Full-render selection and reports |
| Sim gate sweep | Nominal car, 5 tracks | Gate 2b regression (0 exits) |
| `eval_sim` | 50 full-render runs | Exits, sanity fails, selector switches |
| Gate 2a real video | Sample FPV video, dark mat (712 frames cached) | `real_guard`, `run_video`, Gate 2a regression |
| Paper-mat clips | `data/newData/4-8.mp4`: 5 clips, 3.4 min, 848×478 VFR, white mat with black lines; 30 labelled frames, clip 8 = hold-out | Perception benchmark for the race mat |
| Web app recordings | `races/web_*` bundles (original, overlay, telemetry) | Throughput and end-to-end check; manual-driving data for recalibration (S13) |

### Baselines and results

**Controller (sim), S6 → S9 → S9b:**

| Configuration | Full-render hold-out p10 (cars 100–119) | Gate sweep, nominal car, 5 tracks | Notes |
|---------------|------------------------------------------|-----------------------------------|-------|
| PD untuned (S6) | 20.5 m | 0 exits, 46.9 m, 12 laps | Bypass, randomised 3 seeds: p10 3.4 m, 42 exits |
| PD tuned (S9) | 29.4 m | 0 exits, 54.3 m, 16 laps | Bypass vs full gap ≈ 0 |
| PP untuned | 4.7 m | 0 exits, 82.3 m, 25 laps | |
| PP tuned (S9) | 30.1 m | 0 exits, 79.1 m, 24 laps | `eval_sim` 50/50 clean; switch jump max 100 → 67.5 % |
| PP tuned + `relock_frames: 2` (S9b, shipped) | 40.5 m on fresh cars 120–139 (S9: 41.1 m) | 0 exits | `eval_sim` 0/50 exits; switch jump max 67.5 → 40.7 % |

**Controller on real video (`real_guard` / `run_video`, Gate 2a video):**

| Configuration | Saturated frames PD / PP | Wheel steps ≥ 50 % PD / PP |
|---------------|--------------------------|-----------------------------|
| Before S9 | 34 / 27 | 12 / 10 |
| S9 tuned | 23 / 26 | 12 / 11 |
| S9b `relock_frames: 2` | 18 / 20 | 1 / 1 (capped at 50 %) |

All remaining large steps in S9 were the first frame after a held run (perception re-lock), which is why the S9b ramp removed them.

**Perception on the white paper mat (`eval_paper`, label error as % of lane width):**

| Version | Single frame median / p95 | Filtered median / p95 | Held, clips 4–8 |
|---------|---------------------------|-----------------------|-----------------|
| S9c (filtered re-scored after the label-matching fix) | – (1.7 % median before the fix) | 2.4 % / 41.7 % | 11 / 19 / 22 / 10 / 13 % |
| S9d (`dash_chain`) | 1.3 % / 7.1 % | 1.8 % / 9.3 % (hold-out clip 8: 1.2 / 6.3 %) | 7.3 / 11.5 / 11.1 / 2.9 / 4.9 % |

Targets were median ≤ 2 %, p95 ≤ 10 %, held ≤ 15 % on every clip, one configuration everywhere; S9d meets all of them. Worst remaining rows: 7_0500 at row 290 (17 %) and 4_0330 at row 290 (13 %). Detector cost on paper: about 12 ms per frame.

**Throughput:** web app in sim, 60 s race: 24.8–25.6 FPS, pipeline p50 / p95 9.2 / 14.7 ms, 4 laps, 0 exits (`races/web_race_20261202_141657`).

**Not yet measured (S13–S14):** laps and exits on the real car, `bypass_vs_full_gap` on the paper-mat renderer, and the comparison of the calibrated candidate `tuned_calibrated.yaml` (selector trust and bend-sanity gains; 0 exits and 48 → 1.2 switches per minute on the nominal car, but fresh-car PP p10 41 → 7 m when the camera is wrong), which waits for the measured camera.
