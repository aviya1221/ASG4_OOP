<!--
LECTURER GUIDELINES: THE DEMO (lecture 03a, slides 4, 15, 16)
(Hidden on GitHub, visible when editing.)

Assignment step 10: "Perform a well-recorded demo in class."
Requirement 1: "It should work in this class, represented in a real demo."

Demo gate (slide 4): "Demo and acceptance: does it meet the requirements?"

"The demo: prove the requirements, live." Structure (slide 15):
- Context: problem, users and goals in two minutes
- Live scenario: walk real use cases end to end
- Evidence: results against requirements and tests
- Lessons: what worked, what you would change
- Q&A: leave time and answer honestly

Golden rule: demo the requirements, not the code. Every minute should map to
a requirement or a result.

Demo-day checklist (slide 16):
- Freeze a tagged release days before
- Rehearse twice, with a timer
- Seed realistic demo data
- Record a backup video
- Have plan B for network, lighting and hardware

FOR OUR PROJECT (Ex4: The Amazing Race)
Our slot is 10 minutes (`00:00` to `09:00` + Q&A).
The demo script must showcase:
1. Preliminary Gate proof (2a real-time yellow middle line & wheel/speed overlay,
   2b autonomous driving in FPV simulation).
2. Live Smartphone Web App interaction (manual play/drive test + starting a recorded run).
3. Live 1-minute autonomous RC car race on the class track ("no human in the loop")
   and immediate inspection of the recorded `original.mp4`, `overlay.mp4`, and
   `telemetry.csv` (`<time, frame, wheel, speed>`).
-->

# Live Class Demo Plan — Ex4: The Amazing Race

The slot is 10 minutes: 9 minutes of demo, then questions. One person presents and operates the laptop. Every step shows a requirement or a result, not code.

## Demo Script

| Time | Segment | Mode | Action / What Audience Sees | Verified UC / REQ |
|------|---------|------|-----------------------------|-------------------|
| 00:00 | Context | Slides or README | The problem, the user and the goal: camera video in, `wheel` and `speed` out, as many loops as possible in 60 s. The real-car clip at the top of the README plays | REQ-07, UC-01 |
| 01:15 | Gate 2a: video overlay | Recorded video | The sample FPV video with the yellow middle line and the `wheel` / `speed` values | UC-04, REQ-12, REQ-30, REQ-31, REQ-32 |
| 02:00 | Gate 2b: simulation | Simulation | A race on the simulated pink board, started from the web page. It drives by itself and counts its loops | UC-05, REQ-40, REQ-41, REQ-47 |
| 03:00 | Manual drive and emergency stop | Live RC car | The operator opens the website on the phone, drives the car from it, then presses **KILL**. The car stops and ignores the controls until **ARM** | UC-02, REQ-04, REQ-61, REQ-64 |
| 04:00 | One-minute race | Live RC car | The car is on the start line. The operator presses **Race 60s** and steps back. The car drives with no human help and stops by itself after 60 s. The audience counts the loops | UC-01, REQ-03, REQ-07, REQ-62, REQ-68, NFR-04 |
| 05:45 | The recording | Live RC car | The race folder just created: `original.mp4`, `overlay.mp4` and `telemetry.csv`, with the header and a few rows open | UC-03, REQ-33, REQ-34, REQ-35, REQ-36 |
| 06:45 | Evidence | Results table | Loops, exits, frame rate and simulation results from [11-conclusion.md](11-conclusion.md), and the test results from [08-STP-STD.md](08-STP-STD.md) | UC-06, REQ-51, NFR-01, NFR-07 |
| 08:00 | Lessons | Talk | What worked, what we would change, and the known limits listed below | UC-01 |
| 09:00 | Questions | Talk | One minute for questions | UC-01 |

