"""S14y12: per frame, what the detector read and what the filter made of it, while a hold lasts. PYTHONPATH=. python races/newcar/hold_why.py LAP_DIR f0-f1 [...]"""
import csv, sys, cv2, numpy as np; sys.path.insert(0, "races/s14y10")
from drives import pipeline
b, W = sys.argv[1], [tuple(map(int, a.split("-"))) for a in sys.argv[2:]]; p = pipeline("s14y10"); c = cv2.VideoCapture(b + "/original.mp4")
upd = p.filter.update; box = {}
def spy(*a, **k): box["s"] = upd(*a, **k); return box["s"]
p.filter.update = spy
x = lambda q, y: "  -  " if q is None else f"{np.polyval(q, y):5.0f}"
for i, r in enumerate(csv.DictReader(open(b + "/debug.csv"))):
    if i > W[-1][1]: break
    q = p.step(c.read()[1], float(r["time"])); d = q.det; s = box.get("s")
    if any(lo <= i <= hi for lo, hi in W):
        g = lambda o, n: getattr(o, n, None)
        print(f"f{i} live {r['et_mode']:5s} | det tier {g(d,'tier')} L{len(d.line_pts[0]) if d.line_pts else 0} R{len(d.line_pts[-1]) if d.line_pts else 0} dash {len(d.center_pts)} centre x@210/250/330 {x(g(d,'center_poly'),210)}{x(g(d,'center_poly'),250)}{x(g(d,'center_poly'),330)} | "
              f"filter tier {g(s,'fallback_tier')} conf {g(s,'confidence') or 0:.2f} x {x(g(s,'center_poly'),210)}{x(g(s,'center_poly'),250)}{x(g(s,'center_poly'),330)} | {p.edge_track.mode} {p.edge_track.turn:+.0f} n_tr {r['et_n_trusted']} oor {int(p.edge_track.out_of_reach)}")
