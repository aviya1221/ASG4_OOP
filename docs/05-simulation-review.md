<!--
LECTURER GUIDELINES: SIMULATION TECHNICAL REVIEW & SELECTION (lecture 03a, slides 6, 8, 12, 13; lecture 02a, slides 12, 21)
(Hidden on GitHub, visible when editing.)

Assignment steps 3 & 4:
3. "Perform a short technical review on related simulations."
4. "Find or construct your optimal simulation (should be as close as possible
   to the real video and control nature of the RC mini car)."
Preliminary Gate 2b:
"Find (or construct) a related simulation for an FPV car simulation: demonstrate
your control solution on the simulation, and make sure the simulation is as
close as possible to the physical video (fpv car)."

From the lecturer's slides:
- PDR review package (lecture 03a, slide 6):
  - Key technology choices, backed by spikes or prototypes
  - Alternatives considered and why rejected
  - Initial risk register
- PDR vs CDR (lecture 03a, slide 8): at the PDR stage, prototypes are
  "spikes that reduce technical risk".
- Docs as code (lecture 02a, slide 21): "Record decisions: short Architecture
  Decision Records (ADR-n) for each major choice."

FOR OUR PROJECT (Ex4: The Amazing Race)
Evaluate candidate FPV car simulation approaches against how closely they match
the physical mini RC car's low-angle FPV video feed and `<wheel, speed>`
control interface (based on `naomital/my-car-control`), run hands-on spikes,
record ADR-1..n under `## Decisions`, and document Sim-to-Real risks (`R-1..n`).
-->

# Technical Review of Related Simulations & Optimal Simulation Selection

## Evaluation Criteria

Each candidate is scored against what the physical car gives us: a low FPV camera, a `<wheel %, speed %>` control link, and a race on a track we have not seen.

| ID | Criterion | How it is judged | Target |
|---|---|---|---|
| C1 | FPV view fidelity | Camera height, pitch and field of view; mat and line look; blur and sensor noise, compared with the sample videos ([video report](assets/video_report.md)) | The real detector runs unchanged on the simulated frames (`REQ-40`) |
| C2 | Control fidelity | Same `<wheel, speed>` 0–100% meaning, steering deadzone, speed curve, coast-down, injected latency | Same `CarInterface` as the real car; 100 ms latency (`REQ-41`, `REQ-42`, `REQ-46`) |
| C3 | Real-time frame rate | Closed-loop FPS with the full perception and control pipeline | >= 20 FPS (`D-1`, `NFR-01`) |
| C4 | Tuning throughput | Simulated seconds per wall-clock second on one CPU core | >= 100x real time for the tuner (`R-7`) |
| C5 | Track customization | Procedural tracks from a seed, hold-out set, obstacles | New track per seed (`REQ-43`, `REQ-44`, `R-3`, `R-11`) |
| C6 | Referee | Lane exits and laps measured from ground truth, not from perception | Exit and lap counts per run (`REQ-45`, `REQ-47`) |
| C7 | KISS setup | Install steps, extra binaries, GPU, OS support | One `pip install -r requirements.txt` on Windows, no GPU (`NFR-09`) |

## Candidate Simulations

1. **DonkeyCar simulator (gym-donkeycar, Unity).** The closest off-the-shelf match: a small RC car with a front camera, built for lane-keeping and behaviour cloning. It is a separate Unity binary driven over a socket, with its own tracks and textures.
2. **CARLA and AirSim (Unreal).** Photorealistic full-size car simulators with rich sensors. They need a strong GPU and a large install, and model road cars, not a camera a few centimetres above a mat.
3. **Webots and Gazebo.** General robotics simulators with ROS support. Good physics, but the camera and the mat would have to be modelled from scratch, and the toolchain is heavy for a single small car.
4. **Own two-mode simulator (Python, OpenCV).** A top-down texture of a generated track, warped to the FPV view through the same camera model as the detector, plus a kinematic bicycle car with a latency FIFO. A second mode (bypass) skips the image and emits the lane state the detector would report, for fast tuning.

## Spikes

