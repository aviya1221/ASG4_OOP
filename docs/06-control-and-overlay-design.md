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

This document describes the design as it is built in `app/` (state after sessions S4–S11). Parts that wait for the physical car (`RealCar`, measured `car.yaml`, lens calibration) are marked **planned (S13)**. Training and benchmark details (tuned parameters, p10 score, randomization) are in [07-training-and-benchmark.md](07-training-and-benchmark.md); architecture decisions `ADR-1`..`ADR-8` are in [05-simulation-review.md](05-simulation-review.md).

---

<!-- ===================================================================== -->
<!-- PART A: SYSTEM ARCHITECTURE (SDD)                                     -->
<!-- ===================================================================== -->

## Context

The system is one Python process on the control laptop. It takes FPV frames from one of three sources and sends `<wheel, speed>` commands to one of three sinks; the source and sink of a run are always the same object (a `CarInterface`).

| Actor / external system | Role | Link to the system |
|-------------------------|------|--------------------|
| Race Operator (student with a smartphone or the laptop) | Drives manually, starts / stops a 1-minute race, presses the emergency stop, records a race bundle | Phone or laptop browser → laptop web server (HTTP + WebSocket) |
| Race Operator at the laptop | Laptop-local kill (k / space / Enter) and arm (a) in the server console | Keyboard |
| Developer | Runs recorded-video, simulation, benchmark and labelling tools from the command line | CLI (`python -m app....`) |
| Recorded FPV video (`data/raw/*.mp4`) | Frame source in video mode; commands are computed and recorded but drive nothing | File read by `VideoFileCar` |
| FPV simulator (`SimCar`) | Frame source and command sink in simulation mode | In-process Python object |
| Physical RC mini car (FPV camera "FPV CAR HD720", WiFi AP, 1 link) | Frame source (H.265 stream) and command sink in live mode | Laptop WiFi on the car AP; **planned (S13)** `RealCar` |
| Autonomous Race Evaluator / TA | Watches the race and receives the race bundle | `races/<race_id>/` folder, zip download |

## Decomposition

### 2.1 Video & Lane Detection Component (`SDD §2.1`)

Packages `app/vision/`. Turns one FPV frame into a `LaneState`: lane middle line (road centre = dashed middle line), cross-track error in lane widths, heading, curvature, confidence and a detection tier. Runs a classical colour/run-type detector (`LaneDetector`), a temporal filter (`LaneFilter`) that keeps the last estimate when lines are lost, and a bird's-eye-view projection (`CameraModel`, `BevProjector`) with a sanity check used by Pure Pursuit. Configured by `app/vision/config/real.yaml`. Detailed in `EDD-Vision`.

### 2.2 Autonomous Control Loop Component (`SDD §2.2`)

Packages `app/control/` and `app/pipeline.py`. `Pipeline.step(frame, t)` runs detect → filter → BEV → controller and returns the `wheel` (0–100 %, 50 % straight) and `speed` (0–100 %) for that frame. Two controllers: `PDImageController` (image space, always available) and `PurePursuit` (BEV, used while the BEV sanity check is trusted); `ControllerSelector` switches between them. The same `Pipeline` runs in every mode (`REQ-02`). Detailed in `EDD-Control`.

### 2.3 Video Overlay & Telemetry Recorder Component (`SDD §2.3`)

Package `app/telemetry/`. `overlay.py` draws the yellow lane middle line, the `wheel` and `speed` values and diagnostics on a copy of each frame. `RaceRecorder` writes the race bundle under `races/<race_id>/`: `original.mp4`, `overlay.mp4`, `telemetry.csv` (`time,frame,wheel,speed`, one row per source frame), plus `debug.csv` and `summary.json`. Detailed in `EDD-Telemetry`.

### 2.4 FPV Car Simulation Component (`SDD §2.4`)

Package `app/sim/`. Generates tracks from a seed (`track_gen`), moves a bicycle-model car with latency, deadzone and speed curve (`Vehicle`, `car.yaml`), renders the FPV frame through the same `CameraModel` as the detector (`FpvRenderer`), and judges exits and laps (`Referee`). `SimCar` wraps it behind `CarInterface` on a virtual clock. A **bypass** mode (`Bypass`) skips rendering and detection and emits a noisy `LaneState` fitted from real `debug.csv` data (`noise.yaml`), for fast training. Detailed in `EDD-Sim`.

### 2.5 Training & Benchmark Component (`SDD §2.5`)

Packages `app/training/` and `app/tools/`. `benchmark.py` runs a controller configuration over tracks × seeds (bypass or full render, several workers) and writes one `BenchmarkResult` JSON per run plus an aggregate with the p10 distance; `eval_detector` scores the detector against hand labels (`label_frames`); `eval_sim` scores perception against simulator truth. Parameter tuning and the real-video calibration guard are designed in [07-training-and-benchmark.md](07-training-and-benchmark.md). The harness side is detailed in `EDD-Sim`.

### 2.6 KISS Website & Hardware Adapter (`SDD §2.6`)

Package `app/web/` and `app/car_interface.py`. `DriveSession` owns the active car and three threads (control, output, watchdog) and the race modes `idle`, `manual`, `race`, `killed`; the FastAPI server exposes it to the browser (page, MJPEG overlay stream, WebSocket joystick and status, commands, bundle download). The hardware adapter is the `CarInterface` protocol (`get_frame`, `set_control`, `stop`) with `VideoFileCar` and `SimCar` today and `RealCar` **planned (S13)**. Detailed in `EDD-WebApp`.

## Interfaces

```mermaid
flowchart LR
    subgraph Laptop["Control laptop: one Python process"]
        WEB["SDD §2.6 Web server + DriveSession"]
        CI(["CarInterface: get_frame / set_control / stop"])
        VIS["SDD §2.1 Vision"]
        CTL["SDD §2.2 Control (Pipeline)"]
        TEL["SDD §2.3 Overlay + RaceRecorder"]
        SIM["SDD §2.4 Simulation (SimCar)"]
        TRN["SDD §2.5 Benchmark / tools"]
    end
    PHONE["Phone or laptop browser"] -- "HTTP GET /, /video.mjpg, /api/*; WebSocket /ws" --> WEB
    WEB -- "get_frame / set_control" --> CI
    CI -.implemented by.-> SIM
    CI -.implemented by.-> VF["VideoFileCar (recorded mp4)"]
    CI -.implemented by.-> RC["RealCar (planned S13) → RC car WiFi"]
    WEB -- "step(frame, t)" --> CTL
    CTL -- "detect / update" --> VIS
    CTL -- "StepResult" --> TEL
    TEL -- "JPEG frames" --> WEB
    TRN -- "Bypass LaneState or full render" --> SIM
    TRN -- "same controllers" --> CTL
```

