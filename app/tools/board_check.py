"""Board check offline (S15d): the read-out + recommended profile for recordings (the web app's 5 s check).

    python -m app.tools.board_check races/web_manual_20261207_225643 [more ...] [--from 0] [--seconds 5]
        [--profiles app/control/config/profiles.yaml]

Reads `original.mp4` for `--seconds` (25 fps), every frame. Default window = the car on the start line: the
seconds just before the race started (first debug.csv row with a tier); a race-only bundle (race from frame 0,
the car moves at once) gets its first second. `--from N` reads from frame N instead.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2

from app.control.profiles import load_profiles
from app.tools.replay_race import load_debug, race_start
from app.vision.board_check import read_board, recommend


def frames_of(run: Path, start: int, seconds: float, fps: float = 25.0) -> list:
    cap = cv2.VideoCapture(str(run / "original.mp4"))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    out = []
    while len(out) < round(seconds * fps):
        ok, f = cap.read()
        if not ok:
            break
        out.append(f)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--from", dest="start", type=int)
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--profiles", type=Path)
    a = ap.parse_args()
    profs, default = load_profiles(a.profiles)
    for run in a.runs:
        if a.start is not None:
            start, sec = a.start, a.seconds
        else:
            rs = race_start({int(r["frame"]): r for r in load_debug(run)})
            n = round(a.seconds * 25)
            start, sec = (rs - n, a.seconds) if rs >= n else (rs, 1.0)
        fr = frames_of(run, start, sec)
        if not fr:
            print(f"{run.name}: no frames")
            continue
        r = recommend(read_board(fr), profs, default)
        print(f"{run.name} f{start}+{len(fr)}: {r.line()}")


if __name__ == "__main__":
    main()
