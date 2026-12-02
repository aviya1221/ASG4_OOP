<!--
LECTURER GUIDELINES: STP AND STD (lecture 02a, slides 3, 9, 18, 19, 22; lecture 03a, slide 7)
(Hidden on GitHub, visible when editing.)

Assignment step 8: "Define a testing strategy."

"STP and STD: planning and describing the tests."
Cheat sheet: how we will test, and the tests themselves.

STP (Software Test Plan)
  Answers: How will we test; when are we done?
  Written by: test lead. Read by: QA team, project manager.
  Contents:
  - Scope and items under test
  - Test levels: unit, integration, system (simulation & video), acceptance (physical track)
  - Unit tests per class (every class from 06-control-and-overlay-design.md)
  - Approach and tools
  - Environment and test data
  - Entry and exit criteria
  - Schedule, roles and risks

STD (Software Test Description)
  Answers: Which exact tests, steps, results?
  Written by: test engineers. Read by: testers, auditors.
  Contents of each test case:
  - Test case ID and title (e.g. "### TC-001: ...")
  - Requirement it verifies ("- **Verifies:** REQ-nn, UC-nn")
  - Preconditions and setup ("- **Preconditions:** ...")
  - Step-by-step actions ("- **Steps:** ...")
  - Input data ("- **Input data:** ...")
  - Expected result ("- **Expected result:** ...")

State machines go in the STD too (slide 9): test every state transition.
Traceability (slide 19): every requirement traces to design and to test cases.

FOR OUR PROJECT (Ex4: The Amazing Race)
Include unit tests for every class in the `classDiagram` of
`docs/06-control-and-overlay-design.md`, and STD test cases (`TC-001..TC-nnn`)
covering:
- Preliminary Gate 2a (yellow lane middle line + wheel/speed overlay on FPV video)
- Preliminary Gate 2b (autonomous closed-loop driving in FPV simulation)
- Autonomous 1-minute race loop without human in the loop
- Smartphone web app manual driving/play + emergency stop
- To Do #9 race recording (`original.mp4`, `overlay.mp4`, and `telemetry.csv`
  with `<time, frame, wheel, speed>` at original video frame rate).
-->

# Software Test Plan (STP) and Test Description (STD)

## Test Plan (STP)

### Scope and Items Under Test

_TODO: Define components under test (Vision Lane Detector & Overlay Renderer, Autonomous Controller, FPV Simulator, Race Video/CSV Recorder, Training/Benchmark Runner, KISS Smartphone Web App)._

### Test Levels

_TODO: Describe Unit Testing, Component Integration Testing, Simulation & Prerecorded Video System Testing (Preliminary Gate 2a & 2b), and Physical RC Car Track Acceptance Testing._

### Unit Tests per Class

_TODO: Populate unit test table covering every class in the `classDiagram` of [06-control-and-overlay-design.md](06-control-and-overlay-design.md)._

| Class | EDD Component | Methods Tested | Planned Test Cases |
|-------|---------------|----------------|--------------------|
|       |               |                |                    |

### Approach and Tools

_TODO: Testing tools (`pytest`, synthetic FPV frame fixtures, CSV schema validator, browser mobile viewport testing)._

### Environment and Test Data

_TODO: Simulation test tracks, sample prerecorded FPV videos from the course Google Drive, and classroom physical track environment._

### Entry and Exit Criteria

_TODO: Entry and exit criteria for Preliminary Gate (receiving the RC car) and Final Class Race Demo._

### Schedule, Roles and Risks

_TODO: Testing schedule, responsibilities, and test risks._

## Test Cases (STD)

Each test case lists the automated tests (`file::test`, all in `app/tests/`) or the manual steps that run it, and its result on 2026-12-02. **Result** values: *Pass*; *Pass (sim/video)* when the real-car part is still to run; *Not run* when it needs the physical car.

### TC-001: Yellow lane middle line and wheel/speed overlay on FPV video (Gate 2a)