| Interface | Provider → consumer | Contract |
|-----------|--------------------|----------|
| `CarInterface.get_frame()` | car → loop | Returns `(frame BGR, t seconds, frame index)` or `None` at end of stream (`REQ-10`) |
| `CarInterface.set_control(wheel, speed)` | loop → car | `wheel`, `speed` in 0–100 %; speed is clamped to ≥ 0 before the call (`REQ-21`, `REQ-41`); must not block long |
| `CarInterface.stop()` | loop → car | Speed 0 %, release the source |
| `Pipeline.step(frame, t)` → `StepResult` | Control → loop | `wheel`, `speed`, `LaneState`, raw detection, active controller, stage times in ms |
| `LaneState` | Vision → Control, Telemetry | Image space (proc px of a 640×360 frame) or BEV (lane widths); `lateral_err` in lane widths, + = centre to the right; `confidence` 0–1; `tier` |
| `RaceRecorder.write(frame_idx, t, wheel, speed, ...)` | loop → Telemetry | One call per source frame, in order |
| HTTP / WebSocket API | Web server → browser | See "Testing and Rollout Plan" |
| Config files (YAML) | files → all | `real.yaml` (camera, colour thresholds), controller config (`app/control/config/*.yaml`), `car.yaml`, `noise.yaml`, `bypass_calib.yaml` |

## Data

- **Frames:** BGR `numpy` arrays at the source resolution (1080p / 848×478 recordings, 720p live stream, 640×360 sim). The detector resizes to a 640×360 processing frame; coordinates in `LaneState` are in that frame.
- **Per frame:** `Detection` (raw points per scan row and line type) → `LaneState` → `Command (wheel, speed)` → `StepResult` (adds stage times and the selector state).
- **Race bundle** `races/<race_id>/` (one new folder per race; web races are `races/web_*`): `original.mp4`, `overlay.mp4`, `telemetry.csv`, `debug.csv`, `summary.json`. The `.mp4` files are kept out of git, on the laptop (`ADR-8`); `telemetry.csv` stays in git.
- **Benchmark data:** `data/bench/<config_hash>/<track>_s<seed>.json` and `aggregate.json` (gitignored).
- **Labels:** `data/frames/labels.json` (hand-labelled lane centre points on extracted frames).

## Deployment

```mermaid
flowchart TB
    subgraph PhoneDev["Smartphone (any browser)"]
        P["index.html: joystick, Start race, Stop, Kill, Record, MJPEG view"]
    end
    subgraph LaptopDev["Control laptop: Windows, Python 3.12, offline"]
        U["uvicorn + FastAPI (app.web.server, port 8000)"]
        S["DriveSession threads: control / output / watchdog"]
        D["races/ and data/ on local disk"]
    end
    subgraph CarDev["RC mini car"]
        CAM["FPV camera 1280x720 @ 20 FPS H.265"]
        RX["Steering + throttle receiver (gyro)"]
        AP["WiFi AP 802.11g, max 1 link"]
    end
    P -- "same local network: http://laptop-ip:8000, HTTP + WebSocket" --> U
    U --- S
    S --- D
    S -- "laptop WiFi (the AP's single link): video in, control out (planned S13)" --> AP
    AP --- CAM
    AP --- RX
```

The phone and the laptop are on the same local network. The server listens on every network interface and prints the address for the phone when it starts (`lan_address()`); on the laptop itself the page is at `http://localhost:8000`. The car's own WiFi accepts one device only, so in a real race the laptop has to be on the car's WiFi and on the phone's network at the same time (a second WiFi adapter); with one adapter, the page is used in the laptop's browser. The kill path is phone → laptop → car, so the laptop also has a local kill key and a client watchdog. In video and simulation modes no car is involved and the phone (or `localhost`) is the only remote device. No internet connection is used at run time (`NFR-09`).

## Rationale

- **One process, one loop, one `CarInterface`:** the same `Pipeline` runs on recorded video, simulation and the real car (`REQ-02`), so Gate 2a and Gate 2b results carry over to the race. Simple to test and to debug (`ADR-1`, `ADR-3`).
- **Own two-mode simulator** (bypass for speed, full render for perception) instead of an external simulator such as DonkeyCar (`ADR-1`).
- **Classical OpenCV vision** instead of a segmentation network: ≤ 15 ms per 1080p frame on a laptop CPU, no training data needed, every stage inspectable (`ADR-2`).
- **FastAPI + MJPEG + WebSocket** web app: no app install, one Python stack (`ADR-3`).
- **Pure Pursuit with PD fallback** behind a trust-based selector (`ADR-4`); latency compensation built into the controller (`ADR-6`); no lap memory (`ADR-7`).
- **Slow work off the control thread:** overlay drawing, JPEG and MP4 encoding run on the output thread, so the control step stays ~10 ms (S5 measured 14/20 ms p50/p95 with inline encoding, S11 9.2/14.7 ms without).

## Requirement Allocation

| Component | Design Section | Detailed EDD | Allocated Requirements |
|-----------|----------------|--------------|------------------------|
| Video & Lane Detection | `SDD §2.1` | `EDD-Vision` | REQ-10, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, NFR-02, NFR-03 |
| Autonomous Control Loop | `SDD §2.2` | `EDD-Control` | REQ-02, REQ-07, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, NFR-01, NFR-04 |
| Video Overlay & Telemetry Recorder | `SDD §2.3` | `EDD-Telemetry` | REQ-30, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35, REQ-36, REQ-37, REQ-38, NFR-06 |
| FPV Car Simulation | `SDD §2.4` | `EDD-Sim` | REQ-40, REQ-41, REQ-42, REQ-43, REQ-44, REQ-45, REQ-46, REQ-47 |
| Training & Benchmark | `SDD §2.5` | `EDD-Sim` | REQ-50, REQ-51, REQ-52, REQ-53, REQ-54, REQ-55, REQ-56, NFR-07 |
| Website & Hardware Adapter | `SDD §2.6` | `EDD-WebApp` | REQ-01, REQ-03, REQ-04, REQ-05, REQ-11, REQ-60, REQ-61, REQ-62, REQ-63, REQ-64, REQ-65, REQ-66, REQ-67, REQ-68, REQ-69, NFR-05, NFR-08, NFR-09 |

---

<!-- ===================================================================== -->
<!-- PART B: DETAILED ENGINEERING DESIGN (EDD)                             -->
<!-- ===================================================================== -->

## Module and Class Design

### EDD-Vision: Lane Middle-Line Detector and Yellow HUD Overlay

| Module | Class | Responsibility |
|--------|-------|----------------|
| `vision/lane_detector.py` | `LaneDetector`, `DetectorConfig`, `Detection` | `detect(frame, t, prior)`: resize to 640×360, scan 14 rows below the horizon, type runs (asphalt side, red curb, solid vs dashed white), per-frame width vote, second-order DP over rows, robust polynomial fit (deg ≤ 2) of the three lines (left edge, centre, right edge). `polarity` (`light_on_dark` / `dark_on_light` / `auto`, `real.yaml: auto`) selects the dark-mat or white-paper-mat masks; `dash_chain` (paper mat) links the centre dashes on the ground |
| `vision/lane_filter.py` | `LaneFilter`, `FilterConfig` | `update(det, t)` → filtered `LaneState`; gate on jumps, hold the last estimate with decaying velocity when lines are lost, re-lock rules (`max_rejects`, `max_rejects_weak`); `prior(t)` feeds the next detection |
| `vision/lane_state.py` | `LaneState` | The shared per-frame lane record (`space` "image" or "bev") |
| `vision/camera_model.py` | `CameraModel` | Flat-ground pinhole: pitch from the horizon row (VP y 0.498 H), focal length from `hfov_deg`, height from the width model; image ↔ ground in lane widths |
| `vision/bev.py` | `BevProjector`, `SanityConfig`, `Sanity` | `from_detection` / `from_state`: BEV fit of the lane; `sanity_check`: signed normal distance of each edge to a reference curve plus width checks; failing or untestable → PD |
| `telemetry/overlay.py` | (functions) | Yellow middle line, `wheel` / `speed` HUD, demo layer (edge points, PD/PP and trust bar, sanity) |

