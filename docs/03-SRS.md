<!--
LECTURER GUIDELINES: SRS (lecture 02a, slides 3, 5, 6, 19, 22; lecture 03a, slide 5)
(Hidden on GitHub, visible when editing.)

"SRS: what the system must do."
Answers: What must the system do? (with use cases)
Written by: analyst, product owner. Read by: developers, testers, client.
When: requirements phase.
Cheat sheet: what the system shall do, in testable statements.
Language (lecture 03a, slide 5, PRD vs SRS): "The system shall..."

Structure:
1. Introduction: purpose, scope, definitions, references
2. Overall description: product perspective, user classes, operating
   environment, constraints, assumptions
3. Specific requirements: functional requirements, external interfaces,
   non-functional requirements
4. Appendices: use cases, data dictionary, traceability matrix

Two kinds of requirement:
- Functional: behaviour the system provides.
  "REQ-12: The system shall compute the lane middle line for each FPV frame."
- Non-functional: qualities and constraints (performance, latency, reliability,
  usability, maintainability, safety constraints).
  "NFR-01: 95% of frames shall be processed end-to-end within 50 ms (>= 20 FPS)."

Writing requirements that can be tested (slide 6):
- Unambiguous, verifiable, complete, consistent, traceable, prioritised.
- Avoid weak words (fast, easy, user-friendly, simple, robust, etc.).
- One requirement per ID (do not bundle multiple behaviours with "and").

FOR OUR PROJECT (Ex4: The Amazing Race)
ID ranges (see docs/README.md):
- F0 (REQ-01..09): Core System, Operating Modes & Safety
- F1 (REQ-10..19): FPV Video Acquisition & Real-Time Lane Detection
- F2 (REQ-20..29): Autonomous Real-Time Control Loop (wheel & speed, no reverse)
- F3 (REQ-30..39): Video Overlay & Synchronized CSV/Video Race Recording
- F4 (REQ-40..49): FPV Car Simulation Environment
- F5 (REQ-50..59): Training Mechanism & Benchmark Suite
- F6 (REQ-60..69): KISS Smartphone Web Application (manual play, autonomous race control & recording)
Each requirement row cites the SoW deliverable it comes from (D-n) and its MoSCoW priority.
-->

# Software Requirements Specification (SRS) — Ex4: The Amazing Race

## Introduction

_TODO: Purpose, scope, definitions/acronyms (FPV, CTE, HUD, ROI, CSV), and references to [02-SoW.md](02-SoW.md) and the Ex4 brief._

## Overall Description

_TODO: Product perspective, user classes (Student / Smartphone Operator, Autonomous Race Evaluator / TA, Developer), operating environment, constraints (forward-only / no reverse, 1-minute race window, local network), and assumptions._

## Specific Requirements

### Functional Requirements

#### F0: Core System, Operating Modes and Safety (`REQ-01` .. `REQ-09`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

#### F1: FPV Video Acquisition and Real-Time Lane Detection (`REQ-10` .. `REQ-19`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

#### F2: Autonomous Real-Time Control Loop (`REQ-20` .. `REQ-29`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

#### F3: Video Overlay and Synchronized Race Recording (`REQ-30` .. `REQ-39`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

#### F4: FPV Car Simulation Environment (`REQ-40` .. `REQ-49`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

#### F5: Training Mechanism and Benchmark Suite (`REQ-50` .. `REQ-59`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

#### F6: KISS Smartphone Web Application (`REQ-60` .. `REQ-69`)

| ID | Deliverable | Priority | Requirement |
|----|-------------|----------|-------------|
|    |             |          |             |

### External Interfaces

_TODO: User interfaces (KISS smartphone web UI), hardware interfaces (FPV video capture receiver & RC transmitter adapter based on `naomital/my-car-control`), software interfaces (FPV simulator & filesystem `races/` output), and communication interfaces (HTTP/WebSocket)._

### Non-Functional Requirements

| ID | Category | Priority | Requirement |
|----|----------|----------|-------------|
|    |          |          |             |

## Appendices

### Use Cases

Detailed use cases, actors, use-case diagram, activity diagrams, and user stories are specified in [04-use-cases.md](04-use-cases.md).

### Data Dictionary

_TODO: Define `time`, `frame`, `wheel` (0–100%, 50% straight, >50% right, <50% left), `speed` (0–100%, forward only, 0% stop), `Centerline`, `CTE`, and `RaceBundle`._

### Traceability Matrix

| Requirement | Deliverable | Use Case | Design | Test Cases | Status |
|-------------|-------------|----------|--------|------------|--------|
|             |             |          |        |            |        |
