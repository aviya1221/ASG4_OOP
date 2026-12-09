"""S14z2: line components at chosen frames of a recording (replayed like replay_race).

python races/s14z2/cc_dump.py races/web_race_20261208_231738 --config <yaml> --frames 670,860 --out races/s14z2/cc738
Per frame: cc_fNNNNN.png = the scan-region line mask coloured by component type (red = solid, orange = wider
than dash_max_len (S14v block), green = dash node, grey = other), the chain (magenta, numbered), and a text
table of every chain dash's component (rows touched, solid, block, bbox)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.pipeline import Pipeline  # noqa: E402
from app.tools.replay_race import load_debug, race_start  # noqa: E402
from app.web.server import controller_cfgs  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    want = sorted(int(v) for v in a.frames.split(","))
    rows = {int(r["frame"]): r for r in load_debug(a.run)}
    start = race_start(rows)
    pipe = Pipeline(**controller_cfgs(a.config, "pd"))
    det = pipe.detector
    c = det.cfg
    seen = {}
    orig = det._dash_chain

    def spy(model):
        ch = orig(model)
        seen["model"], seen["chain"] = model, ch
        seen["nodes"] = det._dash_nodes(model)
        return ch
    det._dash_chain = spy
    cap = cv2.VideoCapture(str(a.run / "original.mp4"))
    i = -1
    log = open(a.out / "cc.txt", "w")
    while True:
        ok, frame = cap.read()
        if not ok or i >= want[-1]:
            break
        i += 1
        r = rows.get(i)
        if r is None or i < start:
            continue
        seen.clear()
        st = pipe.step(frame, float(r["time"]))
        if i not in want:
            continue
        lab, stats, cents, y0, solid = det._cc
        model = seen.get("model")
        proc = det.preprocess(frame)
        img = proc.copy()
        if model is not None:
            aa, wy0 = model
            bottom = stats[:, 1] + stats[:, 3] + y0
            block = solid | (stats[:, 2] > c.dash_max_len * aa * (bottom - wy0) + 2)
        else:
            block = solid.copy()
        block[0] = False
        piece = det._line_pieces(model) if model is not None else np.zeros(len(stats), bool)
        col = np.zeros((len(stats), 3), np.uint8)
        col[1:] = (150, 150, 150)
        col[block] = (0, 140, 255)
        col[solid] = (0, 0, 255)
        col[piece] = (255, 120, 0)
        nodes = seen.get("nodes", [])
        node_lab = [int(lab[int(round(nd[0])) - y0, int(round(nd[1]))]) for nd in nodes]
        for L in node_lab:
            if L > 0 and not block[L] and not piece[L]:
                col[L] = (0, 200, 0)
        sub = img[y0:y0 + lab.shape[0]]
        m = lab > 0
        sub[m] = col[lab[m]]
        ch = seen.get("chain", [])
        print(f"== f{i} mode {pipe.edge_track.mode} wheel {st.cmd.wheel:.0f} e_far {st.cmd.e_far:+.2f} "
              f"comps {len(stats) - 1} solid {int(solid.sum())} block {int(block.sum())} nodes {len(nodes)} "
              f"chain {len(ch)}", file=log)
        # rows each component touches (from the scan rows)
        rws = (det.rows - y0).astype(int)
        for L in range(1, len(stats)):
            x, yb, w, h, area = (int(v) for v in stats[L])
            touched = int(np.sum([(lab[ry] == L).any() for ry in rws if 0 <= ry < lab.shape[0]]))
            tag = "SOLID" if solid[L] else ("BLOCK" if block[L] else ("PIECE" if piece[L] else ("node" if L in node_lab else "")))
            if area >= c.dash_min_px:
                print(f"  L{L:3d} x{x:4d} y{yb + y0:4d} w{w:4d} h{h:3d} area{area:5d} rows{touched:3d} {tag}",
                      file=log)
        k = 0
        for y, x in ch:
            cv2.circle(img, (int(x), int(y)), 4, (255, 0, 255), 1)
        for nd, L in zip(nodes, node_lab):
            cv2.putText(img, str(L), (int(nd[1]) + 3, int(nd[0]) - 3), 0, 0.3, (0, 0, 0), 1)
        cv2.putText(img, f"f{i} {pipe.edge_track.mode} red solid / orange wide / blue piece / green dash", (4, 14), 0, 0.45,
                    (0, 0, 0), 1)
        cv2.imwrite(str(a.out / f"cc_f{i:05d}.png"), img)
    log.close()
    print(open(a.out / "cc.txt").read())


if __name__ == "__main__":
    main()
