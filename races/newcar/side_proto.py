"""S14y12 second review: prototype of the two S14y10 rules, patched onto the replay (repo code unchanged, open loop).
PYTHONPATH=. .venv/Scripts/python.exe races/newcar/side_proto.py DRIVE width_gate(0/1) dash_start(0/1/2 = votes of the last 3) 0 OUT.pkl guard(0/1/2)
Chosen: 0 2 0 OUT.pkl 2. width_gate 1 was rejected (more hold / stop)."""
import csv, sys, cv2, numpy as np; sys.path.insert(0, "races/s14y10")
from drives import pipeline
b = sys.argv[1]; wg, ds, kp = [int(a) for a in sys.argv[2:5]]
p = pipeline("s14y10"); D = p.detector if hasattr(p, "detector") else p.det; c0 = D.cfg; Wh = []; hist = []; cnt = dict(gate=0, start=0, keep=0)
W = lambda: float(np.median(Wh[-60:])) if len(Wh) >= 15 else None
rw, vs, ou, od, of = D._refine_width, D._vote_scale, D._cut_solid_links, D._dash_nodes, D._finish; N = {}
def ok(a): w = W(); return w is None or .75 <= a / w <= 1.33
def refine(*a):
    r = rw(*a)
    if wg and r is not None and not ok(r[0]): cnt["gate"] += 1; return (W(), c0.vp_y)
    return r
def vote(runs):
    r = vs(runs)
    if wg and W() and (r is None or not ok(r * c0.k_width)): return W() / c0.k_width
    return r
def nodes(m): r = od(m); N["n"] = r; return r
def cut(link, y, x, m):
    r = ou(link, y, x, m); w = W() or m[0]; new = np.zeros(len(y), bool)
    if ds and not r.all():
        lab, stats, cents, y0, solid = D._cc; cam = D.cam0.with_width_model(w, c0.vp_y)
        HH = {(round(q[0], 2), round(q[1], 2)): q for q in N["n"]}
        ids = np.nonzero(solid)[0]
        if len(ids):
            ys, xs = np.nonzero(np.isin(lab, ids)); s = np.arange(0, len(ys), max(1, len(ys) // 4000)); X, Z = cam.to_ground(xs[s].astype(float), ys[s].astype(float) + y0)
            g = np.isfinite(X) & np.isfinite(Z) & (Z > 0) & (Z < 3); L = np.column_stack([X[g], Z[g]]); lid = lab[ys[s], xs[s]][g]
            for k in np.nonzero(~r)[0]:
                q = HH.get((round(y[k], 2), round(x[k], 2)))
                if q is None: continue
                h = q[6] * m[0] / w; (Xd,), (Zd,) = cam.to_ground(np.array([x[k]]), np.array([y[k]]))
                if not (.10 <= h <= .4 and Zd <= 1.5) or not len(L): continue
                dd = np.hypot(L[:, 0] - Xd, L[:, 1] - Zd); j = int(dd.argmin())
                if not .6 <= dd[j] <= 1.4: continue
                Q = L[lid == lid[j]]; e = np.hypot(*(Q - L[j]).T); near = Q[np.argsort(e)[:max(12, int((e < .35).sum()))]]
                tt = np.linalg.svd(near - near.mean(0), full_matrices=False)[2][0]; tt = tt if tt[1] >= 0 else -tt
                if abs(q[4] * tt[0] + q[5] * tt[1]) < .8 or tt[1] < .3: continue
                cr = (Xd - L[j, 0]) * tt[1] - (Zd - L[j, 1]) * tt[0]
                # only toward the side the car is turning to in a hold: a right turn looks for its lane on the right
                if p.edge_track.mode in ("hold",) and np.sign(cr) == p.edge_track.turn: new[k] = True
    hist.append(bool(new.any())); 
    if new.any() and sum(hist[-3:]) >= ds: cnt["start"] += 1; r = r | new
    return r
D._refine_width, D._vote_scale, D._cut_solid_links, D._dash_nodes = refine, vote, cut, nodes

G = int(sys.argv[6]) if len(sys.argv) > 6 else 0; ET = p.edge_track; ob = ET._beyond_reach; gl = []
def beyond(state, width, t=None):
    r = ob(state, width, t)
    if G and not r and state is not None and ET.mode == "hold" and ET.turn != 0 and W():
        lat = state.lateral_err
        if np.sign(lat) == -ET.turn and abs(lat) >= .8 and (G == 1 or width > 1.33 * W() * (c0.near_row - c0.vp_y)): gl.append(len(hist)); return True
    return r
ET._beyond_reach = beyond
c = cv2.VideoCapture(b + "/original.mp4"); M = []; T = []
for i, r in enumerate(csv.DictReader(open(b + "/debug.csv"))):
    g, im = c.read()
    if not g: break
    t = float(r["time"]); q = p.step(im, t); d = q.det; T.append(t)
    if p.edge_track.mode == "pass" and d.state is not None and d.state.fallback_tier == 0 and d.width_model and (W() is None or ok(d.width_model[0])): Wh.append(d.width_model[0])
    lt = q.state.lateral_err if getattr(q, "state", None) is not None else (p.filter.last.lateral_err if p.filter.last is not None else 0)
    M.append((p.edge_track.mode, p.edge_track.turn, float(q.cmd.wheel), p.filter.width, lt))
md = [m[0] for m in M]; w = np.array([m[3] for m in M]); print(f"{b[-28:]} gate {wg} start {ds} |", {k: md.count(k) for k in ("pass", "grace", "hold", "stop")}, cnt, f"width p5/50/95 {np.percentile(w,5):.0f}/{np.percentile(w,50):.0f}/{np.percentile(w,95):.0f}", "wheel jumps>40:", int((np.abs(np.diff([m[2] for m in M])) > 40).sum()))
if "111534" in b:
    for a, z in ((205, 235), (825, 850), (1328, 1400)): print("   ", a, next((k for k in range(a, z) if md[k] == "pass"), None), "".join({"pass": "P", "hold": "h", "grace": "g", "stop": "S", "track": "t"}[md[k]] for k in range(a, z)))
    print("    f1342.. wheel", " ".join(f"{M[k][2]:.0f}" for k in range(1342, 1372, 2)), "| width", " ".join(f"{M[k][3]:.0f}" for k in range(1342, 1372, 4)), "| lat", " ".join(f"{M[k][4]:+.1f}" for k in range(1342, 1372, 4)))
print("    guard frames", len(gl), gl[:60]) if G else None
import pickle; pickle.dump((T, M), open(f"{sys.argv[5]}", "wb")) if len(sys.argv) > 5 else None
