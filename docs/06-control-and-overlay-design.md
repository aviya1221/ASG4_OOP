<!--
LECTURER GUIDELINES: CONTROL LOOP & VIDEO OVERLAY DESIGN — COMBINED SDD + EDD
(lecture 02a, slides 3, 9, 12-17, 22; lecture 03a, slides 6-7)
(Hidden on GitHub, visible when editing.)

Assignment steps 5 & 6:
5. "Given a simulation video, design a control loop framework for driving the
   car in the simulation."
6. "Given a video from the RC car, add an overlay showing the lane center and
   your required controls: Wheel and Speed (no reverse needed)."
Also supports Requirement #2 (KISS smartphone web app for manual driving,
autonomous race control, and To Do #9 race recording).

This document combines the lecturer's SDD (whole-system architecture) and EDD
(detailed component engineering design) into two clear parts:

PART A — SDD: SOFTWARE DESIGN DOCUMENT (lecture 02a, slide 12; lecture 03a, slide 6)
Answers: How is the whole system structured?
Required sections:
- Context: users, smartphone browser, FPV camera/sim, RC car hardware
- Decomposition: numbered subsections (2.1..2.6) for SDD §2.n traceability
- Interfaces: how components communicate
- Data: main entities, video buffers, and CSV files
- Deployment: devices and processes (Component & Deployment Mermaid diagrams)
- Rationale: alternatives and why this architecture
- Requirement allocation: every REQ-nn allocated to an SDD component (PDR exit criterion)

PART B — EDD: ENGINEERING DESIGN DOCUMENT (lecture 02a, slides 13-17; lecture 03a, slide 7)
Answers: How is each component built?
Required sections:
1. Module and class design (Mermaid classDiagram with +/- visibility and multiplicities,
   plus EDD-Vision, EDD-Control, EDD-Telemetry, EDD-Sim, EDD-WebApp component headings)
2. Algorithms and data structures (real-time lane middle-line detection, yellow
   centerline & wheel/speed HUD overlay, steering wheel % and forward-only speed % control loop)
3. Database schema and data formats (exact To Do #9 CSV format: <time, frame, wheel, speed>
   at native video frame rate, plus summary.json and video containers)
4. Sequence diagrams for key flows (Mermaid sequenceDiagram)
5. Error handling and edge cases (including Mermaid stateDiagram-v2 for controller states)
6. Configuration and performance budget (per-frame ms latency budget)
7. Alternatives considered and trade-offs
8. Testing and rollout plan (plus REST/WebSocket API contract for the smartphone web app)
-->

# Control Loop & Video Overlay Design (Combined SDD + EDD)

---

<!-- ===================================================================== -->
<!-- PART A: SYSTEM ARCHITECTURE (SDD)                                     -->
<!-- ===================================================================== -->

## Context

_TODO: Describe system boundary, external actors (Student on Smartphone Web App, Autonomous Race Evaluator / TA), video sources (FPV Camera, Recorded Video, FPV Simulator), and actuation sinks (Physical RC Car via `my-car-control`, FPV Simulator)._

## Decomposition

### 2.1 Video & Lane Detection Component (`SDD §2.1`)

_TODO: Responsibility for frame capture, preprocessing, and real-time lane middle-line calculation._

### 2.2 Autonomous Control Loop Component (`SDD §2.2`)

_TODO: Responsibility for computing `wheel` (%) and forward-only `speed` (%) commands from the detected lane centerline._

### 2.3 Video Overlay & Telemetry Recorder Component (`SDD §2.3`)

_TODO: Responsibility for drawing the yellow middle line and wheel/speed HUD and writing synchronized `original.mp4`, `overlay.mp4`, and `telemetry.csv` (`<time, frame, wheel, speed>`)._

### 2.4 FPV Car Simulation Component (`SDD §2.4`)

_TODO: Responsibility for generating synthetic FPV track frames and updating car pose from `<wheel, speed>` commands._

### 2.5 Training & Benchmark Component (`SDD §2.5`)

_TODO: Responsibility for parameter calibration and computing benchmark metrics on simulation and real videos._

