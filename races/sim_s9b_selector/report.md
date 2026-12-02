# S9b: selector, BEV sanity limits and re-lock ramp in full render

Starting point: `tuned.yaml` from S9, measured in `races/eval_sim/s9_tuned` (nominal car, 100 ms latency,
5 tracks x 5 seeds, full render). PP: 0 exits, bend sanity fails 32.5 %, 48 switches/min, switch
wheel-jump max 67.5 %. Real video (`real_guard`): all >= 50 % wheel steps come on the first frame after
a held run.

**Shipped:** `selector.relock_frames: 2` in `app/control/config/tuned.yaml`. Trust and BEV sanity stay at
their defaults. The looser config goes in as `app/control/config/tuned_calibrated.yaml`, for use only
after the real camera is calibrated (S13/S14).

## 1. Why the bend sanity fails (s9_tuned, PP, per-frame)

| class | fail rate | bad perception* on failed frames | on passed frames |
|---|---|---|---|
| straight | 6.9 % | 22.4 % | 1.6 % |
| entry | 16.2 % | 11.1 % | 1.3 % |
| bend | 31.5 % | 10.8 % | 12.7 % |

\* wrong filtered centre (> 0.5 lane widths) or a mislabelled line.

On the nominal car the check carries no information on bends. Bend mislabels even have small
angle / width change (median 0.06 rad / 0.06). Most bend fails are clean frames that exceed the
angle (82 %) or width-change (52 %) limit.

## 2. Mechanisms added

- `SanityConfig.bend_angle_gain` / `bend_wchange_gain`: the limits grow with the reference line's
  |curvature| x lane width (`Sanity.kappa`). `SanityConfig.judge` re-decides pass / fail from the
  stored statistics, so `real_guard` and offline screens need no re-run of perception. Default 0
  (unchanged behaviour).
- `SelectorConfig.relock_frames`: after a held run (filter tier 3) the wheel covers 1/n of the
  remaining way per frame. The ramp keeps running through held frames: one good frame between two
  held runs changes the held state, and cancelling the ramp there left a 98 % step on real video.
- Selector / sanity sections in the combined YAML, read by `Pipeline`, `benchmark --config`,
  `eval_sim --config/--sel/--san`, `real_guard --config` and `holdout_report`.

## 3. Nominal car, full render (eval_sim, 5 tracks x 5 seeds, 60 s, PP)

| config | exits | distance m | bend fail | sw/min | jump max % |
|---|---|---|---|---|---|
| S9 (`s9_tuned`) | 0 | 1937.6 | 32.5 % | 48.0 | 67.5 |
| A: gains 0.5/0.5, ramp 3 | **3** (all car seed 1) | 2239.4 | 13.8 % | 12.6 | 63.1 |
| B: + trust_alpha 0.1 | 0 | 2287.6 | 13.9 % | 2.5 | 35.6 |
| C: + trust_off 0.4 | 0 | 2291.1 | 13.8 % | 1.2 | 44.3 |
| D: gains 0.8/0.6, alpha 0.1 | **1** | 2287.9 | 11.1 % | 2.0 | 60.1 |
| ramp 3 only (`s9b_ramp3`, PD + PP) | **1** (chicane s2 PP) | 1949.8 | 32.9 % | 48.9 | 45.0 |
| **ramp 2 only (`s9b_ramp2`, shipped)** | **0 / 50 runs** | 1928.9 (PD 1343.2) | 33.4 % | 49.4 | **40.7** |

Grid A–D ran before the hold-through-held fix. The chicane s2 exit with ramp 3 is deterministic:
ramp 0 and ramp 2 pass the same run.

## 4. Hold-out tail (randomised cars, full render, p10 distance to first exit, m)

Cars 100–119 are the set S9 used to pick `tuned.yaml` from its top-k, so S9's numbers there are
optimistic by selection. Cars 120–139 were never used for any choice and are the fair comparison.

