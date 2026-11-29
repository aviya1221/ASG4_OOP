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

_TODO: Context, decision, alternatives rejected, and consequences._

### ADR-2: Vision and Real-Time Overlay Stack

_TODO: Context, decision, alternatives rejected, and consequences._

### ADR-3: KISS Smartphone Web Application and Telemetry Recording Stack

_TODO: Context, decision, alternatives rejected, and consequences._

## Sim-to-Real Risks

_TODO: Risk register (`R-1`..`R-n`) covering lighting reflections, camera latency, battery voltage drop affecting speed %, and track curvature changes, with mitigation strategies._
