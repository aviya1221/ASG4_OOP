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
---

## Backlog for later docs and tests (from the S2 review)
Fold each item into the card that writes that document. These are reminders, not cards.
- **Doc 05 (simulation review):** the D-1 acceptance criterion now requires a comparison of candidate FPV simulations **and** a documented selection decision (ADR).
- **Doc 06 / 07 (design, training):** design details removed from the SoW go here: `real.yaml` 30-second recalibration, `car.yaml` system ID with narrow randomization, the controller's `latency_s` compensation, ≤8 tuned parameters, the p10 score over tracks×seeds, the BEV sanity check that falls back to PD, and the Pure Pursuit side offset for obstacles (stretch).
- **Doc 08 (STP/STD):** a `TC-nnn` for each of the 57 REQs and NFR-01..09 (this clears the current `check_docs` WARN). D-7 acceptance now says all TCs must **pass**, not just run.
- **Doc 11 (conclusion):** plan vs actual against the SoW deliverables and milestones; the AI-tool note under the SoW RACI table.
- **README:** Quick start, Usage, Configuration, Tests, Contribute and License, once the app and simulation exist; set Gate 2b to ✅ when it passes.
- **Lecturer email (still not sent):** R-13 (VFR video vs the "original frame rate" CSV rule) and R-10 (whether the car must steer around obstacles).
- **Schedule:** ignore for now (user decision, 2026-12-01). No dates or Gantt chart; the three-point estimates stay in the SoW as they are.