| config | p10 cars 100–119 | p10 cars **120–139** | exits (40 cars) | clean | mean dist |
|---|---|---|---|---|---|
| PP S9 | 30.1 | **41.1** | 36 | 32/40 | 72.4 |
| PP ramp 2 (shipped) | 12.9 | **40.5** | 44 | 31/40 | 71.9 |
| PP ramp 3 | 13.4 | 41.8 | 42 | 32/40 | 72.3 |
| PP bend gains 0.5/0.5 | 12.8 | 12.9 | 41 | 29/40 | 79.9 |
| PP trust 0.1 / 0.4 | 12.8 | 3.3 | 40 | 31/40 | 76.9 |
| PP C (all) | 28.0 | 7.2 | 52 | 28/40 | 82.1 |
| PD S9 | 29.4 | 35.3 | 27 | 33/40 | 55.1 |
| PD ramp 2 (shipped) | 36.8 | 27.1 | 28 | 33/40 | 55.0 |
| PD ramp 3 | 25.9 | 17.2 | 28 | 32/40 | 55.1 |

With 20 cars, p10 is about the 2nd–3rd worst car, so it moves by ±10 m when a single car flips.
Example: car 111 survives the first 4 s under S9 with CTE −0.39 m, and exits at 3.3 m under every
S9b variant. The consistent signal is:
- the bend gains and slower trust raise the median and mean distance but lose the tail on the
  fresh cars too. On cars with a wrong camera model (FOV / pitch draw), the bend fails are real,
  and falling back to PD is what saves those cars;
- the ramp is neutral for PP on the fresh cars (40.5 / 41.8 vs 41.1). For PD the result swings
  between the two car sets (36.8 vs 29.4, then 27.1 vs 35.3), so it is not resolved.

## 5. Real video (`real_guard`, sample_fpv.mp4, 712 frames, 112 held)

| config | ctrl | sat | >= 50 % steps | max step | step p90 |
|---|---|---|---|---|---|
| S9 tuned | PD | 23 | 12 | 100 | 9.6 |
| S9 tuned + ramp 2 (shipped) | PD | 18 | 1 | 50.0 | 12.7 |
| S9 tuned + ramp 3 | PD | 16 | 0 | 33.3 | 11.3 |
| S9 tuned | PP | 26 | 11 | 100 | 15.0 |
| S9 tuned + ramp 2 (shipped) | PP | 20 | 1 | 50.0 | 14.3 |
| S9 tuned + ramp 3 | PP | 18 | 0 | 48.1 | 14.2 |
| C (calibrated candidate, ramp 3) | PP | 10 | 0 | 49.1 | 16.6 |

All pass the guard.

## 6. Verdict against the card

- Mid-bend sanity fails and switches/min down with 0 exits: **achieved only by the C config**, and C
  loses the hold-out tail. It is not shipped; it is kept as `tuned_calibrated.yaml`.
- Full-render hold-out p10 for PP not worse than S9: **met for the shipped config on the fresh cars**
  (40.5 vs 41.1). On the selection-biased cars it is not met (12.9 vs 30.1).
- Real-video guard: **passes**; >= 50 % steps 12 / 11 -> 1 / 1, capped at 50 %.

Generated by: `eval_sim` (`races/eval_sim/s9b_*`), `holdout_report` (`report.json`; 20-car table
below), and ad-hoc 40-car runs through `benchmark.run_benchmark` (`holdout40*.json`, `ablation.json`).

### holdout_report, cars 100–119 (C with the pre-fix ramp 3)

| config | ctrl | bypass p10 | bypass exits | full p10 | full exits | full clean | full dist | gap | gate exits | gate dist | gate laps |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pp_s9 | pp | 14.88 | 20 | 30.1 | 22 | 15/20 | 75.5 | 1.0226 | 0 | 79.1 | 24 |
| pp_s9b (C) | pp | 14.9 | 28 | 27.98 | 28 | 16/20 | 84.6 | 0.8781 | 0 | 93.3 | 30 |
| pd_s9 | pd | 28.91 | 9 | 29.35 | 11 | 17/20 | 55.9 | 0.0151 | 0 | 54.3 | 16 |
| pd_s9b (ramp 3) | pd | 26.48 | 8 | 25.95 | 13 | 17/20 | 55.9 | -0.0201 | 0 | 55.1 | 16 |
