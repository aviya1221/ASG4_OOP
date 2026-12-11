"""S14y5: board check before (git db40d7c) vs after.

  scenes  the 217 S14y3 synthetic pink scenes (same frames as races/s14y3/eval_offboard.py) -> eval_boardcheck.txt
  white   every white-board recording of the regression set: the tool's default window, every 5 s window and
          every 10th single frame; the whole BoardReading + recommendation must be equal -> white_before_after.txt

    python races/s14y5/eval_s14y5.py [scenes|white]
"""
import glob
import subprocess
import sys
import types
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2

OUT = Path(__file__).parent
sys.path.insert(0, str(OUT.parent / "s14y3"))
sys.path.insert(0, str(OUT.parent.parent))
from eval_offboard import noisy                                   # noqa: E402
from eval_pink import BASE, DEFAULT, PROFILES, frames, scenes     # noqa: E402

from app.tools.board_check import frames_of                       # noqa: E402
from app.tools.replay_race import load_debug, race_start          # noqa: E402
from app.vision import board_check as new                         # noqa: E402

BEFORE = "db40d7c"
old = types.ModuleType("board_check_before")
sys.modules[old.__name__] = old
exec(subprocess.check_output(["git", "show", f"{BEFORE}:app/vision/board_check.py"]).decode("utf-8"), old.__dict__)

WHITE = {"home": "225643 225805 175621 093559 095802", "home_side2": "233935", "clutter": "204940",
         "friend_blue": "094344 231738", "board2": "172838 174552 212528 235216 113432"}


def read(mod, fr, cfg=None):
    return mod.recommend(mod.read_board(fr, cfg), PROFILES, DEFAULT)


def run_scenes():
    out, rows = [], []
    for name, sc in scenes(quick=False).items():
        if sc.ink is None:
            continue
        img = frames(sc, 1, 400)[0][0]
        fr = [noisy(img, 500 + i, 0.7) for i in range(5)]
        a, b = read(old, fr, BASE), read(new, fr, BASE)
        want = "blue" if max(sc.ink) - min(sc.ink) > 40 else "black"
        rows.append((name, sc, want, a, b))
    p = lambda s: (print(s), out.append(s))
    p(f"== summary, {len(rows)} scenes: before ({BEFORE}) -> after ==")
    for label, f in (("recommended race_default", lambda n, w, r: r.profile == "race_default"),
                     ("right ink", lambda n, w, r: r.ink == w),
                     ("ink none", lambda n, w, r: r.ink == "none"),
                     ("paper pink", lambda n, w, r: r.paper == "pink"),
                     ("paper warm", lambda n, w, r: r.paper == "warm"),
                     ("paper white", lambda n, w, r: r.paper == "white"),
                     ("with a warning", lambda n, w, r: bool(r.warnings))):
        p(f"{label:<26} {sum(f(n, w, a) for n, _, w, a, _ in rows):>3} -> {sum(f(n, w, b) for n, _, w, _, b in rows):>3}")
    none = [(n, w, b) for n, _, w, a, b in rows if a.ink == "none"]
    p(f"the {len(none)} 'ink none' scenes: {sum(b.ink == w for _, w, b in none)} read the right ink now, "
      f"{sum(any('may not see' in x for x in b.warnings) for _, _, b in none)} of them with 'may not see it'")
    p("")
    p("== H 14 boards (before | after) ==")
    for n, sc, w, a, b in rows:
        if sc.pink[0] == 14:
            p(f"{n:<20} {a.paper:<5} {a.ink:<5} | {b.paper:<5} {str(b.paper_hsv):<15} {b.ink:<5} -> {b.profile}  "
              f"{'; '.join(b.warnings)}")
    p("")
    p("== all scenes, after ==")
    for n, _, _, _, b in rows:
        p(f"{n:<38} paper {b.paper:<5} {str(b.paper_hsv):<16} ink {b.ink:<5} {str(b.ink_hsv):<16} "
          f"share {b.ink_share:<7} contrast {b.contrast:<5} motion {b.motion:<4} -> {b.profile}  {'; '.join(b.warnings)}")
    (OUT / "eval_boardcheck.txt").write_text("\n".join(out) + "\n")


def run_white():
    out = []
    p = lambda s: (print(s, flush=True), out.append(s))
    p(f"== white-board recordings: board check before ({BEFORE}) vs after, whole reading + profile ==")
    jobs = [(board, rid) for board, ids in WHITE.items() for rid in ids.split()]
    total = diff = 0
    with ProcessPoolExecutor(6) as pool:
        for lines, n, d in pool.map(one_recording, jobs):
            total, diff = total + n, diff + d
            for s in lines:
                p(s)
    p(f"total readings {total}, differing {diff}")
    (OUT / "white_before_after.txt").write_text("\n".join(out) + "\n")


def one_recording(job):
    board, rid = job
    cv2.setNumThreads(1)
    run = Path(next(d for d in sorted(glob.glob(f"races/web_*_{rid}")) if Path(d).is_dir()))
    rs = race_start({int(r["frame"]): r for r in load_debug(run)})
    start, sec = (rs - 125, 5.0) if rs >= 125 else (rs, 1.0)
    fr = frames_of(run, start, sec)
    a, b = read(old, fr), read(new, fr)
    same = a.as_dict() == b.as_dict()
    cap, i, buf, n_win, n_one, bad = cv2.VideoCapture(str(run / "original.mp4")), 0, [], 0, 0, []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        buf.append(f)
        if i % 10 == 0:
            n_one += 1
            if read(old, [f]).as_dict() != read(new, [f]).as_dict():
                bad.append(f"frame {i}")
        if len(buf) == 125:
            n_win += 1
            if read(old, buf).as_dict() != read(new, buf).as_dict():
                bad.append(f"window {i - 124}")
            buf = []
        i += 1
    lines = [f"{board:<11} {run.name} f{start}+{len(fr)}: {'same' if same else 'DIFF'} | {n_win} windows + "
             f"{n_one} single frames, {len(bad)} differ {bad[:8] if bad else ''}",
             f"    before: {a.line()}", f"    after:  {b.line()}"]
    return lines, 1 + n_win + n_one, (not same) + len(bad)


if __name__ == "__main__":
    which = sys.argv[1:] or ["scenes", "white"]
    if "scenes" in which:
        run_scenes()
    if "white" in which:
        run_white()