- **Verifies:** REQ-12, REQ-30, REQ-31, REQ-32, UC-04
- **Preconditions:** `.venv` installed; detector config `app/vision/config/real.yaml`.
- **Steps:** (1) run `test_lane_detector.py::test_centred_straight_road`, `test_recorder.py::test_overlay_draws_yellow_centre_line`, `test_overlay.py::test_hud_shows_wheel_and_speed_values`; (2) run `python -m app.run_video data/raw/sample_fpv.mp4 --out races/gate2a_sample_fpv` and watch `overlay.mp4`.
- **Input data:** synthetic straight road (640×360); HUD values wheel 50/73 %, speed 40/88 %; `data/raw/sample_fpv.mp4`.
- **Expected result:** a centre line is computed for every frame; it is drawn in yellow below the HUD; changing `wheel` changes only the wheel HUD line and changing `speed` only the speed line; the sample video overlay shows the line and both values on every frame.
- **Result:** Pass.

### TC-002: Frame input with timestamp and index

- **Verifies:** REQ-10, UC-04, UC-05
- **Preconditions:** none.
- **Steps:** run `test_sim_full.py::test_video_file_car` and `test_sim_full.py::test_simcar_is_a_car_interface_and_keeps_virtual_time`.
- **Input data:** a 5-frame 25 fps MP4 written by the test; `oval` track at 25 fps for 0.5 s.
- **Expected result:** `get_frame()` returns `(frame, t, index)` with indices 0, 1, 2, … and timestamps 0.04 s apart in the sim; `None` at the end of the source.
- **Result:** Pass.

### TC-003: Lane middle line from a single visible lane line

- **Verifies:** REQ-13, UC-04
- **Preconditions:** none.
- **Steps:** run `test_lane_detector.py::test_one_edge_only_uses_width_model`, `::test_centre_line_only`, `::test_single_edge_centre_along_the_ground_normal`, `::test_single_edge_centre_falls_back_on_a_short_edge`.
- **Input data:** synthetic roads with only the left or right edge, or only the centre line; heading angles ψ for the ground-normal case.
- **Expected result:** a lane state exists and its centre is within the test tolerance of the true centre, placed one lane width from the visible edge along the ground normal.
- **Result:** Pass.

### TC-004: Keep the last estimate when no lane line is detected

- **Verifies:** REQ-14, UC-04
- **Preconditions:** a `LaneFilter` initialised with good measurements.
- **Steps:** run `test_lane_detector.py::test_no_lines_gives_no_state`, `test_lane_filter.py::test_missing_measurements_hold_and_decay_confidence`, `test_sim.py::test_held_state_when_nothing_visible`.
- **Input data:** a frame with no lines; a run of `None` measurements.
- **Expected result:** the detector reports no state; the filter keeps the last centre line and lowers its confidence (below 20 % of the start value after the gap).
- **Result:** Pass.

### TC-005: Confidence and cross-track error per frame

- **Verifies:** REQ-15, REQ-16, UC-04
- **Preconditions:** none.
- **Steps:** run `test_lane_detector.py::test_lateral_error_sign_and_size`, `test_lane_filter.py::test_converges_to_steady_measurement`, `test_detector_golden.py::test_detector_matches_golden_outputs`.
- **Input data:** synthetic roads shifted left / right by known fractions of the lane width; golden real and sim frames.
- **Expected result:** `lateral_err` has the sign of the shift and its size in lane widths; `confidence` is in [0, 1] on every frame; golden outputs (tier, confidence, centre) match exactly.
- **Result:** Pass.

### TC-006: Camera geometry, thresholds and gains read from configuration files

- **Verifies:** REQ-17, REQ-27, UC-06
- **Preconditions:** `real.yaml`, `tuned.yaml` present.
- **Steps:** run `test_camera_model.py::test_nominal_camera_reproduces_real_yaml_width_model`, `test_polarity.py::test_bad_polarity_rejected`, `test_pd_image.py::test_from_yaml`, `test_pure_pursuit.py::test_config_from_yaml`, `::test_tuned_yaml_sections`, `::test_selector_and_sanity_yaml_sections`.
- **Input data:** `app/vision/config/real.yaml`; YAML files written by the tests with changed gains and unknown keys.
- **Expected result:** loaded values equal the file values; missing sections give the defaults; unknown keys or a bad polarity raise an error.
- **Result:** Pass.

