"""S14h block 1, board #1: per spot pass (phone truth) + the car log in that window.
python races/s14h/blk1/passes1.py PHONE_CSV REC"""
import csv, sys
import numpy as np
sys.path.insert(0, ".")
from app.sim import track_gen
from app.tools.board_screen import spot_signs
tr = track_gen.get_track("x_home"); signs = spot_signs(tr)
P = np.loadtxt(sys.argv[1], delimiter=",", skiprows=1)            # rec_t, s, lat, x, y
D = list(csv.DictReader(open(f"{sys.argv[2]}/debug.csv"))); T = list(csv.DictReader(open(f"{sys.argv[2]}/telemetry.csv")))
dt = np.array([float(r["time"]) for r in D])
L = tr.length
# laps: s wraps from > L-0.2 to < 0.2
wraps = [P[i, 0] for i in range(1, len(P)) if P[i - 1, 1] > L - 0.25 and P[i, 1] < 0.25]
print("track length %.2f m; s=0 crossings at rec t" % L, [round(w, 1) for w in wraps], "laps", np.round(np.diff(wraps), 1))
cur, buf = None, []
def flush(name, buf):
    if not buf or name not in signs: return
    a = np.array(buf); t0, t1 = a[0, 0], a[-1, 0]
    if t1 - t0 < 0.3: return
    o = signs[name] * a[:, 2] * 100
    i0, i1 = np.searchsorted(dt, t0), np.searchsorted(dt, t1)
    seg = range(i0, min(i1 + 1, len(D)))
    modes = [D[i]["et_mode"] for i in seg]
    sp = [float(T[i]["speed"]) for i in seg if T[i]["speed"]]
    wh = [abs(float(T[i]["wheel"]) - 50) for i in seg if T[i]["wheel"]]
    print(f"{name:20s} t {t0:5.1f}-{t1:5.1f} ({t1 - t0:4.2f} s)  out max {o.max():4.1f} in max {-o.min():4.1f} cm | "
          f"hold {modes.count('hold'):3d} grace {modes.count('grace'):2d} stop {modes.count('stop'):2d} / {len(modes):3d}  "
          f"speed med {np.median(sp) if sp else 0:4.1f}  |w|>=45 {sum(w >= 45 for w in wh):3d}")
for t, s, lat, x, y in P:
    n = track_gen.spot_name("x_home", s)
    if n != cur:
        flush(cur, buf); cur, buf = n, []
    buf.append((t, s, lat))
flush(cur, buf)
