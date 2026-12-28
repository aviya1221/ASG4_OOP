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

The tests cover every requirement of [03-SRS.md](03-SRS.md) (`REQ-01`..`REQ-69`, `NFR-01`..`NFR-09`) and every class in the `classDiagram` of [06-control-and-overlay-design.md](06-control-and-overlay-design.md). Items under test, by component:

| Component | Package | Items |
|-----------|---------|-------|
| Video & Lane Detection (`SDD §2.1`, `EDD-Vision`) | `app/vision/` | `LaneDetector`, `Detection`, `LaneFilter`, `LaneState`, `CameraModel`, `BevProjector` (incl. BEV sanity check), polarity auto-detection |
| Autonomous Control Loop (`SDD §2.2`, `EDD-Control`) | `app/control/`, `app/pipeline.py` | `PDImageController`, `PurePursuit`, `ControllerSelector`, `Command`, `Pipeline`, `StepResult` |
| Video Overlay & Telemetry Recorder (`SDD §2.3`, `EDD-Telemetry`) | `app/telemetry/`, `app/run_video.py` | `draw_overlay`, `RaceRecorder` (race bundle, `telemetry.csv`) |
| FPV Simulation (`SDD §2.4`, `EDD-Sim`) | `app/sim/` | track generator, vehicle model, renderer, referee, perception bypass, `SimCar` |
| Training & Benchmark (`SDD §2.5`, `EDD-Sim`) | `app/training/`, `app/tools/` | benchmark runner, Optuna tuner, hold-out report, real-video guard, labelling tools |
| Website & Hardware Adapter (`SDD §2.6`, `EDD-WebApp`) | `app/web/`, `app/car_interface.py` | `DriveSession`, `Status`, FastAPI endpoints, `CarInterface`, `VideoFileCar` `RealCar` (`app/real/`) |

Out of scope for this plan: the car's own firmware and the RC transmitter hardware (tested only through `RealCar` once it exists).

### Test Levels

| Level | What it checks | Where it runs | How it runs |
|-------|----------------|---------------|-------------|
| Unit | One class or function with synthetic input (synthetic road frames, hand-made `LaneState`, fake cars) | Laptop, no data needed | `pytest app/tests` |
| Component integration | Several classes together: detector → filter → controller (`Pipeline`), recorder + overlay (`run_video`), `DriveSession` threads with a fake car, HTTP / WebSocket with `TestClient`, simulator + full pipeline | Laptop | `pytest app/tests` |
| System: recorded video (Gate 2a) | The whole pipeline on the sample FPV video and the paper-mat clips; accuracy against hand-labelled frames | Laptop + `data/` (gitignored videos and frame PNGs) | `python -m app.run_video`, `python -m app.tools.eval_paper --dark`, `test_detector_gt.py` |
| System: simulation (Gate 2b) | Closed-loop driving in the FPV simulator, lane exits, laps, hold-out cars and tracks | Laptop | `python -m app.tools.eval_sim`, `python -m app.training.benchmark`, `app/training/holdout_report.py` |
| Acceptance: physical track | The real car on the race mat: 1-minute race, kill switch, race recording | Classroom / home practice mat | Manual, with the web app |

### Unit Tests per Class

Every class of the `classDiagram` in [06-control-and-overlay-design.md](06-control-and-overlay-design.md) has unit tests (`app/tests/`, 231 tests).

