---
name: frequent-commit
description: Enforces frequent, small, atomic, and graded git commits aligned with TODO.md and lecturer-doc-check. Use this skill continuously before starting a new task, right after finishing any single document section, feature slice, test, or bug fix, and whenever checking workspace status. It prevents large monolithic commits by verifying git working tree size, ensuring check_docs.py passes with 0 errors, and enforcing atomic commits with matching TODO.md updates.
---

# Frequent Commit Discipline (`frequent-commit`)

In this course (Boaz Ben-Moshe, Intro2SE), **the git commit history is explicitly graded**. Large, infrequent "dump" commits (or committing multiple unrelated documents/features at once) hurt the project grade and violate the lecturer's "Docs as Code" rules (lecture 02a, slide 21).

This skill enforces **frequent, small, atomic commits** throughout the entire development lifecycle of **Ex4: The Amazing Race**.

## Core Rules

1. **One Logical Unit = One Commit:**
   - Finish one section or one document -> verify -> commit immediately.
   - Finish one code module or class -> verify -> commit immediately.
   - Fix one contradiction/bug -> verify -> commit immediately.
   - **Never** start the next `TODO.md` item while the previous completed item is still uncommitted in the working tree.

2. **Hard Thresholds (When You MUST Commit Before Proceeding):**
   - **Files changed threshold:** If `> 3` deliverable files are modified/untracked (excluding initial scaffolding), stop and commit the completed logical unit before touching more files.
   - **Lines changed threshold:** If `git diff` exceeds `~150–250` lines of new/changed content, commit the current coherent slice before continuing.
   - **Task boundary threshold:** Every single checkbox `- [ ]` in `TODO.md` must have its own dedicated commit (or a series of 2–3 even smaller sub-commits, with the final one ticking `- [x]` in `TODO.md`).

3. **Pre-Commit Quality Gate (Mandatory Before Every Commit):**
   - Run the frequent-commit & doc-check guard script:
     ```bash
     & "C:\Users\Hod Cohen\AppData\Local\Programs\Python\Python313\python.exe" .claude/skills/frequent-commit/scripts/check_commit_readiness.py
     ```
   - This script automatically runs `lecturer-doc-check` (`check_docs.py`) and inspects `git status` / `git diff` to warn if too many changes are piling up without a commit.
   - **Never commit while `check_docs.py` reports any `ERROR`.**

4. **Sync `TODO.md` in the Same Commit:**
   - When a commit completes a task listed in `TODO.md`, tick its checkbox (`- [x]`) in **that exact same commit** — never earlier (when the section is still empty) and never in a separate batch commit later.

5. **Clear, Traceable Commit Messages:**
   - Use concise imperative messages that reference the step, document, or ID (`REQ-nn`, `UC-nn`, `D-n`, `TC-nnn`):
     - `docs(readme): define problem statement, scope, and preliminary gate (Step 1)`
     - `docs(sow): specify deliverables D-1..D-7, milestones M1..M3, and risks (Step 1)`
     - `docs(srs): add functional requirements F0..F3 and NFR-01..06 (Step 2)`
     - `feat(vision): implement yellow lane centerline and wheel/speed overlay (REQ-11, REQ-30)`

## Workflow

### Step 1: Check Commit Readiness (Before & After Each Unit of Work)

Run:

```bash
& "C:\Users\Hod Cohen\AppData\Local\Programs\Python\Python313\python.exe" .claude/skills/frequent-commit/scripts/check_commit_readiness.py
```

The script checks:
1. Whether `.git` is initialized and connected to `origin` (`https://github.com/aviya1221/ASG4_OOP.git`).
2. How many files and lines are currently uncommitted, flagging `COMMIT_NOW` if changes are accumulating.
3. Whether `TODO.md` has newly ticked checkboxes and whether any ticked checkbox still points to an empty section.
4. Whether `check_docs.py` passes with `0 error(s)`.

### Step 2: Stage Only the Atomic Slice

Do **not** blindly run `git add -A` if you modified unrelated files. Stage the specific files belonging to the current task plus `TODO.md`:

```bash
git add <specific-files> TODO.md
git status --short
```

### Step 3: Commit & Push Frequently

```bash
git commit -m "<type>(<scope>): <concise summary>"
git push
```
