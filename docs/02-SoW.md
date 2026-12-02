<!--
LECTURER GUIDELINES: SCOPE OF WORK (lecture 02a, slides 3, 4, 22; lecture 03a, slides 11-14)
(Hidden on GitHub, visible when editing.)

"Scope of Work: the agreement before the code."
Answers: What is delivered, when, at what cost?
Written by: project manager, client. Read by: client, management, team.
When: before the project starts.
Cheat sheet: what we deliver, when, for how much, and how it is accepted.

Six parts:
1. Objectives: business problem, goals and background of the project
2. Deliverables: concrete outputs (software, documents, training, support)
3. In and out of scope: what is included, and explicitly what is not
4. Milestones: phases, dates and checkpoints
5. Acceptance criteria: how the client decides each deliverable is done
6. Assumptions, risks and roles: constraints, dependencies, who does what

Common pitfalls:
- Vague deliverables: "a working system" cannot be accepted or rejected
- No acceptance test: delivery turns into an argument
- No out-of-scope list: every new idea becomes "included"

Traceability (slide 19): deliverables get IDs (e.g. "D-2 Real-time overlay engine")
so the SRS requirements can trace back to them.

Tools from lecture 03a (Software Project Management):
- Milestones: work breakdown, then a Gantt chart (slide 11).
- Estimates: three-point estimate E = (O + 4M + P) / 6 (slide 12).
- Risks (slide 13): risk matrix and register (ID | Risk | Mitigation).
- Roles (slide 14): RACI table per activity.

