"""S14h: car-log quantities per spot (phone gives the spot). python spot_log.py PHONE_CSV REC SPOT"""
import csv, sys
import numpy as np
sys.path.insert(0, ".")
from app.sim import track_gen
P = np.loadtxt(sys.argv[1], delimiter=",", skiprows=1); spot = sys.argv[3]
D = list(csv.DictReader(open(f"{sys.argv[2]}/debug.csv"))); T = {r["frame"]: r for r in csv.DictReader(open(f"{sys.argv[2]}/telemetry.csv"))}
f = lambda v: float(v) if v not in ("", None) else np.nan
rows = []
for r in D:
    if not r["tier"]: continue
    t = float(r["time"]); i = int(np.argmin(abs(P[:, 0] - t)))
    if abs(P[i, 0] - t) > 0.3 or track_gen.spot_name("x_home", P[i, 1]) != spot: continue
    tm = T.get(r["frame"], {})
    rows.append([abs(f(tm.get("wheel")) - 50), f(tm.get("speed")), f(r["lateral_err"]), f(r["e_far"]), f(r["kappa_near"]),
                 f(r["confidence"]), r["et_mode"] == "hold", P[i, 2] * 100])
a = np.array(rows, float)
for k, n in enumerate(("|w-50|", "speed", "lat_err", "e_far", "kappa_near", "conf", "hold", "phone lat cm")):
    print(f"  {n:12s} p10 {np.nanpercentile(a[:, k], 10):6.2f} med {np.nanmedian(a[:, k]):6.2f} p90 {np.nanpercentile(a[:, k], 90):6.2f}")
