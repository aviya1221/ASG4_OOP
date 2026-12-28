<!--
LECTURER GUIDELINES: USE CASES (lecture 02a, slides 3, 7, 8, 9, 10, 11, 22)
(Hidden on GitHub, visible when editing.)

"Use cases: requirements as user goals."
Answers: How do users interact with it?
Written by: analyst, UX designer. Read by: developers, testers, client.
When: with the SRS (use cases are an SRS appendix).
Cheat sheet: how each actor reaches a goal, including the errors.

Use-case template (slide 7):
1. Name and ID: verb phrase, e.g. "UC-01 Run autonomous 1-minute race"
2. Actor: who starts it (a person or another system)
3. Preconditions: what must be true before it starts
4. Main success flow: numbered steps, actor and system alternating
5. Alternative flows: branches and errors, numbered from the step they leave (e.g. 2a., 3a.)
6. Postconditions: what is guaranteed when it ends

Use-case diagram (slide 10) and Activity diagram (slide 11) go here.
User stories (slide 8): "As a <role>, I want <goal> so that <benefit>" plus
Given / When / Then acceptance criteria.

FOR OUR PROJECT (Ex4: The Amazing Race)
Each use case lists the requirements it covers (REQ-nn, NFR-nn), so the SRS
traceability matrix can fill its "Use case" column.
Cover:
- UC-01 Run autonomous 1-minute race (no human in the loop)
- UC-02 Drive and play with RC car manually from smartphone web app
- UC-03 Record race video, yellow lane-center overlay, and frame-synced CSV
- UC-04 Run preliminary gate overlay on prerecorded FPV video (Guideline 2a)
- UC-05 Run closed-loop autonomous drive in FPV simulation (Guideline 2b)
- UC-06 Calibrate/train controller and run benchmark suite (To Do #7)
-->

# Use Cases — Ex4: The Amazing Race

## Actors

| Actor | Kind | Role |
|-------|------|------|
| Race operator (student) | Primary, person | Drives the car from a phone or the laptop, starts and stops races, records races |
| Developer (student) | Primary, person | Runs the pipeline on recorded video, runs the simulation, calibrates, tunes and benchmarks |
| Lecturer / evaluator | Secondary, person | Accepts the Gate and the race; reads the race bundles |
| Race timer | Primary, system | Ends an autonomous race 60 s after it starts |
| RC car with FPV camera | Secondary, external system | Sends camera frames; receives `<wheel, speed>` |
| FPV simulation | Secondary, external system | Renders camera frames for a simulated car; receives `<wheel, speed>` |

## Use-Case Diagram

Actors are outside the system boundary. `include` marks a use case that always runs as part of another; `extend` marks one that runs only on the operator's choice.

```mermaid
flowchart LR
    Op([Race operator])
    Dev([Developer])
    Timer([Race timer])
    Car[[RC car + FPV camera]]
    Sim[[FPV simulation]]
    Eval([Lecturer / evaluator])

    subgraph SYS[Ex4 autonomous racing system]
        UC01((UC-01 Run autonomous 1-minute race))
        UC02((UC-02 Drive car manually from phone))
        UC03((UC-03 Record race bundle))
        UC04((UC-04 Run Gate overlay on recorded video))
        UC05((UC-05 Run closed-loop drive in simulation))
        UC06((UC-06 Calibrate controller and run benchmark))
    end

    Op --> UC01
    Op --> UC02
    Timer --> UC01
    Dev --> UC04
    Dev --> UC05
    Dev --> UC06
    UC01 --- Car
    UC02 --- Car
    UC05 --- Sim
    UC06 --- Sim
    UC04 -. include .-> UC03
    UC01 -. extend .-> UC03
    UC02 -. extend .-> UC03
    UC06 -. include .-> UC05
    UC03 --- Eval
```

## Use Cases

### UC-01: Run autonomous 1-minute race

- **Actor:** Race operator (starts the race); Race timer (ends it).
- **Preconditions:** The car is on the track and powered; the laptop receives camera frames; the web app is open on the phone or the laptop; the car is calibrated.
- **Main success flow:**
  1. The operator presses Start race in the web app.
  2. The system starts the 60 s race timer, starts recording (UC-03) and switches to autonomous mode.
  3. For each new camera frame, the system finds the lane middle line, computes `wheel` and `speed`, and sends them to the car.
  4. The system shows the live overlay, the remaining time and the loop count in the web app.
  5. The race timer reaches 60 s.
  6. The system sets `speed` to 0%, stops recording and shows the race summary.
- **Alternative flows:**
  - 1a. The camera stream is not available: the system refuses to start and shows "no camera".
  - 3a. No lane line is found in a frame: the system keeps the last lane estimate and lowers `speed` by the lower confidence.
  - 3b. No lane estimate exists at all: the system commands `wheel` 50% and `speed` 0% until a lane is found again.
  - 3c. No new frame arrives for 500 ms: the system sets `speed` to 0% and shows "video lost"; the race ends.
  - 3d. The operator presses the emergency stop: the system sets `speed` to 0% within 200 ms, ends the race and saves the bundle recorded so far.
  - 3e. The operator presses Stop: the flow continues at step 6.
- **Postconditions:** The car is stopped (`speed` 0%); the race bundle is saved under `races/`.
- **Covered requirements:** REQ-01, REQ-03, REQ-04, REQ-05, REQ-07, REQ-11, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-60, REQ-62, REQ-63, REQ-64, REQ-65, REQ-68, REQ-69, NFR-01, NFR-04, NFR-05, NFR-08, NFR-09.

### UC-02: Drive and play with RC car manually from the website

- **Actor:** Race operator.
- **Preconditions:** The car is powered; the phone is on the same local network as the laptop.
- **Main success flow:**
  1. The operator opens the web app address in the phone browser.
  2. The system shows the manual drive screen with the live camera view and the emergency stop.
  3. The operator moves the on-screen `wheel` and `speed` controls.
  4. The system sends each new `<wheel, speed>` to the car.
  5. The operator releases the controls.
  6. The system sends `wheel` 50% with `speed` 0%.
- **Alternative flows:**
  - 1a. The laptop server is not reachable: the browser shows a connection error; nothing is sent to the car.
  - 3a. The operator presses Record: the system records the session (UC-03) while driving continues.
  - 4a. The connection to the phone drops for 500 ms: the system sets `speed` to 0%.
  - 4b. The operator presses the emergency stop: the system sets `speed` to 0% within 200 ms.
- **Postconditions:** The car is stopped; if recording was on, the bundle is saved.
- **Covered requirements:** REQ-04, REQ-60, REQ-61, REQ-64, REQ-65, NFR-05.

### UC-03: Record race video, overlay, and frame-synchronized CSV

- **Actor:** Race operator (by Record, or as part of UC-01); Developer (as part of UC-04).
- **Preconditions:** Frames are arriving from a source (car, simulation or video file); `races/` is writable.
- **Main success flow:**
  1. The actor starts recording.
  2. The system creates a new race folder under `races/`.
  3. For each source frame, the system stores the original frame, draws the yellow middle line with the `wheel` and `speed` values on a copy, and writes one telemetry row `time,frame,wheel,speed`.
  4. The actor stops recording, or the race ends.
  5. The system closes `original.mp4`, `overlay.mp4` and `telemetry.csv`.
- **Alternative flows:**
  - 2a. The disk is full or the folder cannot be created: the system shows an error and does not start recording; driving is not affected.
  - 3a. A frame arrives with a timestamp step larger than the nominal one (VFR): the system writes the row with the real timestamp of that frame.
  - 3b. No lane estimate exists for a frame: the system still writes the row, with the commands actually sent.
- **Postconditions:** The race folder holds the three files; `telemetry.csv` has exactly one row per source frame.
- **Covered requirements:** REQ-30, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35, REQ-36, REQ-37, REQ-66, REQ-67, NFR-06.

### UC-04: Process prerecorded FPV video with real-time lane and control overlay

- **Actor:** Developer (Preliminary Gate 2a).
- **Preconditions:** A recorded FPV video is on disk; the camera configuration file exists.
- **Main success flow:**
  1. The developer runs the pipeline on the video with an output folder.
  2. The system reads each frame with its timestamp.
  3. The system finds the lane middle line and computes `wheel` and `speed` for the frame.
  4. The system records the frame, the overlay and the telemetry row (UC-03).
  5. At the end of the video, the system prints the frame count and the processing times.
- **Alternative flows:**
  - 1a. The video file cannot be opened: the system stops with an error message and writes no folder.
  - 3a. Only one lane line is visible: the system estimates the middle line from that line and the lane-width model.
  - 3b. No lane line is visible: the system keeps the last estimate with lower confidence.
- **Postconditions:** A race folder with `original.mp4`, `overlay.mp4` and a valid `telemetry.csv` exists for the video.
- **Covered requirements:** REQ-01, REQ-02, REQ-10, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-20, REQ-21, REQ-30, REQ-31, REQ-32, NFR-01, NFR-02.

### UC-05: Execute closed-loop autonomous control in FPV simulation

- **Actor:** Developer (Preliminary Gate 2b).
- **Preconditions:** The simulation is configured with the measured camera and car parameters.
- **Main success flow:**
  1. The developer starts a simulation run with a track seed.
  2. The system generates the track and places the simulated car at the start.
  3. The system renders the FPV frame of the simulated car.
  4. The system finds the lane middle line, computes `wheel` and `speed`, and applies them to the simulated car.
  5. Steps 3–4 repeat until a loop is completed or the time limit is reached.
  6. The system reports the loops, loop times and lane exits.
- **Alternative flows:**
  - 2a. Obstacles are enabled: the system places small static obstacles on the track.
  - 4a. The simulated car leaves the road: the system records a lane exit and ends the run.
  - 4b. A latency is configured: the system delays the frames by that latency before step 4.
- **Postconditions:** The run result (loops, exits, times) is saved; a recorded run has a race bundle.
- **Covered requirements:** REQ-01, REQ-02, REQ-20, REQ-21, REQ-25, REQ-40, REQ-41, REQ-42, REQ-43, REQ-44, REQ-45, REQ-46, REQ-47, NFR-04.

### UC-06: Calibrate controller parameters and run benchmark suite

- **Actor:** Developer.
- **Preconditions:** The simulation runs (UC-05); hand-labelled frames of the real videos exist.
- **Main success flow:**
  1. The developer starts a tuning run with a set of training track seeds.
  2. The system runs the controller on each track (UC-05) and changes at most 8 parameters to improve the score.
  3. The system scores the best parameters on hold-out tracks.
  4. The system runs the detector on the labelled real frames and reports its error.
  5. The system saves the results with the configuration hash and writes the new configuration file.
- **Alternative flows:**
  - 2a. The tuning budget runs out before improvement: the system keeps the best parameters found so far.
  - 3a. The hold-out score is lower than the current configuration: the system keeps the current configuration and reports the gap.
  - 4a. A labelled frame is missing: the system skips it and lists it in the report.
- **Postconditions:** A benchmark result file exists; the configuration file holds the accepted parameters.
- **Covered requirements:** REQ-17, REQ-27, REQ-38, REQ-43, REQ-50, REQ-51, REQ-52, REQ-53, REQ-54, REQ-55, REQ-56, NFR-03, NFR-07.

## Activity Diagrams

**UC-01 Run autonomous 1-minute race** (main flow with alternatives 1a, 3a–3e):

```mermaid
flowchart TD
    A([Operator presses Start race]) --> B{Camera stream available?}
    B -- no --> B1[Show 'no camera'] --> Z([End])
    B -- yes --> C[Start 60 s timer and recording]
    C --> D[Receive newest frame]
    D --> E{Frame within 500 ms?}
    E -- no --> S[Set speed 0%]
    E -- yes --> F{Lane line found?}
    F -- yes --> G[Update lane estimate]
    F -- no --> H{Last estimate exists?}
    H -- yes --> G2[Keep last estimate, lower confidence]
    H -- no --> I[wheel 50%, speed 0%]
    G --> J[Compute wheel and speed]
    G2 --> J
    J --> K[Send command to car and record frame]
    I --> K
    K --> L{Emergency stop, Stop or 60 s?}
    L -- no --> D
    L -- yes --> S
    S --> T[Close race bundle and show summary] --> Z
```

**UC-04 Process prerecorded FPV video** (main flow with alternatives 1a, 3a, 3b):

```mermaid
flowchart TD
    A([Developer runs pipeline on video]) --> B{Video opens?}
    B -- no --> B1[Print error] --> Z([End])
    B -- yes --> C[Create race folder]
    C --> D[Read next frame and timestamp]
    D --> E{Lane lines visible?}
    E -- both --> F[Fit middle line]
    E -- one --> G[Middle line from one line plus width model]
    E -- none --> H[Keep last estimate, lower confidence]
    F --> I[Compute wheel and speed]
    G --> I
    H --> I
    I --> J[Write original frame, overlay frame and telemetry row]
    J --> K{More frames?}
    K -- yes --> D
    K -- no --> L[Close files and print timing] --> Z
```

## User Stories

1. **As a** race operator, **I want** to start an autonomous race with one tap **so that** the car drives the 1-minute race without me.
   - **Given** the car is on the track and the web app is open
   - **When** I press Start race
   - **Then** the car drives on its own and stops with `speed` 0% after 60 s
2. **As a** race operator, **I want** an emergency stop on every screen **so that** I can stop the car at once if it heads off the track.
   - **Given** the car is moving in any mode
   - **When** I press the emergency stop
   - **Then** the car receives `speed` 0% within 200 ms
3. **As a** race operator, **I want** to drive the car from my phone **so that** I can test the car and the track before a race.
   - **Given** the phone is on the laptop's network
   - **When** I move the on-screen controls
   - **Then** the car steers and moves forward as commanded, and stops when I release them
4. **As a** lecturer, **I want** every race recorded as a bundle **so that** I can check the commands against the video frame by frame.
   - **Given** a race has ended
   - **When** I open its folder under `races/`
   - **Then** I find `original.mp4`, `overlay.mp4` and `telemetry.csv` with one row per frame
5. **As a** developer, **I want** to run the pipeline on a recorded video **so that** I can show Gate 2a without the car.
   - **Given** the sample FPV video is on disk
   - **When** I run the pipeline on it
   - **Then** every frame shows the yellow middle line with `wheel` and `speed`, and `telemetry.csv` passes the check script
6. **As a** developer, **I want** to tune the controller on generated tracks **so that** it also drives a track it has not seen.
   - **Given** a set of training and hold-out track seeds
   - **When** I run the tuning and the benchmark
   - **Then** I get a result file with the hold-out score for the chosen parameters