| Spike | What was tested | Finding | Evidence |
|---|---|---|---|
| Sample video analysis (S1) | Resolution, frame timing, colour ranges, vanishing point, lane width per image row on the 3 sample videos | Variable frame rate (mean 25 fps, frame steps 33–188 ms); vanishing point at 0.498 H, stable across videos; lane width = 2.47 (y - y_vp) px; only ~50% of frames show both lines, 11–14% show none. These numbers set the camera model and the noise model. | [video report](assets/video_report.md), `app/vision/config/real.yaml` |
| Bypass mode (S6) | Kinematic car + lane-state emitter with noise, frame gaps and line dropouts fitted from the Gate 2a `debug.csv` | 110–150x real time on one core (5 tracks x 3 seeds x 60 s in 7–8 s); untuned PD: 0 exits on all 5 tracks with the nominal car | `app/sim/bypass.py`, `app/sim/config/noise.yaml` |
| Camera model and BEV (S7) | Flat-ground pinhole camera from the measured horizon row; detector points projected to the ground | Hand-labelled frames through the BEV path: p95 error 6.9% of the lane width pooled; FOV is a guess (120°) | `app/vision/camera_model.py`, `app/vision/bev.py` |
| Full render, Gate 2b (S8) | FPV frames by one homography per frame + blur, gamma, gain, noise and pitch jitter; full detector and controller in the loop with 100 ms latency | Render 1.7 ms per frame; PD 0 exits on video, oval, s_bend, chicane and hold-out tracks; bypass-vs-full p10 gap +29% before and +6.0% after calibrating the bypass | `races/sim_gate2b`, `races/sim_*` |
| Perception against ground truth (S8b, S8d) | Detector output on rendered frames compared with the true lane projected through the renderer's camera | After the detector fixes: 0 lane exits in 50 of 50 runs (5 tracks x 5 seeds x PD and Pure Pursuit) | `races/eval_sim/s8d_before_after.md` |
| Speed and demo (S8c) | Detector speed-up and real-time multiplier; live view and recordings | Detector 10.9 -> 6.7 ms per frame; full render 1.4–3.0x real time per core on the shared laptop; Gate 2b re-run 25/25 clean in both modes, gap -0.7% | `races/sim_chicane_s2`, `races/sim_oval_pp`, `races/sim_video_pp` |
| DonkeyCar | Planned half-day install and drive spike | **Not run.** The first install attempt was blocked on the development machine. We did not pursue it further, as a deliberate trade-off: our own simulator had already passed Gate 2b, and its spikes answered the questions a DonkeyCar spike would ask. DonkeyCar stays the fallback, and the decision rests on a desk review (see `ADR-1`). | none |
| Car control (`naomital/my-car-control`) | Video and control protocol of the physical car | Not run yet. This is a hardware spike, not a simulator candidate: it needs the physical car and does not affect the simulator choice. Planned as the real-car investigation in milestone `M2`. | none |

## Comparison Table

Scores: ++ strong, + adequate, - weak, -- missing or very costly. DonkeyCar, CARLA/AirSim and Webots/Gazebo are scored from a desk review; the own simulator from the spikes above.

| Criterion | DonkeyCar (Unity) | CARLA / AirSim | Webots / Gazebo | Own two-mode simulator |
|---|---|---|---|---|
| C1 FPV view fidelity | + small-car camera, but its own tracks and textures; a matching mat means building Unity scenes | - road-car scenes; camera height and mat would need custom assets | - mat and camera modelled from scratch | ++ same `CameraModel` as the detector, noise fitted to the sample videos; FOV still a guess |
| C2 Control fidelity | + steering and throttle; no direct hook for our measured latency and frame-time noise | + full vehicle dynamics, but of a road car | + physics engine; car model to be built | ++ same `CarInterface`, `<wheel, speed>` 0–100%, deadzone, speed curve, FIFO latency |
| C3 Real-time FPS | + real time, GPU helps | - heavy GPU load | + real time | ++ 25 fps paced live view; render 1.7 ms per frame |
| C4 Tuning throughput | - real time only, cannot run the detector faster | -- | - | ++ bypass 110–150x real time; full render 1.4–3x per core for the top-k check |
| C5 Track customization | + track editor, not seed-based | - map editing tools | + world files | ++ track per seed, fixed set, hold-out, occluders and line-coloured decoys |
| C6 Referee | + cross-track error from the sim | + | + | ++ exits (both front or both rear wheels over the edge line) and laps from ground truth |
| C7 KISS setup | - separate binary + socket bridge | -- large install, GPU | - large install, ROS toolchain | ++ pure Python, in `requirements.txt` |