| Class | EDD Component | Methods Tested | Planned Test Cases |
|-------|---------------|----------------|--------------------|
| `CarInterface` | `EDD-WebApp` | protocol: `get_frame`, `set_control`, `stop` (`isinstance` checks on both adapters) | TC-002, TC-015 |
| `VideoFileCar` | `EDD-WebApp` | `get_frame` (index, timestamp, `max_frames`), `set_control` (`last_control`), `stop` | TC-002, TC-041 |
| `SimCar` | `EDD-Sim` | `get_frame` (virtual time), `set_control` (after latency), `take_reset`, `truth`, `stop` | TC-002, TC-015, TC-024, TC-026 |
| `Pipeline` | `EDD-Control` | `step`, `reset` (via `run_video`, full-render benchmark and `DriveSession`) | TC-015, TC-017, TC-031 |
| `StepResult` | `EDD-Control` | fields `cmd`, `state`, `ms`, `active`, `trust` (read by the recorder and the web session) | TC-010, TC-017 |
| `LaneDetector` | `EDD-Vision` | `detect` (straight, shifted, one edge, centre only, no lines, 1080p, near dash, paper mat, hairpin dash chain), golden outputs | TC-001, TC-003, TC-004, TC-005, TC-009 |
| `Detection` | `EDD-Vision` | `state`, `ms`, detector points used by the demo overlay | TC-001, TC-009 |
| `LaneFilter` | `EDD-Vision` | `update` (init, convergence, outlier gate, re-lock, hold and confidence decay, variable `dt`) | TC-004, TC-005 |
| `LaneState` | `EDD-Vision` | `lateral_err`, `confidence`, `fallback_tier`, `describe_poly` | TC-004, TC-005 |
| `CameraModel` | `EDD-Vision` | `project` / `unproject` round trip, width model vs `real.yaml`, horizon | TC-006, TC-021 |
| `BevProjector` | `EDD-Vision` | `from_state`, BEV sanity (`Sanity`, `SanityConfig`, bend gains) | TC-016 |
| `ControllerSelector` | `EDD-Control` | `step` in PD / Blend / PP, fallback, dwell, crossfade, re-lock ramp, `from_yaml` | TC-016, TC-006 |
| `PDImageController` | `EDD-Control` | `step` (bounds, symmetry, slow-downs, no state, derivative, deadzone), `from_yaml` | TC-011, TC-012, TC-013, TC-006 |
| `PurePursuit` | `EDD-Control` | `step` (bounds, symmetry, lookahead, slow-downs, latency compensation, track error), `from_yaml` | TC-011, TC-012, TC-013, TC-014 |
| `Command` | `EDD-Control` | `wheel` 0–100 %, `speed` 0–100 % (never negative) | TC-011 |
| `RaceRecorder` | `EDD-Telemetry` | `write` (order check), `close` (`summary.json`), `telemetry.csv`, `debug.csv`, `original.mp4`, `overlay.mp4` | TC-018, TC-019, TC-020 |
| `DriveSession` | `EDD-WebApp` | `manual`, `joystick`, `start_race`, `idle`, `kill`, `arm`, `start_recording`, `stop_recording`, `wait_jpeg`, watchdogs, `bundles`, `bundle_zip` | TC-032..TC-040 |
| `Status` | `EDD-WebApp` | `snapshot()` fields `mode`, `race_left_s`, `laps`, `lap_counting`, `watchdog`, `last_kill_ms` | TC-034, TC-036, TC-039 |

### Approach and Tools

- **`pytest`** (9.2, in `.venv`) runs all unit and integration tests: `python -m pytest app/tests -q`.
- **Synthetic FPV frames** (`app/tests/synthetic_road.py`): straight and curved roads, one edge, centre only, no lines, near dashes, paper mat (dark lines on white), hairpin dash chains, at 640×360 and 1080p. They give exact ground truth for the centre line.
- **Golden outputs** (`app/tests/data/`, `test_detector_golden.py`): detector results on saved real and simulated frames; any change on the light-on-dark path must stay bit-identical.
- **Hand labels**: `data/frames/labels.json` (dark-mat sample video) and `data/frames_paper/labels.json` (paper mat), scored by `test_detector_gt.py` and `app/tools/eval_paper.py`.
- **Fake car** (`FakeCar` in `test_web.py`): logs every command with a wall-clock time, so kill latency and watchdog timing are measured, not assumed.
- **FastAPI `TestClient`** for the HTTP and WebSocket endpoints.
- **CSV contract check**: the recorder tests and `check_docs.py` read the `telemetry.csv` header `time,frame,wheel,speed`.
- **Simulator benchmark** (bypass and full render) with fixed seeds, so system tests are reproducible.
- **Manual checks** for what cannot run in pytest: the web page in a phone browser (360 px wide) and on the laptop, the offline run, the physical car.

### Environment and Test Data

