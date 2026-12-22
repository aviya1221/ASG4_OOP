"""S14y10: the line components and dash nodes of single frames, with a mask picture.
PYTHONPATH=. python races/s14y10/nodes.py CONFIG DRIVE F,F,.. OUT_DIR [--set ...]"""
import sys; sys.path.insert(0, "races/s14y10")
from pathlib import Path
import cv2, numpy as np
from drives import live, over, replay
cfg, drive, ids, out = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")], Path(sys.argv[4])
o = over(sys.argv[sys.argv.index("--set") + 1:]) if "--set" in sys.argv else {}
T = [float(r["time"]) for r in live(drive)]
out.mkdir(parents=True, exist_ok=True)
for i, t, im, p, r, lv in replay(cfg, drive, T[max(ids)], T[max(0, min(ids) - 60)], **o):
    if i not in ids:
        continue
    d, m = p.detector, r.det.width_model
    lab, st, ce, y0, solid = d._cc
    nd = {(round(n[0], 1), round(n[1], 1)): n for n in d._dash_nodes(m)}
    print(f"f{i} w {m[0] / 2.47:.2f} tail {d._turn_tail} chain_n {getattr(d, '_chain_n', 0)} e_mode {p.edge_track.mode}")
    v = cv2.resize(im, (640, 360))[y0:y0 + lab.shape[0]].copy()
    rng = np.random.default_rng(1); col = rng.integers(60, 255, (len(st), 3)); col[0] = 0
    for k in range(1, len(st)):
        if st[k, 4] < 8: continue
        key = (round(ce[k, 1] + y0, 1), round(ce[k, 0], 1)); n = nd.get(key)
        print(f"   cc{k:3} x {st[k,0]:3}-{st[k,0]+st[k,2]:3} y {st[k,1]+y0:3}-{st[k,1]+st[k,3]+y0:3} px {st[k,4]:5} {'SOLID' if solid[k] else '     '}"
              + (f" DASH XZ {n[2]:+.2f} {n[3]:.2f} axis {np.degrees(np.arctan2(n[4], n[5])):+.0f} half {n[6]:.2f} asp {n[7]:.1f}" if n else ""))
    cv2.imwrite(str(out / f"n{drive}_{i}.png"), np.vstack([v, col[lab].astype(np.uint8)]))
