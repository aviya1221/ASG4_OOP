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

_TODO: Describe the autonomous FPV RC car racing goal (completing at least 1 loop under 1 minute without leaving the lane, and maximizing loops in 1 minute) plus the KISS smartphone web application for manual driving/play and synchronized race recording._

## Deliverables

| ID | Deliverable | Description | Acceptance Criterion |
|----|-------------|-------------|----------------------|
| D-1 | Technical Review & Optimal FPV Simulation | Short technical review of related simulations and a runnable FPV car simulation matching the real video and `<wheel, speed>` controls (To Do #3, #4, Guideline 2b) | Simulation runs closed-loop at >= 20 FPS and accepts `<wheel, speed>` commands |
| D-2 | Real-Time Lane Center & Control Overlay Engine | Vision pipeline computing the lane middle line (yellow) and required `wheel` (%) and `speed` (%) overlay on FPV video frames in real time (To Do #6, Guideline 2a) | Processes sample FPV video in real time (>= 20 FPS) with visible yellow middle line and wheel/speed HUD |
| D-3 | Autonomous Real-Time Control Loop Framework | Closed-loop controller driving the car autonomously without human intervention, forward only / no reverse (To Do #5, Guideline 4) | Completes >= 1 full track loop in <= 60 seconds with 0 off-lane exits |
| D-4 | Synchronized Race Video & CSV Telemetry Recorder | Recording pipeline saving Original Video, Overlay Video, and `<time, frame, wheel, speed>` CSV at the original video frame rate (To Do #9) | Every recorded race folder contains `original.mp4`, `overlay.mp4`, and `telemetry.csv` with 1-to-1 frame sync |
| D-5 | Training Mechanism & Benchmark Suite | Calibration/training workflow and quantitative benchmark evaluated on both simulation and real FPV videos (To Do #7) | Automated benchmark script outputs CTE, FPS, lane-keeping survival rate, and loops/min on sim and real videos |
| D-6 | KISS Smartphone Web Application | Mobile web UI allowing students to drive/play with the car from a smartphone, launch/stop 1-minute autonomous races, view live overlay, and record races (Requirement #2, To Do #9) | Opens in smartphone browser with 0 app install, drives car in manual or auto mode, and saves full To Do #9 recording bundle |
| D-7 | Test Suite, Recorded Race Bundles, Live Demo & Report | STP/STD test suite, recorded race sets, 10-minute class demo, and framework results conclusion (To Do #8–#11) | All `TC-nnn` tests executed, `check_docs.py` reports 0 errors, and live class demo completed |

## Scope

### In Scope

_TODO: Detail in-scope capabilities (FPV lane detection, yellow centerline + wheel/speed HUD overlay, FPV simulation, autonomous control loop without reverse, smartphone web app for manual driving + autonomous race trigger + recording, CSV/video artifact recording)._

### Out of Scope

_TODO: Detail explicit out-of-scope items (reverse gear maneuvers, multi-car collision avoidance, native iOS/Android app store installation, cloud GPU dependency during live racing)._

## Milestones

_TODO: Add Milestone table (M1 Preliminary Gate 2a+2b to receive physical RC car, M2 Simulation/Real Training & Smartphone Web App, M3 Recorded Races & Live Class Demo) and Mermaid `gantt` chart._

## Acceptance Criteria

_TODO: Summarize gate acceptance rules for Preliminary Gate (M1) and Final Class Race Demo (M3)._

## Risks and Roles

_TODO: Add three-point effort estimates, Risk Register (`R-1`..`R-5`), and team RACI matrix._
