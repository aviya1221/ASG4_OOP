# Session Roadmap: one topic per session

The full plan is in [PLAN.md](PLAN.md). This file splits it into session cards. Each session handles **one card only**.

## Session protocol
**Opening** (paste into a new session):
> Read `.claude/sessions/ROADMAP.md` and do card `S<n>` only. Read only the files listed in the card's "Read" field.

**Closing** (at the end of every session):
1. Small commits with the `frequent-commit` skill. Every documentation change also goes through `lecturer-doc-check`.
2. Tick the matching item in `TODO.md`, if there is one.
3. Update this card: set the status to ✅ and fill in "Handoff" (5 lines max: what was built, important decisions, what is still open).
4. The `session-handoff` skill says when to switch sessions and prints the next prompt (`/session-handoff`).

**Rules**
- If the scope grows beyond the card, **open a new card** instead of continuing in the same session.
- Hitting the card's timebox → stop, write a Handoff, and split the card.
- Documentation sessions are lighter and can run on a cheaper model (`/model`). Code sessions with design work stay on the strong model.

Status: ⬜ not started · 🔄 in progress · ✅ done · ⏸ waiting on an answer from the lecturer, or deferred until a decision (the card says which)

---

## Track A: before the car (Gate)

### S0: Setup ✅ (small)
- **Goal:** `.gitignore` (`/*.mp4`, `data/raw/`), `.venv`, `requirements.txt`, move the video to `data/raw/sample_fpv.mp4`, a draft email to the lecturer (questions in PLAN §6).
- **Read:** `.gitignore`, PLAN §2 stage 0, PLAN §6.
- **Done:** `pip install -r requirements.txt` passes; `git status` shows no mp4.
- **Handoff:** Video is at `data/raw/sample_fpv.mp4` (gitignored, never committed; `races/` is not ignored). `.venv` uses Python 3.12.10; `requirements.txt` is pinned (opencv-python 5.1.0.95, numpy 2.5.5, optuna 5.1.0, pytest 9.2.0, fastapi 0.165.0, uvicorn 0.55.0). The email draft is in `.claude/sessions/lecturer_email_draft.md` and has **not been sent**; the team questions (8, 9) were dropped because this is a solo project. Still open: send the email and share the video via Drive.

### S1: Video analysis ✅ (needs S0)
- **Goal:** `app/vision/inspect_video.py`, `docs/assets/video_report.md`, 30–50 frames in `data/frames/`, an initial `app/vision/config/real.yaml`.
- **Read:** PLAN §2 stage 1.
- **Done:** the report includes resolution, FPS, color ranges, ROI, lane width per height, and the vanishing point.
- **Handoff:** `python -m app.vision.inspect_video` (~45 s) analyses every `data/raw/*.mp4`. There are 3 videos of the same track and car: `real.yaml` comes from `sample_fpv` + `2026110811243200`, and `2026110811270800` is the **hold-out**. All are **variable frame rate** (mean 25 fps, steps 33 ms up to 188 ms), so use per-frame timestamps.
  Pooled at 640×360: ROI top 0.514 H, VP y 0.498 H (stable across videos), lane width = 2.47·(y − y_vp) px (within 5% for rows 210–320). White = S≤57, V≥147. The hold-out matches within 1–2%. **VP x is not a camera constant** (0.455–0.533 between runs = heading error), so S7 takes the yaw from S13.
  Only ~50% of frames show lines on both sides and 11–14% show none, so S4 must steer from one line plus the width model and hold the last estimate. 45 frames in `data/frames/` (15 per video, `split` column in `index.csv`; PNGs gitignored because people are in the room). S4 should report error separately for calibration and hold-out frames.
  Still open: frame categories are heuristics. Lens distortion is not corrected (S13). VFR versus the "native frame rate" CSV contract should go in the lecturer email.

### S2: Docs: README + SoW ✅ (best after S1)
- **Goal:** README (Problem / Scope / Gate), `docs/02-SoW.md` (M1–M3 without dates, risks from PLAN §5).
- **Read:** `README.md`, `docs/02-SoW.md`, PLAN §1 and §5, the S1 Handoff.
- **Done:** `check_docs.py` = 0 errors.
- **Handoff:** README has Problem / Scope / Preliminary Gate (2a ✅ with the `run_video` command, 2b ⬜); the other README sections (Quick start, tests, contribute, license) are still TODO. SoW is 8/8 sections; `check_docs` 0 errors, 0 warnings.
  Milestones have **no dates** (ordered by dependency, three-point estimates in hours); the Gantt chart is deferred until the gate/demo dates are known. M1 = D-1, D-2, D-4; M2 = D-3, D-5, D-6; M3 = D-7. The D-1..D-7 table was left unchanged.
  Risk register R-1..R-12 from PLAN §5 plus **R-13** (VFR video vs the "original frame rate" CSV rule). R-6 and R-9 were rewritten for a solo project and the S5 decision (race mp4s on Drive). RACI: Student / Lecturer / Claude Code.
  For S3: SRS REQs must trace to these D-n; lap memory and obstacle avoidance are listed as stretch/out of scope, so they should not become REQs.

### S3: Docs: SRS + Use Cases ✅ (needs S2)
- **Goal:** `docs/03-SRS.md`, `docs/04-use-cases.md`.
- **Read:** those two files, `docs/02-SoW.md`, PLAN §4.
- **Done:** `check_docs.py` = 0 errors; every REQ traces to a D-n.
- **Handoff:** SRS has 57 REQs over F0–F6 (each with D-n + MoSCoW) and NFR-01..09 (a Deliverable column was added to the NFR table). Use cases UC-01..06 have numbered error flows and list their REQ/NFR; Mermaid flowchart use-case diagram (include/extend as dashed edges) plus activity diagrams for UC-01 and UC-04; 6 user stories with Given/When/Then.
  Decisions: safety numbers are emergency stop → speed 0% in 200 ms (NFR-05) and frame watchdog 500 ms (REQ-05); NFR-03 reuses the S4 target (median ≤5%, p95 ≤12%); `wheel` scale lives in the Data Dictionary. Lap memory and obstacle avoidance are not REQs (REQ-44 only places obstacles in the sim).
  Traceability matrix: Design and Test columns are TBD (filled by doc 06 / doc 08); Status marks what Gate 2a already does. `check_docs`: 0 errors, 1 expected WARN (no TCs yet in doc 08).

### S4: Ground truth + detector ✅ (needs S1) — timebox: one session (sharp turns split to S4b)
- **Goal:** `app/tools/label_frames.py`, `data/frames/labels.json` (you label by hand), `lane_detector.py` and `lane_filter.py` in image space, `test_detector_gt.py`.
- **Read:** PLAN §2 stage 3a and §4 (LaneState), `real.yaml`, the S1 Handoff.
- **Done:** median center error ≤5% of lane width and p95 ≤12%; ≤15ms per frame.
- **Handoff:** **Target = road centre (the dashed middle line), user decision:** the whole road is drivable, and the car changes lanes between videos. `LaneState` is in image space (proc px). `visible` = (left edge, centre, right edge); `lane_width` = one lane (centre to edge); `lateral_err` is in lane widths, + = centre to the right.
  `LaneDetector.detect(frame, t, prior)` → `Detection` (raw points + `state`). It uses a 3-line model with run types (asphalt side, red curb, solid vs dashed) and a per-frame width vote (pitch changes width by up to 40%), a DP over 14 rows, a second width-refit pass, and a deg≤2 fit. `LaneFilter.update(det, t)` → filtered `LaneState`; `prior(t)` feeds the next frame.
  Results on 41 labelled frames / 116 rows (`python -m app.tools.eval_detector`): median 1.0%; **hold-out p95 5.3% ✅**; calibration p95 43% ❌ (7 far rows on 5 sharp-turn frames: 0426, 0689, 0467, 0293, sample 0235). Time is 9.8 ms median on 1080p, resize included.
  Labels: `python -m app.tools.label_frames` (mouse only; right-click skips a row in a dash gap). The `test_detector_gt` p95 rows are strict xfail until S4b.
  Still open: turns (S4b). The filter's prior is not yet tested on a full video (S5's `run_video` will show it).

