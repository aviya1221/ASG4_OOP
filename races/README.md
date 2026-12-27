# Recorded Races (`races/`) — Ex4 To Do #9

Per **To Do #9**:
> *"Perform a set of races; make sure to record everything: Original video, Overlay Video, CSV file with `<time, frame, wheel, and speed>` commands at the original video frame rate."*

Every race run (whether initiated in **Autonomous 1-Minute Race Mode** or **Manual Play & Record Mode**, in simulation or on the physical RC mini car) is saved in its own subfolder `races/<race_id>/` containing:

1. `original.mp4` — The raw, unmodified FPV video stream at its native frame rate.
2. `overlay.mp4` — The synchronized video at the same frame rate with the yellow lane middle-line overlay and required controls HUD (`Wheel %` and `Speed %`).
3. `telemetry.csv` — Frame-by-frame command log at the exact original video frame rate with the mandatory header:
   ```csv
   time,frame,wheel,speed
   ```
   - `time`: Elapsed race time in seconds (float, e.g., `0.000`, `0.033`).
   - `frame`: 0-based frame index matching `original.mp4` and `overlay.mp4` (`0, 1, 2, ...`).
   - `wheel`: Steering command percentage (`0` to `100`, where `50` is straight ahead, `55` is slightly right of forward, `<50` is left).
   - `speed`: Speed command percentage (`0` to `100`).
4. `summary.json` — Metadata and benchmark summary (mode, track name, duration, FPS, completed loops, off-lane count, mean CTE).
5. `debug.csv` — Optional per-frame diagnostics (stage timings in ms, lateral error, curvature, confidence, fallback tier). It is not part of the To Do #9 contract.

The `.mp4` files are not committed (they show people in the room and are 60+ MB each). They are shared through Drive together with `data/raw/`; five compressed one-minute videos, with the room blurred in the car views, are in `docs/assets/videos/`. Regenerate a video-file race with `python -m app.run_video <video> --out races/<race_id>` and a simulator race with `python -m app.run_sim --track <track> --out races/<race_id>`.

## Recorded Race Index

| Race ID | Mode | Source | Duration (s) | Loops | Off-Lane Exits | Artifacts |
|---------|------|--------|--------------|-------|----------------|-----------|
| `sample_run_01` | Template / Verification | Sample Verification | 0.10 | 0 | 0 | `telemetry.csv`, `summary.json` |
| `gate2a_sample_fpv` | Gate 2a: PD on recorded FPV video (`app/run_video.py`) | `data/raw/sample_fpv.mp4` | 28.46 | n/a | n/a | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_video` | Gate 2b: PD in the full-render simulator (`app/run_sim.py`), 100 ms latency | `video` (video-like track) | 59.96 | 4 | 0 | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_oval` | Gate 2b: PD in the full-render simulator (`app/run_sim.py`), 100 ms latency | `oval` (fixed track) | 59.96 | 3 | 0 | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_s_bend` | Gate 2b: PD in the full-render simulator (`app/run_sim.py`), 100 ms latency | `s_bend` (fixed track) | 59.96 | 2 | 0 | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_chicane` | Gate 2b: PD in the full-render simulator (`app/run_sim.py`), 100 ms latency | `chicane` (fixed track) | 59.96 | 2 | 0 | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_holdout` | Gate 2b: PD in the full-render simulator (`app/run_sim.py`), 100 ms latency | `holdout` (hold-out track) | 59.96 | 3 | 0 | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_video_pp` | Pure Pursuit with PD fallback in the full-render simulator, 100 ms latency | `video` (video-like track) | 59.96 | 6 | 0 | `original.mp4`, `overlay.mp4` (Drive), `telemetry.csv`, `debug.csv`, `summary.json` |
| `sim_gate2b` | Benchmark: 5 tracks x 5 seeds, without rendering and with full rendering | generated tracks | 60 per run | 141 | 1 (full render, `chicane` seed 2) | per-run JSON, `aggregate.json` |
| `eval_sim/baseline` | Perception evaluation before the S8b fixes: full render against projected ground truth (`app/tools/eval_sim.py`), PD and Pure Pursuit, 100 ms latency | 5 tracks x 5 seeds | 60 per run | n/a | 4 (`chicane` s2 PD; `oval` s0/s1, `s_bend` s1 PP) | per-run JSON, `summary.json` (per-frame CSVs and frame dumps are regenerated) |
| `eval_sim/s8b_after` | Same evaluation after the S8b perception fixes (before/after table: `eval_sim/s8b_before_after.md`) | 5 tracks x 5 seeds | 60 per run | n/a | 4 (`s_bend` s2 PD; `video` s0, `chicane` s0/s2 PP) | per-run JSON, `summary.json` |
| `eval_sim/s9_tuned` | Same evaluation with the S9 tuned controllers (`app/control/config/tuned.yaml`, `--config`) | 5 tracks x 5 seeds | 60 per run | n/a | 0 | per-run JSON, `summary.json` |
| `sim_s9_tuning` | S9 Optuna report: hold-out track with unseen randomised cars, bypass and full render, plus the nominal-car 5-track sweep (`app/training/holdout_report.py`) | `holdout` + 5 tracks | 60 per run | see `report.md` | see `report.md` | `report.md`, `report.json` |