FOR OUR PROJECT (Ex4: The Amazing Race)
Deliverables D-1..D-7 cover:
- D-1 Technical Review & Optimal FPV Simulation Environment (To Do #3, #4, Guideline 2b)
- D-2 Real-Time Lane Detection & Video Overlay Engine (To Do #6, Guideline 2a)
- D-3 Autonomous Real-Time Control Loop Framework (To Do #5, Guideline 4)
- D-4 Synchronized Race Telemetry & Video Recording Pipeline (To Do #9)
- D-5 Training/Calibration Mechanism & Benchmark Suite (To Do #7)
- D-6 KISS Smartphone Web Application for Manual Play, Autonomous Race Control & Recording (Requirement #2, To Do #9)
- D-7 Verification Suite, Recorded Races, Live Class Demo & Final Report (To Do #8, #9, #10, #11)
Milestone M1 is the Preliminary Gate required to receive the physical RC mini car.
-->

# Scope of Work (SoW) — Ex4: The Amazing Race

## Objectives

**Problem.** A mini RC car streams FPV video from a front camera. The system must turn that video into `wheel` (%) and `speed` (%) commands in real time and drive the car autonomously, forward only, around a track marked with lane lines.

**Goals.**

1. **Pass the Preliminary Gate** (Guideline 2) to receive the physical car: (2a) the yellow lane middle line and the `wheel` / `speed` controls drawn in real time on the sample FPV video, and (2b) the autonomous controller driving closed-loop in an FPV car simulation.
2. **Win the 1-minute race:** complete at least 1 full loop in under 60 s without leaving the lane, then as many loops as possible in 60 s.
3. **Generalise to a new track.** The final competition may use a different track or add small obstacles. Tuning is therefore done on many generated tracks, and the track in the sample video is only one of them.
4. **Make the car easy to use:** a KISS smartphone web app for manual driving, starting autonomous races, and recording every race as `original.mp4`, `overlay.mp4` and `telemetry.csv`.

**Background.** The car and camera are fixed, so they are measured once and calibrated, and the simulation varies them only within the measurement error. The track changes, so the simulation varies it widely. The sample videos have a variable frame rate (mean 25 fps), and both lane edges are visible in only about half the frames, so the detector must keep working from a single line.

## Deliverables

| ID | Deliverable | Description | Acceptance Criterion |
|----|-------------|-------------|----------------------|
| D-1 | Technical Review & Optimal FPV Simulation | Short technical review of related simulations and a runnable FPV car simulation matching the real video and `<wheel, speed>` controls (To Do #3, #4, Guideline 2b) | `docs/05-simulation-review.md` compares candidate FPV simulations with a documented selection decision, and the chosen simulation runs closed-loop at >= 20 FPS accepting `<wheel, speed>` commands |
| D-2 | Real-Time Lane Center & Control Overlay Engine | Vision pipeline computing the lane middle line (yellow) and required `wheel` (%) and `speed` (%) overlay on FPV video frames in real time (To Do #6, Guideline 2a) | Processes sample FPV video in real time (>= 20 FPS) with visible yellow middle line and wheel/speed HUD |
| D-3 | Autonomous Real-Time Control Loop Framework | Closed-loop controller driving the car autonomously without human intervention, forward only / no reverse (To Do #5, Guideline 4) | Completes >= 1 full track loop in <= 60 seconds with 0 off-lane exits |
| D-4 | Synchronized Race Video & CSV Telemetry Recorder | Recording pipeline saving Original Video, Overlay Video, and `<time, frame, wheel, speed>` CSV at the original video frame rate (To Do #9) | Every recorded race folder contains `original.mp4`, `overlay.mp4`, and `telemetry.csv` with 1-to-1 frame sync |
| D-5 | Training Mechanism & Benchmark Suite | Calibration/training workflow and quantitative benchmark evaluated on both simulation and real FPV videos (To Do #7) | Automated benchmark script outputs CTE, FPS, lane-keeping survival rate, and loops/min on sim and real videos |
| D-6 | KISS Smartphone Web Application | Mobile web UI allowing students to drive/play with the car from a smartphone, launch/stop 1-minute autonomous races, view live overlay, and record races (Requirement #2, To Do #9) | Opens in smartphone browser with 0 app install, drives car in manual or auto mode, and saves full To Do #9 recording bundle |
| D-7 | Test Suite, Recorded Race Bundles, Live Demo & Report | STP/STD test suite, recorded race sets, 10-minute class demo, and framework results conclusion (To Do #8–#11) | All `TC-nnn` tests pass, recorded race bundles exist under `races/`, the final conclusion report is complete, `check_docs.py` reports 0 errors, and the 10-minute live class demo is completed |

## Scope

### In Scope

- Lane detection in image space and a yellow middle-line overlay with a `wheel` % and `speed` % display (`D-2`).
- An FPV car simulation that renders the real camera view and accepts `<wheel, speed>` commands, with procedurally generated tracks and small obstacles (`D-1`).
- An autonomous control loop: an image-space PD controller first (Gate 2a), then Pure Pursuit with a physics-based speed profile and a confidence governor that slows the car when the lane is uncertain (`D-3`).
- A synchronized race recorder that writes `original.mp4`, `overlay.mp4` and `telemetry.csv` (`time,frame,wheel,speed`) for every race (`D-4`).
- Camera and car calibration, controller tuning in the simulation, and a benchmark on simulated and real video (`D-5`).
- A smartphone web app for manual driving, 1-minute autonomous races, live overlay view and recording, with no app install (`D-6`).
- Tests, recorded races, the live class demo and the final report (`D-7`).

### Out of Scope

- Reverse driving or any maneuver that needs reverse.
- Racing against or avoiding other cars.
- Native iOS or Android apps distributed through an app store.
- Cloud GPUs or any internet service during a live race.
- Tuning to the one track shown in the sample video.
- Lap memory (learning the track during a race). It is a stretch goal, attempted only after the Gate and within a fixed timebox.

## Milestones

Dates are not fixed yet: `M1` depends on when the lecturer reviews the Gate, and `M3` on the class demo date. The milestones are therefore ordered by dependency, and effort is estimated with the three-point formula E = (O + 4M + P) / 6 (03a slide 12), in hours of solo work. A Gantt chart will be added once the dates are known.

| ID | Milestone | Deliverables | Exit checkpoint | Depends on | O / M / P (h) | E (h) |
|----|-----------|--------------|-----------------|------------|---------------|-------|
| M1 | Preliminary Gate (2a + 2b), to receive the physical RC car | `D-1`, `D-2`, `D-4` | 2a: overlay and valid race bundle from the sample video (passed). 2b: the controller completes a closed-loop lap in the simulation | none | 20 / 30 / 50 | 31.7 |
| M2 | Calibration, Training & Smartphone Web App | `D-3`, `D-5`, `D-6` | Car calibrated on the physical car; benchmark runs on simulated and real video; the web app drives the car and records a race | M1 (needs the car) | 30 / 45 / 75 | 47.5 |
| M3 | Recorded Races & Live Class Demo | `D-7` | Races recorded under `races/`, all `TC-nnn` run, 10-minute class demo held, conclusion written | M2 | 10 / 15 / 25 | 15.8 |

Each component also has its own timebox. If it runs more than 50% over, work falls back to the simpler version (for example, the image-space PD controller instead of Pure Pursuit).

## Acceptance Criteria

Each deliverable is accepted by the criterion in its row of the [Deliverables](#deliverables) table. The milestones are accepted as follows:

- **`M1` Preliminary Gate** (accepted by the lecturer):
  - 2a: running `python -m app.run_video` on the sample FPV video processes every frame, shows the yellow middle line and the `wheel` / `speed` values, and writes a race folder whose `telemetry.csv` passes `check_docs.py`.
  - 2b: in the FPV simulation, the autonomous controller completes at least 1 loop with 0 lane exits, using only the rendered camera frames as input.
- **`M2`**: on the physical car, the controller completes at least 1 loop in 60 s or less with 0 lane exits, and the web app opens in a phone browser and saves a full race bundle.
- **`M3` Final class race demo**: the car runs a 1-minute autonomous race on the class track, the race is recorded under `races/`, the demo follows `docs/10-demo-plan.md`, and `check_docs.py` reports 0 errors.

## Assumptions, Risks and Roles

### Assumptions and Constraints

- The physical RC car is handed out only after the Preliminary Gate (`M1`) is accepted, so all work before `M1` uses the sample FPV videos and the simulation.
- The car chassis and camera are fixed and do not change during the project.
- The car accepts only `<wheel, speed>` commands, and the race is forward only (no reverse).
- No internet or cloud service is available or used during a live race.
- The sample FPV videos have a variable frame rate (about 25 fps on average).
- The final competition track may differ from the track in the sample videos and may include small obstacles.

### Risk Register

Likelihood (L) and impact (I) are rated Low / Medium / High (03a slide 13).

| ID | Risk | L | I | Mitigation |
|----|------|---|---|------------|
| R-1 | Bird's-eye-view (BEV) calibration is wrong before the car is available | M | M | The Gate does not depend on it, because the PD controller works in image space. A sanity check falls back to PD when BEV fails. Recalibrate on the physical car in `M2`. |
| R-2 | Real latency is high (video sent through a phone or Wi-Fi, 100–300 ms) | H | H | Ask the lecturer about the connection early, inject latency in the simulation, and make the controller compensate for a measured delay. |
| R-3 | The demo track is new | H | H | Track generator with a hold-out set, the confidence governor, and a conservative preset ready as a backup. |
| R-4 | Different lighting or floor in the classroom | M | H | Color thresholds that adapt to the floor, plus a 30-second on-site camera recalibration at the start of the demo. |
| R-5 | Sim-to-real gap in the car dynamics | M | H | Measure the car's dynamics once, vary the simulated car only within the measurement error, and check against real recordings. |
| R-6 | Speed infrastructure eats the time for the documents | M | M | Timeboxes, one roadmap card per session, and the Gate first. |
| R-7 | The tuner overfits the simulation | M | M | Hold-out tracks, a small number of tuned parameters, and a score based on the worst runs rather than the average. |
| R-8 | Dashed lines or motion blur make the detector lose confidence | H | M | Fallback tiers, the lane filter, and automatic slowdown. |
| R-9 | Race video files are too large for git (about 60 MB each) | H | L | Race `.mp4` files are ignored by git and shared on Drive; `telemetry.csv` stays in the repository. |
| R-10 | Small obstacles in the final competition | M | H | Obstacles in the simulation from the start, a detector that tolerates hidden lines, and the confidence governor. Steering around obstacles is a stretch goal, pending the lecturer's answer. |
| R-11 | Overfitting to the track in the sample video | M | H | All tuning runs on generated tracks; the sample track is only one of them. |
| R-12 | Fast (bypass) simulation results differ from full rendering | M | M | Recheck the top results with full rendering and track the gap between the two as a gate. |
| R-13 | The sample video has a variable frame rate, but the CSV contract says "original frame rate" | M | L | Write one row per source frame with its own timestamp, and confirm the rule with the lecturer. |
| R-14 | The race mat is white with black lines, but the simulation renders the sample video's dark mat | H | M | Detector polarity setting verified on real hand-drawn white-mat clips; add a white paper-mat texture to the simulation renderer (see [simulation review](05-simulation-review.md)). |
| R-15 | The hand-drawn race track varies in line width, dash length and lane width | H | M | Lane width estimated per frame with a wide prior, verified on hand-drawn clips; vary line width and dash pattern in the generated tracks. |
| R-16 | Real frames arrive with gaps up to about 230 ms and repeated frames, more than the simulation models | M | M | Refit the simulation's frame-timing noise from the live car stream; the lane filter holds the last estimate through gaps. |

### Roles (RACI)

This is a solo project. R = responsible, A = accountable, C = consulted, I = informed.

| Activity | Student (developer) | Lecturer |
|----------|---------------------|----------|
| Documents (SoW to conclusion) | A, R | I |
| Vision, control and simulation code | A, R | I |
| Preliminary Gate demo | A, R | C (accepts) |
| Physical car calibration and races | A, R | I |
| Smartphone web app | A, R | I |
| Live class demo | A, R | C (evaluates) |

Claude Code (an AI coding assistant) is used as a tool for writing code and documents. The student reviews and is responsible for everything committed.