### EDD-Control: Real-Time Autonomous and Manual Control Loop

| Module | Class | Responsibility |
|--------|-------|----------------|
| `pipeline.py` | `Pipeline`, `StepResult` | `step(frame, t)`: detector (with filter prior) → filter → BEV → selector → controller; `reset()` between runs |
| `control/pd_image.py` | `PDImageController`, `PDImageConfig`, `Command` | PD + far-row feedforward on image-space CTE; speed governor; `None` lane → (50, 0) |
| `control/pure_pursuit.py` | `PurePursuit`, `PurePursuitConfig` | Look-ahead `L_d = L0 + k_v·v` on the BEV lane, curvature speed limit with coast-down, `latency_s` pose prediction |
| `control/selector.py` | `ControllerSelector`, `SelectorConfig`, `Selection` | EMA trust of the BEV sanity check; hysteresis 0.5 / 0.7, `blend_s` 0.15 s crossfade, `min_pd_s` 0.5 s dwell; fallback to PD is immediate |
| `web/session.py` | `DriveSession` (manual part) | Joystick `wheel` / `speed` from the phone with a 0.5 s dead man; speed pad springs to 0 % |
| `car_interface.py` | `CarInterface`, `VideoFileCar` | Actuation boundary (see `EDD-WebApp`) |

### EDD-Telemetry: Frame-Synchronized Video and CSV Recorder

| Module | Class | Responsibility |
|--------|-------|----------------|
| `telemetry/recorder.py` | `RaceRecorder` | Opens the race folder; `write(frame_idx, t, wheel, speed, frame, overlay, debug)` appends one `telemetry.csv` row and one `debug.csv` row and the video frames; `close(extra)` flushes the files and writes `summary.json` |
| `run_video.py` | `drive()` | Generic loop: `CarInterface` → `Pipeline` → overlay → `RaceRecorder` (video and sim CLI runs) |
| `maps/track_map.py` | `TrackMap`, `list_maps` | Top-down track map (S13m): closed centre line with road width, start line at s = 0, tightest radius; `save` / `load` `tracks/<name>.yaml` + PNG; `project(point)` → (s, lateral); `list_maps` = the map library |
| `maps/progress.py` | `LapTracker`, `CommandLocaliser`, `MapProgress` | `LapTracker.update(t, s, exited)` → laps, s in the lap, progress, current / last / best lap time, exit voids the lap; `CommandLocaliser.update(t, wheel, speed)` → s estimate from the commands; `MapProgress.step` = one of them per control frame for `DriveSession` |
| `telemetry/overlay.py` | `draw_minimap` | Bottom-right mini-map: track, car dot and heading at s, lap / progress / lap-time panel |

### EDD-Sim: FPV Car Simulator and Benchmark Harness

| Module | Class | Responsibility |
|--------|-------|----------------|
| `sim/track_gen.py` | `Track`, `Seg`, `Obstacle` | Tracks from straights and arcs: `video`, `oval`, `s_bend`, `chicane`, `holdout`, `rand<seed>`; dashed centre, red curbs, occluders and line-coloured decoys |
| `sim/vehicle.py` | `Vehicle`, `CarParams` | Kinematic bicycle with FIFO command latency, steering deadzone, speed % → m/s curve, coast-down; parameters with ranges from `car.yaml` |
| `sim/render.py` | `FpvRenderer`, `RenderEffects` | One homography per frame through `CameraModel`; blur, gamma, gain, noise, pitch jitter, optional motion blur |
| `sim/sim_car.py` | `SimCar` | `CarInterface` on a virtual clock; processing time drawn from `noise.yaml`; `truth()` for evaluation |
| `sim/referee.py` | `Referee` | Lane exit (both front or both rear wheels over the edge line), laps, CTE |
| `sim/bypass.py`, `sim/noise_model.py` | `Bypass`, `NoiseModel` | Noisy `LaneState` without rendering: visibility Markov chain, VFR gaps, tiers, bias, `kappa_gain` |
| `training/benchmark.py` | `BenchmarkResult`, `RunSpec` | Runs tracks × seeds × car draws, mode bypass / full / both, worker pool; JSON per run + aggregate |
| `training/real_guard.py` | `GuardResult` | Check of a configuration on the real videos (design in doc 07) |

### EDD-WebApp: KISS Website Server and API

