"""S14y12: one lap: car position on the board (phone track) next to the commands and the filter state, per 0.4 s.
python races/newcar/lap_log.py track.npz LAP_DIR T0 [t0 t1]   T0 = video time minus telemetry time"""
import csv, sys, numpy as np
sys.path.insert(0, ".")
from app.sim import track_gen as G
z = np.load(sys.argv[1]); vt, vp = z["t"], z["p"]; b = sys.argv[2]; off = float(sys.argv[3]); lo, hi = (map(float, sys.argv[4:6]) if len(sys.argv) > 5 else (0, 999))
T = list(csv.DictReader(open(b + "/telemetry.csv"))); D = list(csv.DictReader(open(b + "/debug.csv")))
F = lambda R, k: np.array([float(r[k]) if r.get(k) not in (None, "") else np.nan for r in R])
t, w, s = F(T, "time"), F(T, "wheel"), F(T, "speed"); n = min(len(t), len(D)); mode = [r["et_mode"] for r in D]
for a in np.arange(max(t[0], lo - off), min(t[-1], hi - off), .4):
    i = np.where((t[:n] >= a) & (t[:n] < a + .4))[0]; m = (vt >= a + off) & (vt < a + off + .4) & np.isfinite(vp[:, 0])
    if not len(i): continue
    p = np.median(vp[m], 0) if m.any() else [np.nan] * 2; md = [mode[k] for k in i]; j = i[len(i) // 2]
    print(f"v{a+off:5.1f} f{i[0]:4d} pos {p[0]:5.1f} {p[1]:5.1f} | wheel {np.median(w[i]):4.0f} cmd {np.median(s[i]):3.0f} | " + " ".join(f"{k}{md.count(k)}" for k in dict.fromkeys(md)) +
          f" | lat {np.nanmedian(F(D,'lateral_err')[i]):+.2f} e_far {np.nanmedian(F(D,'e_far')[i]):+.2f} tier {D[j]['tier']} det {D[j]['det_tier']} conf {D[j]['confidence'][:4]} L{D[j]['vis_left'][:4]} C{D[j]['vis_centre'][:4]} R{D[j]['vis_right'][:4]} turn {D[j]['et_turn']}")