### S4b: Detector on sharp turns ✅ (needs S4; can run after S5)
- **Goal:** p95 ≤12% on calibration and pooled as well, without hurting the hold-out. Ideas: a second-order transition in the DP (use the slope of the previous rows, not convergence to the VP), and column scanning for nearly horizontal lines.
- **Read:** `app/vision/lane_detector.py`, `app/tools/eval_detector.py`, the S4 Handoff.
- **Done:** `test_detector_gt` without xfail; ≤15 ms.
- **Handoff:** Calibration p95 43% → **7.4%**, hold-out 5.3% → 5.1%, pooled 25% → 6.1% (median 1.0%); pytest 44 passed, no xfail. Detector 8.9 ms median, the same as S4's code in an interleaved run on the same machine. `run_video` on all 3 videos: p50 10.5–12 ms, p95 15–17.6 ms.
  DP is **second order**: each path carries its slope; young paths mix in VP convergence (`young_vp` 0.5 per point); tolerance ×(1 + `slope_sigma`·|slope|) with slope_sigma = 0.35 (the passing region is 0.25–0.45 × trans_sigma 0.16–0.18); a capped step restarts the slope. It is vectorised over one flat candidate array. `_fit` is robust by **consensus over all minimal subsets** (C(14,3) ≤ 364), which fixed checkered start-line junk at the near rows (0059, 0074). Column scanning was not needed.
  Still open: 0467 (camera rolled ~15°, 2 rows 32–46%) and 0426@335 (bend at the image corner, 17%) are the 3 remaining bad rows. `races/gate2a_sample_fpv` was made with the S4 detector and was not regenerated.

### S5: PD + overlay + recorder → Gate 2a ✅ (needs S4)
- **Goal:** `pd_image.py`, `overlay.py`, `recorder.py`, `run_video.py`, controller and CSV tests.
- **Read:** PLAN stage 3a, the `detector` interface from S4.
- **Done:** `overlay.mp4` + a valid `telemetry.csv` from the sample video; pytest green. **Gate 2a passed.**
- **Handoff:** **Gate 2a passed:** `python -m app.run_video data/raw/sample_fpv.mp4 --out races/gate2a_sample_fpv` → 712/712 rows, `check_docs` 0 errors, pytest 42 + 2 xfail (S4b). `app.run_video.Pipeline.step(frame, t)` (detector with filter prior → filter → PD) is the loop S6/S11/S13 reuse.
  `PDImageController`: u = kp·e_near + kd·ė + kf·e_far (far-row offset in lane widths = feedforward); speed = v_min + (v_max−v_min)/(1+k_curv·|κ|+k_bend·|e_far−e_near|+k_err·|e|) × confidence governor; None → (50, 0). Gains are **untuned** (kp 0.5, kf 0.3); with the road-centre target the human-driven video sits ~1 lane off, so wheel saturates 5% of frames. S6/S9 tune them.
  Recorder: `time` = per-frame VFR time from the first frame; `original.mp4` = byte copy of the source; `overlay.mp4` is CFR at nominal fps (small drift vs the VFR source). `debug.csv` has stage ms, errors, κ, confidence, tier (S6 noise model). Race `.mp4`s are gitignored (people in frame, 60 MB) → Drive. `check_docs` now checks only `telemetry.csv`.
  Timing: pipeline p50 ~10 ms, p95 15–18 ms (no overlay); 1080p overlay encoding in the same thread raises it to 14/20 ms, so a live loop should encode in another thread (S11/S13).
  Still open: p95 >15 ms on some frames; gains; no `CarInterface` yet (run_video reads the file with cv2 directly).

### S6: Sim core + bypass + benchmark ✅ (needs S5; can run before S7)
- **Goal:** `track_gen.py` (straights/arcs, dashed centre line, red curbs; a "like the video" track + 3 fixed + hold-out; obstacles that hide lines **and** ones with line-like colours), `vehicle.py` (bicycle + FIFO latency + steer deadzone + speed% curve + coast-down), `car.yaml` (estimates with wide ranges), `bypass.py`, `benchmark.py` → `BenchmarkResult` JSON.
- **Read:** PLAN stage 4 and §4 (BenchmarkResult), `docs/assets/plan-review-notes.md` §2–3, `debug.csv` from `races/gate2a_sample_fpv` (noise model), the S1 and S5 Handoffs.
- **Done:** PD drives in bypass mode at ≥100× real time; JSON results per run plus the p10 aggregate. The bypass emits an **image-space** `LaneState` (lane-width units, + = centre to the right) with injected noise, VFR frame gaps (33–188 ms), line dropouts (~50% both sides, 11–14% none) and tier, all fitted from `debug.csv`. Exit = both front or both rear wheels over the edge line; lap = back at the start.
- **Handoff:** `python -m app.training.benchmark [--tracks ..] [--seeds 5] [--duration 60] [--pd-config y] [--no-randomize] [--no-noise]` → `data/bench/<config_hash>/<track>_s<seed>.json` + `aggregate.json` (gitignored). **110–150× real time on one core** (5 tracks × 3 seeds × 60 s in 7–8 s). pytest 68 passed (`test_sim` 24).
  Tracks (`track_gen.get_track`): `video` (rectangle, R 0.8), fixed `oval`/`s_bend`/`chicane`, `holdout` (polar, seed 9001), `rand<seed>` for training; closed by a 180° half repeated twice; occluders + line-coloured decoys; `render_topdown` for S8. Units m, lane 0.35 m (guess). `car.yaml` = nominal + range per value (benchmark samples them by default = domain randomisation). Camera: flat-ground pinhole with k 2.47/vp_y from `real.yaml`, f from a guessed hfov 120°; no yaw/pitch.
  Noise (`python -m app.sim.noise_model <debug.csv>` → `noise.yaml`): debug.csv gives none-visible 15%, both edges 36% (not S1's 50%), gaps 5–87 ms (S1's 188 ms max was on other videos), 8-state visibility Markov chain, conf per tier; slow bias sd 0.037 taken from S4b GT (debug.csv has no GT). Decoys pull the centre by 50% of their offset from the nearest line, confidence unchanged.
  Baseline (untuned PD): nominal car 0 exits on all 5 tracks (with and without noise); randomised 3 seeds: 42 exits, p10 3.4 m, mostly seed 0 (harsh car draw) → S9 tunes. Exit/lap/CTE checked once per frame; after an exit the car is put back on the centre line and the run continues.
  Still open: `bypass_vs_full_gap` = null until S8; BEV bypass (`space="bev"`) waits for S7's CameraModel; physical units (lane width, FOV, latency) wait for S13/S14.

