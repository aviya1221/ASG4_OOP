"""Score the lane detector against the hand labels (data/frames/labels.json).

Usage:
    python -m app.tools.eval_detector [--worst 8]

Error per labelled row = |detected road centre - labelled centre| / lane width,
where lane width is the real.yaml model w(y) = k * (y - vp_y) at that row (one
lane, centre line to edge). A frame where the detector finds nothing scores
MISS_ERR on each of its rows, so misses are never hidden. Reported separately
for calibration and hold-out frames, and pooled. Timing is the detector's own
per-frame time on the full-resolution PNGs, resize included.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.vision.lane_detector import LaneDetector

FRAMES = Path("data/frames")
LABELS = FRAMES / "labels.json"
MISS_ERR = 1.0  # a miss counts as a full lane width off


@dataclass
class Report:
    errors: dict[str, list[float]] = field(default_factory=lambda: {"calibration": [], "holdout": []})
    rows: list[tuple[str, int, float]] = field(default_factory=list)   # file, y, error
    ms: list[float] = field(default_factory=list)
    misses: int = 0
    frames: int = 0

    def stats(self, split: str | None = None) -> dict:
        e = np.array(self.errors[split] if split else sum(self.errors.values(), []), float)
        if len(e) == 0:
            return {"n": 0}
        return {"n": int(len(e)), "median": float(np.median(e)), "p95": float(np.percentile(e, 95)),
                "max": float(e.max())}


def evaluate(labels_path: Path = LABELS, detector: LaneDetector | None = None) -> Report:
    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    det = detector or LaneDetector()
    width = det.cfg.width_at
    rep = Report()
    first = True
    for name, lab in labels["frames"].items():
        if lab.get("unusable"):
            continue
        img = cv2.imread(str(FRAMES / name))
        if img is None:
            raise FileNotFoundError(f"{FRAMES / name} (regenerate with python -m app.vision.inspect_video)")
        if first:                     # warm-up: first call pays allocation costs
            det.detect(img)
            first = False
        d = det.detect(img)
        rep.ms.append(d.ms)
        rep.frames += 1
        if d.state is None:
            rep.misses += 1
        for y_str, x in lab["rows"].items():
            if x is None:
                continue
            y = float(y_str)
            err = MISS_ERR if d.state is None else abs(d.state.center_x(y) - x) / float(width(y))
            rep.errors[lab["split"]].append(err)
            rep.rows.append((name, int(y), err))
    return rep


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--worst", type=int, default=8)
    args = ap.parse_args()
    rep = evaluate()
    print(f"{rep.frames} frames, {rep.misses} with no detection")
    for split in ("calibration", "holdout", None):
        s = rep.stats(split)
        tag = split or "all"
        if s["n"]:
            print(f"{tag:12s} n={s['n']:3d}  median={100 * s['median']:5.1f}%  p95={100 * s['p95']:5.1f}%  "
                  f"max={100 * s['max']:5.1f}%  of lane width")
    ms = np.array(rep.ms)
    print(f"time per frame: median {np.median(ms):.1f} ms, p95 {np.percentile(ms, 95):.1f} ms")
    print("worst rows:")
    for name, y, e in sorted(rep.rows, key=lambda r: -r[2])[: args.worst]:
        print(f"  {name:28s} y={y}  {100 * e:5.1f}%")


if __name__ == "__main__":
    main()
