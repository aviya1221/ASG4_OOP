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

_TODO: Define Primary and Secondary Actors (Student / Race Operator via Smartphone Web App, Autonomous Control Loop Timer, TA / Evaluator, FPV Camera & RC Car Hardware / FPV Simulator)._

## Use-Case Diagram

_TODO: Add Mermaid use-case diagram showing actors outside the system boundary and `<<include>>` / `<<extend>>` relationships._

## Use Cases

### UC-01: Run autonomous 1-minute race

_TODO: Fill in Actor, Preconditions, Main success flow, Alternative flows (`2a.`, `3a.`), Postconditions, and Covered requirements._

### UC-02: Drive and play with RC car manually from smartphone web app

_TODO: Fill in Actor, Preconditions, Main success flow, Alternative flows, Postconditions, and Covered requirements._

### UC-03: Record race video, overlay, and frame-synchronized CSV

_TODO: Fill in Actor, Preconditions, Main success flow, Alternative flows, Postconditions, and Covered requirements._

### UC-04: Process prerecorded FPV video with real-time lane and control overlay

_TODO: Fill in Actor, Preconditions, Main success flow, Alternative flows, Postconditions, and Covered requirements._

### UC-05: Execute closed-loop autonomous control in FPV simulation

_TODO: Fill in Actor, Preconditions, Main success flow, Alternative flows, Postconditions, and Covered requirements._

### UC-06: Calibrate controller parameters and run benchmark suite

_TODO: Fill in Actor, Preconditions, Main success flow, Alternative flows, Postconditions, and Covered requirements._

## Activity Diagrams

_TODO: Add Mermaid activity flowcharts matching the main and alternative flows of the core use cases._

## User Stories

_TODO: Add user stories ("As a ... I want ... so that ...") with complete Given / When / Then acceptance criteria._