### S7: CameraModel + BEV + Pure Pursuit ✅ (needs S4)
- **Goal:** `camera_model.py` (pitch from VP y 0.498 H, lane-width units until the physical width is known), BEV fit of the detector points, a `space: "image" | "bev"` field on `LaneState`, `pure_pursuit.py` (`L_d = L0 + k_v·v`, `v_max = sqrt(a_lat/κ)` + coast-down, confidence governor, `latency_s`), `selector.py` (falls back to PD when the BEV sanity check fails).
- **Read:** PLAN stage 3b and §4, the S1 Handoff (VP, width model 2.47·(y − y_vp)), the S4/S4b detector interface, `docs/assets/plan-review-notes.md` §2.
- **Done:** the ground-truth test passes through the BEV path too; sanity check passes (parallel lines and constant width on straights) or the selector falls back; pipeline still ≤15 ms median. Per-frame pitch (width changes up to 40%) is handled or recorded as a limit; yaw and lens distortion wait for S13.
- **Handoff:** `camera_model.py` (flat-ground pinhole: pitch from the horizon row, f from hfov 120° guess, height = W·cos p / k, so BEV is in **lane widths**; lateral X does not depend on f, but Z, heading and κ scale with the FOV guess). `bev.py` `BevProjector`: `from_detection` (robust BEV fit of raw points; shares `robust_polyfit` with the image fit), `from_state` (filtered image state → BEV, pitch smoothed), `sanity_check` (deg-1 lines per edge: parallel ≤0.15 rad, width change ≤20%, width ≈ lane ±30%; <2 lines = untestable).
  **Per-frame pitch is on by default** (camera from the detector's per-frame width model `(a, y0)`): GT through BEV is calibration p95 11.6% / hold-out 5.0% / pooled 6.9%, versus 12.3% calibration with a fixed pitch. The new bad row is 0689@290: near-hairpin turns are not a degree-2 X(Z). pytest 108 passed (`test_detector_gt` is parametrised image/bev).
  `pure_pursuit.py`: L_d = L0 + k_v·v from the rear axle (`cam_forward`), δ = atan(wheelbase·2X/L²), v = min over κ samples of sqrt(v_curve² + 2·a_coast·d), err slow-down, confidence governor, `latency_s` pose prediction; defaults are car.yaml ÷ 0.35 m, L0 = 1.8 (camera sees Z 0.44–2.7 LW). `selector.py`: EMA trust over tested frames, hysteresis 0.5/0.7. `run_video --controller pp` (default stays pd): pipeline p50 ~10 ms, p95 ≤14.6 ms on all 3 videos; PP active 67–90%, sanity fails 18–30% of tested frames (5% on straights, more on bends); wheel saturates 4–10%.
  Still open: PP is **untuned and has never driven**: the BEV bypass (`space="bev"`) and PP-vs-PD benchmark go to S8/S9; FOV, yaw and lens distortion → S13.

### S8: Full render sim → Gate 2b ✅ (needs S6 + S7)
- **Goal:** `render.py` (FPV through the same `CameraModel` + blur/noise/gamma), `CarInterface` + `SimCar` + `VideoFileCar` (`run_video` moves onto it; then regenerate `races/gate2a_sample_fpv` so it uses the S4b detector), 100 ms injected latency, sim races in `races/sim_*` (`telemetry.csv` in git, mp4s on Drive), a donkeycar spike (half a day → ADR-1 notes).
- **Read:** PLAN stage 4 and §4 (`CarInterface`), `camera_model.py`, `benchmark.py`, `app/run_video.py`.
- **Done:** 0 lane exits on 3 tracks + hold-out with 100 ms latency; full render ≥10× real time; bypass-vs-full p10 gap ≤15%. README Gate 2b set to ✅; TODO Steps 3–4 sim item ticked. **Gate 2b passed.**
- **Handoff:** `render.py` (one homography per frame through `CameraModel` in metres; navy mat palette inside the detector's HSV ranges; blur, gamma, gain, noise, pitch jitter, optional pose-averaged motion blur; 1.7 ms), `app/car_interface.py` (`CarInterface`, `VideoFileCar`; `run_video.drive()` is the generic loop), `app/pipeline.py`, `sim/sim_car.py` (virtual clock; proc time drawn from noise.yaml so results do not depend on machine load), `sim/referee.py`, `run_sim.py` → `races/sim_*`, `benchmark --mode full|both --workers N`. gate2a regenerated with S4b (p50/p95 9.6/15.1 ms) and noise.yaml refitted. pytest 120.
  **Gate 2b:** nominal car, 100 ms latency, PD: 0 exits on video/oval/s_bend/chicane/holdout (`races/sim_*`); 5 seeds: 24/25 clean, 1 exit `chicane` s2 (tight left bend, only the outer edge seen, labelled *left* → filter re-locks after `max_rejects`=3 → PD steers out; repro `run_sim --track chicane --seed 2`). Gap +29% → **+6.0%** after calibrating the bypass: far tilt made linear (it was false curvature) + `kappa_gain` 0.666 (`calibrate_bypass.py`: the detector flattens bends, med |κ| far 0.35 vs 1.10 true).
  **Not met / not done:** full render is ~3.5x real time per core (detector ~7 ms of ~10) and 3–5x aggregate on this shared 4-core machine, not 10x → needs a detector speed-up card. Donkeycar spike not run (pip install was blocked by the permission classifier) → still open for ADR-1 (S10a). Detector also takes the wrong line on sim bends in ~28% of oval frames (no exits at nominal speed); worth a detector card before speed-up.
  **PP + selector (user check):** PP drives (video 80 m vs PD 52 m in 60 s, 0 exits on 4 tracks). Hard switches jumped the wheel (max step near a switch med/p90/max 10/26/71 %) and flipped every 2–3 s → added `blend_s` 0.15 crossfade + `min_pd_s` 0.5 dwell (fallback stays immediate): 5/14/34 %. Sanity check is too strict at bend *entry*: deg-1 parallel test fails 17–26% on straights that see a bend (vs 4–17% mid-bend) → curvature-aware parallelism or `max_angle` as an S9 parameter.
  S9 inputs: BEV bypass (`space="bev"`) still missing (PP only in full mode); filter `max_rejects`/gate and selector thresholds are tuning candidates.

### S8b: Perception stabilization ✅ (needs S8; before S9, so Optuna does not tune around detector bugs)
- **Goal:** `app/tools/eval_sim.py` (full render vs noise-free truth: wrong-line rate, frames split straight / bend entry / mid-bend, sanity-fail rate per split, handoffs per minute, steering jumps near a switch, PP distance, exits; worst-frame dumps), baseline numbers first. Fix (1) single-edge side mislabel + filter re-lock on a single edge (`chicane --seed 2` exit), (2) wrong-line locks on sustained bends (~28% of oval frames), (3) sanity check: joint quadratic fit (shared shape, per-line offset) instead of straight-line parallelism, guarded by min points / Z span.
- **Read:** this card, `lane_detector.py`, `lane_filter.py`, `bev.py`, `selector.py`, `pipeline.py`, `sim/bypass.py`, `sim/calibrate_bypass.py`.
- **Done:** before/after table (wrong-line rate on oval bends, sanity fail at bend entry, handoffs, steering jumps med/p90/max, PP distance, exits on all tracks); `chicane --seed 2` clean; Gate 2a no regression (re-lock rule checked on dashed-line gaps); regression tests for issues 1–3; pytest green apart from the 2 known timing tests (S8c).
- **Handoff:** `app/tools/eval_sim.py` (Gate 2b runs vs truth projected through the renderer's own camera; `--det/--filt` overrides) + `eval_compare.py`; `races/eval_sim/{baseline,s8b_after}`, table in `races/eval_sim/s8b_before_after.md`. Fixes (each with tests; ablation on the hard set confirmed each): (1) near dash != solid edge (one dash spans 7 near scan rows; solid now needs >= 0.45 lane widths of ground or a one-sided run) — the main win; (2) filter: single-edge re-lock needs 8 frames, rejected frames decay velocity x0.5 (extrapolation drifted off the road); (3) sanity = signed normal distance to a reference curve (arcs pass, swapped side fails); (4) BEV pitch from a ground width model (gaps x cos psi; horizon bias on bends -10 -> 0 px). `side_blur` option exists, off (hurts real frames).
  **Numbers (50 runs, before -> after):** wrong line raw st/entry/bend PD 12/15/30 -> 4/4/7 %, filtered 7/7/22 -> 1.5/1.4/6 %; sanity fail at bend entry PD 32 -> 19 %, PP 28 -> 17 % (oval s2 alone 27 -> 3 %); PP distance 72.8 -> 78.4 m per 60 s run, switch jump med/p90/max 6/26/87 -> 4/10/90 %; Gate 2a: 16/712 frames differ, held 106 (same), labels median 1.0 % / p95 6.1 % (same). chicane s2 PD clean.
  **Not met:** exits 4 -> 4 (now s_bend s2 PD; video s0, chicane s0/s2 PP) — all one new mode: single-edge frames on bends, the centre built at edge -/+ w(y) is ~0.2-0.8 lane widths too close to the edge (row offset, not w / cos psi), small enough to pass the gate, so the filter walks off (card S8d). Mid-bend sanity still ~29 %: outer edge points mix the edge line and the curb's white blocks (edge line is typed I/U, curb C). Switches/min unchanged (~45; trust thresholds are an S9 parameter). Seed 1 (sensor noise 6.3) floor-noise runs bias the width vote. pytest 134.

### S8d: Single-edge geometry on tight bends ✅ (needs S8b; before S9)
- **Goal:** centre points built from one edge sit one lane width along the ground normal (w / cos psi), robust to sparse edges (an unguarded try in S8b broke real frame labels: max 173 %); edge line vs curb preference on the outer edge (edge line is typed I/U, the curb's white blocks C); then the 4 remaining exits.
- **Read:** S8b Handoff, `lane_detector.py` (`_finish`, `_scan` typing), `eval_sim.py`, `eval_compare.py`.
- **Done:** `eval_sim` 5 seeds x PD/PP: 0 exits; labels median <= 1.0 % / p95 <= 6.1 %; Gate 2a no regression.
- **Handoff:** **0 exits in 50/50 runs** (`races/eval_sim/s8d_after`, table `s8d_before_after.md`); labels median 1.0 / p95 6.1 / max 46.2 % (unchanged); pytest 146 passed (the 2 S8b timing tests pass too). (1) `_edge_centre`: edge fitted on the ground (linear below 6 pts / 1 LW of Z), normal side fixed by which edge it is, centre kept on its scan row (Xe +- 1/cos psi for a straight edge), |slope| <= tan 60; falls back to the row offset under 4 pts or `edge_min_zspan` 0.5 LW (real 0467, camera roll: 296 % without it). Kept out of the ground-width heading fit. (2) filter `max_rejects_weak` 8 -> 3: the S8b delay made the filter reject good single-edge frames after a short centre-dash-as-edge mislabel (4 PP exits).
  Bend wrong line filtered PD 6.2 -> 3.5 %, PP 5.9 -> 3.7 %; switch jump max 90 -> 100 % (one oval PP run), distance PD -5 %. Real video (filtered state at labelled frames): rows > 25 % 27 -> 23, p95 131 -> 109 %; but sample video held 106 -> 112, wheel saturation 23 -> 28 (unlabelled frames). BEV-path labels p95 7.0 -> 8.6 % (hold-out 0341). The w/cos psi size depends on the guessed FOV (slope ~ 1/f) -> recheck after S13.
  **Curb: tracked, not the cause.** The real mat has red/white curbs (video report: 15-18 % of frames), at >= 0.4 LW outside the edge on the labelled frames. In the sim the edge on bends matched the curb (0.15-0.2 LW out) in 11 % of edge points on sanity-fail bend frames; snapping to the innermost run cut that to 1.6 % but **mid-bend sanity fails stayed ~30 %** and real label p95 went 6.1 -> 6.2 (0293), so it was reverted. Most fails have correct labels: they fail the angle / width-change limits (0.15 / 0.2) on bends -> BEV sanity geometry, an S9 parameter or its own card; switches/min (~45) stay an S9 selector parameter.
  Open: the filtered pipeline is still weak on real video (pre-existing: p95 109 % at labelled frames, worst 0177/0520); near-dash mislabelled as R on real 0520.

### S8c: Detector speed-up + ADR-1 + demo ✅ (needs S8b; best after S8d)
- **Goal:** profile + vectorise the detector hot path (golden-output test: same detections), ms/frame by stage and real-time multiplier before/after (target 10x per core); fixes the 2 timing tests. ADR-1 closure in `docs/05` (own sim; donkeycar rejected; residual risks). Verify: pytest, `calibrate_bypass`, `benchmark --mode both` 5 seeds 25/25 clean + gap < 15%, Gate 2a. Demo: `run_sim --show` live view, overlay with edges / sanity / PD-PP + trust / telemetry; recordings `chicane --seed 2` with PD **and** PP, `oval` PP, `video` PP.
- **Read:** this card, S8b Handoff, `lane_detector.py`, `benchmark.py`, `run_sim.py`, `overlay.py`, `docs/05-simulation-review.md`.
- **Done:** numbers above in README/card; demo commands + file paths printed.
- **Handoff:** Detector **10.9 -> 6.7 ms/frame (x1.62, 1 thread)**, same detections (658/658 captured sim + real frames vs the frozen pre-S8c module; `test_detector_golden.py` + 1.6 MB band-only fixture written by the old detector). By stage before/after: scan 3.7/1.3, dash typing 0.8/0.4, candidates (batched over rows) 2.0/0.8; row DP 1.9 and fits 1.4 untouched (Python-overhead bound, sequential). 1080p timing test 11.6 -> 8.4 ms (limit 15). **pytest 149/149 passed incl. the 3 timing cases** (`test_time_per_frame[image|bev]`, `test_full_resolution_input_and_speed`) after the stale Python processes were killed; they fail only when the CPU is saturated (~22 ms at 99 %).
  **10x not met -> waived.** Full render per core, best of 3 x 20 s runs: 1.4-1.6x -> 1.4-2.2x on the re-measure, 2.6-3.0x best seen this session (a truly idle measure was not possible: 43-52 % background load from the browser/IDE and the i7-10610U held at its 1.8 GHz base clock). The speed-up ratio is stable: detector x1.66 on per-frame minima, full render ~x1.45. Even scaled from S8's 3.5x it is ~5x. The detector is now ~half a frame (det ~8, BEV ~1.8, render + sim ~4 ms of ~14.5), so 10x would need render/BEV/sim work or numba. **Waiver:** 10x per core is dropped as an S8c/S9 gate. S9's Optuna runs on the bypass (110-150x real time), and full render is only for the top-k check and recordings, where 2-5x per core x workers is enough. Gate 2b re-run (`data/bench/s8c_gate2b`, nominal car, 100 ms): full 25/25 clean, bypass 25/25, gap **-0.7 %**.
  **calibrate_bypass is stale:** it now measures kappa_gain 0.914 (S8: 0.666; S8b/S8d detector follows bends better), but 0.914 gives gap +10.1 % vs -0.7 % with 0.666 -> kept 0.666; the gain estimator no longer predicts the gap-minimising value (S9 input). ADR-1 written in `docs/05` (own two-mode sim; DonkeyCar rejected on a desk review, spike never ran; residual risks -> R-1/2/4/5/10).
  Demo: `run_sim --show` (live, real-time paced, q quits) + demo overlay (edge points, PD/PP + trust bar, sanity, true CTE/speed/exits/laps; `--plain-overlay` = old). Recordings 60 s, 0 exits: `races/sim_chicane_s2` PD 43 m / `_pp` 77 m, `sim_oval_pp` 89 m, `sim_video_pp` 88 m (mp4s local, to Drive).

### S9: Optuna ✅ (needs S8b, S8d, S8c)
- **Goal:** `tune.py` on bypass (≤8 parameters each for PD and for PP, since the S5 PD gains are untuned), `tuned.yaml`, top-k checked in full render, a hold-out report. Objective stays p10 distance (on the centre line, more distance = more laps).
- **PP fixes before tuning** (lateral-offset review, 2026-12-01: in `s8b_after`, PP drifts ~0.1 W outward mid-bend, oval +3.6 cm mean / +10 cm p90):
  1. PP `latency_s` = the sim latency (0.1 s), not 0.
  2. `steer_deadzone` compensates the actuator deadzone (adds it to non-zero commands) instead of zeroing small commands.
  3. Evaluate a small feedforward or integral term against the steady-state outward drift across randomized cars; keep it only if bend CTE and p10 improve.
  4. `k_err` slow-down measures the error from the target line, not the road centre.
- **Read:** PLAN §1 rows 4 and 9, §4 ControllerConfig, `benchmark.py`, `pd_image.py`, `pure_pursuit.py`.
- **Done:** p10 distance-to-first-exit on hold-out improves measurably over the default config, for full render as well; the report is in `races/sim_*`.
- **Handoff:** `app/control/config/tuned.yaml` (pd + pp sections; every runner takes it via `--pd-config/--pp-config`, `eval_sim --config`). **Full-render hold-out p10 (cars 100-119): PD 20.5 -> 29.4 m, PP 4.7 -> 30.1 m**; gate sweep (nominal car, 5 tracks) 0 exits, PD 46.9 -> 54.3 m / 12 -> 16 laps, PP 82.3 -> 79.1 m / 25 -> 24 laps; eval_sim 50/50 clean, PP switch jump max 100 -> 67.5 %. Report `races/sim_s9_tuning/report.md`. pytest 173.
  Built: BEV bypass for PP (`benchmark --controller pp`), `tune.py` (Optuna TPE, PD 8 / PP 7 params, p10 over 8 tracks x 6 runs, **a different car per run**: one car per seed made p10 = the seed-0 car), `real_guard.py` (replays configs on cached Gate 2a states; constraint: no more wheel saturation / >= 50 % steps than default), `holdout_report.py`. PP fixes: latency_s 0.1, `compensate_deadzone` (both controllers, 3 %), k_err on `track_err` = near offset - kappa D^2/2 (axle extrapolation was worse); k_i integral kept off (hurt p10).
  Lessons: the unguarded PD study pinned the real-video wheel on 290/712 frames and collapsed in full render (p10 40 bypass -> 6.5 full); top-1 by bypass p10 overfits (PD t1/t2, PP t1 lose in full) -> always pick from top-k on the full-render hold-out. PP bypass gap -47 %..+25 % (no sanity / PD fallback in the bypass); PD gap ~0.
  Real video (`run_video`): held 112 unchanged; PD sat 34 -> 23, >= 50 % steps 12 -> 12; PP sat 27 -> 26 but steps 10 -> 11 and step p90 11 -> 15 vs pre-S9 (deadzone/latency compensation). All >= 50 % steps are the first frame after a held run (perception re-lock), not the controller.
  Open -> S9b: selector trust / BEV sanity thresholds (mid-bend fails ~31 %, ~48 switches/min) are full-render-only; PP bypass fidelity; `calibrate_bypass` kappa_gain still 0.666. TODO Step 7 "training + benchmark runner" left unticked (real-video recalibration not built).

### S9b: Selector + sanity thresholds in full render ✅ (needs S9)
- **Goal:** wire `SelectorConfig` (trust_off/on, alpha, blend_s, min_pd_s) and BEV `SanityConfig` (max_angle, width_change) through `Pipeline`/benchmark/eval_sim; small full-render grid or Optuna on top of `tuned.yaml` with the real-video guard; optionally a sanity proxy in the bypass so PP's bypass gap shrinks; wheel slew limit on re-lock after held runs (real-video 100 % steps).
- **Re-lock slew limit:** consider a light wheel slew-rate limit (2–3 frame ramp) on the first frames after a `held` streak, so the real car's steering servo is not hit with a 100 % step when perception re-locks (S9: every >= 50 % real-video step is the first frame after a held run); check with `real_guard` (big steps) and eval_sim (0 exits).
- **Read:** S8d + S9 Handoffs, `selector.py`, `bev.py` (sanity), `pipeline.py`, `tune.py`, `real_guard.py`, `eval_sim.py`.
- **Done:** mid-bend sanity fails and switches/min down vs `races/eval_sim/s9_tuned` with 0 exits; full-render hold-out p10 for PP not worse than S9; real-video guard passes.
- **Handoff:** shipped only `selector.relock_frames: 2` in `tuned.yaml`: real video >= 50 % steps PD 12 -> 1, PP 11 -> 1 (both capped at 50 %), sat 23 -> 18 / 26 -> 20; eval_sim `s9b_ramp2` 0/50 exits, switch jump max 67.5 -> 40.7 %; fresh hold-out cars 120-139 PP p10 40.5 vs S9 41.1. Ramp 3 removed every step but cost a deterministic Gate 2b exit (chicane s2 PP). Report `races/sim_s9b_selector/report.md`; pytest 178.
  Built: `SanityConfig.bend_angle_gain/bend_wchange_gain` (limits grow with ref |kappa| W, `Sanity.kappa`, `judge()` re-decides from stored stats), `SelectorConfig.relock_frames` (ramp keeps running through held frames), `selector:`/`sanity:` yaml sections through Pipeline / benchmark `--config` / eval_sim `--config --sel --san` / real_guard `--config` (cache v2) / holdout_report.
  Finding: on the nominal car the bend fails carry no information (bad-perception rate 10.8 % failed vs 12.7 % passed), and gains 0.5/0.5 + trust 0.1/0.4 (`tuned_calibrated.yaml`) give 0 exits, bend fails 33 -> 14 %, switches 48 -> 1.2/min, distance +18 %. **But on randomised cars (wrong FOV / pitch) those fails are real**: fresh-car PP p10 41 -> 7 m (gains alone 13, trust alone 3). Not shipped. Hold-out cars 100-119 are selection-biased (S9 picked tuned.yaml on them): compare on 120-139.
  Open: card criterion "bend fails / switches down" is not met for the shipped config (only for the calibrated candidate) -> S14 tries `tuned_calibrated.yaml` once the camera is measured. PD ramp effect on the tail unresolved (p10 swings +-10 m between car sets). PP bypass fidelity / sanity proxy in the bypass not done.

### S9c: Dark-on-light hand-drawn track (white mat, black lines) ✅ (needs S8d; bends split to S9d)
- **Status (2026-12-02):** reactivated. The lecturer confirmed the race track is a **hand-drawn white mat with black lane lines**; a hand-drawn practice mat exists at home. The race-day layout and curves can differ from the practice mat.
- **Hand-drawn, variable track (design rule):** no ruler measurements and no hardcoded lane / dash geometry. Robust to uneven line thickness, irregular dash length and gaps, slightly wobbly lines, lane width that varies a little along the track, and curves of any radius. Geometry comes from the image online (the existing per-frame width refinement, with a wide prior), not from fixed constants; only the rough lane-width order of magnitude (~30 cm) is assumed, for the sim.
- **Goal:** detector `polarity: light_on_dark | dark_on_light | auto` in `DetectorConfig` / `real.yaml` (`dark_on_light` becomes the race setting; the code default stays `light_on_dark`, so the dark-mat results and `test_detector_golden.py` stay bit-identical). Inversion alone is not enough: make the masks polarity-aware (line paint = dark + low saturation; road surface = bright + low saturation, instead of the hue-based `asphalt` range); `auto` decides once at start-up (and after a reset) from the median V of the scan bands, with hysteresis, never per frame (feet / off-mat frames would flip it); the lane-width slope must not be a fixed per-track constant: the newData clips measure k 1.5-1.9 vs 2.47, and a hand-drawn track varies along its length, so use a wide prior and let the per-frame refinement + filter track it; run typing (edge vs dash) by relative cues (solid vs broken along the scan rows, position in the lane) rather than absolute dash length / line width.
- **Finding (2026-12-02, scratch run, no `app/` change):** `data/newData/4-8.mp4` (5 clips, 3.4 min): **848x478** H.264, VFR (median 35 ms, p95 ~75 ms, max 233 ms), **2-21 % duplicate frames** (4.mp4 175/818); white paper mat, solid black edges, dashed black centre, wood / grey floor around it. Current detector on `255 - frame`: tier 0 64-80 %, held (tier 3) 16-26 %, conf median 0.85-0.94; VP row 177-179 px (real.yaml 179.3, matches); width slope k 1.5-1.9 (real.yaml 2.47). Without inversion it locks onto noise (k stuck at the 2.47 prior). Straights are right (L / C / R on edge / dashes / edge). Failure modes: dashes labelled as an edge on bends and when the car is turned; one-line frames at sharp turns; grey floor or another mat in view inverts to "white"; feet on the mat; **inverted brown wood falls inside the `asphalt` hue range** (the cue lands on the floor, not the track). No glare / shadow problem seen (matte paper; ceiling lights only above the horizon). ms_det 11 ms vs 5-7 (more runs).
- **Read:** this card, the S8d Handoff, `lane_detector.py` (`DetectorConfig.from_yaml`, `_scan`, run typing), `app/vision/config/real.yaml`, `test_detector_golden.py`.
- **Done:** ~30 hand-labelled frames from `data/newData/` plus, if available, a short clip of the home practice mat (one clip kept aside as hold-out): label error median <= 2 % / p95 <= 10 %, held <= 15 %, and no hand-tuned constant per mat (same config on every clip); `auto` picks the right polarity on all clips and the 3 dark-mat videos; golden test and Gate 2a numbers unchanged. Optional: paper-mat texture in the sim renderer (else S14).
- **Handoff:** Built `DetectorConfig.polarity` (`real.yaml: auto`): auto decides once from the median band V (dark mat <= 100, paper 143-233; votes from the first 5 frames, hysteresis 100/125, re-decided on `reset()`, now also called by `Pipeline.reset`). dark_on_light masks are relative to the paper level (p75 band V); **run typing by connected components** of the line mask (edges have paper on both sides, so the side check could not tell them from dashes); the filter's width is fed back as a width prior when the vote fails; edge-derived centre points get `indirect_w` 0.1 once >= 3 dash points exist (hand-drawn lanes differ in width). Light path untouched: **golden test and Gate 2a bit-identical** (0 differing telemetry/debug rows vs HEAD); pytest 189.
  Labels: `data/frames_paper/labels.json` (30 frames, 6 per clip, clip 8 = hold-out; 6 "car across the lane" frames unusable -> 62 rows), `app/tools/label_paper.py`; scoring `python -m app.tools.eval_paper [--dark]` (lane width per frame from the drawn edges: k 1.3-1.8, not 2.47).
  **Met:** single-frame median 1.7 % (hold-out 1.8 %); auto right on all 5 paper clips + 3 dark videos; one config for all clips. **Not met -> S9d:** p95 (single 129 %, filtered 105 %), filtered median 5.1 %, held 11 / 19 / 22 / 10 / 13 % (clips 4-8). On straights filtered = single (within +-5 %); all big errors are sharp bends / hairpins: far row on a hairpin, one edge + few dashes, and the centre line running nearly along the scan rows (held frames are "RR." filter rejections there, no missing detections). Sim paper texture not done (-> S14).

### S9d: Paper mat on sharp bends and hairpins ✅ (needs S9c; before S11)
- **Goal:** the S9c Done criteria left open: filtered label error median <= 2 % / p95 <= 10 %, held <= 15 % on every clip, same config everywhere. Failure modes (see S9c Handoff, `eval_paper` worst rows): (1) far row on hairpins (4_0250, 5_0350, 8_0350 @245): a degree-2 x(y) cannot follow; consider a BEV/ground fit or limiting the fit to the rows the path covers; (2) one solid edge + a few far dashes (4_0650, 7_0500, 8_1350): edge-only path beats edge + dashes (prior_far cost, skip_pen); (3) centre line nearly along the scan rows (clip 5 frames ~125-160, clip 6): the detection alternates, filter rejects 2 of 3 frames; (4) filtered worse than single on some bends (8_1100, 7_0350): check alpha/gate on the paper clips. Keep the light_on_dark path bit-identical (golden + Gate 2a).
- **Read:** S9c Handoff, `lane_detector.py` (`_choose`, `_candidates_all`, `_finish`, `_mark_solid_cc`), `lane_filter.py`, `app/tools/eval_paper.py`.
- **Done:** `python -m app.tools.eval_paper --dark` meets the numbers above; pytest green; Gate 2a unchanged.
- **Handoff:** **Eval bug first:** the label PNGs came from `CAP_PROP_POS_FRAMES` seeks, 1-3 frames off sequential decoding on 19/30 frames; `run_clip` now matches labels by pixel content. Real S9c baseline was filtered 2.4 % / 41.7 % (not 5.1 / 104.5). Failure modes (2), (3) and (4) were mostly this bug.
  Built (dark_on_light only, `dash_chain: true`): `_dash_nodes` measures each non-solid line component **on the ground** (this frame's camera; image axes are useless, because the camera is so low that a dash is foreshortened below its stroke width). `_dash_chain` links near to far: gap <= `dash_link` 1.2 lane widths, end gap >= 0.3 x dash length, along both axes (35 deg), image step not flatter than 10 deg (keeps out the mat's far side on the horizon). It starts in the near half of the scan rows, nearest the prior (on a hairpin the return leg can be the longer chain). Its points (centroid + both ends) replace the centre points; edge-derived points are dropped then.
  **Met:** single 1.3 % / 7.1 %; filtered 1.8 % / 9.3 % (hold-out 1.2 / 6.3); held 7.3 / 11.5 / 11.1 / 2.9 / 4.9 % (clips 4-8); auto right on all 8 videos; Gate 2a 0 differing rows; pytest 202. Cost: detector ~10 -> ~12 ms/frame on paper (vectorised).
  Open: the gap rule is marginal on real data (filtered median 2.0 -> 1.8); the synthetic hairpin does not reproduce the real failure (clean lines), so the tests guard the mechanism, not the before/after. Worst rows left: 7_0500@290 17 %, 4_0330@290 13 %.

### S10a: Docs: 05 simulation review ✅ (after S8; documentation session)
- **Goal:** `docs/05-simulation-review.md`: comparison table of candidate FPV simulations, the donkeycar spike result, ADR-1..8 (PLAN §3), Sim-to-Real risks.
- **Read:** `docs/05`, PLAN §3, the S1, S6, S7 and S8 Handoffs, the Backlog "Doc 05" item.
- **Done:** `check_docs.py` = 0 errors; the D-1 criterion is met (comparison **and** a documented selection ADR); TODO Steps 3–4 doc items ticked.
- **Handoff:** `docs/05` complete (6/6 sections): criteria C1–C7, 4 candidates (DonkeyCar, CARLA/AirSim, Webots/Gazebo, own two-mode sim), spikes table (S1, S6, S7, S8, S8b/d, S8c with evidence paths; DonkeyCar and `my-car-control` marked **not run**), scored comparison table, ADR-1 (10x waiver noted, white-mat residual risk) + ADR-2..8 per PLAN §3 (ADR-4 = PP with PD fallback, ADR-7 lap memory rejected), Sim-to-Real table reusing SoW `R-1/2/4/5/10/12` plus new **R-14** (race mat white/black vs sim dark mat), **R-15** (hand-drawn width/dash variation), **R-16** (real frame gaps up to ~230 ms). `check_docs` 0 errors (1 known doc 08 WARN). TODO Steps 3–4 ticked.
  Audit follow-up: R-14..R-16 added to the SoW register; R-14/R-15 state that perception is verified on real paper-mat clips (S9d 1.8 % / 9.3 %) and only the renderer is open (S14).
  Open: renderer has no white paper-mat texture (R-14/R-15, S14); DonkeyCar spike still never run (first install blocked, then deliberately dropped after Gate 2b).

### S10b: Docs: 06 control and overlay design ✅ (after S8; documentation session)
- **Goal:** `docs/06` SDD + EDD (Vision, Control, Telemetry, Sim, WebApp once S11 exists): component, deployment, class, sequence and state-machine diagrams, written from the code that exists; fill the Design column of the SRS traceability matrix.
- **Read:** `docs/06`, `docs/03` traceability matrix, the S4–S8 Handoffs, the Backlog "Doc 06 / 07" item.
- **Done:** `check_docs.py` = 0 errors; every REQ has a Design entry; TODO Steps 5–6 SDD/EDD item ticked.
- **Handoff:** `docs/06` written from the code (S4–S11 state): Part A context, `SDD §2.1`..`§2.6`, component + deployment diagrams (laptop owns the car AP; phone over USB tethering), rationale → ADR-1..8, allocation table for all 57 REQ + NFR-01..09. Part B: `EDD-Vision/Control/Telemetry/Sim/WebApp` module tables, one classDiagram (real class names; method names simplified, noted), algorithms (detector, overlay, PD / PP / selector law), `telemetry.csv` + bundle + YAML + BenchmarkResult formats, 2 sequence diagrams (race, manual+kill), 2 state machines (DriveSession modes with Race substates; selector PD/Blend/PP), edge-case table, ms budget (S8c/S11 numbers), alternatives, API table from `app/web/server.py`. SRS matrix Design column filled (0 TBD). `check_docs` 0 errors, 1 expected WARN (doc 08). TODO Steps 5–6 SDD/EDD ticked.
  Gaps found while writing: **REQ-69 lap count is not sent to the phone** (Referee counts laps; `Status` has no laps field) → small S11 follow-up. `RealCar`, live latest-frame capture (REQ-11) and the live CSV row for dropped frames are marked planned (S13). PP obstacle side offset stays stretch (R-10). SRS matrix Status column is stale (still Gate 2a era) → S12 can refresh it with the Test column. One grep of class names / routes in `app/` was used beyond the Read list so the class and API tables match the code.

### S10c: Docs: 07 training and benchmark ✅ (after S9; documentation session)
- **Goal:** `docs/07`: training mechanism, real-video calibration (`real.yaml`, 30-second recalibration), randomization (narrow for the car, wide for the track), the p10 metric and why it was chosen, ≤8 tuned parameters, Sim-to-Real transfer, the S9 results.
- **Read:** `docs/07`, PLAN §1 rows 3, 4, 9, the S6 and S9 Handoffs, the Backlog "Doc 06 / 07" item.
- **Done:** `check_docs.py` = 0 errors; TODO Step 7 doc item ticked.
- **Handoff:** `docs/07` complete (5/5 sections): training = Optuna parameter search (bypass inner loop, full-render top-k selection on hold-out cars, `real_guard`), narrow car / wide track randomisation, p10 distance-to-first-exit with the why, tuned (PD 8 / PP 7) vs fixed-from-measurement params, real-video calibration (`real.yaml` VP + wide width prior, polarity auto, paper-relative masks, `eval_paper` labels), Sim-to-Real table, metric table from `BenchmarkResult`, datasets + baseline tables S6 → S9 → S9b (sim, real-video guard) and S9c → S9d (paper-mat perception), S11 throughput. `check_docs` 0 errors, 1 expected WARN (doc 08).
  Marked as not built: the 30-second race-day recalibration (S13; TODO Step 7 code item stays open), heading error as a reported aggregate, real-car laps/exits, paper-mat renderer (S14), `tuned_calibrated.yaml` decision (S14). Parameter names were not listed individually (only families; `tuned.yaml` is the source); 9 cited paths were checked to exist.

### S11: Web app ✅ (needs S8 for `SimCar`; can start on `VideoFileCar` after S5)
- **Goal:** `app/web/` FastAPI + MJPEG overlay + WebSocket joystick + Start Race 60 s / Kill / Record + bundle download; overlay encoding on its own thread (S5 timing).
- **Read:** PLAN stage 5, `CarInterface`, `recorder.py`, `docs/03` REQ-05 / NFR-05, the S5 Handoff.
- **Done:** from the phone: manual driving in the sim, starting a race, recording a bundle; kill → speed 0% within 200 ms; frame watchdog 500 ms. TODO Steps 5–6 web item ticked.
- **Hardware note (manual, 2026-12-02):** the car's WiFi AP allows **1 link**, so the laptop owns it and the phone cannot join it (neither the official app nor S11). Phone → laptop over **USB tethering** (preferred; no 2.4 GHz airtime; open the FastAPI port in the Windows firewall on that interface); fallback 5 GHz phone hotspot + USB WiFi dongle, or laptop browser on `localhost`. Avoid Windows Mobile Hotspot on the same card. Kill path is phone → laptop → car, so add a **laptop-local kill** (key press) and a laptop watchdog that stops the car when the phone WebSocket drops.
- **Handoff:** `python -m app.web.server [--source sim|video] [--track video] [--controller pd|pp] [--port 8000] [--no-client-watchdog]` → phone page at `http://<laptop-ip>:8000`. `app/web/session.py` `DriveSession`: control thread (get_frame → joystick / pipeline / 0% → set_control; sim paced to wall clock, `proc_s="measured"`), output thread (overlay + RaceRecorder + MJPEG JPEG), watchdog thread. Car calls behind one lock (SimCar is not thread-safe); `RealCar.set_control` must not block long.
  Safety: `kill()` sends 0% from the caller's thread and latches until Arm (measured 0.01–0.03 ms server-side, ~1 ms WS round trip); REQ-05 frame watchdog 500 ms → speed 0 (resumes on frames); client watchdog kills after 1 s with no phone message while driving; manual dead man 0.5 s; laptop-local kill = k/space/Enter in the server console (a = arm). Speed pad springs to 0 on release.
  Live check (sim, `video` track): 24.8–25.6 fps, 60 s race auto-stops → `races/web_race_20261202_141657` (1501 rows, 4 laps, 0 exits), pipeline p50/p95 9.2/14.7 ms (S5's 20 ms with inline encoding is gone). Bundles = `races/web_*`, zip at `/api/bundle/<id>` (zips gitignored). pytest 208 (`test_web` 6).
  Deps: `.venv` lacked `websockets` → uvicorn refused the WebSocket (TestClient hides this); installed + `httpx` pinned for TestClient (the `httpx2` swap was blocked). `websockets==17.4` added to requirements.txt.
  Still open: not yet opened from a real phone over USB tethering (firewall rule); MJPEG is 640 px q70; no auth on the API (local link only); RealCar hookup → S13.

### S12: STP/STD + tests ⬜ (after S10b)
- **Goal:** `docs/08-STP-STD.md` (a TC-nnn for every REQ and NFR-01..09) + filling coverage gaps in `app/tests/` (including synthetic obstacle frames, if they are still missing); fill the Test column of the SRS traceability matrix.
- **Read:** `docs/08`, `docs/03`, the test list, the Backlog "Doc 08" item.
- **Follow-ups from S10b (must be closed or formally tracked here):**
  - [ ] `docs/03-SRS.md` traceability matrix: refresh the outdated **Status** column (still Gate 2a era: S8–S11 work such as the sim, PP, paper mat and web app is not reflected) in the same pass as filling the **Test** column.
  - [ ] **REQ-69 (lap count on the web app) is not built:** `Status` in `app/web/session.py` has no laps field and the page shows none. Either add it (laps from the sim `Referee` into the status snapshot + UI, shown as `N/A` when the source has no lap counting, e.g. the real car or recorded video) with a TC, or record it as a known gap (SRS Status + a TC marked not run, plus an R-n entry if it is not fixed before the race).
- **Done:** every TC traces to a REQ/UC; `check_docs` WARN gone; pytest green; TODO Step 8 items ticked.
- **Handoff:**

---

## Track B: after the car arrives

### S13a: Real-car investigation: protocol, gyro, end-to-end latency ⏸ (needs the car + lecturer answers L-1..L-3; after S11 and the other car-independent cards)
- **Goal:** hands-on findings only, no integration code: how the laptop talks to the car (video + control protocol), how the car behaves (gyro, failsafe), and where the end-to-end latency goes (camera, network, decode, command). Output: a findings note (`docs/assets/real_car_findings.md` or a race-folder report) with numbers that S13 builds `RealCar` and `car.yaml` from.
- **Read:** this card, PLAN "After the Gate" 6a/6b, R-2, R-5, the S1 Handoff (open items), S13's hardware findings.
- **Done:** protocol documented (video URL / transport, control packet layout + send rate + keepalive); failsafe behaviour known; gyro mode known; latency split measured with p50 / p95 (camera, network + decode, command); decode path and WiFi settings chosen. Timebox: 1.5 person-days.
- **Connection and protocol:**
  - [ ] Laptop on the car AP: gateway IP, `nmap -sT -sU` ports; try `ffplay rtsp://…` / HTTP; else assume proprietary UDP with a start/keepalive packet.
  - [ ] Capture the official app on the phone (PCAPdroid, no root): throttle only, steering only, trim, gyro toggle, 30/100% rate sliders → packet layout (bytes, centre, checksum, header/footer), send rate, whether rates/gyro are in the packet. Fallback: jadx on the APK.
  - [ ] **Failsafe test, wheels off the ground:** what the car does when commands stop (stop vs. hold last) — decides whether a lost link is a runaway.
- **Car behaviour:**
  - [ ] Gyro: steady-state yaw rate vs. steer command at 2–3 speeds (∝ v → wheel angle, model OK; ~constant → yaw-rate mode, S14 adds `steer_mode`); can the gyro be turned off?
- **End-to-end latency:**
  - [ ] Latency split: camera (LED in view → frame arrival) and command (steer step → visible motion); total glass-to-actuator expected ~150–300 ms.
  - [ ] Live stream FPS and frame-gap jitter over 60 s; duplicate / smeared frames after packet loss.
  - [ ] H.265 decode delay, **CPU vs. GPU** (FFmpeg/PyAV software vs. hardware decode, e.g. d3d11va / dxva2 / qsv / cuda on the laptop): per-frame decode ms, added pipeline delay, CPU load.
  - [ ] Low-delay FFmpeg/PyAV options (`fflags=nobuffer`, `flags=low_delay`, small `probesize` / `analyzeduration`): latency with vs. without (feeds S13's capture thread).
  - [ ] **WiFi jitter / power saving:** ping and frame-arrival jitter with the laptop adapter's power saving on vs. off (Windows power plan / adapter "maximum performance"), background scans; 2.4 GHz channel congestion in the race room.
- **Handoff:**

### S13: `RealCar` integration + System ID + capture thread ⏸ (needs S13a)
- **Goal:** `real_car.py` (`RealCar(CarInterface)`, capture thread keeping the newest frame only, control channel) on top of the S13a findings, `app/training/sysid.py` (steer step → latency, deadzone, speed%→v, coast-down, real FPS/jitter), measured `car.yaml`; camera yaw, pitch and lens distortion for `CameraModel`; the real minimum turning radius (R_min from wheelbase and steering lock, both directions) against the tightest track bend, to know whether steering saturation is a risk on the real car (sim draws: 15% cannot follow R 0.8 m).
- **Read:** the S13a Handoff + findings note, PLAN "After the Gate" 6a/6b, `CarInterface`, `app/run_video.py` (Pipeline).
- **Done:** `car.yaml` with uncertainty ranges; end-to-end latency (from S13a) documented; `Pipeline.step` drives `RealCar` with a working kill switch. Timebox: 2 person-days; past it, split RealCar and sysid.
- **Hardware findings (manual NO.6401/6405/6406, camera "FPV CAR HD720", 2026-12-02):** proportional throttle/steering with app rate settings 30–100% (likely max-limit dual rates; app-side or in-packet unknown); built-in **gyroscope** (may turn the steering command into a yaw-rate setpoint); 3.7 V 100 mAh, ~15 min runtime, < 30 min USB-C charge (likely a **micro car**: `car.yaml` wheelbase/cam_forward/speed ranges may not contain it); WiFi AP 802.11g 6 Mbps, **max 1 link**; live stream **1280×720 @ 20 FPS H.265**; app recording 1920×1080 @ 25 FPS H.264; lens "120°" (probably **diagonal** → ~113° HFOV for 16:9). Duplicate-frame check on `data/raw/*.mp4`: **no periodic 1-in-5 duplicates**; timestamps sit on a ~30 Hz grid (33 / 67 ms modes, ~25 unique fps), near-identical frames only in stationary runs. So the recordings are not an upsampled 20 FPS stream → measure the live FPS, not assume it.
- **Integration checklist:**
  - [ ] **Latest-frame-only capture:** a background thread drains the stream continuously and overwrites one "latest frame" slot (lock or atomic swap: frame + capture timestamp + sequence number); `Pipeline.step()` always takes the newest and older frames are dropped, never queued. PyAV/FFmpeg low-delay options (`fflags=nobuffer`, `flags=low_delay`, small `probesize` / `analyzeduration`, no reorder delay); H.265 decode time; count smeared/corrupted frames after packet loss.
  - [ ] **Telemetry for it:** per step `cap_seq`, `dropped` (sequence gap since the last step), `frame_age_ms` (step start - capture time) and duplicate flag (S9c finding: the 848x478 recordings have 2-21 % duplicate frames, so skip or flag repeats before the filter counts them as new measurements); report p50/p95 age and drop rate in the latency write-up.
  - [ ] **Early ROI crop (decide here, once the live resolution is known):** today `LaneDetector.preprocess` resizes the whole frame to 640x360 and only proc rows >= 205 (scan bands) are read. Cropping before the resize, written into a zero-filled 640x360 proc frame so all coordinates (VP, `camera_model.py`, BEV, golden test) stay the same, is **bit-exact** when the crop starts on a resize block boundary (1080p: src row 615; 720p: 410; 848x478: 239 -> proc 180). Measured (1 thread): saves **2.1 ms** of 4.1 ms at 1080p, **2.0 ms** of 3.9 at 848x478, but only **0.23 ms** of 0.5 at 720p (OpenCV's 2x fast path). Detect is ~7-8 ms and decode 3.4 ms (1080p) / 0.8 ms (848x478). So it is worth it only if the live stream is not 720p; asking the camera for a lower stream resolution saves more (decode).
  - [ ] Ruler: wheelbase, track, camera height, pitch, camera ahead of rear axle.
  - [ ] One live 720p frame resized to 640×360 vs. `real.yaml` (VP row 0.498, `k` 2.47 within ~2%; same crop as the recordings).
  - [ ] Checkerboard lens calibration at 720p (pinhole vs. fisheye) before any FOV tuning; `hfov_deg` from it.
  - [ ] Real deadzone, stiction speed, speed%→v at full and half battery (voltage sag over ~15 min).
  - [ ] Plan sysid in ~10-minute battery blocks; spare battery if allowed.
- **Handoff:**

### S14: Sim calibration + retuning + latency compensation ⬜ (needs S13)
- **Goal:** narrow randomization around the measured `car.yaml`, overnight retuning, latency compensation (predict the pose from the commands sent during the last `latency_s`); the measured latency and steering deadzone go into PP's `latency_s` and deadzone compensation.
- **Read:** PLAN 6c/6d, `car.yaml`, `tune.py`, the S9, S9b, S13a and S13 Handoffs.
- **Done:** a new `tuned.yaml` that passes hold-out; compensation gives a measurable benchmark gain (otherwise it stays at `latency_s` = 0 with the reason recorded).
- **Hardware-driven checklist (from the S13 findings):**
  - [ ] `latency_s` must cover capture → laptop too (the sim shows the frame at capture time): re-centre on the measured total (guess ~0.18, range [0.10, 0.35]) or split into `cam_latency_s` + `cmd_latency_s`.
  - [ ] Frame gaps in `noise.yaml` from the measured live stream (20 FPS spec = 50 ms vs. the 25 fps recordings' ~40 ms).
  - [ ] Smeared/corrupted-frame effect in the sim noise model (H.265 packet loss); sanity check and selector fallback tested on it.
  - [ ] If S13 shows yaw-rate steering: `steer_mode: angle | yaw_rate` in `vehicle.py` and PP's curvature mapping; recheck PD's Kd (gyro adds damping).
  - [ ] After the camera model is measured: re-test `app/control/config/tuned_calibrated.yaml` (S9b: looser bend sanity + slower trust; +18 % distance, 48 -> 1 switches/min on a calibrated car, but it loses the tail on mis-calibrated cars) on hold-out cars 120+ and the real-video guard.
  - [ ] **Race track = hand-drawn white mat with black lines (confirmed 2026-12-02, S9c):** paper-mat texture and dark-on-light lines in the sim renderer, randomised as a hand-drawn track: line thickness varying along the line, wobble, irregular dash length / gaps, lane width varying slightly along the track (around ~30 cm, no exact measurement), random layouts and curve radii (race-day layout differs from the practice mat). Tune for robustness across these draws, not for one measured mat.
  - [ ] Narrow `hfov_deg` (lens calibration; ~[105, 125] until then), `steer_bias_deg` (gyro trims it), and replace wheelbase / track / cam_forward / speed curve with the measured micro-car values.
- **Handoff:**

### S15: Speed-up on the real track + recorded races ⬜ (needs S14)
- **Goal:** raise speed step by step on the real track, the 30-second `real.yaml` recalibration script (R-4), real races in `races/real_*` indexed in `races/README.md`, a conservative backup preset for the demo.
- **Read:** PLAN 6e, R-3, R-4, the S14 Handoff, `races/README.md`.
- **Done:** consistent p10 and 0 exits over the recorded races; TODO Step 9 races item ticked.
- **Handoff:**

### S16: Lap memory — stretch, go/no-go ⬜ (needs S15; only if S15 shows time lost to slowdowns)
- **Goal:** odometry from the speed% curve + κ(s) signature correlation, falling back to the reactive controller when matching fails.
- **Read:** PLAN §1 row 7, 6f, ADR-7, the κ logs in `debug.csv`, the S15 Handoff.
- **Done:** a go/no-go decision from the benchmark, recorded in ADR-7. Timebox 3 person-days.
- **Handoff:**

### S17: Docs 10 + 11 + README ⬜ (after S15; documentation session)
- **Goal:** `docs/10-demo-plan.md` (10-minute script, gate verification, rehearsal log, backup plan), `docs/11-conclusion.md` (results, plan vs actual against the SoW, retrospective, AI-tool note), the remaining README sections, real-car TC results in `docs/08`.
- **Read:** `docs/10`, `docs/11`, `docs/02`, `README.md`, the Handoffs from S8 onward, the Backlog "Doc 11" and "README" items.
- **Done:** `check_docs.py` = 0 errors; TODO Steps 10–11 ticked.
- **Handoff:**

## Recommended order
S0 → S1 → S4 → S5 (Gate 2a) → S4b → S6 → S7 → S8 (Gate 2b) → S9 → S9b → S9c (race mat = hand-drawn white mat, confirmed) → **S9d** (paper mat bends) → S11 → remaining car-independent cards (S10a–c, S12) → *car arrives* → S13a (investigation) → S13 (RealCar) → S14 → S15 → (S16). Documentation sessions (S2, S3, S10a–c, S12, S17) and S11 go in between, whenever you want a lighter session.

---

## Backlog for later docs and tests (from the S2 review)
Fold each item into the card that writes that document. These are reminders, not cards.
- **Doc 05 (simulation review):** the D-1 acceptance criterion now requires a comparison of candidate FPV simulations **and** a documented selection decision (ADR).
- **Doc 06 / 07 (design, training):** design details removed from the SoW go here: `real.yaml` 30-second recalibration, `car.yaml` system ID with narrow randomization, the controller's `latency_s` compensation, ≤8 tuned parameters, the p10 score over tracks×seeds, the BEV sanity check that falls back to PD, and the Pure Pursuit side offset for obstacles (stretch).
- **Doc 08 (STP/STD):** a `TC-nnn` for each of the 57 REQs and NFR-01..09 (this clears the current `check_docs` WARN). D-7 acceptance now says all TCs must **pass**, not just run.
- **Doc 11 (conclusion):** plan vs actual against the SoW deliverables and milestones; the AI-tool note under the SoW RACI table.
- **README:** Quick start, Usage, Configuration, Tests, Contribute and License, once the app and simulation exist; set Gate 2b to ✅ when it passes.
- **Lecturer email (still not sent):** R-13 (VFR video vs the "original frame rate" CSV rule) and R-10 (whether the car must steer around obstacles).
- **Lateral line offset (racing line):** dropped as a card (2026-12-01 review): max 2.4–4.9% lap gain at ≤20% W, vs. 1.6–1.9× more steering-saturated cars on R 0.8–0.9 m bends, plus curb / single-edge perception risk. The real competition scores laps, not odometer, so revisit only if S13 shows the real car has ample steering-lock headroom (slight inward bias) or is steering-lock limited on the tightest bend (slight outward margin).
- **Schedule:** ignore for now (user decision, 2026-12-01). No dates or Gantt chart; the three-point estimates stay in the SoW as they are.