### TC-007: Process the newest frame in live mode

- **Verifies:** REQ-11, UC-01
- **Preconditions:** `RealCar` with latest-frame capture (planned S13); the car's camera streaming.
- **Steps:** (1) add a 100 ms artificial delay to the pipeline; (2) drive for 10 s; (3) compare the processed frame indices with the received indices.
- **Input data:** the live camera stream.
- **Expected result:** after a delay, the next processed frame is the newest one received (indices skip); no queue grows.
- **Result:** Not run (needs `RealCar`, S13).

### TC-008: Lane-centre accuracy on hand-labelled frames

- **Verifies:** NFR-03, REQ-52, UC-06
- **Preconditions:** `data/frames/` PNGs and labels; paper-mat clips `data/newData/4-8.mp4` and `data/frames_paper/labels.json`.
- **Steps:** (1) run `test_detector_gt.py` (dark mat, calibration and hold-out splits); (2) run `python -m app.tools.eval_paper --dark` (paper mat, filtered).
- **Input data:** hand-labelled frames of the sample video; 30 labelled paper-mat frames (clip 8 = hold-out).
- **Expected result:** centre error median ≤ 5 % and p95 ≤ 12 % of the lane width on every split.
- **Result:** Pass: dark mat median 1.0 %, p95 6.1 % (S8d); paper mat filtered median 1.8 %, p95 9.3 % (hold-out 1.2 / 6.3 %, S9d).

### TC-009: Lane detection time per frame

- **Verifies:** NFR-02, UC-04
- **Preconditions:** development laptop, no other heavy load.
- **Steps:** run `test_lane_detector.py::test_full_resolution_input_and_speed` and `test_detector_gt.py::test_time_per_frame`.
- **Input data:** a 1920×1080 synthetic frame (20 runs); the labelled real frames.
- **Expected result:** median detection time ≤ 15 ms per 1080p frame.
- **Result:** Pass (8.4 ms at 1080p, 6.7 ms at 640×360, S8c; paper mat ~10–12 ms, S9d).

### TC-010: End-to-end processing time per frame

- **Verifies:** NFR-01, UC-04, UC-01
- **Preconditions:** development laptop; overlay encoding on its own thread (S11).
- **Steps:** (1) run `python -m app.run_video data/raw/sample_fpv.mp4 --out races/<id>`; (2) compute p95 of `ms_total` in `debug.csv`; (3) in the web app (sim source), read `proc_ms` and the bundle's `debug.csv` after a 60 s race.
- **Input data:** sample video (712 frames); 60 s sim race.
- **Expected result:** p95 of frame-input-to-command time ≤ 50 ms.
- **Result:** Pass (sim/video): video p95 15–18 ms; web race p50/p95 9.2/14.7 ms. Real-car run in S13.

### TC-011: Wheel and speed commands in range, forward only

- **Verifies:** REQ-20, REQ-21, REQ-06, UC-01, UC-05
- **Preconditions:** none.
- **Steps:** run `test_pd_image.py::test_bounds`, `::test_max_deflection_respected`, `::test_centred_straight_drives_straight`, `::test_steers_towards_centre`, `::test_mirror_symmetry`, `::test_speed_never_negative_with_extreme_slowdown`, `test_pure_pursuit.py::test_bounds`, `::test_straight_ahead`, `::test_symmetric`, `::test_centre_to_the_right_steers_right`, `test_recorder.py::test_telemetry_contract`.
- **Input data:** lane states with offsets up to ±3 lane widths, bends, extreme slow-down gains.
- **Expected result:** `wheel` in [0, 100] with 50 % straight and > 50 % toward a centre on the right; `speed` in [0, 100] and never negative; mirrored inputs give mirrored `wheel`.
- **Result:** Pass.

