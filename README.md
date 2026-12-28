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

End-to-end real-time autonomous driving, FPV simulation, video overlay, and a simple website to drive, race and record, for a mini RC car.

<p align="center">
  <img src="docs/assets/readme/real_car_lap.gif" width="904" alt="One autonomous lap: the car camera with the yellow middle line, wheel and speed on the left, the same lap from above on the right">
</p>
<p align="center"><b>One autonomous lap on the real car, 13.4 seconds.</b> Left: what the car sees, with the lane middle line in yellow and the <code>wheel</code> / <code>speed</code> commands. Dots mark what the detector found: green and blue on the lane edges, white on the dashed middle line.<br>Right: the same lap from above.</p>

<p align="center">
  <img src="docs/assets/readme/web_app_simulator.png" width="904" alt="The web app during a simulated race: live view with the dashed middle line, both lane edges and the overlay, next to the race controls, speed dial, steering wheel, track map and telemetry">
</p>
<p align="center"><b>Our web app during a simulated race, on the same pink board.</b> The yellow line follows the dashed middle line, and the green and blue dots mark the lane edges.<br>Below: time left, speed, steering, the car's place on the track, and live telemetry.</p>

**How it works:** camera frame → lane detection → middle line → PD controller → `wheel` % and `speed` % → car. Every race is recorded as video and CSV.

