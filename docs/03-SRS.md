<!--
LECTURER GUIDELINES: SRS (lecture 02a, slides 3, 5, 6, 19, 22; lecture 03a, slide 5)
(Hidden on GitHub, visible when editing.)

"SRS: what the system must do."
Answers: What must the system do? (with use cases)
Written by: analyst, product owner. Read by: developers, testers, client.
When: requirements phase.
Cheat sheet: what the system shall do, in testable statements.
Language (lecture 03a, slide 5, PRD vs SRS): "The system shall..."

Structure:
1. Introduction: purpose, scope, definitions, references
2. Overall description: product perspective, user classes, operating
   environment, constraints, assumptions
3. Specific requirements: functional requirements, external interfaces,
   non-functional requirements
4. Appendices: use cases, data dictionary, traceability matrix

Two kinds of requirement:
- Functional: behaviour the system provides.
  "REQ-12: The system shall compute the lane middle line for each FPV frame."
- Non-functional: qualities and constraints (performance, latency, reliability,
  usability, maintainability, safety constraints).
  "NFR-01: 95% of frames shall be processed end-to-end within 50 ms (>= 20 FPS)."

Writing requirements that can be tested (slide 6):
- Unambiguous, verifiable, complete, consistent, traceable, prioritised.
- Avoid weak words (fast, easy, user-friendly, simple, robust, etc.).
- One requirement per ID (do not bundle multiple behaviours with "and").

FOR OUR PROJECT (Ex4: The Amazing Race)
ID ranges (see docs/README.md):
- F0 (REQ-01..09): Core System, Operating Modes & Safety
- F1 (REQ-10..19): FPV Video Acquisition & Real-Time Lane Detection
- F2 (REQ-20..29): Autonomous Real-Time Control Loop (wheel & speed, no reverse)
- F3 (REQ-30..39): Video Overlay & Synchronized CSV/Video Race Recording
- F4 (REQ-40..49): FPV Car Simulation Environment
- F5 (REQ-50..59): Training Mechanism & Benchmark Suite
- F6 (REQ-60..69): KISS Smartphone Web Application (manual play, autonomous race control & recording)
Each requirement row cites the SoW deliverable it comes from (D-n) and its MoSCoW priority.
-->

# Software Requirements Specification (SRS) — Ex4: The Amazing Race

## Introduction

**Purpose.** This document states what the Ex4 system shall do, as testable requirements. It is written for the developer, the tester and the lecturer, and it is the source for the design (`docs/06-control-and-overlay-design.md`) and the tests (`docs/08-STP-STD.md`).

**Scope.** The system turns the FPV video of a mini RC car into `wheel` (%) and `speed` (%) commands and drives the car autonomously, forward only, for a 1-minute race. It also overlays the lane middle line and the commands on the video, records every race, runs the same controller in an FPV simulation, tunes and benchmarks the controller, and offers a smartphone web app for manual driving and race control. The scope and its limits follow the deliverables `D-1`..`D-7` in [02-SoW.md](02-SoW.md).

**Definitions.**

| Term | Meaning |
|------|---------|
| FPV | First-person view: the video from the camera at the front of the car |
| Lane middle line | The road centre line the car follows (the dashed middle line of the track), drawn in yellow |
| CTE | Cross-track error: lateral distance between the car and the lane middle line, in lane widths |
| HUD | Heads-up display: the `wheel` and `speed` values drawn on the overlay video |
| ROI | Region of interest: the lower part of the frame below the horizon where lane lines are searched |
| VFR | Variable frame rate: frames arrive at uneven intervals (the sample videos average 25 fps, with gaps of 33–188 ms) |
| CSV | Comma-separated values; here the race telemetry file `telemetry.csv` |
| Race bundle | The folder of one race: `original.mp4`, `overlay.mp4` and `telemetry.csv` |
| Lane exit | The car leaves the drivable road |
| MoSCoW | Priority scale: Must, Should, Could, Won't |