### TC-012: Speed reduced for curvature and low confidence

- **Verifies:** REQ-22, REQ-23, UC-01
- **Preconditions:** none.
- **Steps:** run `test_pd_image.py::test_curvature_and_error_slow_down`, `::test_confidence_governor`, `test_pure_pursuit.py::test_curvature_and_error_slow_down`, `::test_near_bend_is_slower_than_far_bend`, `::test_confidence_governor`.
- **Input data:** lane states with growing curvature; confidence at `conf_stop`, mid-way and 1.0.
- **Expected result:** `speed` falls as curvature grows; `speed` is 0 at `conf_stop`, lower at mid confidence than at full confidence.
- **Result:** Pass.

### TC-013: No lane estimate gives wheel 50 % and speed 0 %

- **Verifies:** REQ-24, UC-01
- **Preconditions:** none.
- **Steps:** run `test_pd_image.py::test_no_state_stops_straight`, `test_pure_pursuit.py::test_no_state_stops`.
- **Input data:** `state = None`.
- **Expected result:** `Command(wheel=50, speed=0)`.
- **Result:** Pass.

### TC-014: Control latency compensation

- **Verifies:** REQ-26, UC-01
- **Preconditions:** none.
- **Steps:** run `test_pure_pursuit.py::test_latency_compensation`.
- **Input data:** `PurePursuitConfig(latency_s=0.1)` vs `latency_s=0.0`; a bend to the right ahead; a straight centred lane.
- **Expected result:** on the second step, after a right turn was commanded, the compensated controller predicts the car's motion during the latency and steers less than the uncompensated one; on a straight centred lane both give 50 %.
- **Result:** Pass.

### TC-015: Same pipeline and one command per frame in every mode

- **Verifies:** REQ-02, REQ-25, UC-04, UC-05
- **Preconditions:** none.
- **Steps:** run `test_recorder.py::test_run_video_end_to_end` (video), `test_sim_full.py::test_full_benchmark_drives_the_real_pipeline` (sim, full render), `test_sim_full.py::test_simcar_is_a_car_interface_and_keeps_virtual_time`, `test_web.py::test_sim_race_writes_bundle` (web session).
- **Input data:** 12-frame synthetic road video; `oval` track.
- **Expected result:** the same `Pipeline` class produces the commands in all three runs; each frame is followed by one `set_control` before the next `get_frame`; the commands reach the car (the sim car moves).
- **Result:** Pass (sim/video). Real-car mode in S13.

### TC-016: Controller selector state machine (PD / Blend / PP)

- **Verifies:** REQ-20, UC-05
- **Preconditions:** `ControllerSelector` in `pp` mode with a BEV state (`EDD-Control` state machine).
- **Steps:** run `test_pure_pursuit.py::test_selector_pd_mode_never_uses_pp`, `::test_selector_falls_back_and_recovers`, `::test_selector_fallback_is_immediate_but_return_waits_for_dwell`, `::test_selector_crossfades_the_wheel_after_a_switch`, `::test_selector_without_bev_uses_pd`, `::test_selector_needs_pp_for_pp_mode`, `::test_relock_ramps_the_wheel_after_a_held_run`, `test_camera_model.py::test_sanity_fails_with_wrong_pitch`.
- **Input data:** sequences of trust values and sanity results.
- **Expected result:** every transition happens: PD → Blend when trust > 0.7 after 0.5 s in PD; Blend → PP after the 0.15 s crossfade; PP → PD at once when sanity fails or trust < 0.5; Blend → PD when sanity fails. The `wheel` is crossfaded, not stepped.
- **Result:** Pass.

### TC-017: Autonomous race without operator input, stopped after the race time

