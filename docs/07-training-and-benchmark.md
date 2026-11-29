<!--
LECTURER GUIDELINES: TRAINING MECHANISM & BENCHMARK (Assignment Step 7)
(Hidden on GitHub, visible when editing.)

Assignment step 7:
"Define the training mechanism & benchmark for the car, both in simulation and
on real videos."

Guidelines 1 & 3:
- "The actual track may change, yet the minimal requirement in order to pass is
  to perform a full (single) loop on the given track in under 1 minute, without
  getting off the track (stay on lane)."
- "Your goal is to maximize the number of laps without getting off the track in
  1 minute."

FOR OUR PROJECT (Ex4: The Amazing Race)
Document both:
1. How the vision and control pipeline is trained/tuned in the FPV simulation
   and calibrated on real FPV videos (including manual driving recordings
   collected via the smartphone web app).
2. The standardized benchmark suite and metrics (Cross-Track Error [CTE],
   heading error, frame processing FPS/latency, lane-keeping survival rate,
   and loops completed per 60 seconds) used to evaluate performance across
   simulation and real RC car videos.
-->

# Training Mechanism & Benchmark Specification — Ex4: The Amazing Race

## Simulation Training Mechanism

_TODO: Describe how controller gains / lookahead distances / vision parameters are optimized in the FPV simulation across straightaways, sharp curves, and varying track widths._

## Real Video Calibration Mechanism

_TODO: Describe how the system calibrates to real FPV video feeds from the physical RC mini car (lighting/HSV auto-calibration, perspective ROI tuning, and comparing autonomous wheel/speed predictions against human smartphone teleoperation recordings)._

## Sim-to-Real Transfer

_TODO: Describe how simulation parameters map to physical RC car actuation commands (`wheel` deadband, steering trim, `speed` PWM threshold, latency compensation)._

## Benchmark Metrics

_TODO: Define quantitative benchmark metrics:_
- **Lane Center Accuracy (Cross-Track Error — CTE):** RMS and p95 pixel/normalized deviation from the lane middle line.
- **Control Smoothness & Stability:** Frame-to-frame steering jitter ($\Delta\text{wheel}$) and oscillation rate.
- **Real-Time Throughput:** Mean and p95 frame processing time (ms) and effective FPS.
- **Race Survival & Lap Performance:** Total completed loops in 60 seconds and count of off-lane excursions (must be 0 to pass).

## Benchmark Datasets and Baselines

_TODO: List the simulation benchmark tracks and prerecorded real FPV video clips, along with baseline benchmark tables._