**Result:** the own two-mode simulator is the only candidate that runs our real detector on frames that look like the car's camera and also tunes at more than 100x real time. DonkeyCar is the strongest off-the-shelf option and is kept as the fallback if the physical car shows a gap our renderer cannot model (`ADR-1`).

## Decisions

### ADR-1: Optimal FPV Car Simulation Architecture

**Status.** Accepted (S8, closed in S8c).

**Context.** The simulator has to look like the real car's camera: a low FPV view of a dark mat with white edge lines, a dashed centre line and red/white curbs (the sample videos; the race mat was later confirmed as a white mat with black lines, `R-14`), at a variable frame rate, with lens blur and sensor noise. It has to take the real control interface, `<wheel %, speed %>`, through about 100 ms of latency. It also has to generate new tracks for the hold-out set (`R-3`, `R-11`), and run fast enough to tune controllers on thousands of runs (`R-7`).

**Decision.** We built our own two-mode simulator in Python, sharing code with the real pipeline:

- **Full render** (`app/sim/render.py`, `app/sim/sim_car.py`). Each frame is one homography of a top-down track texture, made through the same `CameraModel` the detector uses. Then blur, gamma, gain, sensor noise and pitch jitter fitted to the sample videos (`app/sim/config/noise.yaml`). `SimCar` implements the same `CarInterface` as the video player and the real car. So the full detector, filter and controller run unchanged, and recordings have the same `original.mp4` / `overlay.mp4` / `telemetry.csv` bundle.
- **Bypass** (`app/sim/bypass.py`). No image: it emits the lane state the detector would report for the car's pose, with the detector's measured flattening of bends (`app/sim/calibrate_bypass.py`). It runs more than 100x real time, which makes it the tuning mode.
- **Car model** (`app/sim/vehicle.py`). A kinematic bicycle with an actuator FIFO for latency, steering and speed limits from `car.yaml`, and per-run random draws within the expected range of the real car (`R-5`).

**Alternatives rejected.**

- **DonkeyCar simulator (gym-donkeycar, Unity).** Desk review only. The first install attempt was blocked on the development machine, and we chose not to pursue the spike once our own simulator had passed Gate 2b. Rejected for four reasons: (1) its camera, tracks and textures are its own, and matching our low FPV view, mat colours and curbs would mean building Unity scenes; (2) there is no direct way to inject our measured latency and frame-time noise; (3) a separate binary plus a socket bridge breaks the KISS, one-`pip install` setup; (4) it cannot run our real detector at more than 100x real time for tuning. If the physical car shows a sim-to-real gap that our renderer cannot model, a spike would reopen this decision.
- **CARLA, AirSim, Webots, Gazebo.** Full-size cars or robotics stacks with GPU and installation cost far above what one small FPV car needs. None models our camera or mat out of the box.

**Consequences.**

- Gate 2b passed on this simulator (S8). After the detector fixes (S8b, S8d), the full-render evaluation gives 0 lane exits in 50 of 50 runs (5 tracks x 5 seeds x PD and Pure Pursuit, 100 ms latency).
- The bypass stays within 15% of full render on the p10 distance score (`R-12`). Every tuned result is rechecked in full render.
- Speed (S8c): the detector speed-up made full render about 1.6x faster per frame. Full render reaches 1.4–3x real time per core, below the original 10x target. That target was dropped: tuning runs on the bypass (110–150x), and full render is only used for the top-k check and recordings, where a few times real time per core is enough.
- **Residual risks:**
  - The renderer is flat-ground, with a guessed camera FOV and no lens distortion or camera roll (`R-1`), until the camera is calibrated on the physical car.
  - The car model is kinematic and its ranges are guesses until measured (`R-5`).
  - Real latency may be higher than 100 ms (`R-2`).
  - The renderer models neither classroom lighting and reflections (`R-4`) nor obstacles (`R-10`).
  - The race mat is white with black lines, while the renderer draws the sample video's dark mat (`R-14`).

