# Initial Concept Brainstorm & Red-Team Review — Ex4: The Amazing Race

| Field | Value |
|---|---|
| Document type | Pre-project concept record (input to the SoW, the simulation review and the design) |
| Status | Reviewed — the outcome is summarised in [Red-Team Outcome](#5-red-team-outcome) |
| Source | Brainstorming session with an AI assistant (Gemini), then a red-team review with Claude Code |
| Date | 2026-11-30 |
| Execution plan | [.claude/sessions/PLAN.md](../.claude/sessions/PLAN.md) |

This record keeps the first technical concept for the project and how it was reviewed. It is not one of the lecturer's documents in the chain ([docs/README.md](README.md)). Its conclusions feed into the formal documents, mainly [05-simulation-review.md](05-simulation-review.md) (decisions and Sim-to-Real risks), [06-control-and-overlay-design.md](06-control-and-overlay-design.md) and [07-training-and-benchmark.md](07-training-and-benchmark.md).

## 1. Objective

> *Given a video feed from an FPV RC car, design a real-time control loop allowing the RC car to perform as many racing loops as possible in 1 minute (without getting out of the lane).*  — Ex4 assignment brief

**Performance goal.** The aim is not only a car that stays in the lane, but the best lap count we can reach. The expected baseline in the class is basic OpenCV lane detection with a plain PID controller. To do better, we have to find failure modes early and design for speed from the start: optimisation, low latency, and a good racing line.

## 2. Facts and Constraints

| Topic | Fact / constraint |
|---|---|
| Track markings | A center line and two outer boundary lines (left and right). |
| Track variability | The track is fixed in the early stage. In the final race it may be different or have small obstacles, and it may change before then too. |
| Available input | A real FPV sample video recorded from the RC car on the track. |
| Runtime hardware | A Windows 11 laptop (CPU + integrated GPU, no dedicated GPU). High FPS and low end-to-end latency are critical, so heavy neural networks are out. |
| Vehicle | A fixed, known RC car. The control interface is `wheel` % (50% = straight) and `speed` % (0–100%). The connection details (camera link, command channel) are still to be confirmed with the lecturer. |
| Architecture | Driving logic must be fully decoupled from hardware I/O. |

## 3. Initial Concept

### 3.1 Simulation and testing strategy (two environments)
- **Closed loop (motion, control, speed, lap time):** `gym-donkeycar`. It is light on the CPU, has a low FPV camera angle, and reports cross-track error, lap time and lane-exit telemetry. Rejected candidates and why: Webots (high setup cost), CARLA / AirSim (too heavy without a GPU), F1TENTH (LiDAR-based), Gymnasium `CarRacing` (top-down view).
- **Open loop (computer vision):** the real FPV video through `cv2.VideoCapture`, to tune lane perception under real lighting, reflections and motion blur, with a debug HUD.

### 3.2 Decoupled three-layer architecture
1. **Perception:** an RGB frame → a normalised lane state (near/far error, edge margins, lane width, confidence). One small configuration file for the simulator and one for the real car.
2. **Control:** lane state + `dt` → `(wheel, speed)`. Identical in the simulator and on the car.
3. **Hardware adapter (`CarInterface`):** `get_frame()`, `set_control(wheel, speed)`. The simulator adapter injects real-world imperfections: a 2–3 frame latency buffer and brightness / blur noise.

### 3.3 Control strategy: dual-lookahead PID
- Pure Pursuit was set aside at first because it needs geometric camera calibration (bird's-eye view) and tends to cut corners at speed.
- A **near scanline** feeds a PID controller, with a small clamped integral term against steering trim. A **far scanline** gives feed-forward for early turn-in and drives an adaptive speed.

### 3.4 Using all three lines
1. **Four-level fallback:** all three lines visible → center line missing (use the boundary midpoint) → one boundary missing (center line + the visible boundary) → only one boundary visible (offset by half the last measured lane width).
2. **Safety zones:** gentle corrections in the middle of the lane; strong corrections and a speed cut near an edge.
3. **Apex shifting:** move the target point toward the inside of the turn, inside a safety margin.
4. **Adaptive speed profile:** full speed on straights, slow down before a turn, full speed again on the exit.

### 3.5 Proposed build order
1. A reliable three-line fallback + center-line PID + adaptive speed.
2. Safety zones and a higher base speed.
3. Apex shifting.

## 4. Questions Raised for Review

1. **Video facts:** resolution, real FPS, the colour ranges of the lines and the floor, the ROI and the horizon, lane width at different heights, and visual traps in the footage.
2. **Perception:** where do two scanlines fail (sharp turns, dashed lines, lens distortion)? Are bird's-eye view, sliding windows or curve fitting better?
3. **Classical vs hybrid:** is pure OpenCV enough, or would a Kalman filter or a small model add a clear gain without hurting FPS?
4. **Sim-to-Real:** what is most likely to make the car fail in the move from the simulator to the real car (camera latency, stale capture buffers, steering deadzone, battery sag, inertia)?
5. **Unconventional ideas**, ranked by lap-time gain against risk: learning the track on lap 1, latency compensation by state prediction, a zero-latency capture pipeline, active braking pulses, automatic headless tuning.

## 5. Red-Team Outcome

| Item | Decision | Reason |
|---|---|---|
| Three-layer architecture, `CarInterface` | **Keep** | It lets the same controller run in the simulator, on video and on the car. |
| Open-loop testing on the real video | **Keep** | Measurable against hand-labelled frames (ground truth). |
| Latency and noise injection in the simulator | **Keep** | Extended with a vehicle model (bicycle model, deadzone, coast-down). |
| Three-line fallback + confidence | **Keep** | Extended: speed is also scaled by perception confidence. |
| Two scanlines | **Modify** | Fit a degree-2 polynomial to 6–10 rows per line; near/far values and the overlay polyline both come from the fit. |
| PID in image space | **Modify** | It is the first deliverable (Preliminary Gate 2a) and stays as the fallback. Pure Pursuit on bird's-eye-view points comes later, with a physical speed profile (`v_max = sqrt(a_lat / κ)`). |
| `gym-donkeycar` as the main simulator | **Modify** | Its own lightweight simulator becomes the main one. It has a fast mode that skips rendering for tuning and a full-render mode for validation. `gym-donkeycar` stays as a secondary check. |
| Automatic tuning (Optuna) | **Keep, refined** | At most 8 parameters. The objective is distance driven until the first lane exit, capped at 60 s, taken at the 10th percentile across random tracks and seeds. |
| Active braking pulse | **Drop** | The assignment does not need reverse, and the `speed` command starts at 0%. Slowing down is coasting only, so coast-down is measured and modelled. |
| Apex shifting, lap-1 track memory | **Defer** | Only after the real car's latency and dynamics are measured, and with a timebox. |
| Small neural model | **Drop for now** | Classical OpenCV + a filter is enough and easier to justify. |
| Latency compensation, newest-frame capture | **Keep** | Built in from the start, and turned on once latency is measured on the car. |

The detailed decisions, their reasoning and the alternatives will be written up in [05-simulation-review.md](05-simulation-review.md) as the related work is done.
