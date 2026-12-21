"""S14y12: the new-car block against the old car, from the car's own camera (no phone needed for these numbers).

    python -m app.tools.newcar_report races/newcar/<time> [--old-circles races/s14y6/20261213_131059]
        [--old-board races/s14y6/20261213_115904/board]

- board: first frame of each car side by side -> <block>/board_vs_old.jpg (camera tilt / height by eye);
- start: the first command that moved (live, from block.json);
- straight<v>: drift while driving, deg/s (+ = turning right) -> steer trim; speed needs the phone video;
- trim<n>: the same drift with the wheel n CH1 units to the left; `trim_fit` = the trim that gives no drift;
- <side><v>: lap time of the full-lock circle and mean yaw = 360 / lap; the old car's 16 % circles next to them.
  yaw = v / R, so the same yaw at the same command = the same car; R itself comes from the phone (S14y6 tools).
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np

from app.training import yaw as Y
from app.training.sysid import DPP_FALLBACK

GO_AFTER_S = 0.5                       # record(): the wheels set for 0.5 s before the car moves


def load(bundle: Path) -> tuple[list[np.ndarray], np.ndarray, np.ndarray]:
    rows = list(csv.DictReader(open(bundle / "telemetry.csv", encoding="utf-8")))
    t = np.array([float(r["time"]) for r in rows])
    s = np.array([float(r["speed"] or 0) for r in rows])
    cap, G = cv2.VideoCapture(str(bundle / "original.mp4")), []
    while (r := cap.read())[0]:
        G.append(Y.gray_small(r[1]))
    n = min(len(G), len(t))
    return G[:n], t[:n], s[:n]


def driving(t: np.ndarray, s: np.ndarray, settle: float = 0.5) -> np.ndarray:
    """Frames while the command is > 0, without the first `settle` s (the car gets going)."""
    on = np.where(s > 0)[0]
    if not len(on):
        return on
    return on[t[on] >= t[on[0]] + settle]


def drift(bundle: Path) -> dict:
    G, t, s = load(bundle)
    ix = driving(t, s)
    if len(ix) < 10:
        return {"frames": int(len(ix))}
    rate = Y.shift_rates(G, t)[ix]
    return {"frames": int(len(ix)), "drift_deg_s": round(float(-np.median(rate) * DPP_FALLBACK), 1)}


def circle(bundle: Path) -> dict:
    G, t, s = load(bundle)
    ix = driving(t, s, settle=1.0)
    p = Y.lap_period(G, t, ix)
    if p is None:
        return {"frames": int(len(ix)), "lap_s": None}
    per = p[0] * np.mean(np.diff(t[ix])) / np.median(np.diff(t[ix]))      # lap_period's lag is in median gaps
    return {"frames": int(len(ix)), "lap_s": round(float(per), 2), "yaw_deg_s": round(360.0 / per, 1),
            "ncc": round(p[1], 2)}


def first_frame(bundle: Path) -> np.ndarray | None:
    ok, img = cv2.VideoCapture(str(bundle / "original.mp4")).read()
    return img if ok else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block", type=Path)
    ap.add_argument("--old-circles", type=Path, default=Path("races/s14y6/20261213_131059"))
    ap.add_argument("--old-board", type=Path, default=Path("races/s14y6/20261213_115904/board"))
    a = ap.parse_args(argv)
    meta = json.loads((a.block / "block.json").read_text(encoding="utf-8"))
    out: dict = {"car": meta.get("car"), "charge": meta.get("charge"), "start_onset": meta.get("start_onset")}
    if (a.block / "board").is_dir():
        new, old = first_frame(a.block / "board"), first_frame(a.old_board) if a.old_board.is_dir() else None
        if new is not None:
            pair = [new] if old is None else [old, cv2.resize(new, (old.shape[1], old.shape[0]))]
            cv2.imwrite(str(a.block / "board_vs_old.jpg"), cv2.hconcat(pair))
            out["board"] = "board_vs_old.jpg (left: old car, right: new)" if old is not None else "no old frame"
    for d in sorted(p for p in a.block.iterdir() if p.is_dir()):
        if d.name.startswith(("straight", "trim")):
            out[d.name] = drift(d)
        elif d.name.startswith(("left", "right")):
            out[d.name] = circle(d)
    pts = [(s["trim"], out[s["stage"]]["drift_deg_s"]) for s in meta.get("stages", [])
           if "trim" in s and "drift_deg_s" in out.get(s["stage"], {})]
    if len(pts) >= 2:                                          # drift against trim: where the line crosses zero
        k, b = np.polyfit(*zip(*pts), 1)
        out["trim_fit"] = {"deg_s_per_unit": round(float(k), 2),
                           "steer_trim": round(float(-b / k), 1) if k > 0.1 else None}
    for side in ("left", "right"):
        if (a.old_circles / side).is_dir():
            out[f"old_{side}16"] = circle(a.old_circles / side)
    text = json.dumps(out, indent=1, ensure_ascii=False)
    (a.block / "report.json").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
