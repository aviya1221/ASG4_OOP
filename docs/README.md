# Documentation guide (Ex4: The Amazing Race)

This explains how the documents in this folder fit together for **Ex4: The Amazing Race: Real-time Autonomous Control of RC cars**. It is based on the lecturer's slides (Boaz Ben-Moshe, Intro2SE) and the Ex4 assignment brief:

- **Lecture 02a: Software Engineering Documents** (SOW, SRS, use cases, SDD, EDD, API docs, STP/STD, README)
- **Lecture 03a: Software Project Management** (milestones, risks, roles, the demo, closing the project)

> **Every document file starts with a hidden comment block (`<!-- ... -->`) holding the lecturer's definition of that document.**
> You see it when you edit the file; GitHub hides it when it renders the page. Fill each section according to that definition.

## The chain of documents

| Step | Ex4 To Do | Our file | Lecturer's document | Answers | Written by | Read by |
|------|-----------|----------|---------------------|---------|------------|---------|
| 1 | To Do #1 | [README.md](../README.md) | README | What is the problem & scope; how do I install, run, verify the Preliminary Gate? | Maintainers | New developers, users, TAs |
| 2 | To Do #1 (formal) | [02-SoW.md](02-SoW.md) | Scope of Work | What is delivered (`D-1..D-7`), when (`M1..M3`), and how is it accepted? | Project manager, client | Client, management, team |
| 3 | To Do #2 | [03-SRS.md](03-SRS.md) | SRS | What must the autonomous control, overlay, sim, and smartphone web app do? | Analyst, product owner | Developers, testers, client |
| 4 | To Do #2 (appendix) | [04-use-cases.md](04-use-cases.md) | Use cases | How do actors (Student on Smartphone, Autonomous Controller, TA) interact with it? | Analyst, UX designer | Developers, testers, client |
| 5 | To Do #3 & #4 | [05-simulation-review.md](05-simulation-review.md) | PDR Technical Review & Spikes | Which FPV car simulations exist, how did they compare in spikes, and why is our chosen/built simulation optimal? | The team | The team, reviewers |
| 6 | To Do #5 & #6 | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) | Combined SDD + EDD (+ API docs) | Part A (SDD): How is the whole system structured? Part B (EDD): How are the lane-center overlay, control loop, CSV recorder, and smartphone web app built? | Architect & component engineers | Team leads, implementers, reviewers |
| 7 | To Do #7 | [07-training-and-benchmark.md](07-training-and-benchmark.md) | Training & Benchmark Specification | How do we calibrate/train and benchmark the car in simulation and on real FPV videos? | Control / ML engineer | Developers, testers, reviewers |
| 8 | To Do #8 | [08-STP-STD.md](08-STP-STD.md) | STP / STD | How will we test every class and requirement; which exact test cases (`TC-nnn`)? | Test lead / test engineers | QA team, PM / testers, auditors |
| 9 | To Do #4–#7, #9 | [../app/](../app/README.md) & [../races/](../races/README.md) | Implementation & Recorded Race Artifacts | Code, smartphone web app, and recorded race bundles (`original.mp4`, `overlay.mp4`, `telemetry.csv`) | Developers | Users, TAs, evaluators |
| 10 | To Do #10 | [10-demo-plan.md](10-demo-plan.md) | The demo (lecture 03a) | Does it meet the requirements live in class? | The team | Lecturer, class |
| 11 | To Do #11 | [11-conclusion.md](11-conclusion.md) | Closing the project (lecture 03a) | What are the framework results, and plan versus actual? | The team | Lecturer |

The lecturer's three rules for every document:

1. Write each document **for its reader**.
2. **Trace** it to the documents before and after it.
3. **Keep it current** as the code changes.

## Shared ID scheme (traceability)

"Traceability ties the documents together" (lecture 02a, slide 19). Every item gets an ID so the next document can point back at it:

