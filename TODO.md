# Ex4: The Amazing Race — Project TODO Checklist

Track progress across the 11 assignment steps. Tick each checkbox in the **same commit** that completes the task, after verifying `python .claude/skills/lecturer-doc-check/scripts/check_docs.py` passes with 0 errors.

## Step 1: Repository, Problem Statement & Scope
- [x] Adapt `lecturer-doc-check` skill and create Ex4 documentation & folder skeleton
- [x] Fill in `README.md` Problem Statement, Scope summary, and Preliminary Gate overview
- [x] Add the real-car clip, the web app picture and the remaining sections (Quick Start to License and Contact) to `README.md`
- [x] Add the five one-minute videos (two pink tracks and the simulator) to `docs/assets/videos/`, linked from `README.md`
- [x] Publish one full real race: blurred original video, combined overlay + top view video (4 laps in one minute) and CSV
- [x] Fill in formal Scope of Work in `docs/02-SoW.md` (Objectives, Deliverables `D-1..D-7`, In/Out of Scope, Milestones `M1..M3`, Acceptance Criteria, Risks & Roles)

## Step 2: Software Requirements Specification (SRS) & Use Cases
- [x] Define functional requirements (`F0`..`F6`: `REQ-01`..`REQ-69`) and measurable non-functional requirements (`NFR-01`..`NFR-09`) in `docs/03-SRS.md`
- [x] Define data dictionary and initial traceability matrix in `docs/03-SRS.md`
- [x] Define actors, use-case diagram, detailed use cases (`UC-01`..`UC-06` with alternative/error flows), activity diagrams, and user stories in `docs/04-use-cases.md`

## Steps 3 & 4: Technical Review on Simulations & Optimal FPV Simulation
- [x] Evaluate related FPV RC car simulations and run hands-on spikes in `docs/05-simulation-review.md`
- [x] Record comparison table, Architecture Decision Records (`ADR-1`..`ADR-n`), and Sim-to-Real risks in `docs/05-simulation-review.md`
- [x] Implement/configure the optimal FPV car simulation under `app/sim/` matching the real FPV video and `<wheel, speed>` control nature (Preliminary Gate 2b)

## Steps 5 & 6: Control Loop Framework, Video Overlay & Website
- [x] Complete Part A (SDD) and Part B (EDD) in `docs/06-control-and-overlay-design.md` (Component, Deployment, Class, Sequence, and State Machine diagrams)
- [x] Implement real-time lane center detection and yellow centerline + Wheel % / Speed % HUD overlay in `app/vision/` (Preliminary Gate 2a)
- [x] Implement autonomous real-time control loop (`wheel` %, `speed` %) in `app/control/`
- [x] Implement KISS website in `app/web/` supporting manual driving/play, autonomous 1-minute race control, live FPV overlay viewing, and full race recording
- [ ] Build a top-down (bird's-eye) map of each driven track from an overhead photo, and show live lap progress, lap count and lap times on the overlay for the real car and the simulator (ROADMAP S13m)

## Step 7: Training Mechanism & Benchmark
- [x] Define simulation training mechanism, real FPV video calibration mechanism, Sim-to-Real transfer, and benchmark metrics in `docs/07-training-and-benchmark.md`
- [x] Implement calibration/training and automated benchmark runner in `app/training/`

## Step 8: Testing Strategy (STP / STD)
- [x] Define Software Test Plan (STP) including unit-test coverage for every design class in `docs/08-STP-STD.md`
- [x] Define Software Test Descriptions (`TC-001`..`TC-nnn`) traced to `REQ-nn`, `NFR-nn`, and `UC-nn` in `docs/08-STP-STD.md`
- [x] Implement automated unit and integration tests under `app/tests/`

## Step 9: Perform & Record Races (Original Video, Overlay Video, CSV)
- [x] Implement synchronized frame-rate recorder in `app/telemetry/` producing `original.mp4`, `overlay.mp4`, and `telemetry.csv` (`<time, frame, wheel, speed>`)
- [x] Execute and record simulation and physical RC car races under `races/<race_id>/` and index them in `races/README.md`

## Step 10: Live Class Demo
- [x] Write the 10-minute live class demo script, preliminary gate verification, release checklist, and backup plan in `docs/10-demo-plan.md`
- [x] Open the website on a real phone on the same network and run TC-032 (race, KILL, ARM, portrait and landscape); passed 2026-12-28 on the simulator
- [ ] Create the `demo-v1` tag, hold two timed rehearsals and fill in the rehearsal log in `docs/10-demo-plan.md`

## Step 11: Conclusion & Framework Results
- [x] Summarize final framework benchmark & race results, Plan vs. Actual against `02-SoW.md`, and retrospective in `docs/11-conclusion.md`
- [ ] Add the result of the live class demo to `docs/11-conclusion.md`
