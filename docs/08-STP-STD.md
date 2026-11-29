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

### TC-001: Compute yellow lane middle line and wheel/speed overlay on FPV video

_TODO: Fill in Verifies, Preconditions, Steps, Input data, and Expected result._
