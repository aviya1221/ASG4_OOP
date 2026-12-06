"""Offline replay of a recorded real-car drive through the detector + filter (S14p).

Usage:
    python -m app.tools.replay_race races/web_manual_20261206_183237 [--check] [--dump 340,355,370]
        [--from 300 --to 400] [--out <dir>] [--config app/control/config/<tuned>.yaml]

The detector and filter depend only on the frames and their capture times, not on the commands,
so feeding `original.mp4` (decode index = debug.csv `frame`) with debug.csv `time` reproduces the
live lane state. `--check` compares lateral_err / confidence / tier with debug.csv (a changed
detector shows up as a difference). `--dump` writes the proc frame of those frames with the scan
runs (grey), the dash chain (magenta), the left / centre / right path points (blue / green / red)
and the fitted centre (yellow). Writes replay.csv (frame, time, lateral_err, confidence, tier,
chain, n_left, n_centre, n_right, mode, u, wheel) to --out. `--config` loads a controller file like
the web app (S14p: its `edge_track:` section turns the tracked-edge fallback on; `mode` is its
pass / track / hold / stop, `u` / `wheel` the PD command with that file's gains); the dump then
also draws the tracked edge's last pixels (cyan) and the target (orange).
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from app.pipeline import Pipeline


def load_debug(run: Path) -> list[dict]:
    with open(run / "debug.csv", newline="") as f:
        return list(csv.DictReader(f))


def draw(det, proc: np.ndarray, chain) -> np.ndarray:
    img = proc.copy() if proc.ndim == 3 else cv2.cvtColor(proc, cv2.COLOR_GRAY2BGR)
    for y, runs in zip(det.rows, det.runs):
        for x, w, _ in runs:
            cv2.line(img, (int(x - w / 2), int(y)), (int(x + w / 2), int(y)), (160, 160, 160), 1)
    for y, x in chain:
        cv2.circle(img, (int(x), int(y)), 4, (255, 0, 255), 1)
    for pts, col in zip(det.line_pts, ((255, 0, 0), (0, 200, 0), (0, 0, 255))):
        for y, x in pts:
            cv2.circle(img, (int(x), int(y)), 2, col, -1)
    if det.state is not None:
        ys = np.linspace(det.rows[-1], det.rows[0], 30)
        xs = np.polyval(det.state.center_poly, ys)
        cv2.polylines(img, [np.column_stack([xs, ys]).astype(np.int32)], False, (0, 255, 255), 1)
    return img


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dump", default="")
    ap.add_argument("--from", dest="lo", type=int, default=0)
    ap.add_argument("--to", dest="hi", type=int, default=10 ** 9)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    out = a.out or Path("races/s14p") / a.run.name
    out.mkdir(parents=True, exist_ok=True)
    rows = {int(r["frame"]): r for r in load_debug(a.run)}
    dump = {int(v) for v in a.dump.split(",") if v}
    from app.web.server import controller_cfgs
    pipe = Pipeline(**controller_cfgs(a.config, "pd"))
    det_obj = pipe.detector
    chain_seen: list = []
    orig = det_obj._dash_chain

    def spy(model):
        ch = orig(model)
        chain_seen.append(ch)
        return ch
    det_obj._dash_chain = spy

    cap = cv2.VideoCapture(str(a.run / "original.mp4"))
    res, diffs, i = [], [], -1
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        i += 1
        if i > a.hi:
            break
        r = rows.get(i)
        if r is None:
            continue
        t = float(r["time"])
        chain_seen.clear()
        st = pipe.step(frame, t)
        if i < a.lo:
            continue
        s = st.state
        ch = chain_seen[-1] if chain_seen else []
        d = st.det
        res.append({"frame": i, "time": t, "lateral_err": s.lateral_err if s else "",
                    "confidence": s.confidence if s else "", "tier": s.fallback_tier if s else "",
                    "chain": len(ch), "n_left": len(d.line_pts[0]), "n_centre": len(d.line_pts[1]),
                    "n_right": len(d.line_pts[2]), "mode": pipe.edge_track.mode,
                    "u": round(st.cmd.u, 3), "wheel": round(st.cmd.wheel, 1)})
        if a.check and s is not None and r.get("lateral_err"):
            diffs.append(abs(s.lateral_err - float(r["lateral_err"])))
        if i in dump:
            img = draw(d, det_obj.preprocess(frame), ch)
            et = pipe.edge_track
            if et.mode == "track":
                for y, x in et.edge:
                    cv2.circle(img, (int(x), int(y)), 1, (255, 255, 0), -1)
                for y, x in et.target:
                    cv2.circle(img, (int(x), int(y)), 2, (0, 140, 255), -1)
            cv2.putText(img, f"{et.mode} u{st.cmd.u:+.2f}", (4, 30), 0, 0.45, (0, 140, 255), 1)
            cv2.putText(img, f"f{i} t{t:.2f} lat {s.lateral_err if s else float('nan'):+.2f}", (4, 14),
                        0, 0.45, (0, 255, 255), 1)
            cv2.imwrite(str(out / f"f{i:05d}.png"), img)
    with open(out / "replay.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    print(f"{len(res)} frames -> {out}")
    if diffs:
        dd = np.array(diffs)
        print(f"check vs debug.csv: |d lateral_err| median {np.median(dd):.4f} p95 {np.percentile(dd, 95):.4f} "
              f"max {dd.max():.4f} (n {len(dd)})")


if __name__ == "__main__":
    main()