If the first live race fails, there is time for one restart. If that fails too, go to the [Backup Plan](#backup-plan) and say so openly.

## Preliminary Gate Verification

Both parts passed before the car was received. They can be shown again at any time, without the car:

- [ ] **2a, video overlay:** `python -m app.run_video data/raw/sample_fpv.mp4 --out races/demo_gate2a`. Expected: 712 frames processed, a yellow middle line and the two values on every frame of `overlay.mp4`. The sample video is not in git, so check that it is on the demo laptop.
- [ ] **2b, simulation:** `python -m app.web.server --source sim --track x_pink --profile s14y10b`, open <http://localhost:8000> and press **Race 60s**. Expected: the car drives by itself and the race stops after 60 s.
- [ ] **2b, the original Gate run:** `python -m app.run_sim --track video --out races/demo_gate2b`. Expected: at least 1 loop and 0 lane exits.

## Release

The demo runs from a tagged version that does not change after the first rehearsal.

- **Tag:** `demo-v1` on `main`. It is not created yet; create it a few days before the demo.
- **Frozen settings:** profile `s14y10b`, speed cap 30 %, and the car calibration in `app/real/config/real_car.yaml`. The speed trial profiles are not used in the demo.

Before the tag:

- [ ] `python -m pytest` passes.
- [ ] `python .claude/skills/lecturer-doc-check/scripts/check_docs.py` shows 0 errors.
- [ ] A fresh clone starts with the Quick Start in the README.

On the day, before the class starts:

- [ ] The car battery is full, and a second charged battery or car is ready if one is available.
- [ ] The laptop is connected to its charger and heavy programs are closed. On battery it processes frames about half as fast.
- [ ] The laptop is on the car's WiFi, and the page shows live video.
- [ ] The phone and the laptop share a network, and the phone shows the page at the address that the server printed. Set the phone's screen timeout to 5 minutes or more.
- [ ] The board is flat and clean, with no objects or feet on it.
- [ ] One short test race. Its `summary.json` shows about 25 fps.
- [ ] **KILL** stops the car, and **ARM** releases it.

Command for the live part: `python -m app.web.server --source real --profile s14y10b`

## Demo Data

| Item | Where | Used for |
|------|-------|----------|
| Sample FPV video | `data/raw/sample_fpv.mp4` (not in git) | Gate 2a |
| Simulated pink board | `--track x_pink`, profile `s14y10b` | Gate 2b |
| Recorded real race, 60 s, 4 loops | `races/web_race_20261227_185222/` | Evidence, and backup for the recording segment |
| Real race with top view, 4 laps in one minute | `docs/assets/videos/race_20261214_4_laps_combined.mp4` | Evidence, and first backup for the live race |
| Five more one-minute videos | `docs/assets/videos/` | Backup for the live race and for the simulation |
| Results | [11-conclusion.md](11-conclusion.md) | Evidence segment |

Other light needs no preset: the detector adapts its thresholds to the board in the picture.

## Rehearsals

Two full rehearsals with a timer, on the tagged version. **None has been held yet.** Fill in a row after each one.

| # | Date | Total time | Loops / exits in the live race | What went wrong | What changed |
|---|------|------------|--------------------------------|-----------------|--------------|
| 1 | not held yet | | | | |
| 2 | not held yet | | | | |

The first rehearsal also runs one race with every other network on the laptop switched off, to finish TC-043.

## Backup Plan

| Problem | What we do |
|---------|------------|
| No video from the car, or the WiFi link drops | The software stops the car after 500 ms without a frame. Reconnect to the car's WiFi and restart the server once. If it fails again, show the recorded race |
| Car battery is weak (the car is slow) | Change the battery or the car. If there is no spare, race anyway: at least 1 loop is the minimum |
| The page shows about 13 fps instead of 25 | Check the charger, close other programs, restart the server |
| The phone cannot open the page | Check that both devices are on the same network and that the firewall allows Python. If it still fails, run everything from the laptop's browser at `http://localhost:8000` |
| Glare or a very different light | Move the board or shade the lamp, then run **Board check** on the page |
| The car leaves the lane | Press **KILL**, put the car back on the start line, press **ARM** and race again, once |
| The car breaks | Show `docs/assets/videos/track2_car_view_overlay.mp4` with its top view, then run the race live in the simulator |
| The laptop fails | A second laptop with the tagged version, the sample video and the videos installed, if one is available |

The videos and the simulator work without internet.

## Known Issues

- **Tight U-turns.** The lane leaves the camera's view in the sharpest right U-turns, so the car turns on its last known direction. It usually comes out well, but some passes end on the outer line, in a stop or in an exit. A board without U-turns is much safer.
- **Speed varies between drives.** At the same commands the same car took 14.0 s to 18.7 s per lap. The cause is not proven; the battery is one candidate.
- **Slow frames.** Two of the three web races on 2026-12-27 ran at 13 fps. The cause was not found. An earlier test showed that running on battery halves the processing speed.
- **Obstacles.** The detector tolerates hidden lines, but the car does not steer around an obstacle.
- **Black boards with white lines.** They need a separate setting that has not been driven on the car yet.
- **Phone during a real race.** The car's own WiFi accepts one device only, so in a real race the laptop has to be on the car's WiFi and on the phone's network at the same time (a second WiFi adapter); with one adapter, the page is used in the laptop's browser.
- **Loop count on the real car.** The page counts loops in the simulator. On the real car we count them by eye or from the video.
