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

Status: ⬜ not started · 🔄 in progress · ✅ done · ⏸ waiting on an answer from the lecturer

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

### S2: Docs: README + SoW ⬜ (best after S1)
- **Goal:** README (Problem / Scope / Gate), `docs/02-SoW.md` (M1–M3 without dates, risks from PLAN §5).
- **Read:** `README.md`, `docs/02-SoW.md`, PLAN §1 and §5, the S1 Handoff.
- **Done:** `check_docs.py` = 0 errors.
- **Handoff:**

### S3: Docs: SRS + Use Cases ⬜ (needs S2)
- **Goal:** `docs/03-SRS.md`, `docs/04-use-cases.md`.
- **Read:** those two files, `docs/02-SoW.md`, PLAN §4.
- **Done:** `check_docs.py` = 0 errors; every REQ traces to a D-n.
- **Handoff:**

### S4: Ground truth + detector ✅ (needs S1) — timebox: one session (sharp turns split to S4b)
- **Goal:** `app/tools/label_frames.py`, `data/frames/labels.json` (you label by hand), `lane_detector.py` and `lane_filter.py` in image space, `test_detector_gt.py`.
- **Read:** PLAN §2 stage 3a and §4 (LaneState), `real.yaml`, the S1 Handoff.
- **Done:** median center error ≤5% of lane width and p95 ≤12%; ≤15ms per frame.
- **Handoff:** **Target = road centre (the dashed middle line), user decision:** the whole road is drivable, and the car changes lanes between videos. `LaneState` is in image space (proc px). `visible` = (left edge, centre, right edge); `lane_width` = one lane (centre to edge); `lateral_err` is in lane widths, + = centre to the right.
  `LaneDetector.detect(frame, t, prior)` → `Detection` (raw points + `state`). It uses a 3-line model with run types (asphalt side, red curb, solid vs dashed) and a per-frame width vote (pitch changes width by up to 40%), a DP over 14 rows, a second width-refit pass, and a deg≤2 fit. `LaneFilter.update(det, t)` → filtered `LaneState`; `prior(t)` feeds the next frame.
  Results on 41 labelled frames / 116 rows (`python -m app.tools.eval_detector`): median 1.0%; **hold-out p95 5.3% ✅**; calibration p95 43% ❌ (7 far rows on 5 sharp-turn frames: 0426, 0689, 0467, 0293, sample 0235). Time is 9.8 ms median on 1080p, resize included.
  Labels: `python -m app.tools.label_frames` (mouse only; right-click skips a row in a dash gap). The `test_detector_gt` p95 rows are strict xfail until S4b.
  Still open: turns (S4b). The filter's prior is not yet tested on a full video (S5's `run_video` will show it).

### S4b: Detector on sharp turns ⬜ (needs S4; can run after S5)
- **Goal:** p95 ≤12% on calibration and pooled as well, without hurting the hold-out. Ideas: a second-order transition in the DP (use the slope of the previous rows, not convergence to the VP), and column scanning for nearly horizontal lines.
- **Read:** `app/vision/lane_detector.py`, `app/tools/eval_detector.py`, the S4 Handoff.
- **Done:** `test_detector_gt` without xfail; ≤15 ms.
- **Handoff:**

### S5: PD + overlay + recorder → Gate 2a ⬜ (needs S4)
- **Goal:** `pd_image.py`, `overlay.py`, `recorder.py`, `run_video.py`, controller and CSV tests.
- **Read:** PLAN stage 3a, the `detector` interface from S4.
- **Done:** `overlay.mp4` + a valid `telemetry.csv` from the sample video; pytest green. **Gate 2a passed.**
- **Handoff:**

### S6: Sim core + bypass + benchmark ⬜ (needs S5; can run before S7)
- **Goal:** `track_gen.py` (including obstacles), `vehicle.py`, `car.yaml`, `bypass.py`, `benchmark.py`.
- **Read:** PLAN stage 4 and §4 (BenchmarkResult), `debug.csv` from S5 (for the noise model).
- **Done:** PD drives in bypass mode at ≥100× real time; JSON results.
- **Handoff:**

### S7: CameraModel + BEV + Pure Pursuit ⬜ (needs S4)
- **Goal:** `camera_model.py`, BEV inside the detector, `pure_pursuit.py`, `selector.py`.
- **Read:** PLAN stage 3b, the S1 Handoff (vanishing point), the S4 detector.
- **Done:** the ground-truth test passes through the BEV path too; sanity check (parallel lines on straights).
- **Handoff:**

### S8: Full render sim → Gate 2b ⬜ (needs S6 + S7)
- **Goal:** `render.py`, `sim_car.py`, 100ms of injected latency, sim races in `races/sim_*`, a donkeycar spike (half a day).
- **Read:** PLAN stage 4, `camera_model.py`, `benchmark.py`.
- **Done:** 0 lane exits on 3 tracks + hold-out; bypass-vs-full gap ≤15%. **Gate 2b passed.**
- **Handoff:**

### S9: Optuna ⬜ (needs S8)
- **Goal:** `tune.py`, `tuned.yaml`, a hold-out report.
- **Read:** PLAN §1 rows 4 and 9, §4 ControllerConfig, `benchmark.py`.
- **Done:** a measurable improvement in p10 on hold-out compared with the default config.
- **Handoff:**

### S10: Docs: 05 + 06 + 07 ⬜ (after S8; can be split into 3 sessions)
- **Goal:** ADR-1..8, SDD/EDD, training & benchmark — written from the code that exists.
- **Read:** the three files, PLAN §3, the Handoffs from S4–S9.
- **Done:** `check_docs.py` = 0 errors.
- **Handoff:**

### S11: Web app ⬜ (needs S5; independent of S6–S10)
- **Goal:** `app/web/` FastAPI + MJPEG + WebSocket + Start / Kill / Record.
- **Read:** PLAN stage 5, `CarInterface`, `recorder.py`.
- **Done:** from the phone: manual driving in the sim, starting a race, recording a bundle.
- **Handoff:**

### S12: STP/STD + tests ⬜ (after S10)
- **Goal:** `docs/08-STP-STD.md` + filling coverage gaps in `app/tests/`.
- **Read:** `docs/08`, `docs/03`, the test list.
- **Done:** every TC is traced to a REQ/UC; pytest green.
- **Handoff:**

---

## Track B: after the car arrives
- **S13** System ID + `RealCar` + capture thread (6a, 6b)
- **S14** Sim calibration + retuning + latency compensation (6c, 6d)
- **S15** Speed-up on the real track + recorded races (6e)
- **S16** Lap memory — stretch, go/no-go (6f)
- **S17** Docs 10 + 11

## Recommended order
S0 → S1 → S4 → S5 (Gate 2a) → S4b → S6 → S7 → S8 (Gate 2b) → S9. Documentation sessions (S2, S3, S10, S12) and S11 go in between, whenever you want a lighter session.