**References.** [02-SoW.md](02-SoW.md) (deliverables `D-1`..`D-7`, risks `R-1`..`R-13`); [04-use-cases.md](04-use-cases.md); the Ex4 assignment brief (Guidelines 2 and 4, Requirement 2, To Do #9), summarised in the main [README](../README.md); `docs/assets/video_report.md` (measurements of the sample videos).

## Overall Description

**Product perspective.** The system is a laptop program between the car and the operator. Its input is a stream of camera frames with timestamps, from one of three sources: a recorded video file, the FPV simulation, or the live camera of the RC car. Its output is a `<wheel, speed>` command per frame, sent to the simulation or to the RC transmitter adapter, plus an overlay video and a telemetry file. The vision and control steps are the same for all three sources.

**User classes.**

| User class | Goal | Frequency |
|------------|------|-----------|
| Student / race operator | Drives the car from a phone, starts and stops autonomous races, records races | Every session |
| Lecturer / evaluator | Accepts the Preliminary Gate and watches the class race; reads race bundles | At the Gate and the demo |
| Developer | Calibrates the camera and car, tunes the controller, runs the benchmark | During development |

**Operating environment.** A Windows laptop with Python 3.12 running the pipeline and the web server; a smartphone browser on the same local network; the FPV receiver and the RC transmitter adapter connected to the laptop (details pending the physical car, see `R-2`).

**Constraints.**

- Forward only: `speed` is 0–100%, and the system never drives in reverse.
- A race lasts 60 s; the minimum pass is 1 full loop in 60 s or less with 0 lane exits.
- During an autonomous race the computer performs 100% of steering and throttle (no human in the loop).
- No internet service or cloud GPU during a live race; everything runs on the laptop and the local network.
- The telemetry file has the header `time,frame,wheel,speed` and one row per source frame (To Do #9).

**Assumptions.**

- The car and camera stay fixed, so their geometry is measured once (camera height, pitch, field of view).
- The race track is a hand-drawn white mat with black lane lines (confirmed by the lecturer); line thickness, dash length and lane width vary a little, and the race-day layout can differ from the practice mat (`R-14`, `R-15`). The sample videos show light lines on a darker floor, so the system detects either polarity. Small obstacles are possible (`R-3`, `R-10`).
- The source video can have a variable frame rate; each frame carries its own timestamp (`R-13`).

## Specific Requirements

### Functional Requirements

#### F0: Core System, Operating Modes and Safety (`REQ-01` .. `REQ-09`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-01 | D-3 | Must | The system shall run in one of three operating modes selected at start: recorded video, simulation or live RC car. |
| REQ-02 | D-1 | Must | The system shall use the same lane detection and control steps in every operating mode. |
| REQ-03 | D-3 | Must | The system shall set `speed` to 0% when 60 s have passed since the start of an autonomous race. |
| REQ-04 | D-6 | Must | The system shall set `speed` to 0% when the operator presses the emergency stop. |
| REQ-05 | D-3 | Must | The system shall set `speed` to 0% when no new camera frame has arrived for 500 ms. |
| REQ-06 | D-3 | Must | The system shall never send a `speed` command below 0% (no reverse). |
| REQ-07 | D-3 | Must | The system shall generate every `wheel` command and every `speed` command of an autonomous race without operator input. |

#### F1: FPV Video Acquisition and Real-Time Lane Detection (`REQ-10` .. `REQ-19`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-10 | D-2 | Must | The system shall read each FPV frame together with its capture timestamp and frame index. |
| REQ-11 | D-3 | Should | The system shall process the newest available frame in live mode, discarding older frames that wait in the queue. |
| REQ-12 | D-2 | Must | The system shall compute the lane middle line for each processed FPV frame. |
| REQ-13 | D-2 | Must | The system shall estimate the lane middle line from a single visible lane line when the other lane lines are not visible. |
| REQ-14 | D-2 | Must | The system shall keep the last lane estimate when no lane line is detected in a frame. |
| REQ-15 | D-2 | Must | The system shall report a lane confidence value between 0 and 1 for each processed frame. |
| REQ-16 | D-2 | Must | The system shall report the cross-track error (CTE) in lane widths for each processed frame. |
| REQ-17 | D-5 | Should | The system shall read the camera geometry and lane colour thresholds from a configuration file. |

#### F2: Autonomous Real-Time Control Loop (`REQ-20` .. `REQ-29`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-20 | D-3 | Must | The system shall compute a `wheel` command between 0% and 100% for each processed frame, on the `wheel` scale of the Data Dictionary (50% = straight). |
| REQ-21 | D-3 | Must | The system shall compute a `speed` command between 0% and 100% for each processed frame. |
| REQ-22 | D-3 | Should | The system shall reduce the `speed` command as the measured curvature of the lane ahead increases. |
| REQ-23 | D-3 | Must | The system shall reduce the `speed` command as the lane confidence decreases. |
| REQ-24 | D-3 | Must | The system shall command `wheel` 50% with `speed` 0% when no lane estimate exists. |
| REQ-25 | D-3 | Must | The system shall send the command of each processed frame to the active car (simulation or RC car) before processing the next frame. |
| REQ-26 | D-3 | Should | The system shall compensate for a configured control latency, given in seconds. |
| REQ-27 | D-5 | Must | The system shall read the controller gains from a configuration file. |

#### F3: Video Overlay and Synchronized Race Recording (`REQ-30` .. `REQ-39`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-30 | D-2 | Must | The system shall draw the lane middle line in yellow on each processed frame. |
| REQ-31 | D-2 | Must | The system shall display the current `wheel` value in percent on each overlay frame. |
| REQ-32 | D-2 | Must | The system shall display the current `speed` value in percent on each overlay frame. |
| REQ-33 | D-4 | Must | The system shall save the unmodified source video of a race as `original.mp4` in the race folder. |
| REQ-34 | D-4 | Must | The system shall save the overlay video of a race as `overlay.mp4` in the race folder. |
| REQ-35 | D-4 | Must | The system shall write `telemetry.csv` with the header `time,frame,wheel,speed` in the race folder. |
| REQ-36 | D-4 | Must | The system shall write one telemetry row per source frame, with that frame's own timestamp in seconds from the first frame in `time`. |
| REQ-37 | D-4 | Should | The system shall create one new folder under `races/` for each recorded race. |
| REQ-38 | D-5 | Could | The system shall write per-frame diagnostics (processing time per stage, CTE, curvature, confidence) to a file separate from `telemetry.csv`. |

#### F4: FPV Car Simulation Environment (`REQ-40` .. `REQ-49`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-40 | D-1 | Must | The system shall render the simulated FPV view from the measured camera height, pitch and field of view of the real car. |
| REQ-41 | D-1 | Must | The system shall accept `<wheel, speed>` commands in the simulation with the same 0–100% meaning as on the RC car. |
| REQ-42 | D-1 | Should | The system shall move the simulated car with steering and speed response parameters measured on the real car. |
| REQ-43 | D-1 | Must | The system shall generate a track from a numeric seed, giving the same track for the same seed. |
| REQ-44 | D-1 | Should | The system shall place small static obstacles on generated tracks when configured. |
| REQ-45 | D-1 | Must | The system shall detect a lane exit when the simulated car leaves the drivable road. |
| REQ-46 | D-1 | Should | The system shall delay the simulated camera frames by a configured latency in milliseconds. |
| REQ-47 | D-1 | Must | The system shall count completed loops with the time of each loop in the simulation. |

#### F5: Training Mechanism and Benchmark Suite (`REQ-50` .. `REQ-59`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-50 | D-5 | Must | The system shall run the controller on a list of generated tracks without operator input as one benchmark run. |
| REQ-51 | D-5 | Must | The system shall report mean absolute CTE, frames per second, lane exits, laps and distance to the first exit for each benchmark run. |
| REQ-52 | D-5 | Should | The system shall report the lane-centre error of the detector against hand-labelled frames of the real videos. |
| REQ-53 | D-5 | Should | The system shall tune at most 8 controller parameters automatically against the simulation. |
| REQ-54 | D-5 | Must | The system shall score tuned parameters on hold-out tracks that were not used for tuning. |
| REQ-55 | D-5 | Should | The system shall save each benchmark result as a JSON file that includes a hash of the configuration used. |
| REQ-56 | D-5 | Could | The system shall let the developer mark lane points by hand on extracted video frames. |

#### F6: KISS Smartphone Web Application (`REQ-60` .. `REQ-69`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
| REQ-60 | D-6 | Must | The system shall serve the web app to a smartphone browser on the local network without installing an app. |
| REQ-61 | D-6 | Must | The system shall let the operator drive the car manually with on-screen `wheel` and `speed` controls. |
| REQ-62 | D-6 | Must | The system shall start a 1-minute autonomous race when the operator presses Start race. |
| REQ-63 | D-6 | Must | The system shall stop a running race when the operator presses Stop. |
| REQ-64 | D-6 | Must | The system shall show the emergency stop button on every screen of the web app. |
| REQ-65 | D-6 | Should | The system shall stream the live overlay video to the web app. |
| REQ-66 | D-6 | Must | The system shall start recording a race bundle when the operator presses Record. |
| REQ-67 | D-6 | Must | The system shall close the race bundle files when recording stops. |
| REQ-68 | D-6 | Should | The system shall show the remaining race time on the web app during a race. |
| REQ-69 | D-6 | Could | The system shall show the number of completed loops on the web app during a race. |

### External Interfaces

- **User interface.** A web page sized for a phone screen: manual drive controls, Start race, Stop, Record, the emergency stop on every screen, the live overlay view, and the race timer (`F6`). A command-line entry point runs the pipeline on a recorded video (`python -m app.run_video <video> --out races/<id>`).
- **Hardware interfaces.** The FPV video receiver delivers camera frames to the laptop. The RC transmitter adapter (based on `naomital/my-car-control`) receives `<wheel, speed>` in percent. The exact connection (USB capture or phone relay) is open until the car is delivered (`R-2`).
- **Software interfaces.** The FPV simulation exchanges frames and `<wheel, speed>` commands with the pipeline through the same interface as the real car. Configuration files hold the camera geometry, colour thresholds and controller gains. Race bundles are written to the `races/` folder.
- **Communication interfaces.** HTTP between the phone and the laptop for pages and commands, with a push channel (WebSocket) for the live video and race state, on the local network only.

### Non-Functional Requirements

| ID | Category | Deliverable | Priority | Requirement |
|----|----------|-------------|----------|-------------|
| NFR-01 | Performance | D-2 | Must | 95% of frames shall be processed from frame input to command output within 50 ms (>= 20 FPS) on the development laptop, with overlay encoding excluded. |
| NFR-02 | Performance | D-2 | Should | Lane detection shall take at most 15 ms per 1080p frame at the median on the development laptop. |
| NFR-03 | Accuracy | D-2 | Must | On the hand-labelled frames, the lane-centre error shall have a median of at most 5% and a 95th percentile of at most 12% of the lane width. |
| NFR-04 | Race performance | D-3 | Must | The car shall complete at least 1 full loop in 60 s or less with 0 lane exits. |
| NFR-05 | Safety | D-6 | Must | After the emergency stop is pressed, the car shall receive `speed` 0% within 200 ms. |
| NFR-06 | Recording integrity | D-4 | Must | 100% of source frames of a recorded race shall have exactly one row in `telemetry.csv`, with frame indices in order and no gaps. |
| NFR-07 | Generalisation | D-5 | Should | In the simulation, at least 90% of 20 or more hold-out tracks shall be completed for 1 loop with 0 lane exits. |
| NFR-08 | Usability | D-6 | Should | From the web app home screen, an autonomous race shall start in at most 2 taps on a phone screen 360 px wide. |
| NFR-09 | Portability | D-7 | Must | The system shall run a full race with no internet connection, on Windows with Python 3.12. |

## Appendices

### Use Cases

Detailed use cases, actors, use-case diagram, activity diagrams, and user stories are specified in [04-use-cases.md](04-use-cases.md).

### Data Dictionary

| Name | Type and unit | Meaning |
|------|---------------|---------|
| `time` | float, seconds | Timestamp of a source frame, measured from the first frame of the race; uneven steps are allowed (VFR) |
| `frame` | int, from 0 | Index of the source frame in the race video |
| `wheel` | float, 0–100 % | Steering command: 50% straight, above 50% right, below 50% left |
| `speed` | float, 0–100 % | Throttle command, forward only: 0% stop, 100% full speed |
| Lane middle line | curve in image pixels | Estimated road centre line for one frame, drawn in yellow |
| Lane width | float, pixels | Width of one lane (centre line to edge) at a given image row |
| CTE | float, lane widths | Lateral offset of the car from the lane middle line; positive when the line is to the right |
| Curvature ahead | float, 1/m or 1/lane width | Bend of the lane middle line ahead of the car, used to set `speed` |
| Confidence | float, 0–1 | How reliable the lane estimate of a frame is; 0 means no estimate |
| Lane exit | event | The car leaves the drivable road (detected in the simulation, judged by eye on the real track) |
| Race bundle | folder under `races/` | `original.mp4`, `overlay.mp4` and `telemetry.csv` of one race |
| `telemetry.csv` | CSV file | Header `time,frame,wheel,speed`, one row per source frame |

### Traceability Matrix

Design references point to the components (`SDD §2.n`) and detailed designs (`EDD-<Name>`) in [06-control-and-overlay-design.md](06-control-and-overlay-design.md); test cases point to the STD in [08-STP-STD.md](08-STP-STD.md). Status is the state on 2026-12-02 (after S12): "Done" means implemented and its test cases pass; parts that need the physical car name the session that runs them (S13–S15).

| Requirement | Deliverable | Use Case | Design | Test Cases | Status |
|-------------|-------------|----------|--------|------------|--------|
| REQ-01 | D-3 | UC-01, UC-04, UC-05 | SDD §2.6, EDD-WebApp | TC-041 | Done for video and sim; live RC car planned (S13) |
| REQ-02 | D-1 | UC-04, UC-05 | SDD §2.2, EDD-Control | TC-015, TC-031 | Done for video and sim; RC car S13 |
| REQ-03 | D-3 | UC-01 | SDD §2.6, EDD-WebApp | TC-017, TC-040 | Done |
| REQ-04 | D-6 | UC-01, UC-02 | SDD §2.6, EDD-WebApp | TC-035, TC-040 | Done (web app, laptop key); real-car check S13 |
| REQ-05 | D-3 | UC-01 | SDD §2.6, EDD-WebApp | TC-036, TC-040 | Done |
| REQ-06 | D-3 | UC-01, UC-02 | SDD §2.2, EDD-Control | TC-011 | Done |
| REQ-07 | D-3 | UC-01 | SDD §2.2, EDD-Control | TC-017, TC-042 | Done in sim; real track S15 |
| REQ-10 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-002 | Done |
| REQ-11 | D-3 | UC-01 | SDD §2.6, EDD-WebApp | TC-007 | Planned (`RealCar`, S13) |
| REQ-12 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-001 | Done (dark mat and paper mat) |
| REQ-13 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-003 | Done |
| REQ-14 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-004 | Done |
| REQ-15 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-005 | Done |
| REQ-16 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-005 | Done |
| REQ-17 | D-5 | UC-06 | SDD §2.1, EDD-Vision | TC-006 | Done |
| REQ-20 | D-3 | UC-01, UC-04, UC-05 | SDD §2.2, EDD-Control | TC-011, TC-016 | Done |
| REQ-21 | D-3 | UC-01, UC-04, UC-05 | SDD §2.2, EDD-Control | TC-011 | Done |
| REQ-22 | D-3 | UC-01 | SDD §2.2, EDD-Control | TC-012 | Done |
| REQ-23 | D-3 | UC-01 | SDD §2.2, EDD-Control | TC-012 | Done |
| REQ-24 | D-3 | UC-01 | SDD §2.2, EDD-Control | TC-013 | Done |
| REQ-25 | D-3 | UC-01, UC-05 | SDD §2.2, EDD-Control | TC-015 | Done for video and sim; RC car S13 |
| REQ-26 | D-3 | UC-01 | SDD §2.2, EDD-Control | TC-014 | Done |
| REQ-27 | D-5 | UC-06 | SDD §2.2, EDD-Control | TC-006 | Done |
| REQ-30 | D-2 | UC-03, UC-04 | SDD §2.3, EDD-Telemetry | TC-001 | Done |
| REQ-31 | D-2 | UC-03, UC-04 | SDD §2.3, EDD-Telemetry | TC-001 | Done |
| REQ-32 | D-2 | UC-03, UC-04 | SDD §2.3, EDD-Telemetry | TC-001 | Done |
| REQ-33 | D-4 | UC-03 | SDD §2.3, EDD-Telemetry | TC-019, TC-044 | Done |
| REQ-34 | D-4 | UC-03 | SDD §2.3, EDD-Telemetry | TC-019, TC-044 | Done |
| REQ-35 | D-4 | UC-03 | SDD §2.3, EDD-Telemetry | TC-018, TC-044 | Done |
| REQ-36 | D-4 | UC-03 | SDD §2.3, EDD-Telemetry | TC-018, TC-044 | Done |
| REQ-37 | D-4 | UC-03 | SDD §2.3, EDD-Telemetry | TC-019 | Done |
| REQ-38 | D-5 | UC-06 | SDD §2.3, EDD-Telemetry | TC-020 | Done |
| REQ-40 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-021 | Done (nominal camera; measured values S14) |
| REQ-41 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-022 | Done |
| REQ-42 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-022 | Partly done (guessed car values; measured values S14) |
| REQ-43 | D-1 | UC-05, UC-06 | SDD §2.4, EDD-Sim | TC-023 | Done |
| REQ-44 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-023 | Done |
| REQ-45 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-024, TC-031 | Done |
| REQ-46 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-025 | Done |
| REQ-47 | D-1 | UC-05 | SDD §2.4, EDD-Sim | TC-026, TC-031 | Done |
| REQ-50 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-027 | Done |
| REQ-51 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-027 | Done |
| REQ-52 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-008 | Done |
| REQ-53 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-028 | Done |
| REQ-54 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-028 | Done |
| REQ-55 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-027 | Done |
| REQ-56 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-029 | Done |
| REQ-60 | D-6 | UC-01, UC-02 | SDD §2.6, EDD-WebApp | TC-032 | Done (laptop browser); phone over USB tethering open |
| REQ-61 | D-6 | UC-02 | SDD §2.6, EDD-WebApp | TC-033 | Done |
| REQ-62 | D-6 | UC-01 | SDD §2.6, EDD-WebApp | TC-034 | Done |
| REQ-63 | D-6 | UC-01 | SDD §2.6, EDD-WebApp | TC-034, TC-040 | Done |
| REQ-64 | D-6 | UC-01, UC-02 | SDD §2.6, EDD-WebApp | TC-032 | Done |
| REQ-65 | D-6 | UC-01, UC-02 | SDD §2.6, EDD-WebApp | TC-037 | Done |
| REQ-66 | D-6 | UC-03 | SDD §2.6, EDD-WebApp | TC-038 | Done |
| REQ-67 | D-6 | UC-03 | SDD §2.6, EDD-WebApp | TC-038 | Done |
| REQ-68 | D-6 | UC-01 | SDD §2.6, EDD-WebApp | TC-034 | Done |
| REQ-69 | D-6 | UC-01 | SDD §2.6, EDD-WebApp | TC-039 | Done (sim laps; `N/A` for video / RC car) |
| NFR-01 | D-2 | UC-01, UC-04 | SDD §2.1, §2.2, EDD-Control | TC-010 | Met on video and sim (p95 15–18 ms; web 14.7 ms) |
| NFR-02 | D-2 | UC-04 | SDD §2.1, EDD-Vision | TC-009 | Met (8.4 ms at 1080p; paper mat median 10.5 ms, p95 13.0 ms) |
| NFR-03 | D-2 | UC-06 | SDD §2.1, EDD-Vision | TC-008 | Met (dark mat 1.0 % / 6.1 %; paper mat 1.8 % / 9.3 %) |
| NFR-04 | D-3 | UC-01, UC-05 | SDD §2.2, EDD-Control | TC-042 | Not run (real car, S15) |
| NFR-05 | D-6 | UC-01, UC-02 | SDD §2.6, EDD-WebApp | TC-035 | Met in the web session (< 1 ms); real car S13 |
| NFR-06 | D-4 | UC-03 | SDD §2.3, EDD-Telemetry | TC-018, TC-044 | Met (712/712 rows; web bundles) |
| NFR-07 | D-5 | UC-06 | SDD §2.5, EDD-Sim | TC-030 | Not run as specified (20 hold-out tracks, S14) |
| NFR-08 | D-6 | UC-01 | SDD §2.6, EDD-WebApp | TC-032 | Met (Start race = 1 tap); phone check open |
| NFR-09 | D-7 | UC-01 | SDD §2.6, EDD-WebApp | TC-043 | Not run (offline rehearsal, S15) |
