# Meaning checklist per document (Ex4: The Amazing Race)

These are the checks the script cannot make. They are derived from the lecturer's definitions (lecture 02a "Software Engineering Documents", lecture 03a "Software Project Management") and the Ex4 assignment brief ("The Amazing Race: Real-time Autonomous Control of RC cars"). The guideline block at the top of each file is the full source. If this list and a guideline block ever disagree, the guideline block wins.

## Contents

- [Every document](#every-document)
- [README](#readme)
- [Doc 02: SoW](#doc-02-sow)
- [Doc 03: SRS](#doc-03-srs)
- [Doc 04: Use cases](#doc-04-use-cases)
- [Doc 05: Simulation review (To Do 3 & 4)](#doc-05-simulation-review-to-do-3--4)
- [Doc 06: Control and overlay design (To Do 5 & 6 — SDD + EDD)](#doc-06-control-and-overlay-design-to-do-5--6--sdd--edd)
- [Doc 07: Training and benchmark (To Do 7)](#doc-07-training-and-benchmark-to-do-7)
- [Doc 08: STP / STD (To Do 8)](#doc-08-stp--std-to-do-8)
- [App README & Races folder (To Do 9)](#app-readme--races-folder-to-do-9)
- [Doc 10: Demo plan (To Do 10)](#doc-10-demo-plan-to-do-10)
- [Doc 11: Conclusion (To Do 11)](#doc-11-conclusion-to-do-11)
- [Across documents](#across-documents)
- [TODO.md](#todomd)

## Every document

The lecturer's three rules (02a slide 2):

- **Written for its reader.** The SRS is for developers, testers and the client, so it avoids implementation jargon. The EDD section is for implementers, so it is precise about classes, algorithms and flows.
- **Traced** to the documents before and after it, using the shared IDs (`D-n`, `REQ-nn`, `NFR-nn`, `UC-nn`, `SDD §2.n`, `EDD-<Name>`, `TC-nnn`, `ADR-n`, `R-n`).
- **Kept current.** A change in one document that makes another one wrong is a contradiction until both are updated.

Ex4 assignment brief limits and rules that apply everywhere:

- **Need-to-work challenge:** design only what can be implemented and demonstrated live in class.
- **Minimal passing threshold:** at least 1 full loop on the track in under 1 minute without leaving the lane; racing goal is maximizing loops in 1 minute.
- **Preliminary Gate (Guideline 2):** before getting the physical RC mini car, the system must demonstrate:
  - **2a:** Real-time computation and rendering of the lane middle line (e.g., yellow) and required `wheel` (%) and `speed` (%) controls on the given FPV video.
  - **2b:** A related FPV car simulation (as close as possible to the physical FPV car video and control nature) demonstrating the autonomous control solution.
- **Autonomous racing mode ("no human in the loop"):** during an autonomous race, the computer performs 100% of steering (`wheel`) and throttle (`speed`, forward only, no reverse) autonomously.
- **KISS Smartphone Web App:** provides both (a) manual play/teleoperation from the smartphone to drive/test the car, (b) autonomous race start/stop/emergency kill-switch and live overlay viewing, and (c) full race recording producing the three required To Do #9 artifacts (`original.mp4`, `overlay.mp4`, and `telemetry.csv` with `<time, frame, wheel, speed>` at the original video frame rate).

## README

(02a slide 20; Ex4 To Do #1)

- The first line under the title says what the system is, in one sentence.
- To Do #1 puts the problem definition and project scope summary here (with the formal detailed SoW in `docs/02-SoW.md`).
- The required sections are present: problem statement, scope, preliminary gate, quick start, usage example, configuration and environment, running the tests, repository structure, how to contribute, license and contact.
- Quick start is KISS (usable by a non-CS student) and uses real commands. No secrets or API keys anywhere.

## Doc 02: SoW

(02a slides 3-4; 03a slides 11-14)

- **Objectives:** the autonomous FPV racing problem, preliminary gate and 1-minute race goal.
- **Deliverables:** a table of concrete deliverables with IDs (`D-1`..`D-7`) and measurable acceptance criteria. "A working system" is the lecturer's example of a vague deliverable.
- **In and out of scope:** both `### In scope` and `### Out of scope` are explicitly populated.
- **Milestones:** includes `M1` (Preliminary Gate 2a + 2b to receive the RC car), `M2` (Calibration, Training & Smartphone Web App), and `M3` (Recorded Races & Live Class Demo).
- Nothing promised in the SoW is missing from the SRS, and nothing in the SRS falls outside the SoW.

## Doc 03: SRS

(02a slides 5-6, 19; 03a slide 5; Ex4 To Do #2)

- **What, not how.** Requirements describe observable behaviour and qualities. Specific libraries or internal class names belong in `06-control-and-overlay-design.md`.
- Functional requirements read "The system shall...", **one behaviour per ID**.
- Non-functional requirements (`NFR-nn`) are measurable: number, unit and condition (e.g., frame latency in ms / FPS, 1 loop in <= 60 s with 0 off-lane exits, 100% CSV frame sync).
- Each requirement is unambiguous, verifiable, complete, consistent, traceable (to a `D-n`) and prioritised (MoSCoW).
- **All 7 Ex4 feature groups (`F0`..`F6`) are covered:**
  - `F0` (`REQ-01..09`): Core modes (Sim / Recorded Video / Live RC Car), 60s race timer, emergency stop
  - `F1` (`REQ-10..19`): FPV video capture & real-time lane center detection
  - `F2` (`REQ-20..29`): Autonomous control loop (`wheel` % and `speed` %, no reverse)
  - `F3` (`REQ-30..39`): Real-time video overlay (yellow centerline + wheel/speed HUD) & synchronized CSV/video race recording
  - `F4` (`REQ-40..49`): FPV simulation environment
  - `F5` (`REQ-50..59`): Training/calibration mechanism & benchmark evaluation
  - `F6` (`REQ-60..69`): KISS smartphone web app (manual play/drive mode, autonomous race control, and To Do #9 recording trigger)
- The appendices exist: use cases (link to `04-use-cases.md`), data dictionary (defining `wheel`, `speed`, `frame`, `time`, CTE, etc.) and traceability matrix.

## Doc 04: Use cases

(02a slides 7-11)

- Names are verb phrases (e.g., `UC-01 Run autonomous 1-minute race`, `UC-02 Drive and record car manually from smartphone`).
- The actor is who starts the use case: a person (Student / Race Operator) or an external system/timer.
- Preconditions are things that must be true before it starts.
- The main success flow has numbered steps, alternating between actor and system.
- **Alternative flows include errors** and are numbered from the step they leave (`2a.`, `3a.`), such as lane lost, camera feed disconnected, or emergency stop pressed.
- Postconditions state what is guaranteed at the end (e.g., car stopped, `original.mp4`, `overlay.mp4`, and `telemetry.csv` flushed and saved).
- Each use case lists the `REQ-nn` / `NFR-nn` it covers.
- Use-case diagram and activity diagrams match the text flows.
- User stories follow "As a ... I want ... so that ..." with Given / When / Then acceptance criteria.

## Doc 05: Simulation review (To Do 3 & 4)

(Ex4 To Do #3 & #4; PDR package, 03a slide 6; ADRs, 02a slide 21)

- Covers To Do #3 ("Perform a short technical review on related simulations") and To Do #4 ("Find or construct your optimal simulation — as close as possible to the real video and control nature of the RC mini car").
- **Every candidate simulation evaluated has clear comparison criteria** (FPV camera perspective fidelity, wheel/speed control physics, real-time FPS, track customization, KISS ease of setup).
- Hands-on spikes have concrete evidence (what was tested, findings, screenshots/links in `docs/assets/`).
- Architecture Decision Records (`ADR-1`, `ADR-2`, ...) justify the chosen/constructed optimal simulation and why alternatives were rejected.
- Sim-to-Real gap and technical risks (`R-1`, `R-2`, ...) have concrete mitigations.

## Doc 06: Control and overlay design (To Do 5 & 6 — SDD + EDD)

(02a slides 9, 12-17; 03a slides 6-7; Ex4 To Do #5 & #6)

- Combines **Part A: System Architecture (SDD)** and **Part B: Detailed Engineering Design (EDD)** in one cohesive document:
  - **Part A (SDD):** Context, Decomposition (`### 2.1`..`### 2.6` so the traceability matrix can cite `SDD §2.n`), Interfaces, Data, Deployment (Component & Deployment Mermaid diagrams), Rationale, Requirement Allocation (every `REQ-nn` allocated to a component).
  - **Part B (EDD):** Contains the 8 lecturer EDD sections and explicit component designators (`EDD-Vision`, `EDD-Control`, `EDD-Telemetry`, `EDD-Sim`, `EDD-WebApp`):
    1. Module and class design (Mermaid `classDiagram` with `+`/`-` visibility and multiplicities)
    2. Algorithms and data structures (lane middle-line detection, yellow centerline + wheel/speed HUD overlay, steering `wheel` % and forward-only `speed` % control loop)
    3. Database schema and data formats (exact `telemetry.csv` schema `<time, frame, wheel, speed>` at original video FPS + video stream formats)
    4. Sequence diagrams for key flows (Mermaid `sequenceDiagram` for real-time frame -> lane center -> control -> overlay & CSV recording, plus smartphone manual/auto control)
    5. Error handling and edge cases (including Mermaid `stateDiagram-v2` for the controller lifecycle and off-lane/disconnection recovery)
    6. Configuration and performance budget (per-frame ms budget adding up to real-time FPS)
    7. Alternatives considered and trade-offs
    8. Testing and rollout plan (plus API / WebSocket endpoints for the smartphone web app and `my-car-control` hardware adapter)

## Doc 07: Training and benchmark (To Do 7)

(Ex4 To Do #7)

- Explicitly defines the **training / calibration mechanism** in both:
  1. Simulation environment
  2. Real FPV videos from the RC car (including data recorded via smartphone manual driving or sample videos)
- Defines the **Sim-to-Real transfer** procedure.
- Defines a quantitative **benchmark suite** (Cross-Track Error [CTE], heading stability, processing FPS, lane-keeping survival rate, lap time, and total loops in 60 seconds) evaluated identically on simulation and real videos.

## Doc 08: STP / STD (To Do 8)

(02a slides 18-19; Ex4 To Do #8; 03a slide 7)

- STP: scope and items under test, test levels (unit, integration, simulation system, physical track acceptance), unit tests per class (covering every class in `06-control-and-overlay-design.md`), approach and tools, environment and test data, entry and exit criteria, schedule, roles and risks.
- STD: every test case (`TC-001`, `TC-002`, ...) has an ID and title, `Verifies:` (`REQ-nn` / `NFR-nn` / `UC-nn`), preconditions, steps, input data and a concrete expected result.
- Includes explicit test cases for Preliminary Gate 2a (overlay on real video), Preliminary Gate 2b (autonomous loop in simulation), smartphone manual driving + recording, and To Do #9 artifact verification (`original.mp4`, `overlay.mp4`, `telemetry.csv` frame sync).

## App README & Races folder (To Do 9)

(02a slides 20-21; Ex4 To Do #9)

- `app/README.md` documents the implementation structure, quick start, and attribution/license for reused code (such as `naomital/my-car-control`).
- `races/README.md` documents the race recording convention.
- Every recorded race directory under `races/<race_id>/` contains:
  1. `original.mp4` (raw FPV video)
  2. `overlay.mp4` (video with yellow middle line + Wheel % and Speed % overlay)
  3. `telemetry.csv` with header `time,frame,wheel,speed` at the original video frame rate (no reverse).

## Doc 10: Demo plan (To Do 10)

(03a slides 15-16; Ex4 To Do #10)

- Structured for the live class demo (<= 10 minutes, leaving time for Q&A): context, live scenario (both autonomous 1-minute race and smartphone web app control/recording), evidence against requirements and benchmark metrics, lessons learned, Q&A.
- Every row in the demo script maps to a `REQ-nn` or `UC-nn`.
- Includes a pre-recorded backup video and hardware/lighting fallback plan.

## Doc 11: Conclusion (To Do 11)

(03a slide 17; Ex4 To Do #11)

- Concise summary of the **framework results** (loops completed in 1 minute, lane-keeping accuracy, FPS, simulation vs. real car benchmark comparison).
- Plan vs. actual against the `02-SoW.md` deliverables (`D-1`..`D-7`) and milestones (`M1`..`M3`).
- Retrospective (keep, stop, start) and future work.

## Across documents

- **Names are consistent.** The same actor, component and class names are used across SRS, Use Cases, Design, and STP/STD.
- **Traceability holds in both directions:** `D-n` (SoW) -> `REQ-nn` / `NFR-nn` (SRS) -> `UC-nn` (use cases) -> `SDD §2.n` & `EDD-<Name>` (Design) -> `TC-nnn` (STD).
- **Diagrams sit in the right document** (02a slide 9):
  - Use case and activity diagrams: `03-SRS.md` / `04-use-cases.md`
  - Component, deployment, class, sequence, and state machine diagrams: `06-control-and-overlay-design.md` (and state machines also allowed in `08-STP-STD.md`)
  - Gantt chart: `02-SoW.md` / `11-conclusion.md`

## TODO.md

- A ticked checkbox whose section is still empty contradicts the commit rules ("tick the checkbox in the same commit that finishes the task").
- Tasks map cleanly to the 11 items in the Ex4 To Do list.