### 2.6 KISS Smartphone Web Application & Hardware Adapter (`SDD §2.6`)

_TODO: Responsibility for serving the mobile web UI (manual driving/play, 1-minute autonomous race control, recording trigger) and dispatching commands to the RC hardware interface._

## Interfaces

_TODO: Component Diagram (Mermaid) and internal/external interface contracts._

## Data

_TODO: High-level data flow of video frames, control commands, and recorded race bundles under `races/<race_id>/`._

## Deployment

_TODO: Deployment Diagram (Mermaid) showing Smartphone Browser (Wi-Fi), Control Laptop (Python Vision/Control/Web Server), FPV Video Receiver, and RC Mini Car Transmitter._

## Rationale

_TODO: Architectural rationale and alignment with `ADR-1`..`ADR-3`._

## Requirement Allocation

| Component | Design Section | Detailed EDD | Allocated Requirements |
|-----------|----------------|--------------|------------------------|
|           |                |              |                        |

---

<!-- ===================================================================== -->
<!-- PART B: DETAILED ENGINEERING DESIGN (EDD)                             -->
<!-- ===================================================================== -->

## Module and Class Design

### EDD-Vision: Lane Middle-Line Detector and Yellow HUD Overlay

_TODO: Detailed module responsibilities for `FrameSource`, `LaneDetector`, and `OverlayRenderer`._

### EDD-Control: Real-Time Autonomous and Manual Control Loop

_TODO: Detailed module responsibilities for `AutonomousController`, `ManualTeleopController`, and `CarActuator`._

### EDD-Telemetry: Frame-Synchronized Video and CSV Recorder

_TODO: Detailed module responsibilities for `RaceRecorder` writing `original.mp4`, `overlay.mp4`, and `telemetry.csv`._

### EDD-Sim: FPV Car Simulator and Benchmark Harness

_TODO: Detailed module responsibilities for `FpvTrackSimulator` and `BenchmarkEvaluator`._

### EDD-WebApp: KISS Smartphone Web Server and API

_TODO: Detailed module responsibilities for `RaceWebServer` and mobile control/recording endpoints._

_TODO: Add Mermaid `classDiagram` showing all classes, `+`/`-` attributes and methods, inheritance, composition, and multiplicities._

## Algorithms and Data Structures

_TODO: Specify (1) Real-time lane middle-line extraction algorithm, (2) Yellow middle-line and Wheel % / Speed % overlay rendering (e.g., 50% straight, 55% slight right, 0–100% speed without reverse), and (3) Closed-loop steering and speed control law._

## Database Schema and Data Formats

_TODO: Specify the exact To Do #9 `telemetry.csv` schema (`time,frame,wheel,speed`) synchronized 1-to-1 with the original video frame rate, plus `summary.json` and calibration config format._

## Sequence Diagrams for Key Flows

_TODO: Add Mermaid `sequenceDiagram` blocks for (1) Autonomous 1-minute race frame-to-command-to-CSV loop, and (2) Smartphone manual driving & recording flow._

## Error Handling and Edge Cases

_TODO: Add Mermaid `stateDiagram-v2` for the race controller lifecycle (`Idle`, `ManualPlay`, `AutonomousRacing`, `LaneLostRecovery`, `EmergencyStop`, `Finished`) and table of edge cases._

## Configuration and Performance Budget

_TODO: Per-frame latency budget table (Frame acquisition + Lane detection + Control computation + Actuation + Overlay & CSV write <= 50 ms for >= 20 FPS)._

## Alternatives Considered and Trade-Offs

_TODO: Engineering trade-offs (e.g., classical OpenCV HSV/Hough/sliding-window centerline vs. heavy deep segmentation; PID/Pure-Pursuit vs. end-to-end RL)._

## Testing and Rollout Plan

_TODO: API endpoint reference for the smartphone web app (`POST /api/race/start`, `POST /api/race/stop`, `POST /api/control/manual`, `POST /api/record/toggle`, `GET /api/video/overlay.mjpg`) and component rollout sequence._
