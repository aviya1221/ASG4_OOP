# S9 tuning report (Optuna on the bypass, checked in full render)

Tuned file: `app/control/config/tuned.yaml` = `pd_t3` + `pp_t2` (PP falls back to the tuned PD: row `pp_tuned_combined`).

## How
- `python -m app.training.tune --controller pd|pp --trials 60 --seeds 6` (bypass, ~60-120x real time).
  Objective = p10 of distance to the first exit, 60 s runs, 8 training tracks (`video oval s_bend chicane rand1-4`)
  x 6 runs each, **a different randomised car per run** (car.yaml ranges, own latency 0.05-0.25 s) + perception noise.
  Default config enqueued as trial 0. PD: kp kd kf v_max v_min k_curv k_bend k_err. PP: L0 k_v a_lat_max v_max
  steer_gain k_err conf_full (7). Fixed: latency_s 0.1, steer_deadzone 3, geometry, speed curve, a_coast.
- **Real-video guard** (`app/training/real_guard.py`): every trial is first replayed on the cached Gate 2a video states;
  more wheel saturation (> max(1.25x, +5)) or more >= 50 % steps (> +2) than the default -> infeasible, not simulated.
- `python -m app.training.holdout_report`: hold-out track, cars 100-119 (never seen in tuning), bypass and full render;
  plus the Gate 2b condition (nominal car, 100 ms, full render, 5 tracks).

## Hold-out (cars 100-119) and Gate sweep
p10 / dist in m; gap = (full - bypass) / bypass p10.

| config | ctrl | bypass p10 | bypass exits | full p10 | full exits | full clean | full dist | gap | gate exits | gate dist | gate laps |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pd_default | pd | 30.51 | 5 | **20.45** | 9 | 17/20 | 49.3 | -0.33 | 0 | 46.9 | 12 |
| pd_t1 | pd | 14.05 | 28 | **13.88** | 39 | 14/20 | 64.3 | -0.01 | 0 | 63.8 | 18 |
| pd_t2 | pd | 13.55 | 26 | **13.59** | 31 | 13/20 | 59.6 | +0.00 | 0 | 60.3 | 17 |
| pd_t3 | pd | 28.91 | 9 | **29.35** | 11 | 17/20 | 55.9 | +0.02 | 0 | 54.3 | 16 |
| pp_default | pp | 8.76 | 27 | **4.67** | 29 | 15/20 | 75.1 | -0.47 | 0 | 82.3 | 25 |
| pp_t1 | pp | 14.8 | 37 | **3.17** | 27 | 15/20 | 74.3 | -0.79 | 0 | 81.4 | 25 |
| pp_t2 | pp | 14.88 | 20 | **13.48** | 24 | 15/20 | 72.9 | -0.09 | 0 | 78.1 | 24 |
| pp_t3 | pp | 11.36 | 34 | **14.22** | 22 | 15/20 | 72.9 | +0.25 | 1 | 79.7 | 25 |
| pp_tuned_combined | pp | 14.88 | 20 | **30.1** | 22 | 15/20 | 75.5 | +1.02 | 0 | 79.1 | 24 |

Picked: `pd_t3` (full p10 20.5 -> 29.4, +44 %; gate 0 exits, 46.9 -> 54.3 m, 12 -> 16 laps) and `pp_t2`
(full p10 4.7 -> 13.5; with the tuned PD fallback 30.1; gate 0 exits, 82.3 -> 79.1 m, 25 -> 24 laps).
`pd_t1/t2` and `pp_t1` win in the bypass but not in full render (bypass overrates them); `pp_t3` has a gate exit.

## Full-render eval (`eval_sim`, nominal car, 5 tracks x 5 seeds, `races/eval_sim/s9_tuned`)
| | S8d PD | S9 PD | S8d PP | S9 PP |
|---|---|---|---|---|
| exits (25 runs) | 0 | 0 | 0 | 0 |
| distance (m, sum) | 1157 | 1341 | 1939 | 1938 |
| switches / min | - | - | 45.0 | 48.0 |
| switch wheel jump max (%) | - | - | 100 | 67.5 |
| sanity fail mid-bend | 32 % | 31 % | 30 % | 33 % |

## Real video (Gate 2a sample, `run_video`, 712 frames)
| | held | wheel saturated frames | steps >= 50 % | step p90 | max step |
|---|---|---|---|---|---|
| PD pre-S9 | 112 | 34 | 12 | 10.0 | 100 |
| PD tuned | 112 | 23 | 12 | 9.6 | 100 |
| PP pre-S9 | 112 | 27 | 10 | 11.0 | 100 |
| PP S9 defaults (fixes, untuned) | 112 | 33 | 17 | 15.9 | 100 |
| PP tuned | 112 | 26 | 11 | 15.0 | 100 |

All >= 50 % steps on the real video are the first frame after a held run (perception re-acquires the lane 0.5-2.5 lane
widths away), not the controller; held is perception only (same for every config).

## Bypass ablation of the PP fixes (10 seeds, 5 tracks, one car per seed)
| PP variant | train p10 | hold-out p10 | exits |
|---|---|---|---|
| pre-S9 (latency 0, deadzone zeroed, k_err near row) | 5.7 | 54.4 | 150 |
| + latency 0.1 + deadzone compensation (k_err near row) | 5.8 | 54.0 | 149 |
| + k_err from the target line (S9 defaults) | 20.4 | 54.8 | 157 |
| + integral k_i 0.3 / 1.0 (rejected; measured with the first, axle-extrapolated error) | 5.7 / 4.2 | 48.8 / 13.3 | 151 / 205 |

One-car-per-seed p10 is dominated by the seed-0 car (exits within 1-4 m on every track), hence tune.py's car per run.