| Prefix | Meaning | Defined in | Example |
|--------|---------|------------|---------|
| `D-n` | Deliverable | [02-SoW.md](02-SoW.md) | `D-2` Real-time lane & control overlay engine |
| `REQ-nn` | Functional requirement | [03-SRS.md](03-SRS.md) | `REQ-11` The system shall... |
| `NFR-nn` | Non-functional requirement | [03-SRS.md](03-SRS.md) | `NFR-01` Frame latency <= 50 ms |
| `UC-nn` | Use case | [04-use-cases.md](04-use-cases.md) | `UC-01` Run autonomous 1-minute race |
| `SDD §2.n` | Component (section in Part A of Design) | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) | `SDD §2.2` Control Loop Service |
| `EDD-<Name>` | Detailed design of one component (Part B of Design) | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) | `EDD-Vision`, `EDD-Control`, `EDD-Telemetry`, `EDD-Sim`, `EDD-WebApp` |
| `TC-nnn` | Test case | [08-STP-STD.md](08-STP-STD.md) | `TC-001` |
| `R-n` | Risk | [02-SoW.md](02-SoW.md) / [05-simulation-review.md](05-simulation-review.md) | `R-1` Lighting change on physical track |
| `ADR-n` | Architecture decision record | [05-simulation-review.md](05-simulation-review.md) | `ADR-1` Optimal FPV simulation choice |

Requirement number ranges per Ex4 feature group:

| Feature | Requirement IDs | Scope |
|---------|-----------------|-------|
| `F0` Core System, Operating Modes & Safety | `REQ-01` to `REQ-09` | Mode selection (Simulation / Recorded Video / Live RC Car), 60-second race timer, emergency stop, autonomous no-human-in-the-loop mode |
| `F1` FPV Video Acquisition & Real-Time Lane Detection | `REQ-10` to `REQ-19` | Frame capture, perspective/ROI preprocessing, lane boundaries & middle-line calculation, lane-loss detection |
| `F2` Autonomous Real-Time Control Loop | `REQ-20` to `REQ-29` | Steering (`wheel` %, 50% straight, 55% slight right) and speed (`speed` %, forward only / no reverse) control law, curve speed adaptation, hardware/sim command dispatch |
| `F3` Video Overlay & Synchronized Race Recording | `REQ-30` to `REQ-39` | Yellow middle-line and `wheel`/`speed` HUD overlay rendering; simultaneous recording of `original.mp4`, `overlay.mp4`, and `telemetry.csv` (`<time, frame, wheel, speed>`) at original video frame rate |
| `F4` FPV Car Simulation Environment | `REQ-40` to `REQ-49` | FPV camera view matching physical mini RC car, `<wheel, speed>` physics response, configurable tracks, closed-loop execution for Preliminary Gate 2b |
| `F5` Training Mechanism & Benchmark Suite | `REQ-50` to `REQ-59` | Parameter tuning/training in simulation and calibration on real videos; automated benchmark outputting CTE, FPS, lane-keeping survival, and loops per minute |
| `F6` KISS Smartphone Web Application | `REQ-60` to `REQ-69` | Mobile web UI for manual driving/play from the phone, autonomous 1-minute race start/kill-switch, live FPV overlay display, and triggering/downloading To Do #9 race recordings |

The **traceability matrix** lives in the SRS appendix and grows with each step:

| Requirement | Use case | Design | Test cases | Status |
|-------------|----------|--------|------------|--------|
| REQ-11 | UC-01 | SDD §2.1, EDD-Vision | TC-001, TC-002 | Passed |

A requirement with no test case is a **Gap**.

## UML: which diagram goes where

From lecture 02a, slide 9:

| Diagram | Kind | Shows | Goes in |
|---------|------|-------|---------|
| Use case | Behaviour | Actors, their goals and the system boundary | [03-SRS.md](03-SRS.md) / [04-use-cases.md](04-use-cases.md) |
| Activity | Behaviour | Step-by-step flow with decisions and parallel work | [03-SRS.md](03-SRS.md), [04-use-cases.md](04-use-cases.md) |
| Component | Structure | Deployable parts and the interfaces between them | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) (Part A: SDD) |
| Deployment | Structure | Devices (PC, Smartphone, FPV RC Car) and what runs on each | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) (Part A: SDD) |
| Class | Structure | Classes, attributes, operations and relationships | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) (Part B: EDD) |
| Sequence | Behaviour | Messages between objects in the real-time frame-to-control loop | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) (Part B: EDD) |
| State machine | Behaviour | States of the race controller and events that change them | [06-control-and-overlay-design.md](06-control-and-overlay-design.md) (Part B: EDD), [08-STP-STD.md](08-STP-STD.md) |

**We use Mermaid**, because GitHub renders it directly inside Markdown files.