### ADR-2: Vision and Real-Time Overlay Stack

**Status.** Accepted (S4, S7).

**Context.** The detector must run within 15 ms per frame on a laptop CPU (`NFR-02`), work with only one line visible in about half of the frames, and feed both an image-space and a ground-plane controller. No labelled training set exists.

**Decision.** Classic OpenCV: colour masks and scan rows find line points in the image, a robust polynomial fit gives the lane in image space, and the same points are projected to a bird's-eye view (BEV) through `CameraModel` and fitted there. A lane filter holds the last estimate through dropouts. The overlay draws on the original frame on its own thread.

**Alternatives rejected.** Full-image BEV warp and sliding windows (slower and blurs far rows); a neural network (no labelled data and no GPU on the car laptop).

**Consequences.** Detector 6.7 ms per frame (S8c). The FOV and lens distortion are guesses until the camera is calibrated (`R-1`). Colour thresholds depend on the mat (`R-4`, `R-14`).

### ADR-3: KISS Website and Telemetry Recording Stack

**Status.** Accepted (S5, S11).

**Context.** The website must work on a phone: drive the car, start a 60 s race, stop it within 200 ms (`NFR-05`) and download the race bundle, with no app install.

**Decision.** FastAPI on the laptop serves one page for mouse, keyboard and touch; video goes to the browser as MJPEG, joystick and commands come back over a WebSocket. The recorder writes `original.mp4`, `overlay.mp4` and `telemetry.csv` (`time,frame,wheel,speed`, one row per source frame).

**Alternatives rejected.** A native phone app (install and build cost); WebRTC video (more setup for one local link); polling HTTP for commands (higher latency for the kill button).

**Consequences.** Kill reaches the car loop in under 1 ms server-side. The car's WiFi allows one link, so the laptop uses it, and the phone reaches the laptop over a network that both share. There is no authentication; the API is for a local link only.

### ADR-4: Controllers: Pure Pursuit with PD Fallback

**Status.** Accepted (S5, S7, S9).

**Context.** The Gate needed a controller that works without a calibrated camera; the race rewards distance and laps.

**Decision.** Two controllers share one pipeline. PD in image space needs no camera calibration and was used for Gate 2a and 2b. Pure Pursuit in the BEV, with a curvature speed profile and a confidence governor, drives faster. A selector uses Pure Pursuit while the BEV sanity check passes and falls back to PD when it fails, with a short crossfade.

**Alternatives rejected.** Stanley (needs a reliable heading from a single low camera); PD only (slower on bends: 52 m against 80 m in 60 s on the sim video track, S8).

**Consequences.** Both controllers are tuned (`tuned.yaml`). Pure Pursuit depends on the guessed FOV (`R-1`) until the camera is measured.

### ADR-5: Narrow Car Randomization, Wide Track Randomization, p10 Distance

**Status.** Accepted (S6, S9).

**Context.** The tuner must not overfit the simulator (`R-7`) or the sample track (`R-11`), and the race is lost by one bad run, not won by the average.

**Decision.** Each run draws a car from narrow ranges around `car.yaml` and a track from a wide generator. The tuning score is the 10th percentile (p10) of the distance driven before the first exit, over tracks x runs. At most 8 parameters per controller are tuned, and the result is checked on hold-out cars and tracks in full render.

**Alternatives rejected.** Mean distance (hides the bad runs); one car per seed (S9: p10 became the score of the worst car only).

**Consequences.** Full-render hold-out p10: PD 20.5 -> 29.4 m, Pure Pursuit 4.7 -> 30.1 m (S9). The car ranges are guesses until measured on the real car (`R-5`).

### ADR-6: Built-In Latency Compensation

**Status.** Accepted (S6, S9).

**Context.** The video and commands pass through WiFi, so the car acts on old frames (`R-2`).