| Module | Class | Responsibility |
|--------|-------|----------------|
| `web/server.py` | `create_app()`, `run_command()` | FastAPI routes, laptop-console keys, CLI `python -m app.web.server [--source sim\|video] [--track ...] [--controller pd\|pp] [--port 8000]`; S15f: `GET /api/tracks`, `POST /api/track/<name>` (restart the simulator on another `track_gen` track without restarting the server; refused while racing, recording or killed), `GET /api/track_shape` (centre line for the mini-map), `GET /api/maps`, `GET /api/map/<name>.png` (map images in `tracks/`, name-guarded); S15i: `SourceSwitch`, `GET /api/sources`, `POST /api/source/<sim\|video\|real>[?track=][&video=]` (change the source from the page without restarting the server, see (2b')) |
| `web/session.py` | `DriveSession`, `SessionConfig`, `Status` | Modes `idle` / `manual` / `race` / `killed`; control thread (frame → joystick, pipeline or 0 % → `set_control`), output thread (overlay + `RaceRecorder` + MJPEG JPEG), watchdog thread; one lock around car calls |
| `web/static/index.html` | — | One responsive page, no build step: phone layout (≥ 360 px: video, status bar, KILL, Arm / Manual / Race / Stop / Record, telemetry deck, recordings, setup card; the page scrolls and the KILL row stays fixed at the top while it does; in Manual it becomes one fixed screen with the video, KILL, the mode buttons and two touch pads, and with the phone held sideways the video fills the screen, with see-through pads on top of it (steering under the left thumb, speed under the right one) and one row with KILL, Stop, Rec and a full-screen button) and desktop cockpit (≥ 900 px: video with a telemetry deck under it — the race HUD in one row (a `speed` dial, a steering wheel and a mini-map, see Algorithms (2b)) above race time left, laps and fps / step ms / exits / CTE; a 420 px control panel on the right — KILL + Arm, Manual / Race / Stop / Record with keycap badges, a keyboard drive card with live `W A S D` keycaps, a clickable `1`–`9` / `0` speed-cap bar and the dead-man note, a mouse-pad drawer, a recordings card with the latest recording and an "Open library" button, a setup card in the dark HUD style (simulator: track picker; real car / video: map picker; config profile + board check); a "Library" link in the status bar on every layout). Keyboard driving `W A S D` / arrows (throttle ramps to the cap at 3 % per 50 ms tick, 60 % in ~1 s, so a driver can hold a steady speed: `1`–`9` = 10–90 %, `0` = 100 %, `-` / `=` = ±5 % (5–100 %); a lower cap applies at once; `Q` = cruise: holds the cap without `W`, ended by `S`, `Q`, KILL, any dead-man event or leaving manual mode), `Space` / `Esc` = KILL (key auto-repeat ignored), `M R X E C` = Manual / Race / Stop / Arm / Record. Dead man: throttle release, window blur, hidden tab, page leave, context menu or `Cmd` send `speed` 0 % at once. KILL goes over WebSocket and HTTP. State shown: mode, link, REC, frame watchdog, lost page link, errors, race time left, laps, the `speed` dial and the steering wheel |
| `web/library.py`, `web/static/library.html` | `Library`, `LibraryError` | Race library (S15c), a page of its own at `/library` so its text fields never reach the drive page's keys (both pages share a Drive / Library top bar on the library side). Laptop: the recordings grouped by day on the left (time, race / manual, length, profile, tags, phone-video mark), the chosen one on the right; phone: the list, then one recording with a Back button. Per recording: per bundle the tags (free text, suggestions from the tags already used, filter by tag), a note, one download per file, a "logs only" zip (csv + json, built in memory) and the whole zip, a `<video>` player with HTTP Range (seeking) for the files the browser can decode, and a linked phone video (`races/*.mp4`, picker sorted by time from the bundle, offset "phone t = rec t + N s"). Tagging `best` makes an annotated local git tag `best-run-YYYYMMDD-HHMM`; pushing it is a separate button with a confirm dialog. Reads and writes only `races/web_*` folders and `races/*.mp4`; zips, video files and git are refused while racing, driving manually or recording |
| `real_car.py` | `RealCar` | **Planned (S13):** capture thread keeping only the newest frame, control channel to the car |

```mermaid
classDiagram
    class CarInterface {
        <<interface>>
        +get_frame() tuple
        +set_control(wheel float, speed float) void
        +stop() void
    }
    class VideoFileCar {
        -cap VideoCapture
        +get_frame() tuple
        +set_control(wheel float, speed float) void
        +stop() void
    }
    class SimCar {
        -vehicle Vehicle
        -renderer FpvRenderer
        -referee Referee
        +get_frame() tuple
        +set_control(wheel float, speed float) void
        +stop() void
        +truth() dict
    }
    class Pipeline {
        -detector LaneDetector
        -filter LaneFilter
        -bev BevProjector
        -selector ControllerSelector
        +step(frame ndarray, t float) StepResult
        +reset() void
    }
    class StepResult {
        +wheel float
        +speed float
        +state LaneState
        +stage_ms dict
    }
    class LaneDetector {
        -cfg DetectorConfig
        +detect(frame ndarray, t float, prior LaneState) Detection
    }
    class Detection {
        +points dict
        +state LaneState
    }
    class LaneFilter {
        -cfg FilterConfig
        +update(det Detection, t float) LaneState
        +prior(t float) LaneState
    }
    class LaneState {
        +space str
        +lateral_err float
        +heading float
        +curvature float
        +lane_width float
        +confidence float
        +tier int
    }
    class CameraModel {
        +pitch float
        +hfov_deg float
        +image_to_ground(u, v) tuple
    }
    class BevProjector {
        -camera CameraModel
        +from_detection(det Detection) LaneState
        +from_state(s LaneState) LaneState
        +sanity_check(det Detection) Sanity
    }
    class ControllerSelector {
        -cfg SelectorConfig
        -trust float
        +select(sanity Sanity, t float) Selection
    }
    class PDImageController {
        -cfg PDImageConfig
        +update(s LaneState, t float) Command
    }
    class PurePursuit {
        -cfg PurePursuitConfig
        +update(s LaneState, t float) Command
    }
    class Command {
        +wheel float
        +speed float
    }
    class RaceRecorder {
        -dir Path
        +write(frame_idx int, t float, wheel float, speed float) void
        +close(extra dict) dict
    }
    class DriveSession {
        -car CarInterface
        -pipe Pipeline
        +status Status
        +joystick(wheel float, speed float) void
        +start_race() bool
        +kill(reason str) float
        +arm() void
        +start_recording(prefix str) str
        +stop_recording() void
        +snapshot() dict
    }
    class Status {
        +mode str
        +wheel float
        +speed float
        +race_left_s float
        +laps int
        +recording str
    }
    CarInterface <|.. VideoFileCar
    CarInterface <|.. SimCar
    DriveSession "1" o-- "1" CarInterface : drives
    DriveSession "1" *-- "1" Pipeline
    DriveSession "1" *-- "1" Status
    DriveSession "1" o-- "0..1" RaceRecorder : records with
    Pipeline "1" *-- "1" LaneDetector
    Pipeline "1" *-- "1" LaneFilter
    Pipeline "1" *-- "1" BevProjector
    Pipeline "1" *-- "1" ControllerSelector
    Pipeline "1" *-- "1" PDImageController
    Pipeline "1" *-- "0..1" PurePursuit
    Pipeline ..> StepResult : returns
    BevProjector "1" *-- "1" CameraModel
    LaneDetector ..> Detection : creates
    Detection "1" *-- "1" LaneState
    LaneFilter ..> LaneState : creates
    PDImageController ..> Command : creates
    PurePursuit ..> Command : creates
```

Method names in the diagram are simplified (`update`, `select`, `image_to_ground`); the code signatures are the reference.

## Algorithms and Data Structures

**(1) Lane middle-line detection (`EDD-Vision`).** Per frame: resize to 640×360; for 14 scan rows below the horizon (rows ≥ 205), classify runs of pixels by HSV into asphalt, white line (solid or dashed by run length and gaps), red curb; build candidate (left edge, centre, right edge) triples; vote the lane width of this frame (pitch changes it by up to 40 %); a second-order dynamic programme over the rows picks one path per line, each path carrying its slope (tolerance × (1 + 0.35·|slope|), young paths pulled toward the vanishing point); fit each line robustly (consensus over all minimal subsets, deg ≤ 2). When only one edge is seen, centre points are placed one lane width along the ground normal of that edge (`_edge_centre`, `REQ-13`). The result is the image-space `LaneState`: centre line, `lateral_err` in lane widths, curvature, `confidence` (`REQ-12`, `REQ-15`, `REQ-16`). `LaneFilter` gates outliers, holds the last state when nothing is detected (`REQ-14`) and re-locks after 3 (weak) / 8 (single edge) rejects. Measured: 6.7 ms per frame at 640×360 input, 8.4 ms at 1080p (S8c); labels median 1.0 %, p95 6.1 % of the lane width (S8d) (`NFR-02`, `NFR-03`).

**(1b) White paper mat with black lines (race track, S9c / S9d).** *Polarity auto-detection:* with `polarity: auto` the detector decides once at start-up, and again after every `reset()` (also called by `Pipeline.reset`), never per frame: it takes the median V of the scan bands over the first 5 frames (dark mat ≤ 100, paper 143–233) with hysteresis 100 / 125, so feet or off-mat frames cannot flip it. In `dark_on_light` the masks are relative to the paper level (p75 band V): line paint = dark and low saturation, road = bright and low saturation, instead of the hue-based asphalt range. Edges and dashes are typed by connected components of the line mask (an edge is one long component, dashes are short ones), not by absolute dash length. The lane-width slope is not a fixed constant (paper clips measure k 1.3–1.9 vs 2.47 on the dark mat): the filter's width is fed back as a prior when the per-frame vote fails. *Ground-plane dash chaining* (`dash_chain: true`): each dash component is measured on the ground through this frame's camera (in the image a dash is foreshortened below its stroke width, so image axes are useless); `_dash_chain` links dashes from near to far when the gap is ≤ `dash_link` 1.2 lane widths and the direction agrees within 35°, starting nearest the prior in the near half of the rows; the chain's points (centroid and both ends) replace the centre points and edge-derived centre points are dropped. Measured on 5 paper clips: filtered label error median 1.8 %, p95 9.3 % (hold-out 1.2 / 6.3 %), held frames 2.9–11.5 %; `auto` picks the right polarity on all 8 videos; the dark-mat path is bit-identical (golden test, Gate 2a). Cost: detector **median 10.5 ms, p95 13.0 ms per frame on the paper mat** (848×478 clips, resize included; vs 6.7–8.4 ms on the dark mat). The two worst filtered rows (`7_0500@290` 17 %, `4_0330@290` 13 %) are filter lag on fast hairpin transitions (the detector alone is 11 % / 3 % on those frames), not a detector miss.

**(2) Overlay (`EDD-Vision`, `EDD-Telemetry`).** On a copy of the source frame: the fitted centre line in yellow (scaled from proc px to source px), edge lines thinner, and a HUD with `wheel` (e.g. "W 55 %", 50 % = straight, > 50 % = right) as a bar around a centre mark and `speed` (0–100 %) as a bar (`REQ-30`..`REQ-32`). The demo layer adds detected points, the active controller and trust bar, sanity result and, in the simulator, true CTE / speed / exits / laps.

**(2b) Race HUD on the page (`EDD-WebApp`, S15b).** Drawn only in the browser (SVG in `web/static/index.html`) from the 10 Hz status message; nothing is added to the overlay frame, the MJPEG stream, `telemetry.csv` or the recorded overlay video, so the control thread's per-frame time does not change (sim race, median `proc_ms` over 3 runs of 12 s: 9.1–9.4 ms with the HUD code, 9.4–9.6 ms without; S15f with the mini-map / pose and a 10 Hz status reader: 8.5–10.6 ms vs. 8.8–9.9 ms before, within noise). *Speed dial:* the `speed` command as a percentage of the car's 100 % on a 270° arc (there is no measured speed). Colours (S15f): blue = the current command, rising and falling with it; white mark = the page's speed cap (keys `1`–`0`); red = from the cap to 100 %, moving with the cap. The cap value is in a box at the bottom of the dial. *Steering wheel:* turns with the `wheel` command (drawn ±90° at full lock); the caption gives the front-wheel angle `(wheel − 50) / 50 · max_steer_deg` and the command, e.g. "R 12.3° · 83 %". `max_steer_deg` and the saturation knee come from configuration in the status (`Status.max_steer_deg`, `Status.steer_knee`): real car and its videos = 18.7° from `car_real.yaml` and the CH1 saturation knee from `real_car.yaml`; simulator = the simulated car's lock, no knee. The rim turns amber past the knee and red at full lock; two thin amber arcs on the outer ring (S15f) mark where that zone starts on each side, so the operator sees how much steering is left before the rim changes colour (no arcs without a knee, e.g. the simulator). *Mini-map (S15f):* simulator = the running track's centre line (`GET /api/track_shape`) with the car's true position and heading (`pose` in the status, read in the 10 Hz status push, not on the control thread); real car / recorded video = the map image picked in the setup card (`tracks/`, S13m format), without a car marker until the real-car localisation of S13m feeds the page; no map picked = an empty tile. Between status messages both dials ease toward the last command with `requestAnimationFrame` (time constant 45 ms); the numbers show the exact last command. KILL stays above the HUD on every layout. *Layout (S15g):* the deck under the video has three panels: race clock and laps on the left, the speed dial, wheel and mini-map in the centre, and the four telemetry tiles (fps, step ms, exits, CTE) on the right; on a phone the centre panel spans the width with the two data panels under it. The setup card shows the selected profile in parts: its name with a running / not-running tag, the boards it is good on, a one-line summary, the config file, the date, and the full notes folded; the running profile is also in the card header. The race library has one link only: a large card at the bottom of the control panel (pinned there on a laptop, last on a phone) with the number of recordings and the latest one. Page-only change: no new status fields, no per-frame work.

**(2b') Source switch from the page (`EDD-WebApp`, S15i).** The setup card has a Source row (Sim / Video / Real car, then Switch, which asks for confirmation); Video adds a list of recorded videos (`data/raw/*.mp4` and every race bundle's `original.mp4`, newest first), Sim uses the track list. *Design:* a switch builds a brand-new `DriveSession` (`build_session` with the server's start-up options; the running profile carries over) instead of swapping the car inside the running one, because a source brings about ten per-source settings (real-time pacing, ground truth, lap counting, pose, track picker, steering limits and knee, map progress) and a partial swap could mix them. `SourceSwitch` holds the running session; every endpoint, the WebSocket and the console kill read the session through it, so they follow a switch. *Order:* (1) refused unless Idle: not racing, driving manually, recording, killed or in a board check; one switch at a time; (2) the new session is built, not started, and sent active neutral; (3) link check: its source must deliver a frame within 4 s (real car: the laptop must be on the car WiFi), else its car is stopped and the old source keeps running, with a message such as "real refused: no frames in 4 s (laptop on the car WiFi?); still on sim"; (4) the old session is closed completely: kill (speed 0 sent), its threads joined, its car / link stopped, so no command from the old source can reach the car; (5) the new session starts in Idle and the page reloads the stream, track / map rows and profile. *KILL during a switch:* it reaches the running session and the one being started; a kill before step 4 aborts the switch, a kill during step 4 makes the new session start Killed. The control thread is unchanged (one new status field, `video`); sim race, median `proc_ms` over 3 runs of 10 s: 8.2–9.8 ms against 10.1–10.7 ms before (noise). Screenshots: `docs/assets/hud/hud_s15i_laptop_sim.png`, `hud_s15i_laptop_video_picked.png`, `hud_s15i_laptop_video.png`, `hud_s15i_phone_video_setup.png`, `hud_s15i_laptop_back_to_sim.png`.

**(2c) Track map, progress and lap count (`EDD-Telemetry`, S13m).** The real car sends no odometry and no IMU data, so a lap counter needs a map and a position estimate. *Map:* one per track, built offline from a top-down trace of the board (`app.tools.trace_track`: board photo or phone video, homography to metric top-down, dashes chained into the centre line) or from a simulator track (`app.tools.build_map`); the centre line is resampled to 1 cm steps, s = 0 is the start line and the point order is the driving direction. *Position:* in the simulator, s comes from the referee (truth). On the real car and its videos, `CommandLocaliser` integrates the sent commands through the car's identified model (`car_real_board.yaml`: speed % → m/s with latency and speed lag, wheel % → curvature `κ = −tan δ / wheelbase`). Every 0.1 m it matches the curvature steered over the last 1 m against the map's curvature (smoothed over 0.1 m, clipped at the car's tightest turn) for shifts of ±0.3 m. The car turns about 0.08 m after the drawn bend (`turn_lag_m`). When the best shift explains the steering at least 10 % better than no shift and the window contains a bend (curvature s.d. ≥ 2 m⁻¹), half the shift is applied. *Laps:* `LapTracker` unwraps s; a lap is a forward pass over s = 0; driving backwards unwinds it; an exit voids the current lap's time and keeps the last valid s (the car is put back there). Every race in the web app starts at the start line, so the tracker is reset at race start. *Measured (simulator, home board `x_home`, race profile, full render, seeds 0–8, 60 s, car speed gain drawn per seed):* lap count right in 9/9 runs (commands only, no map: 6/9); s error median 1.6–12.5 cm, max 6–21 cm; error at the end of lap 1 −6 to +13 cm (no map: −49 to +33 cm, growing to 1.5 m by lap 3). Real recordings: not yet scored. *Cost:* the match is one 61 × 50 array operation every 0.1 m of travel, run in the control thread.

**(3) Control law (`EDD-Control`).**
- *PD (image space):* `u = kp·e_near + kd·ė + kf·e_far`; `wheel = clamp(50 + 50·u, 0, 100)`. Speed: `v = v_min + (v_max − v_min) / (1 + k_curv·|κ| + k_bend·|e_far − e_near| + k_err·|e|)`, multiplied by a confidence governor (`REQ-22`, `REQ-23`). No lane estimate → `wheel` 50 %, `speed` 0 % (`REQ-24`).
- *Pure Pursuit (BEV):* look-ahead `L_d = L0 + k_v·v` from the rear axle; the car pose is first predicted forward by `latency_s` (`REQ-26`, `ADR-6`); `δ = atan(wheelbase · 2X / L_d²)`; speed = min over curvature samples ahead of `sqrt(v_curve² + 2·a_coast·d)` with `v_curve = sqrt(a_lat / κ)`, then error slow-down and confidence governor.
- *Selector:* trust = EMA of BEV sanity passes over tested frames; PP becomes active above 0.7 and is left below 0.5; switching PD → PP crossfades over 0.15 s and PD stays at least 0.5 s; a failing check switches to PD immediately (the BEV sanity fallback from the SoW).
- *Safety clamp:* every command is clamped to `0 ≤ speed ≤ 100`, `0 ≤ wheel ≤ 100` before `set_control` (`REQ-20`, `REQ-21`).
- Gains and thresholds come from YAML (`REQ-27`); the tuned set (≤ 8 parameters) is in `app/control/config/tuned.yaml` (doc 07).

**Planned, stretch:** a Pure Pursuit side offset to pass small obstacles (`REQ-44` obstacles exist in the simulator; steering around them waits for the lecturer's answer on R-10).

## Database Schema and Data Formats

**`telemetry.csv`** (To Do #9, `REQ-35`, `REQ-36`, `NFR-06`):

| Column | Type | Meaning |
|--------|------|---------|
| `time` | float, s | Capture time of this source frame, from the first frame of the race (per-frame timestamps, so variable-frame-rate sources keep their own timing) |
| `frame` | int | Source frame index, 0, 1, 2, … with no gaps |
| `wheel` | float, % | 0–100, 50 = straight, < 50 left, > 50 right |
| `speed` | float, % | 0–100 |

One row per source frame, header exactly `time,frame,wheel,speed`. In live mode (planned S13), frames dropped by the newest-frame rule still get a row with the command active at that time.

**Other files in the race bundle:**
- `original.mp4`: the unmodified source frames (a byte copy of the input file in video mode) (`REQ-33`).
- `overlay.mp4`: the frames with overlay, MP4 at the nominal frame rate (`REQ-34`); small drift against a VFR source is accepted (R-13).
- `debug.csv`: per-frame stage times (ms), CTE, curvature, confidence, tier, active controller, BEV fields (`REQ-38`).
- `debug.csv` with a track map (S13m): also `lap` (completed laps), `s_m` (m along the centre line in this lap) and `progress` (0–1). These columns are never added to `telemetry.csv`.
- `summary.json`: `frames`, `duration_s`, `fps`, `proc_ms_p50`, `proc_ms_p95`, `tier_counts`, plus run-specific fields (track, seed, laps, exits in the simulator).
- `tags.json` (web bundles, optional, S15c race library): `tags` (list of lower-case words, e.g. `best`, `exit`, `friend-track`), `note` (free text, at most 500 characters), `phone` (`file` = a phone video in `races/`, `offset_s` = phone time minus recording time, or `null`). Written by the library page only; it travels with the bundle folder.

**Track map** (`tracks/<name>.yaml` + `<name>.png`, S13m): `name`, `source` (where the geometry came from), `length_m`, `ds_m` (0.01), `road_width_m` (median / min / max), `tightest_radius_m` and `tightest_at_s_m` (curvature smoothed over `radius_smoothing_m`), `png` (`file`, `px_per_m`, `origin_m` = world (x_min, y_max) at the top-left pixel), and `points`: one `[x_m, y_m, half_width_m]` row per centre-line sample in the driving direction, the first row on the start line. The library holds the home board (`x_home`), the friend's track (`x_friend`) and the simulator tracks.

**Configuration files (YAML):** `app/vision/config/real.yaml` (camera: VP row, width model `k`, `hfov_deg`; HSV thresholds) (`REQ-17`); `app/control/config/*.yaml` (controller gains); `app/sim/config/car.yaml` (nominal value + range per car parameter); `noise.yaml`, `bypass_calib.yaml` (bypass noise and calibration). Recalibrating `real.yaml` from 30 s of real video and system-identifying `car.yaml` are designed in doc 07.

**`BenchmarkResult` JSON** (`REQ-51`, `REQ-55`): config hash, track, seed, car draw, mode, mean |CTE|, FPS, exits, laps with times, distance to the first exit, distance in 60 s.

## Sequence Diagrams for Key Flows

**(1) Autonomous 1-minute race: frame → lane → command → overlay and CSV.**

```mermaid
sequenceDiagram
    participant Ph as Phone
    participant Srv as FastAPI server
    participant DS as DriveSession (control thread)
    participant Car as CarInterface
    participant P as Pipeline
    participant Out as Output thread
    participant Rec as RaceRecorder
    Ph->>Srv: POST /api/race
    Srv->>DS: start_race()
    DS->>Rec: start_recording("race")
    loop every frame until 60 s
        DS->>Car: get_frame()
        Car-->>DS: frame, t, index
        DS->>P: step(frame, t)
        P->>P: detect, filter, BEV, select, control
        P-->>DS: StepResult(wheel, speed)
        DS->>Car: set_control(wheel, speed)
        DS->>Out: frame + StepResult
        Out->>Rec: write(index, t, wheel, speed, overlay)
        Out-->>Ph: overlay JPEG on /video.mjpg
    end
    DS->>Car: set_control(wheel, 0)
    DS->>Rec: close()
    DS-->>Ph: status mode idle via /ws
```

**(2) Manual driving, recording and kill from the phone.**

```mermaid
sequenceDiagram
    participant Ph as Phone
    participant Srv as FastAPI server
    participant DS as DriveSession
    participant Car as CarInterface
    Ph->>Srv: POST /api/manual
    Srv->>DS: manual()
    Ph->>Srv: POST /api/record
    Srv->>DS: start_recording("manual")
    loop while driving (messages at least every 0.5 s)
        Ph->>Srv: WebSocket joystick {wheel, speed}
        Srv->>DS: joystick(wheel, speed)
        DS->>Car: set_control(wheel, speed) on the next frame
    end
    Ph->>Srv: POST /api/kill (or WebSocket kill)
    Srv->>DS: kill("button")
    DS->>Car: set_control(wheel, 0) from the caller thread
    DS->>DS: mode = killed, close bundle
    Srv-->>Ph: last_kill_ms
    Ph->>Srv: GET /api/bundle/{name}
    Srv-->>Ph: zip of the race bundle
```

## Error Handling and Edge Cases

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Manual: manual
    Manual --> Idle: idle
    Idle --> Race: race (Start race)
    Manual --> Race: race (Start race)
    state Race {
        [*] --> Tracking
        Tracking --> LaneLost: no lane estimate
        LaneLost --> Tracking: lane found again
        Tracking --> FrameStall: no new frame for 500 ms
        LaneLost --> FrameStall: no new frame for 500 ms
        FrameStall --> Tracking: frames resume
    }
    Race --> Idle: 60 s elapsed or Stop
    Idle --> Killed: kill
    Manual --> Killed: kill, or no page message for 1 s
    Race --> Killed: kill
    Killed --> Idle: arm
```

In `LaneLost` the filter holds the last estimate first and the controller commands `wheel` 50 %, `speed` 0 % once no estimate is left; in `FrameStall` the watchdog thread re-sends `speed` 0 % every 50 ms in every mode (in `Killed` and `Idle` as active neutral, `wheel` 50 %), because without frames the control thread sends nothing. `Killed` is latched: only `arm` leaves it. A page that stays silent for 1 s kills `Manual` (the phone is the driver), but in `Race` it only sets `client_ok` false and the page shows "phone link lost": the race is autonomous (SRS constraint: no human in the loop), it ends by itself after 60 s (`REQ-03`), and the laptop key or any other open page can still kill it, so a phone screen that sleeps does not throw the race away. `--race-client-watchdog` makes a silent page kill a race too.

```mermaid
stateDiagram-v2
    [*] --> PD
    PD --> Blend: trust > 0.7 and PD held 0.5 s
    Blend --> PP: 0.15 s crossfade done
    PP --> PD: sanity fails or trust < 0.5
    Blend --> PD: sanity fails
```

Second diagram: controller selection inside `Pipeline` (`ControllerSelector`).

| Edge case | Detection | Response |
|-----------|-----------|----------|
| Emergency stop (phone button, WebSocket, laptop key) | `kill()` | Latch set first, then `speed` 0 % sent at once from the caller's thread; while latched every send is forced to `wheel` 50 % / `speed` 0 %, so a control step already in flight cannot overwrite it; stop race, close bundle; WebSocket commands run in a worker thread, so a blocked command never stalls `POST /api/kill`; measured 0.01–0.03 ms server side, ~1 ms WebSocket round trip (`REQ-04`, `NFR-05`) |
| Phone disconnects or its screen sleeps | No page message for 1 s | Manual: kill (client watchdog). Race: `client_ok` false, race continues to its 60 s end; laptop key / other page can kill (`--race-client-watchdog` kills) |
| Manual joystick released / stale | No joystick update for 0.5 s; pad springs to 0 | `speed` 0 % (dead man) |
| Desktop keys released (`W` while not in cruise), `S` pressed, window blurred, tab hidden or context menu opened | Page `keyup` / `blur` / `visibilitychange` / `pagehide` / `contextmenu` / `Cmd` keydown / pad `pointercancel` | Page sends `speed` 0 % at once (measured 14–42 ms to the car in headless Edge, status poll included) |
| WebSocket reconnect storm, malformed or NaN message | Server ignores the message; each socket has its own status task | Link and race unaffected; NaN / inf never reach the car |
| Corrupt frame, decode error or pipeline exception | Control step guard | `speed` 0 % for that frame, `errors` + 1, pipeline reset before the next frame; a bad frame does not reset the 500 ms frame watchdog |
| Rapid Start / Stop / Kill / Arm | Commands from any thread; pipeline reset deferred to the control thread | No thread dies; every bundle is closed; names unique within one second |
| Camera stalls | No new frame for 500 ms | `speed` 0 %, resume on frames (`REQ-05`) |
| 60 s race timer | `race_left_s` reaches 0 | `speed` 0 %, mode `idle`, bundle closed (`REQ-03`) |
| No lane line detected | Detector returns no state | Filter holds and extrapolates with decaying velocity; after that `wheel` 50 %, `speed` 0 % (`REQ-14`, `REQ-24`) |
| One edge only, or a dash read as an edge | Filter gate, re-lock after 3 / 8 rejects | Centre from one edge along its normal (`REQ-13`) |
| BEV geometry implausible (bends, pitch) | Sanity check fails | Immediate PD fallback |
| End of recorded video / sim stream | `get_frame()` returns `None` | Close bundle; in the web app the source is recreated and the pipeline reset |
| Live stream lag (planned S13) | Frame age, sequence gaps | Newest frame only, older frames dropped (`REQ-11`) |
| Lane exit in the simulator | `Referee` | Counted, car put back on the centre line, run continues |

## Configuration and Performance Budget

Budget per frame for ≥ 20 FPS (`NFR-01`: 95 % of frames within 50 ms, overlay encoding excluded). Measured values are from S8c, S11 and the S13 hardware notes.

| Stage | Thread | Budget (ms) | Measured (ms) |
|-------|--------|-------------|---------------|
| Frame acquisition + H.265 decode | capture (live) | 8 | 0.8 (848×478) – 3.4 (1080p) software decode on recordings; live **planned (S13a)** |
| Resize + lane detection | control | 15 | Dark mat: 6.7 (640×360), 8.4 (1080p) median (S8c). **Paper mat (race track, 848×478 clips, resize included): median 10.5, p95 13.0** with `dark_on_light` masks + ground-plane dash chaining (S9d; was 10.8 / 13.7 before the hardening pass removed a duplicate HSV conversion and the full-image dash mask, same detections); polarity auto-detection runs only on the first 5 frames after start / reset, ~0 per frame (`NFR-02`) |
| Filter + BEV + sanity | control | 4 | ~1.8 |
| Controller + selector | control | 1 | < 0.5 |
| `set_control` (actuation send) | control | 2 | sim: in-process; live **planned (S13)** |
| **Control step total** | control | **30** | **p50 9.2, p95 14.7** (web app, sim, S11) |
| Overlay + JPEG + MP4 + CSV write | output (separate thread, S11) | 20 (not in `NFR-01`) | Off the control thread: S5 measured p50/p95 14/20 ms with inline encoding, S11 9.2/14.7 ms with the output thread; 24.8–25.6 FPS sustained |
| Frame watchdog (500 ms), client watchdog (1 s), dead man (0.5 s) | watchdog (separate thread, S11) | — (not in the control path) | Checks timestamps only; kill sends `speed` 0 % from the caller's thread in 0.01–0.03 ms |
| Margin | — | 20 | With the paper-mat detector the control step is expected near 15 / 20 ms p50 / p95; still inside 50 ms |

The end-to-end latency from the camera to the wheels (expected 150–300 ms on the real car) is compensated by `latency_s` in Pure Pursuit and modelled in the simulator as 100 ms FIFO latency (`REQ-46`); its real value comes from S13a.

Main configuration knobs: `real.yaml` (camera, thresholds, `polarity: auto`, `dash_chain`), `DetectorConfig`, `FilterConfig` (`max_rejects`, gate), `SanityConfig` (angle 0.15, width change 0.2), `SelectorConfig` (0.5 / 0.7, `blend_s`, `min_pd_s`), `PDImageConfig`, `PurePursuitConfig` (`L0`, `k_v`, `a_lat`, `latency_s`), `SessionConfig` (watchdogs, port).

## Alternatives Considered and Trade-Offs

| Decision | Chosen | Alternatives | Trade-off |
|----------|--------|--------------|-----------|
| Lane detection | Classical HSV run typing + DP + robust fit (`ADR-2`) | Hough / sliding window; CNN segmentation | Fast on CPU and explainable; needs hand rules for curbs, dashes and one-edge frames (S4b, S8b, S8d) and a second mask set for the white paper mat (S9c / S9d, +3–5 ms) |
| Control | Pure Pursuit with PD fallback (`ADR-4`) | PD only; MPC; end-to-end RL | PP drives further (80 m vs 52 m in 60 s, S8) but depends on BEV geometry, so PD stays as fallback; MPC/RL need an accurate model and much training |
| Latency | Pose prediction inside the controller (`ADR-6`) | Slower driving only | Allows higher speed; depends on the measured latency |
| Simulator | Own bypass + full render (`ADR-1`) | DonkeyCar / Gym | Matches the camera and mat; less physics fidelity |
| Web stack | FastAPI + MJPEG + WebSocket (`ADR-3`) | WebRTC; native app | Simple, no install; MJPEG uses more bandwidth (640 px, quality 70) |
| Frame handling | Newest frame only (planned S13) | Queue every frame | Lower lag; dropped frames still get CSV rows |
| Lap memory | None (`ADR-7`) | Learn the track on lap 1 | Generalises to any track; gives up lap-2 speed gains |

## Testing and Rollout Plan

**Web app API:**

| Method | Path | Purpose | Requirements |
|--------|------|---------|--------------|
| GET | `/` | Drive page (`index.html`) | REQ-60, REQ-64 |
| GET | `/api/status` | `Status` snapshot: mode, `t`, `frame`, `wheel`, `speed`, `race_left_s`, `laps`, `lap_counting`, `recording`, watchdog, `client_ok`, `last_kill_ms`, `errors`, `fps`, `proc_ms` | REQ-68, REQ-69 |
| POST | `/api/manual` | Enter manual driving | REQ-61 |
| POST | `/api/idle` | Leave manual / stop a race (speed 0 %) | REQ-63 |
| POST | `/api/race` | Start a 60 s autonomous race (records a `race_*` bundle) | REQ-62, NFR-08 |
| POST | `/api/kill` | Emergency stop, latched | REQ-04, NFR-05 |
| POST | `/api/arm` | Leave `killed` | REQ-04 |
| POST | `/api/record`, `/api/stop_record` | Start / close a race bundle | REQ-66, REQ-67 |
| GET | `/api/bundles`, `/api/bundle/{name}` | List bundles; download one as zip (refused while racing, driving or recording) | REQ-37 |
| GET | `/library`, `/api/library` | Race library page; bundles with tags, note, phone link, files (size, video codec) and the tags in use (S15c) | — (race library tooling) |
| GET | `/api/bundle/{name}/file/{file}`, `/api/bundle/{name}/logs` | One file of a bundle (HTTP Range; `?dl=1` = download); the csv + json files as one zip. `{file}` must be a file directly inside a `web_*` folder, otherwise 404 | — (race library tooling) |
| POST | `/api/bundle/{name}/meta` | Set tags / note / phone link (`tags.json`); adding `best` makes the local git tag | — (race library tooling) |
| GET | `/api/phone_videos?bundle=`, `/api/phone/{file}` | Phone videos in `races/`, closest in time first; one phone video (HTTP Range) | — (race library tooling) |
| POST | `/api/git/push/{tag}` | Push one `best-run-*` tag to `origin` (the page asks first) | — (race library tooling) |
| GET | `/video.mjpg` | Live overlay, `multipart/x-mixed-replace` JPEG stream | REQ-65 |
| WebSocket | `/ws` | Phone → server: joystick `{wheel, speed}`, commands, heartbeat; server → phone: status every 0.1 s | REQ-61, NFR-05 |

The lap count on the phone (`REQ-69`): `DriveSession` takes an optional `lap_count` callback (the simulator `Referee` total), stores the total at the race's first frame and shows the difference as `laps` in the status; a source without lap counting (recorded video, the real car) sets `lap_counting` false and the page shows `N/A`.

**Hardware adapter (planned S13):** `RealCar(CarInterface)` with the protocol found in S13a (video URL / transport, control packet, send rate, keepalive, failsafe).

**Testing:** pytest unit and integration tests per component (`app/tests/`, 231 tests after the hardening pass): detector golden output and hand-label accuracy (image and BEV), filter and selector rules, controllers, recorder CSV format, simulator (tracks, vehicle, referee, bypass), web session (kill latency, watchdogs, race timer, lap count, reconnect and command storms, corrupt frames, pipeline errors, clean shutdown, page layout and keyboard safety). Test cases `TC-001`..`TC-044` for every REQ and NFR are in [08-STP-STD.md](08-STP-STD.md).

**Rollout:** (1) recorded video → Gate 2a (done, S5); (2) simulator → Gate 2b (done, S8); (3) tuning on the simulator (S9); (4) web app on the simulator (done, S11), then from a phone on the same network; (5) `RealCar` with wheels off the ground, kill test first (S13); (6) slow laps on the mat, then speed up with the tuned parameters; (7) race.
