#!/usr/bin/env python3
"""Checks git working tree size, commit frequency discipline, and runs check_docs.py.

Usage:
    python .claude/skills/frequent-commit/scripts/check_commit_readiness.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
CHECK_DOCS = REPO_ROOT / ".claude" / "skills" / "lecturer-doc-check" / "scripts" / "check_docs.py"

MAX_MODIFIED_FILES_WARN = 4
MAX_DIFF_LINES_WARN = 250


def run_git(*args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    print(f"=== Frequent-Commit & Readiness Check: {REPO_ROOT} ===")

    code, _ = run_git("rev-parse", "--is-inside-work-tree")
    if code != 0:
        print("ERROR  Git repository is not initialized yet! Run `git init` and connect remote.")
        return 1

    _, remotes = run_git("remote", "-v")
    if "ASG4_OOP" not in remotes:
        print("WARN   Remote https://github.com/aviya1221/ASG4_OOP.git is not configured yet.")
    else:
        print("OK     Remote origin is connected to ASG4_OOP.")

    _, status_out = run_git("status", "--porcelain")
    changed_files = [line for line in status_out.splitlines() if line.strip()]

    _, diff_stat = run_git("diff", "--numstat")
    _, staged_stat = run_git("diff", "--cached", "--numstat")

    total_added = 0
    total_deleted = 0
    for block in (diff_stat, staged_stat):
        for line in block.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                total_added += int(parts[0])
                total_deleted += int(parts[1])

    total_lines_changed = total_added + total_deleted
    print(f"STATUS Uncommitted files: {len(changed_files)} | Diff lines: +{total_added} / -{total_deleted} (total {total_lines_changed})")

    if not changed_files:
        print("INFO   Working tree is clean. Ready for the next small task.")
    else:
        if len(changed_files) > MAX_MODIFIED_FILES_WARN:
            print(
                f"WARN   [COMMIT_NOW] {len(changed_files)} files have uncommitted changes "
                f"(threshold: {MAX_MODIFIED_FILES_WARN}). Split into smaller atomic commits!"
            )
        if total_lines_changed > MAX_DIFF_LINES_WARN:
            print(
                f"WARN   [COMMIT_NOW] {total_lines_changed} lines changed since last commit "
                f"(threshold: {MAX_DIFF_LINES_WARN}). Commit your current completed slice now!"
            )

    # Check if TODO.md is modified when other deliverable files are modified
    modified_paths = [line[3:].strip() for line in changed_files]
    print("FILES  " + (", ".join(modified_paths[:10]) + (" ..." if len(modified_paths) > 10 else "") if modified_paths else "none"))

    # Run lecturer-doc-check
    print("\n--- Running lecturer-doc-check (check_docs.py) ---")
    doc_proc = subprocess.run(
        [sys.executable, str(CHECK_DOCS), "--quiet"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print(doc_proc.stdout.strip())
    if doc_proc.stderr.strip():
        print(doc_proc.stderr.strip())

    if doc_proc.returncode != 0:
        print("\nBLOCKED: check_docs.py reported ERRORs. Fix them before committing!")
        return 1

    print("\nREADY: 0 document errors. Remember to commit each completed unit immediately!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
