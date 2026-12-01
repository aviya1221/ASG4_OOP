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

_TODO: Define quantitative and qualitative criteria (FPV camera angle/FOV/texture similarity to physical RC car video, control model matching `<wheel %, speed % without reverse>`, real-time frame rate >= 20 FPS, custom track generation for changing tracks per Guideline 1, KISS cross-platform runnability for non-CS students)._

## Candidate Simulations

_TODO: Review related FPV / autonomous RC car simulations (e.g., DonkeyCar Gym / SDSandbox, Webots / Gazebo, CARLA / AirSim, and a custom homography/2.5D OpenCV FPV track simulator built directly from real track textures and bicycle kinematics)._

## Spikes

_TODO: Document hands-on spikes conducted on candidate simulations and hardware control (`naomital/my-car-control`), with commands tested, observations, and evidence in `docs/assets/`._

## Comparison Table

_TODO: Compare candidate simulations across all evaluation criteria._

## Decisions

### ADR-1: Optimal FPV Car Simulation Architecture

**Status.** Accepted (S8, closed in S8c).

**Context.** The simulator has to look like the real car's camera: a low FPV view of a dark mat with white edge lines, a dashed centre line and red/white curbs, at a variable frame rate, with lens blur and sensor noise. It has to take the real control interface, `<wheel %, speed %>` with no reverse, through about 100 ms of latency. It also has to generate new tracks for the hold-out set (`R-3`, `R-11`), and run fast enough to tune controllers on thousands of runs (`R-7`).

**Decision.** We built our own two-mode simulator in Python, sharing code with the real pipeline:

- **Full render** (`app/sim/render.py`, `app/sim/sim_car.py`). Each frame is one homography of a top-down track texture, made through the same `CameraModel` the detector uses. Then blur, gamma, gain, sensor noise and pitch jitter fitted to the sample videos (`app/sim/config/noise.yaml`). `SimCar` implements the same `CarInterface` as the video player and the real car. So the full detector, filter and controller run unchanged, and recordings have the same `original.mp4` / `overlay.mp4` / `telemetry.csv` bundle.
- **Bypass** (`app/sim/bypass.py`). No image: it emits the lane state the detector would report for the car's pose, with the detector's measured flattening of bends (`app/sim/calibrate_bypass.py`). It runs more than 100x real time, which makes it the tuning mode.
- **Car model** (`app/sim/vehicle.py`). A kinematic bicycle with an actuator FIFO for latency, steering and speed limits from `car.yaml`, and per-run random draws within the expected range of the real car (`R-5`).

**Alternatives rejected.**

- **DonkeyCar simulator (gym-donkeycar, Unity).** Desk review only: the hands-on spike was not run, because installing the package was blocked on the development machine. Rejected for four reasons: (1) its camera, tracks and textures are its own, and matching our low FPV view, mat colours and curbs would mean building Unity scenes; (2) there is no direct way to inject our measured latency and frame-time noise; (3) a separate binary plus a socket bridge breaks the KISS, one-`pip install` setup; (4) it cannot run our real detector at more than 100x real time for tuning. If the physical car shows a sim-to-real gap that our renderer cannot model, a spike would reopen this decision.
- **CARLA, AirSim, Webots, Gazebo.** Full-size cars or robotics stacks with GPU and installation cost far above what one small FPV car needs. None models our camera or mat out of the box.

**Consequences.**

- Gate 2b passed on this simulator (S8). After the detector fixes (S8b, S8d), the full-render evaluation gives 0 lane exits in 50 of 50 runs (5 tracks x 5 seeds x PD and Pure Pursuit, 100 ms latency).
- The bypass stays within 15% of full render on the p10 distance score (`R-12`). Every tuned result is rechecked in full render.
- Speed (S8c): the detector speed-up made full render about 1.6x faster per frame. Full render is still below the 10x real time target per core; see the S8c numbers in [`README`](../README.md).
- **Residual risks:**
  - The renderer is flat-ground, with a guessed camera FOV and no lens distortion or camera roll (`R-1`), until the camera is calibrated on the physical car.
  - The car model is kinematic and its ranges are guesses until measured (`R-5`).
  - Real latency may be higher than 100 ms (`R-2`).
  - The renderer models neither classroom lighting and reflections (`R-4`) nor obstacles (`R-10`).

### ADR-2: Vision and Real-Time Overlay Stack

_TODO: Context, decision, alternatives rejected, and consequences._

### ADR-3: KISS Smartphone Web Application and Telemetry Recording Stack

_TODO: Context, decision, alternatives rejected, and consequences._

## Sim-to-Real Risks

_TODO: Risk register (`R-1`..`R-n`) covering lighting reflections, camera latency, battery voltage drop affecting speed %, and track curvature changes, with mitigation strategies._