- **Verifies:** REQ-07, REQ-03, UC-01
- **Preconditions:** web session on the sim source; no joystick messages.
- **Steps:** (1) run `test_web.py::test_sim_race_writes_bundle` (race time 1 s); (2) manual: start a 60 s race from the web app on the `video` sim track.
- **Input data:** `oval` track (test); `video` track (manual).
- **Expected result:** the pipeline sends non-zero `speed` with no operator input; after the race time the mode returns to `idle` with `speed` 0 % and the bundle is closed.
- **Result:** Pass (sim): S11 live run `races/web_race_20261202_141657`, 60 s, 1501 rows, 4 laps, 0 exits, stopped by itself.

### TC-018: Telemetry CSV contract (To Do #9)

- **Verifies:** REQ-35, REQ-36, NFR-06, UC-03
- **Preconditions:** none.
- **Steps:** run `test_recorder.py::test_telemetry_contract`, `::test_frames_must_be_in_order`, `::test_videos_have_one_frame_per_row`; run `check_docs.py` (header check on every `races/*/telemetry.csv`).
- **Input data:** 5 frames with VFR timestamps 3.00, 3.04, 3.10, 3.12, 3.20 s; 7 frames; an out-of-order frame index.
- **Expected result:** header `time,frame,wheel,speed`; one row per source frame; `time` is each frame's own timestamp from 0 (0, 0.04, 0.10, 0.12, 0.20); frame indices 0..n−1 with no gaps; an out-of-order write raises an error.
- **Result:** Pass (Gate 2a sample: 712/712 rows).

### TC-019: original.mp4 and overlay.mp4 in a new race folder

- **Verifies:** REQ-33, REQ-34, REQ-37, UC-03
- **Preconditions:** none.
- **Steps:** run `test_recorder.py::test_original_copied_from_source`, `::test_videos_have_one_frame_per_row`, `::test_run_video_end_to_end`.
- **Input data:** a source file; 7 frames; a 12-frame video.
- **Expected result:** `original.mp4` is the source bytes unmodified (video mode) or the source frames (live / sim); `overlay.mp4` has one frame per telemetry row; each run writes its own new folder under `races/`.
- **Result:** Pass.

### TC-020: Diagnostics file separate from telemetry

- **Verifies:** REQ-38, UC-06
- **Preconditions:** none.
- **Steps:** run `test_recorder.py::test_videos_have_one_frame_per_row` and `test_web.py::test_sim_race_writes_bundle`.
- **Input data:** recorder rows with `ms_total` and `tier`; a 1 s sim race.
- **Expected result:** `debug.csv` exists next to `telemetry.csv` with one row per frame; `telemetry.csv` keeps only the four contract columns.
- **Result:** Pass.

### TC-021: Simulated FPV view from the measured camera geometry

- **Verifies:** REQ-40, UC-05
- **Preconditions:** `car.yaml` camera height, pitch and field of view.
- **Steps:** run `test_sim_full.py::test_render_shape_and_horizon`, `::test_detector_reads_rendered_lateral_offset`, `::test_render_effects_change_the_image_but_not_the_geometry`, `::test_ground_width_model_recovers_the_horizon_on_bends`, `test_camera_model.py::test_round_trip`.
- **Input data:** nominal car; car shifted left / right in the lane.
- **Expected result:** the rendered horizon row matches the camera pitch; the real detector reads the rendered lateral offset with the right sign and size.
- **Result:** Pass.

### TC-022: Simulated car accepts wheel/speed and moves like the measured car

- **Verifies:** REQ-41, REQ-42, UC-05
- **Preconditions:** `app/sim/config/car.yaml`.
- **Steps:** run `test_sim.py::test_turn_radius_and_direction`, `::test_deadzone_and_coast_down`, `::test_car_yaml_nominal_and_ranges`, `::test_latency_and_speed_curve`.
- **Input data:** `wheel` 0 / 50 / 100 %, `speed` steps.
- **Expected result:** `wheel` 100 % turns right (clockwise) with radius = wheelbase / tan(max steer); the car does not move within the configured latency, then reaches the speed curve value; deadzone and coast-down follow `car.yaml`; nominal and randomisation ranges come from `car.yaml`.
- **Result:** Pass (sim). Replacing the guessed values with measured micro-car values is S14.
