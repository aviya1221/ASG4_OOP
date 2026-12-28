<!--
LECTURER GUIDELINES: CLOSING THE PROJECT (lecture 03a, slides 2, 17)
(Hidden on GitHub, visible when editing.)

Assignment step 11: "Conclude the assignment; write down a short description
of the framework results." Keep it short.

Closing is the last of the five process groups (slide 2):
"Closing: accept, hand over, learn."

Closing the project (slide 17):
- Acceptance: client or advisor signs off against release criteria
- Handover: repository, README, documents, deployment notes
- Retrospective: what to keep, stop and start
- Final report: plan versus actual (scope, time, effort)

FOR OUR PROJECT (Ex4: The Amazing Race)
Summarize the quantitative framework results (loops completed in 1 minute,
stay-in-lane success, average FPS, Cross-Track Error in simulation vs. physical
RC car), compare Plan (02-SoW.md deliverables D-1..D-7) vs. Actual, and provide
a concise retrospective.
-->

# Conclusion & Framework Results — Ex4: The Amazing Race

The framework drives the real car around a track by itself, using only its camera. In the best recorded one-minute race it completed **4 loops in 60 seconds with 0 lane exits**. The minimum was 1 loop. The weak point is the tightest U-turns, where the car still sometimes stops or leaves the lane.

## Framework Results Summary

**Real car**

| Drive | Track | Result | Lap time |
|-------|-------|--------|----------|
| 2026-12-27, one-minute race from the web page | Pink board, simple loop | **4 loops in 60 s, 0 exits** | 12.6–12.8 s |
| 2026-12-24, 92 s | Pink board, simple loop | 7 loops, 0 exits | 11.5 s on average |
| 2026-12-14, 77 s | Pink board, two U-turns | 5 loops, no stop; one wheel on the outer line at times | 13.4–15.0 s |
| 2026-12-08, 65 s | White home board | 3 loops, 0 exits | 17.1–17.4 s |
| 2026-12-27, 192 s | Pink board, two U-turns | 9 loops, **1 exit and 1 stop** | 18.7 s (median) |

These are selected drives, and the last row is there because it was not clean. Other drives on the board with U-turns also had exits and stops. The folders are listed in [races/README.md](../races/README.md).

**Simulation compared with the real car**

| Measure | Simulation | Real car |
|---------|------------|----------|
| Staying in the lane, unseen tracks | 19 of 20 new tracks with 0 exits in 60 s (95 %, target 90 %) | Two pink boards and one white board driven; see the table above |
| Pink board with U-turns, profile `s14y10b` | 6 exits in 460 laps, clean lap 16.4 s (median) | Lap 14.0–18.8 s; exits and stops happen in the U-turns |
| Distance from the middle line | 0.058 m on average on the 20 new tracks (full-size simulated road) | Not measured on the car. The detector's error on labelled paper-mat frames is 1.8 % of the lane width (median) |
| Frame rate | Faster than real time | 24.8 fps in the 4-loop race |
| Processing time per frame, 95th percentile | 14.7 ms | 36.2 ms in the 4-loop race (limit 50 ms) |

**Recording.** In the 4-loop race `original.mp4`, `overlay.mp4` and `telemetry.csv` each hold 1486 frames, one row per recorded frame. The car sent 16 more frames that were skipped because a newer one was already waiting.

**Tests.** All 910 automated tests passed on 2026-12-28. The results of each test case are in [08-STP-STD.md](08-STP-STD.md).

## Plan vs. Actual

| Deliverable | Planned (SoW) | Actual | Status |
|-------------|---------------|--------|--------|
| `D-1` Simulation | Review, decision, closed-loop simulation at 20 fps or more | Built our own simulator after comparing the alternatives. It runs faster than real time and includes the boards we drove | Done |
| `D-2` Lane detection and overlay | Sample video in real time with the middle line and both values | 712 of 712 frames. Extended from the dark mat to white and pink boards | Done |
| `D-3` Control loop | 1 loop in 60 s with 0 exits | 4 loops in 60 s with 0 exits on the real car | Done; tight U-turns are not reliable |
| `D-4` Recorder | Two videos and the CSV, frame by frame | Works for video, simulation and the real car | Done |
| `D-5` Training and benchmark | CTE, frame rate, lane keeping and loops on simulated and real video | All measures in the simulation. On real video: detection error and frame rate only, because a recording cannot be driven | Done, with that limit |
| `D-6` Website | Drive, race, watch and record from a phone browser | Works on the laptop and on a real phone over the local network, and also has a library of recorded races | Done |
| `D-7` Tests, races, demo and report | All test cases pass, races recorded, demo held | Races recorded and report written. Two test cases still have an open part (TC-035 and TC-043 on the car) | Open until the class demo |

| Milestone | Actual |
|-----------|--------|
| `M1` Preliminary Gate | Passed. The car arrived on 2026-12-02 |
| `M2` Calibration, training and website | Reached: the car is calibrated and races from the web page |
| `M3` Races and class demo | Races recorded; the class demo is still ahead |

**Scope.** Lap memory was a stretch goal and was not built. Steering around obstacles was not built either. Work that was not planned: coloured boards, and a second calibration after the first car broke on 2026-12-16.

**Time and effort.** The work started on 2026-11-29. The SoW estimated 95 hours in total. Working hours were not logged, so the estimate cannot be compared with a real number. Most of the work after the car arrived went into tight turns on real boards, which the plan did not list separately.

## Demo Results

- **Preliminary Gate:** passed. 2a: 712 of 712 frames with the overlay. 2b: closed-loop laps with 0 exits in the simulation.
- **Recorded races:** the simulator and real-car races are indexed in [races/README.md](../races/README.md). Six one-minute videos are in `docs/assets/videos/`; [one of them](assets/videos/race_20261214_4_laps_combined.mp4) shows a full real race, 4 laps in a minute, from above and from the car.
- **Live class demo:** not held yet. The plan is in [10-demo-plan.md](10-demo-plan.md). The result will be added here after the demo.

## Retrospective

**Keep**

- One detection and control pipeline for video, simulation and the real car. A fix made in one place worked in all three.
- Recording every drive. Most faults were found by replaying the camera video and the log, not by watching the car.
- Setting the pass criterion before a trial. Several ideas that looked good were rejected this way.

**Stop**

- Trusting a good simulation result as proof. A version that did well in the simulator failed on the real board, because the real lines were worn and the lane left the picture.
- Changing several things between two drives. Different batteries, boards and trims made some comparisons useless.

**Start**

- Driving on the real board earlier, and measuring the battery before every drive.
- Logging working hours, so that the plan can be compared with reality.
- Checking the laptop's charger and frame rate before each drive. One bad drive was very likely caused only by slow processing.

## Future Work

1. **Steady speed:** let the car measure its real speed and correct the command, so that a slow car drives like a fast one.
2. **Tight U-turns:** keep following a known lane edge when the middle line leaves the picture.
3. **Loop count on the real car,** from the track map that already exists for the simulator.
4. **Obstacles:** steer around a small obstacle inside the lane.
5. **Lap memory:** learn the track in the first loop and drive the next ones faster.