| Environment / data | Used by |
|--------------------|---------|
| Windows 11 laptop, Python 3.12.10, `.venv` from `requirements.txt` | all levels |
| Synthetic frames generated in the tests | unit and integration |
| `data/raw/sample_fpv.mp4` (course sample video, dark mat, gitignored) and `races/gate2a_sample_fpv/` | Gate 2a system test, noise model |
| `data/frames/` (hand-labelled frames of the sample video; PNGs gitignored, `test_detector_gt.py` skips without them) | `NFR-03`, `REQ-52` |
| `data/newData/4-8.mp4` (5 paper-mat clips, white mat with black lines; clip 8 = hold-out) and `data/frames_paper/labels.json` | paper-mat accuracy |
| Simulator tracks `video`, `oval`, `s_bend`, `chicane`, `holdout`, `rand<seed>`; randomised cars (training seeds 1000+, hold-out cars 100–139) | Gate 2b, benchmark, `NFR-07` |
| Phone browser on the same local network as the laptop, or the laptop browser on `localhost` | web app manual checks |
| Home practice mat and classroom race track (hand-drawn white mat, black lines) | acceptance (after the car arrives) |

### Entry and Exit Criteria

| Milestone | Entry | Exit |
|-----------|-------|------|
| Each commit with code | Code change done | `pytest` green; `check_docs.py` 0 errors |
| Preliminary Gate 2a (video) | Pipeline runs on the sample video | TC-001, TC-008, TC-009, TC-010, TC-018, TC-019 pass |
| Preliminary Gate 2b (simulation) | Simulator renders FPV and accepts `<wheel, speed>` | TC-021..TC-026 and TC-031 pass (0 exits on the gate tracks) |
| Receiving the RC car (Preliminary Gate) | Gate 2a and 2b passed | All automated TCs pass |
| Final class race demo | `RealCar` connected, web app open in a browser | **All TCs pass**, including the physical-track TCs TC-007, TC-042, TC-043, TC-044 (`D-7`) |

A TC "passes" when every automated test it lists passes and every manual step gives the expected result. A failed TC blocks the milestone until it is fixed or the requirement is changed in the SRS.

### Schedule, Roles and Risks

- **Schedule.** Unit and integration tests run on every commit. System tests on video and simulation re-run after any vision or control change (S9–S9d reports). Physical-track tests ran after the car arrived on 2026-12-02; their results are in the STD.
- **Roles.** Solo project: the developer writes and runs all tests and is also the test lead; the lecturer is the acceptance reviewer at the Gate and the demo.
- **Risks.**

| Risk | Effect on testing | Mitigation |
|------|-------------------|------------|
| Real car broken or not charged (`R-2`) | TC-042, TC-043, TC-044 and the real-car part of TC-035 cannot be repeated | Same `CarInterface` for sim, video and car; `FakeCar` tests the session logic without the car |
| Gitignored data (videos, frame PNGs) missing on a fresh clone | `test_detector_gt.py` and `NFR-03` checks skip | Tests skip with a reason instead of failing; data kept on the development laptop |
| Timing tests on a loaded laptop | Kill / watchdog timing tests can flake | Margins: kill < 200 ms vs ~1 ms measured; watchdog window 450–650 ms |
| Sim-to-Real gap (`R-14`, `R-15`) | Sim results overstate the real car | Real-video guard and paper-mat labels; physical-track acceptance TCs |

## Test Cases (STD)

Each test case lists the automated tests (`file::test`, all in `app/tests/`) or the manual steps that run it, and its latest result: 2026-12-02 for the automated and simulation tests, 2026-12-27 where the real car or a newer date is named. The full automated suite was run again on 2026-12-28 and all 910 tests passed. **Result** values: *Pass*; *Pass (sim/video)* when the real-car part is still to run; *Not run* when it needs the physical car.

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
- **Preconditions:** `RealCar` with latest-frame capture; the car's camera streaming.
- **Steps:** (1) add a 100 ms artificial delay to the pipeline; (2) drive for 10 s; (3) compare the processed frame indices with the received indices.
- **Input data:** the live camera stream.
- **Expected result:** after a delay, the next processed frame is the newest one received (indices skip); no queue grows.
- **Result:** Pass. `test_real_car.py::test_frames_are_the_newest_and_correct` and `::test_stalled_worker_shows_the_newest_frame_after_the_stall` pass with a simulated car stream. On the real car, a race in which each frame took 71 ms (median) instead of the added 100 ms delay skipped 682 waiting frames, and the time from frame arrival to command did not grow (114 ms in the first half, 106 ms in the second; `races/web_race_20261227_184829`, 2026-12-27).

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
- **Result:** Pass (8.4 ms at 1080p, 6.7 ms at 640×360, S8c; paper mat median 10.5 ms / p95 13.0 ms on the 5 clips at 848×478, resize included, after the hardening pass; S9d ~10–12 ms).

