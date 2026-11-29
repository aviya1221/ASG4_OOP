<!--
LECTURER GUIDELINES: README (lecture 02a, slides 3, 20)
(Hidden on GitHub, visible when editing.)

"README: the front door of the repository."
Answers: How do I install, run, contribute?
Written by: maintainers. Read by: new developers, users.
When: from the first commit.
Cheat sheet: how to install, run and contribute in minutes.

What goes in a README:
1. What it is, in one sentence
2. Quick start: install and run
3. Usage example
4. Configuration and environment
5. How to run the tests
6. Project structure
7. How to contribute
8. License and contact

FOR OUR PROJECT (Ex4: The Amazing Race)
Assignment step 1: "Create a repository, define the problem and the scope of
the project (all in the README)."
Preliminary Gate (Guideline 2): before receiving the physical RC mini car, the
team must demonstrate (2a) real-time lane middle-line & wheel/speed overlay on
the given FPV video, and (2b) autonomous control loop in an FPV car simulation.
Sections 4-7 are updated as the app and simulation are implemented.
-->

# Ex4: The Amazing Race — Real-Time Autonomous Control of RC Cars

End-to-end real-time autonomous driving, FPV simulation, video overlay, and KISS smartphone web control & race-recording framework for a mini RC car.

## Problem Statement

_TODO: Fill in Step 1 (problem definition: given an FPV video feed from a mini RC car, compute the lane centerline and steering/speed controls in real time to maximize racing loops in 1 minute without leaving the lane)._

## Scope

_TODO: Fill in Step 1 (summary of in-scope and out-of-scope features; detailed deliverables live in [docs/02-SoW.md](docs/02-SoW.md))._

## Preliminary Gate

_TODO: Document readiness and commands for Guideline 2 preliminary requirements to receive the physical RC mini car:_
1. **2a — Real-time FPV Video Overlay:** Compute and render the yellow lane middle line and required `wheel` (%) and `speed` (%) controls on the sample FPV car video.
2. **2b — FPV Car Simulation Control:** Demonstrate the closed-loop autonomous controller driving in the FPV car simulation.

## Quick Start

_TODO: Fill in once the application and simulation exist (KISS commands for a common student)._

## Usage Example

_TODO: Show how to launch Autonomous 1-Minute Race Mode, Smartphone Manual Play & Recording Mode, and Simulation/Video Replay Mode._

## Configuration and Environment

_TODO: List Python/web dependencies, camera/RC car connection settings, and environment variables._

## Running the Tests

_TODO: Commands to run automated unit, simulation, and document verification tests._

## Repository Structure

- [README.md](README.md) — Project overview, problem statement, scope, preliminary gate, and quick start
- [TODO.md](TODO.md) — Assignment task checklist mapped to commits
- [docs/](docs/README.md) — Software engineering documentation chain (SoW, SRS, Use Cases, Simulation Review, Control & Overlay Design, Training & Benchmark, STP/STD, Demo Plan, Conclusion)
- [app/](app/README.md) — Vision overlay engine, autonomous control loop, FPV simulator, telemetry/CSV recorder, training benchmark suite, and KISS smartphone web app
- [races/](races/README.md) — Recorded race artifact bundles (`original.mp4`, `overlay.mp4`, `telemetry.csv`)

## How to Contribute

_TODO: Workflow for branches, running `check_docs.py`, and small graded commits._

## License and Contact

_TODO: License and team contact details._