**Decision.** The simulator delays commands through a FIFO (100 ms by default), and Pure Pursuit predicts the pose forward by `latency_s` before steering.

**Alternatives rejected.** Ignoring latency (the tuned gains would be too high on the real car).

**Consequences.** The real latency is not measured yet; `latency_s` and the sim latency are set from the measurement on the physical car.

### ADR-7: No Lap Memory

**Status.** Rejected for now.

**Context.** A map of the track learned on the first lap could let the car drive later laps faster.

**Decision.** Not built. Every frame is handled from what the camera sees. The race track can differ from the practice track, and a wrong map is worse than none.

**Consequences.** Revisit only if the real car drives clean laps with steering margin left and the race allows a learning lap.

### ADR-8: Video Storage Outside Git

**Status.** Accepted (S5).

**Context.** A race bundle has two videos of about 60 MB each (`R-9`).

**Decision.** `.mp4` files are ignored by git and stay on the laptop; compressed videos with the room blurred are in `docs/assets/videos/`, and one race has its `original_blurred.mp4` next to its CSV; `telemetry.csv` and reports stay in `races/`. Extracted frames that show people stay local.

**Consequences.** A clone has the telemetry and the compressed videos, but not the raw ones; those stay on the laptop.

## Sim-to-Real Risks

The project risk register is in the [SoW](02-SoW.md) (`R-1`..`R-13`). The table below lists the risks that come from the simulator choice in `ADR-1`, with the mitigation and its state. `R-14`..`R-16` were found during this review and added to the SoW register.

| ID | Sim-to-real gap | Mitigation | State |
|---|---|---|---|
| `R-1` | Camera model: guessed 120° FOV, flat ground, no lens distortion or roll. Pure Pursuit distances and curvature scale with the FOV. | PD in image space does not need it; the selector falls back to PD when the BEV sanity check fails; measure the camera on the physical car. | Open until the car arrives |
| `R-2` | Real latency may be above the simulated 100 ms. | Latency FIFO in the simulator, `latency_s` in Pure Pursuit (`ADR-6`); measure glass-to-actuator latency and retune. | Open |
| `R-4` | Classroom lighting and reflections are not rendered. | Thresholds on saturation and value, not hue; 30-second recalibration of `real.yaml` at the start of the demo. | Partly |
| `R-5` | Kinematic bicycle with guessed steering, speed and deadzone ranges. | Narrow per-run randomization (`ADR-5`); system identification on the real car, then narrow the ranges. | Open |
| `R-10` | Obstacles are only occluders and decoys on the ground, not 3D objects. | Detector tolerates hidden lines; confidence governor slows down. | Partly |
| `R-12` | Bypass results differ from full render. | Calibrated bypass; every tuned result rechecked in full render; Gate 2b gap -0.7% (S8c). | Mitigated |
| `R-14` | The race mat is white with black lines (lecturer, 2026-12-02), but the simulator renders a dark mat with white lines. | **Perception is already handled and verified on real footage:** the detector's `polarity` setting (S9c, S9d) reads hand-drawn white-mat clips with a lane-centre error of median 1.8% / p95 9.3% of the lane width (filtered, labelled frames), and picks the mat type automatically on all 8 test videos. The remaining gap is the simulator renderer only: a white paper-mat texture is planned in the simulator calibration stage (S14). | Perception mitigated; renderer open |
| `R-15` | The race track is hand-drawn: line width, dash length and lane width vary along the track, while generated tracks are exact. | **Perception is already handled and verified on real footage:** lane width is estimated per frame with a wide prior (measured 1.3–1.8 against 2.47 on the dark mat), and the same S9d results (median 1.8% / p95 9.3%) come from hand-drawn clips, including sharp bends. The remaining gap is the simulator: generated tracks still have exact lines; varying line width and dash pattern is planned with the paper-mat texture (S14). | Perception mitigated; renderer open |
| `R-16` | Real frame timing has duplicates and gaps up to ~230 ms; the simulator draws gaps from the Gate 2a video only. | Refit `noise.yaml` from the live car stream; the filter holds the last estimate through gaps. | Open |