### TC-010: End-to-end processing time per frame

- **Verifies:** NFR-01, UC-04, UC-01
- **Preconditions:** development laptop; overlay encoding on its own thread (S11).
- **Steps:** (1) run `python -m app.run_video data/raw/sample_fpv.mp4 --out races/<id>`; (2) compute p95 of `ms_total` in `debug.csv`; (3) in the web app (sim source), read `proc_ms` and the bundle's `debug.csv` after a 60 s race.
- **Input data:** sample video (712 frames); 60 s sim race.
- **Expected result:** p95 of frame-input-to-command time ≤ 50 ms.
- **Result:** Pass on video, in the simulation and in the reference real-car race: video p95 15–18 ms; simulated web race p50 / p95 9.2 / 14.7 ms; real car 28.2 / 36.2 ms (`races/web_race_20261227_185222`). Known deviation: two other real-car races on 2026-12-27 ran at 13 fps with p95 96 ms, above the limit; the cause is open (see [known issues](10-demo-plan.md#known-issues)).

### TC-011: Wheel and speed commands in range

- **Verifies:** REQ-20, REQ-21, UC-01, UC-05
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
- **Result:** Pass. On the real car the web session runs the same `Pipeline`: 1486 frames, 1486 commands (`races/web_race_20261227_185222`).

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
- **Result:** Pass. The steering lock and speed of the real cars were measured and are in `app/sim/config/car_real_pink_new.yaml` and the other `car_real_*` files.

### TC-023: Tracks generated from a seed, with obstacles

- **Verifies:** REQ-43, REQ-44, UC-05, UC-06
- **Preconditions:** none.
- **Steps:** run `test_sim.py::test_track_from_seed_is_reproducible`, `::test_tracks_close_and_do_not_overlap`, `::test_catalogue_has_both_obstacle_kinds`, `::test_occluder_hides_centre_and_decoy_pulls`.
- **Input data:** `rand7` twice, `rand8`; all catalogue tracks.
- **Expected result:** the same seed gives an identical track and another seed a different one; every track is closed, does not overlap itself and has drivable bends; the catalogue places both obstacle kinds (occluder, decoy), which hide the centre line or pull the detection as configured.
- **Result:** Pass.

### TC-024: Lane exit detection in the simulation

- **Verifies:** REQ-45, UC-05
- **Preconditions:** none.
- **Steps:** run `test_sim_full.py::test_simcar_exit_is_counted_and_flagged` and `test_sim.py::test_benchmark_counts_exits_with_wrong_sign_steering`.
- **Input data:** full right lock at 60 % speed on `oval`; a PD controller with inverted steering gain.
- **Expected result:** at least one exit is counted with its time, the car is put back on the centre line and the reset is flagged to the pipeline; distance to first exit < total distance.
- **Result:** Pass.

### TC-025: Simulated camera latency

- **Verifies:** REQ-46, UC-05
- **Preconditions:** `car.yaml` latency 100 ms.
- **Steps:** run `test_sim.py::test_latency_and_speed_curve`.
- **Input data:** a 50 % speed command at t = 0, steps of 10 ms.
- **Expected result:** the car has not moved after 90 ms (inside the latency) and reaches the speed-curve value afterwards.
- **Result:** Pass.

### TC-026: Loop counting with loop times

- **Verifies:** REQ-47, UC-05
- **Preconditions:** none.
- **Steps:** run `test_sim.py::test_benchmark_nominal_clean_run`.
- **Input data:** `oval`, seed 0, 20 s, nominal car, no noise.
- **Expected result:** `laps` ≥ 1 and `lap_times` is in the result JSON.
- **Result:** Pass.

### TC-027: Benchmark run, metrics and JSON result with configuration hash

- **Verifies:** REQ-50, REQ-51, REQ-55, UC-06
- **Preconditions:** none.
- **Steps:** run `test_sim.py::test_benchmark_nominal_clean_run`, `test_sim_full.py::test_full_benchmark_drives_the_real_pipeline`, `::test_full_benchmark_is_reproducible`.
- **Input data:** `oval` in bypass and full-render modes, fixed seeds.
- **Expected result:** one call runs the controller with no operator input; each run's JSON has `config_hash`, `mean_abs_cte`, `fps`, `exits`, `laps`, `distance_to_first_exit_m`; `aggregate.json` is written; the same seed gives the same result.
- **Result:** Pass.

### TC-028: Automatic tuning of at most 8 parameters, scored on hold-out

- **Verifies:** REQ-53, REQ-54, UC-06
- **Preconditions:** none for the unit part; the S9 study for the system part.
- **Steps:** (1) run `test_sim.py::test_tuner_searches_at_most_8_parameters`, `::test_aggregate_p10_split_by_holdout`, `test_pure_pursuit.py::test_real_guard_replay_and_limits`; (2) system: `python -m app.training.tune` then `app/training/holdout_report.py` on hold-out cars.
- **Input data:** `PD_SPACE`, `PP_SPACE`; `oval` + `holdout` tracks; hold-out cars 100–119.
- **Expected result:** each search space has ≤ 8 parameters (PD 8, PP 7); the aggregate reports the hold-out p10 separately from the training tracks; the selected parameters are reported on hold-out cars not used for tuning.
- **Result:** Pass (S9: full-render hold-out p10 PD 20.5 → 29.4 m, PP 4.7 → 30.1 m).

### TC-029: Hand-marking lane points on video frames

- **Verifies:** REQ-56, UC-06
- **Preconditions:** extracted frames in `data/frames/` or `data/frames_paper/`.
- **Steps:** (1) run `python -m app.tools.label_frames` (dark mat) or `python -m app.tools.label_paper` (paper mat); (2) click lane points on a frame and save; (3) run the scoring tool.
- **Input data:** extracted PNG frames.
- **Expected result:** the clicked points are saved in `labels.json` and the scoring tool reads them.
- **Result:** Pass (manual, S4 and S9c: `data/frames/labels.json`, `data/frames_paper/labels.json` with 30 frames).

### TC-030: Generalisation to hold-out tracks in the simulation

- **Verifies:** NFR-07, UC-06
- **Preconditions:** `tuned.yaml`; 20 or more hold-out tracks not used for tuning.
- **Steps:** (1) run `python -m app.tools.eval_sim --config app/control/config/tuned.yaml` on 20+ hold-out tracks (e.g. `rand<seed>` seeds outside the training set) for 60 s each; (2) count runs with ≥ 1 loop and 0 exits.
- **Input data:** ≥ 20 hold-out tracks, randomised hold-out cars.
- **Expected result:** ≥ 90 % of the runs complete 1 loop with 0 lane exits.
- **Result:** Pass (2026-12-27): 19 of 20 tracks (95 %) with 0 exits, tracks `rand9001`–`rand9020`, seed 0, Pure Pursuit with PD fallback, `tuned.yaml`, full rendering, 60 s each, at least 5 loops per run. The one exit was on `rand9010` at 57.3 s. The nominal car was used, not randomised cars. Results: `races/eval_sim/tc030_rand20/`.

### TC-031: Closed-loop autonomous driving in the FPV simulation (Gate 2b)

- **Verifies:** REQ-02, REQ-45, REQ-47, UC-05
- **Preconditions:** `tuned.yaml` (S9b).
- **Steps:** run `python -m app.tools.eval_sim --config app/control/config/tuned.yaml --controller both` on the 5 gate tracks (`video`, `oval`, `s_bend`, `chicane`, `holdout`), 60 s each.
- **Input data:** nominal and randomised cars, render noise on.
- **Expected result:** 0 lane exits on every run; laps counted; the real `Pipeline` drives through the rendered FPV frames.
- **Result:** Pass (Gate 2b, S8; S9 gate sweep 0 exits, PP 79.1 m / 24 laps; S9b `races/eval_sim/s9b_ramp2`: 0/50 exits).

### TC-032: Web app served to a phone browser, one screen with KILL and Start race

- **Verifies:** REQ-60, REQ-64, NFR-08, UC-01, UC-02
- **Preconditions:** `python -m app.web.server --source sim`; a phone on the same local network as the laptop.
- **Steps:** (1) run `test_web.py::test_http_and_websocket` (`GET /` returns the page) and `::test_page_has_desktop_layout_keyboard_and_dead_man` and `::test_lan_address_is_an_address_a_phone_can_use`; (2) manual: open the phone address that the server prints (`http://<laptop-ip>:8000`) in the phone browser with no app installed, at 360 px width, portrait and landscape; (3) count the taps from the home screen to a running race; (4) press KILL, then ARM.
- **Input data:** none.
- **Expected result:** the page loads with no sideways scroll; KILL is in view in portrait and landscape; Start race is one tap from the home screen (≤ 2 taps); KILL stops the race and ARM releases it.
- **Result:** Pass on an emulated phone (2026-12-28, headless Edge with touch, 360×740 and 740×360, opened through the laptop's network address): no sideways scroll, KILL, ARM and Race in view, one tap started the race, KILL gave `killed` and ARM gave `idle`. Pass on a real phone (2026-12-28, same WiFi, sim source, checked by the operator): the page opened, an autonomous race ran, and the page worked in portrait and landscape.

### TC-033: Manual driving with on-screen controls and a dead man

- **Verifies:** REQ-61, UC-02
- **Preconditions:** web session with a fake car (logs every command).
- **Steps:** run `test_web.py::test_manual_joystick_drives_and_dead_man`, `::test_http_and_websocket` (joystick over WebSocket) , `::test_joystick_rejects_non_finite_values` and `::test_page_dead_man_kill_and_cap_behaviour` (the page script under Node: key repeat, context menu, blur, hidden tab, `Cmd`, speed cap, ramp, `-` / `=` cap steps, cruise and its five stop paths, pad `pointercancel`, long press on a pad, a pad still held while the mode changes or the phone turns) and `::test_page_phone_driving_screen_has_a_pad_on_each_side`; manual (phone): press Manual, hold both pads for 2 s, lift one thumb, then the other, in portrait and landscape; manual (laptop browser): press `M`, hold `W` and `A`, release `W`, then hold `W` and switch window.
- **Input data:** joystick `wheel` 70 / `speed` 40; `wheel` 30 / `speed` 20 over `/ws`; NaN / inf values; then no message. Keys `W`, `A`, window blur.
- **Expected result:** the car receives the joystick values; NaN / inf are ignored; with no joystick message for 0.5 s `speed` drops to 0 % and `wheel` is kept; keyboard: `W` ramps to the cap (60 %) in ~1 s (≤ 6 % on the first tick), `A` steers to `wheel` 0 %, releasing `W`, leaving the window or opening a context menu sends `speed` 0 % at once; lowering the cap clamps `speed` on the next tick; `Q` cruise holds the cap with no key held and `S`, `Q`, KILL, blur or leaving manual mode end it (`speed` 0 %); phone: video, KILL and both pads are in view without scrolling, in landscape the video fills the screen height or width with one pad on each side, both pads work together, and lifting the speed thumb sends `speed` 0 %.
- **Result:** Pass (keyboard checked in headless Edge: `W` 60 %, `A` wheel 0 %, release → 0 % in 23–42 ms, blur 29–34 ms, hidden tab 14–44 ms, mouse pad 90 % → 0 % in 13 ms, status poll included). Phone: a real-phone check on 2026-12-28 found that the pads did not fit the portrait screen and were both on the right in landscape; after the fix, portrait driving passed on the real phone, and the landscape video was reported as too small; it now fills the screen (533×300 instead of 283×159 on a 740×300 screen) and passed on an emulated touch phone (eight sizes, 360×560 to 1180×820). Landscape driving with the larger video then passed on the real phone too (operator check, sim source).

### TC-034: Start race, race timer and Stop from the web app

- **Verifies:** REQ-62, REQ-63, REQ-68, UC-01
- **Preconditions:** web session (fake car or sim).
- **Steps:** run `test_web.py::test_sim_race_writes_bundle` and `::test_race_timer_counts_down_and_stop_ends_the_race`.
- **Input data:** Start race, then Stop after ~0.3 s.
- **Expected result:** Start race starts the autonomous race and a bundle; `race_left_s` starts at ≤ 60 s and counts down; Stop sets `speed` 0 %, mode `idle`, clears the timer and closes the bundle.
- **Result:** Pass.

### TC-035: Emergency stop within 200 ms, latched

- **Verifies:** REQ-04, NFR-05, UC-01, UC-02
- **Preconditions:** web session with a fake car driving at 80 %.
- **Steps:** (1) run `test_web.py::test_kill_sends_zero_speed_within_200ms_and_latches` , `::test_http_and_websocket` (`POST /api/kill`), `::test_stale_control_send_after_kill_is_forced_neutral`, `::test_kill_race_with_running_control_thread_never_leaves_speed` and `::test_slow_websocket_command_does_not_block_http_kill`; (2) on the real car, wheels off the ground: press KILL on the page and measure the time to wheel stop on video.
- **Input data:** `kill()` while `speed` 80 %; joystick messages after the kill.
- **Expected result:** `speed` 0 % reaches the car < 200 ms after the request; no non-zero command reaches the car after `kill()` returns, even from a control step already in flight; joystick, Manual and Start race are ignored until Arm; a WebSocket command that blocks does not delay `POST /api/kill`.
- **Result:** Pass in the session (0.01–0.03 ms server side, ~1 ms WebSocket round trip) and up to the car's network link (`test_real_car.py::test_session_kill_reaches_the_car_fast`: speed 0 % is sent in under 50 ms). A throttle command reaches the real motor in about 14 ms (measured on 240 fps video). Step 2 on the real car: the neutral packet left 0.15–0.32 ms after KILL and the wheels stopped each time (3 times in manual, once in a race; checked by eye). The exact time from the button to the wheel stop was not measured on video; NFR-05 sets the limit for the command, not for the wheels.

### TC-036: Frame watchdog and client watchdog

- **Verifies:** REQ-05, UC-01
- **Preconditions:** web session driving at 60 %.
- **Steps:** run `test_web.py::test_frame_watchdog_zero_speed_after_500ms`, `::test_client_watchdog_kills_when_phone_goes_silent`, `::test_race_survives_silent_phone_by_default`, `::test_race_client_kill_is_opt_in`, `::test_corrupt_frames_and_source_errors_do_not_stop_the_loop`, `::test_killed_car_gets_active_neutral_when_frames_stop`, `::test_idle_car_gets_active_neutral_when_frames_stop`.
- **Input data:** the fake camera freezes; the phone goes silent for 0.3 s (client timeout) in manual and in a race; a camera that fails to decode every 5th frame and returns empty / float images.
- **Expected result:** `speed` 0 % is sent 450–650 ms after the last frame and `watchdog` is set in the status; a silent phone kills manual driving with reason `client lost`; in a race it sets `client_ok` false and the race goes on (kills only with `race_client_kill`); corrupt frames are counted in `errors` and the loop keeps driving on good frames; with frames stalled a killed or idle car still gets `wheel` 50 % / `speed` 0 % every watchdog tick.
- **Result:** Pass.

### TC-037: Live overlay video stream

- **Verifies:** REQ-65, UC-01, UC-02
- **Preconditions:** web session running.
- **Steps:** run `test_web.py::test_mjpeg_stream_gets_overlay_jpegs`; manual: watch `/video.mjpg` on the page.
- **Input data:** fake car frames at 25 fps.
- **Expected result:** the output thread publishes new JPEG overlay frames (sequence number grows, JPEG header `FF D8`); the page shows the live overlay.
- **Result:** Pass.

### TC-038: Record and close a race bundle from the web app

- **Verifies:** REQ-66, REQ-67, UC-03
- **Preconditions:** web session; `races_dir` set to a temporary folder.
- **Steps:** run `test_web.py::test_http_and_websocket` (`record`, joystick, `stop_record`, bundle zip download).
- **Input data:** WebSocket commands `record` / `stop_record`.
- **Expected result:** Record starts a `web_*` bundle; stop closes it (`summary.json` written); `GET /api/bundle/<id>` returns a zip with `telemetry.csv`; a path outside `races/` returns 404.
- **Result:** Pass.

### TC-039: Lap count on the web app

- **Verifies:** REQ-69, UC-01
- **Preconditions:** web session with and without a lap counter.
- **Steps:** run `test_web.py::test_race_lap_count_in_status`, `::test_no_lap_counting_reports_na`, `::test_sim_session_counts_laps`.
- **Input data:** a lap counter at 3 before the race, then 5, then 0 (source restarted); a source with no lap counter.
- **Expected result:** `laps` = loops since the race started (0, then 2), never negative after a restart; without lap counting `lap_counting` is false, `laps` is empty and the page shows `N/A`; the sim session counts laps from the referee.
- **Result:** Pass.

### TC-040: Drive session state machine (Idle / Manual / Race / Killed)

- **Verifies:** REQ-03, REQ-04, REQ-05, REQ-63, UC-01, UC-02
- **Preconditions:** web session with a fake car (`EDD-WebApp` state machine).
- **Steps:** run `test_web.py::test_manual_joystick_drives_and_dead_man` (Idle → Manual), `::test_race_timer_counts_down_and_stop_ends_the_race` (Idle → Race, Race → Idle on Stop), `::test_sim_race_writes_bundle` (Race → Idle after the race time), `::test_kill_sends_zero_speed_within_200ms_and_latches` (Manual → Killed, Killed → Idle on Arm), `::test_kill_during_race_stops_race_and_bundle` (Race → Killed), `::test_client_watchdog_kills_when_phone_goes_silent` (Manual → Killed on a silent phone), `::test_race_survives_silent_phone_by_default` (Race stays Race on a silent phone), `::test_rapid_command_storm_from_many_threads` (random transitions from 4 threads, then Kill), `::test_frame_watchdog_zero_speed_after_500ms` (FrameStall), `test_pd_image.py::test_no_state_stops_straight` (LaneLost: `speed` 0 %).
- **Input data:** command sequences on the session.
- **Expected result:** every transition of the state machine in `EDD-WebApp` happens on its trigger; `Killed` is left only by Arm; every transition into `Idle` or `Killed` sends `speed` 0 %.
- **Result:** Pass.

### TC-041: Operating mode selected at start

- **Verifies:** REQ-01, UC-01, UC-04, UC-05
- **Preconditions:** none.
- **Steps:** run `test_web.py::test_video_source_session`, `::test_sim_session_counts_laps`; then, with the car: `python -m app.web.server --source real`.
- **Input data:** `--source video`, `--source sim`; an unknown source.
- **Expected result:** the session uses `VideoFileCar` or `SimCar`; an unknown source is rejected.
- **Result:** Pass for all three sources. Real car: `races/web_race_20261227_185222`, `--source real`.

### TC-042: One-minute autonomous race on the physical track

- **Verifies:** NFR-04, REQ-07, UC-01
- **Preconditions:** `RealCar`; car calibrated; race mat; web app open in a browser.
- **Steps:** (1) place the car on the start line; (2) press Start race; (3) do not touch the controls until the race ends; (4) count loops and lane exits from `overlay.mp4`.
- **Input data:** the classroom race track (hand-drawn white mat, black lines).
- **Expected result:** at least 1 full loop in 60 s with 0 lane exits; the car stops by itself at 60 s.
- **Result:** Pass on a practice board (2026-12-27, `races/web_race_20261227_185222`, pink board with black lines): 4 loops of 12.6–12.8 s in 60 s, 0 lane exits, stopped by itself at 60.03 s. Loops and exits were counted from the car's camera video. To be repeated on the classroom track at the demo.

### TC-043: Full race with no internet connection

- **Verifies:** NFR-09, UC-01
- **Preconditions:** Windows laptop with Python 3.12 and `.venv`; internet disconnected (WiFi only to the car).
- **Steps:** (1) start `python -m app.web.server`; (2) run a 60 s race from the web page; (3) download the bundle.
- **Input data:** sim source now; the real car later.
- **Expected result:** the page, the race and the bundle work with no internet access.
- **Result:** Pass. The real-car race `races/web_race_20261227_185222` (60 s, 4 loops) was started from the web page and recorded while the laptop was on the car's WiFi. That network has no internet, and the laptop has one network adapter, so there was no other connection. The page loads nothing from the internet. The race folder is on the laptop.

### TC-044: Real-car race recording (To Do #9)

- **Verifies:** REQ-33, REQ-34, REQ-35, REQ-36, NFR-06, UC-03
- **Preconditions:** TC-042 set-up.
- **Steps:** (1) record a race from the web app; (2) open the bundle; (3) run `check_docs.py`; (4) compare the row count with the number of received camera frames.
- **Input data:** a real race.
- **Expected result:** `original.mp4`, `overlay.mp4`, `telemetry.csv` (`time,frame,wheel,speed`, one row per source frame at the original frame rate) in a new `races/real_*` folder.
- **Result:** Pass with a remark (`races/web_race_20261227_185222`): `original.mp4`, `overlay.mp4` and `telemetry.csv` hold 1486 frames each, and `check_docs.py` accepts the CSV. The car sent 16 more frames (1 %) that were skipped because a newer one was waiting (`REQ-11`); they are in none of the files. The folder is named `web_race_*`, not `real_*`.
