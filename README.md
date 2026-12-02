<!--
LECTURER GUIDELINES: README (lecture 02a, slides 3, 20)
(Hidden on GitHub, visible when editing.)

"README: the front door of the repository."
Answers: How do I install, run, contribute?
Written by: maintainers. Read by: new developers, users.
When: from the first commit.
Cheat sheet: how to install, run and contribute in minutes.

What goes in a README:
1. What it is, in one sentence
2. Quick start: install and run
3. Usage example
4. Configuration and environment
5. How to run the tests
6. Project structure
7. How to contribute
8. License and contact

FOR OUR PROJECT (Ex4: The Amazing Race)
Assignment step 1: "Create a repository, define the problem and the scope of
the project (all in the README)."
Preliminary Gate (Guideline 2): before receiving the physical RC mini car, the
team must demonstrate (2a) real-time lane middle-line & wheel/speed overlay on
the given FPV video, and (2b) autonomous control loop in an FPV car simulation.
Sections 4-7 are updated as the app and simulation are implemented.
-->

# Ex4: The Amazing Race — Real-Time Autonomous Control of RC Cars

End-to-end real-time autonomous driving, FPV simulation, video overlay, and KISS smartphone web control & race-recording framework for a mini RC car.

## Problem Statement

A mini RC car streams first-person (FPV) video from a front camera. From that video alone, the system must compute, in real time, the middle line of the lane and the two controls the car accepts: `wheel` (%) and `speed` (%). The goal of a race is to drive autonomously, forward only and with no human help, and complete as many track loops as possible in 1 minute without leaving the lane. At least 1 full loop in under 1 minute is the minimum.

Three facts shape the solution:

- **The car is fixed and known.** Its camera and dynamics are measured once and calibrated.
- **The track is not fixed.** The final competition may use a different track or add small obstacles, so nothing may be tuned to the track in the sample video. The race track is a hand-drawn white mat with black lines (confirmed by the lecturer), while the sample videos show light lines on a dark mat, so the detector handles both.
- **The video is imperfect.** The sample recordings have a variable frame rate (about 25 fps on average, frame gaps of 33–188 ms). Both lane edges are visible in only about half of the frames, and no lines at all in 11–14% of them. The detector must therefore work from a single line and hold its last estimate.

Students also need a simple way to drive the car by hand from a smartphone and to record every race as an original video, an overlay video and a `time,frame,wheel,speed` CSV.

## Scope

**In scope:** lane detection and the yellow middle-line overlay with a `wheel` / `speed` display; an FPV car simulation that matches the real camera and the `<wheel, speed>` controls; an autonomous control loop (forward only, no reverse); a calibration, training and benchmark workflow on simulated and real video; a race recorder (`original.mp4`, `overlay.mp4`, `telemetry.csv`); a KISS smartphone web app for manual driving, starting and stopping 1-minute autonomous races, and recording; and a verification suite, recorded race bundles, a live class demo and a final report.

**Out of scope:** reverse driving, racing against or avoiding other cars, native app-store apps, cloud GPUs or any internet service during a live race, tuning to one specific track, and lap memory (stretch goal only).

The deliverables (`D-1`..`D-7`), milestones and acceptance criteria are defined in [docs/02-SoW.md](docs/02-SoW.md).

## Preliminary Gate

The physical RC car is handed out only after both parts of Guideline 2 are shown working (milestone `M1` in the SoW).

| Part | What is shown | Status | How to run |
|------|---------------|--------|------------|
| **2a: Real-time FPV video overlay** | The yellow lane middle line and the required `wheel` (%) and `speed` (%) drawn on the sample FPV video, plus a race bundle | ✅ Passed | `python -m app.run_video data/raw/sample_fpv.mp4 --out races/gate2a_sample_fpv` |
| **2b: FPV car simulation control** | The autonomous controller driving closed-loop in the FPV car simulation | ✅ Passed | `python -m app.run_sim --track video --out races/sim_video` |

Gate 2a result: 712 of 712 frames processed and written to `races/gate2a_sample_fpv/` (`original.mp4`, `overlay.mp4`, `telemetry.csv`). The pipeline takes about 10 ms per frame (median) and 15–18 ms at the 95th percentile, without overlay encoding. The sample video is not in git (`data/raw/` is ignored) and is shared separately.

Gate 2b result: the simulator renders the camera view from a generated track, and the same detector and PD controller drive the simulated car through it, with 100 ms of command latency. Each 60-second race on the video-like track, three fixed tracks and a hold-out track ended with 0 lane exits (`races/sim_*`). Over 5 random seeds per track (`races/sim_gate2b/`), 24 of 25 races had no exit; one chicane race left the lane once. After the detector fixes, a re-run gave 25 of 25 races with no exit (December 2026). The fast simulation mode without rendering predicts the full simulation within 6% (`bypass_vs_full_gap`); the re-run measured 0.7%. Benchmark: `python -m app.training.benchmark --mode both --no-randomize --latency 0.1 --workers 4`.

Detector speed-up: the detector now takes 6.7 ms per frame instead of 10.9 ms, 1.6 times faster on one core. Detections are unchanged: the same output on 658 sim and real frames, with a golden-output test in `app/tests/test_detector_golden.py`. The full simulation runs 1.45 times faster, but it reaches only 2.4 to 2.6 times real time per core on the shared development machine, below the 10 times target. The detector is now only about half of each frame's time: the rest is rendering and the other pipeline stages. Demo: `python -m app.run_sim --track chicane --seed 2 --controller pp --show` opens a live view. Its overlay shows the detected edges, the BEV sanity check, the active controller (PD or Pure Pursuit) and its trust, and the true telemetry. Recordings, each 60 s with 0 exits: `races/sim_chicane_s2` (PD), `races/sim_chicane_s2_pp`, `races/sim_oval_pp`, `races/sim_video_pp`.

## Quick Start

_TODO: Fill in once the application and simulation exist (KISS commands for a common student)._

## Usage Example

_TODO: Show how to launch Autonomous 1-Minute Race Mode, Smartphone Manual Play & Recording Mode, and Simulation/Video Replay Mode._

## Configuration and Environment

_TODO: List Python/web dependencies, camera/RC car connection settings, and environment variables._

## Running the Tests

_TODO: Commands to run automated unit, simulation, and document verification tests._

## Repository Structure

- [README.md](README.md) — Project overview, problem statement, scope, preliminary gate, and quick start
- [TODO.md](TODO.md) — Assignment task checklist mapped to commits
- [docs/](docs/README.md) — Software engineering documentation chain (SoW, SRS, Use Cases, Simulation Review, Control & Overlay Design, Training & Benchmark, STP/STD, Demo Plan, Conclusion)
- [app/](app/README.md) — Vision overlay engine, autonomous control loop, FPV simulator, telemetry/CSV recorder, training benchmark suite, and KISS smartphone web app
- [races/](races/README.md) — Recorded race artifact bundles (`original.mp4`, `overlay.mp4`, `telemetry.csv`)

## How to Contribute

_TODO: Workflow for branches, running `check_docs.py`, and small graded commits._

## License and Contact

_TODO: License and team contact details._