**Try it:** [Quick Start](#quick-start) runs the simulator in your browser, no car needed.

**Full race, 4 laps in one minute:** [watch the combined video](docs/assets/videos/race_20261214_4_laps_combined.mp4) (track from above, car view with overlay, timer, lap counter and the `wheel` / `speed` graph). The same drive as separate files: [original video](races/s14y6/20261214_205429/lap/original_blurred.mp4) · [CSV](races/s14y6/20261214_205429/lap/telemetry.csv)

**More videos, one minute each:**

- **Pink track with two U-turns, real car:** [car view with overlay](docs/assets/videos/track2_car_view_overlay.mp4) · [top view](docs/assets/videos/track2_top_view.mp4)
- **Second pink track, real car:** [car view with overlay](docs/assets/videos/track1_car_view_overlay.mp4) · [top view](docs/assets/videos/track1_top_view.mp4)
- **Simulator, the track with two U-turns:** [car view with overlay](docs/assets/videos/simulator_pink_pd_overlay.mp4)

<sub>Clip, full race and first pair of videos: drive of 2026-12-14; second track: drive of 2026-12-24. Wheel and speed are the commands sent during the drive; the lines are recomputed from the recorded video, and the room is blurred for privacy. In the sharpest turns the lane leaves the camera's view, so the yellow line disappears and the car holds its last steering. After the lower U-turn the car rides on the outer line for a moment.</sub>

## Problem Statement

A mini RC car streams first-person (FPV) video from a front camera. From that video alone, the system must compute, in real time, the middle line of the lane and the two controls the car accepts: `wheel` (%) and `speed` (%). The goal of a race is to drive autonomously, with no human help, and complete as many track loops as possible in 1 minute without leaving the lane. At least 1 full loop in under 1 minute is the minimum.

Three facts shape the solution:

- **The car is fixed and known.** Its camera and dynamics are measured once and calibrated.
- **The track is not fixed.** The final competition may use a different track or add small obstacles, so nothing may be tuned to the track in the sample video. The race track is a hand-drawn white mat with black lines (confirmed by the lecturer), while the sample videos show light lines on a dark mat, so the detector handles both.
- **The video is imperfect.** The sample recordings have a variable frame rate (about 25 fps on average, frame gaps of 33–188 ms). Both lane edges are visible in only about half of the frames, and no lines at all in 11–14% of them. The detector must therefore work from a single line and hold its last estimate.

Students also need a simple website, on their phone, to drive the car by hand and to record every race as an original video, an overlay video and a `time,frame,wheel,speed` CSV.

## Scope

**In scope:** lane detection and the yellow middle-line overlay with a `wheel` / `speed` display; an FPV car simulation that matches the real camera and the `<wheel, speed>` controls; an autonomous control loop; a calibration, training and benchmark workflow on simulated and real video; a race recorder (`original.mp4`, `overlay.mp4`, `telemetry.csv`); a KISS website for the phone and the laptop, for manual driving, starting and stopping 1-minute autonomous races, and recording; and a verification suite, recorded race bundles, a live class demo and a final report.

**Out of scope:** racing against or avoiding other cars, native app-store apps, cloud GPUs or any internet service during a live race, tuning to one specific track, and lap memory (stretch goal only).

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

You need Python 3.12 and git. No car is needed: this drives the simulated car on the pink board. On Windows, in PowerShell:

```powershell
git clone https://github.com/aviya1221/ASG4_OOP.git
cd ASG4_OOP
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.web.server --source sim --track x_pink --profile s14y10b
```

Open <http://localhost:8000> and press **Race 60s**. The car drives by itself for one minute, and the race is saved under `races/`. If you pressed **KILL**, press **ARM** before the next race.

## Usage Example

| I want to... | Do this |
|---|---|
| Race for 1 minute in the simulator | Start the app as in Quick Start, press **Race 60s** |
| Drive by hand | Open the page, press **Manual**, and **Rec** to record |
| Use it from a phone | Put the phone and the laptop on the same network, and open the `phone on the same network: http://...` address that the server prints when it starts. No app is needed |
| Stop the car now | Press **KILL** on the page, or Space in the laptop's console |
| Drive the real car | Join the car's WiFi on the laptop, then `python -m app.web.server --source real --profile s14y10b` |
| Draw the overlay on a recorded video | `python -m app.run_video <video.mp4> --out races/<race_id>` |
| Record a simulator race without the web page | `python -m app.run_sim --track video --out races/<race_id>` |

Every race folder holds `original.mp4`, `overlay.mp4` and `telemetry.csv` (`time,frame,wheel,speed`). `wheel` 50 % is straight, 0 % is full left and 100 % is full right. `speed` is 0–100 %.

## Configuration and Environment

- **Dependencies:** all versions are pinned in [requirements.txt](requirements.txt) (OpenCV, NumPy, PyAV, FastAPI, Uvicorn, Optuna, pytest).
- **Driving profiles:** [app/control/config/profiles.yaml](app/control/config/profiles.yaml). `--profile race_default` is the default race setup; `s14y10` and `s14y10b` are the ones used on the pink boards.
- **Car connection and calibration:** [app/real/config/real_car.yaml](app/real/config/real_car.yaml) holds the ports, the steering trim and the throttle range.
- **Network:** the phone and the laptop are on the same network, and the phone opens `http://<laptop-ip>:8000`. If the page does not load, allow Python (port 8000) in the laptop's firewall. The car's own WiFi accepts one device only, so in a real race the laptop has to be on the car's WiFi and on the phone's network at the same time (a second WiFi adapter); with one adapter, the page is used in the laptop's browser.
- **Environment variables:** the app needs none, and it uses no API keys.

## Running the Tests

```powershell
python -m pytest
python .claude/skills/lecturer-doc-check/scripts/check_docs.py
```

The first command runs the unit and simulation tests in `app/tests/`. Close heavy programs first, because a few tests measure speed. The second checks the documents. The test plan is in [docs/08-STP-STD.md](docs/08-STP-STD.md).

## Repository Structure

- [README.md](README.md) — Project overview, problem statement, scope, preliminary gate, and quick start
- [TODO.md](TODO.md) — Assignment task checklist mapped to commits
- [docs/](docs/README.md) — Software engineering documentation chain (SoW, SRS, Use Cases, Simulation Review, Control & Overlay Design, Training & Benchmark, STP/STD, Demo Plan, Conclusion)
- [app/](app/README.md) — Vision overlay engine, autonomous control loop, FPV simulator, telemetry/CSV recorder, training benchmark suite, and KISS website
- [races/](races/README.md) — Recorded race artifact bundles (`original.mp4`, `overlay.mp4`, `telemetry.csv`)

## How to Contribute

1. Pick an open item in [TODO.md](TODO.md).
2. Make one small change, and update its document and test with it.
3. Run both commands from [Running the Tests](#running-the-tests). The document check must show 0 errors.
4. Commit that one change with a clear message, and tick its `TODO.md` box in the same commit.

Raw race videos stay out of git: they are large and show people. The videos in `docs/assets/videos/` and the `original_blurred.mp4` files in `races/` are compressed, and the room in the car views is blurred.

## License and Contact

This is a course project. No license has been chosen yet, so ask the team before you reuse the code. Reused sources are listed in [app/README.md](app/README.md#reused-code-and-attribution).

For questions, open an [issue](https://github.com/aviya1221/ASG4_OOP/issues) in this repository.
