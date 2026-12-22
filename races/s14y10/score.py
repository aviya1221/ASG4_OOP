"""S14y10: wrong-side steering in replays of the real pink drives. Truth = the bend ahead of the car from the phone path
(races/s14y9/block_1214/b*.npz), for 131753 (no such path) its four U windows. A frame counts while the car moved and stood < 8 cm
from the centre line, and the bend 2..12 cm ahead has one sign over +-0.3 s (the time sync's error).
PYTHONPATH=. python races/s14y10/score.py CONFIG[+key=v+key=v] ...   (+ overrides, e.g. s14y9+det.dash_tail_half=0.06)"""
import csv, sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from app.sim import track_gen
from drives import D, live, over, replay
OFF = {"1": 12.9, "2": 0.9, "3": 1.2}
U4 = [("U1", 17.6, 18.9), ("U2", 30.0, 31.6), ("U1", 47.6, 48.9), ("U2", 60.0, 61.8)]   # 131753, both are right U-turns


def truth(drive):
    """Per live frame: (+1 right / -1 left / 0 unknown, s, lateral m)."""
    t = np.array([float(r["time"]) for r in live(drive)])
    if drive not in OFF:
        g = np.zeros(len(t)); s = np.full(len(t), np.nan)
        for n, a, b in U4:
            m = (t >= a) & (t <= b); g[m] = 1; s[m] = 1.3 if n == "U1" else 2.4
        return g, s, np.zeros(len(t))
    trk = track_gen.get_track("x_pink"); z = np.load(f"races/s14y9/block_1214/b{drive}.npz")
    sg, lg, kg = [], [], []
    for x, v in zip(z["X"], z["v"]):
        if not np.isfinite(x).all():
            sg.append(np.nan); lg.append(np.nan); kg.append(np.nan); continue
        _j, s, lat = trk.project(x)
        a = [trk.kappa[int(np.argmin(np.abs(trk.s - q % trk.length)))] for q in s + np.arange(.02, .12, .01)]
        sg.append(s); lg.append(lat); kg.append(-np.mean(a))          # trk.kappa is + to the left
    sg, lg, kg = map(np.array, (sg, lg, kg))
    sp = np.array([float(r["speed"] or 0) for r in csv.DictReader(open(f"{D[drive]}/telemetry.csv"))])
    g, S, A = np.zeros(len(t)), np.full(len(t), np.nan), np.full(len(t), np.nan)
    for i, q in enumerate(t + OFF[drive]):
        m = np.abs(z["t"] - q) <= .3; j = int(np.argmin(np.abs(z["t"] - q))); S[i], A[i] = sg[j], lg[j]
        if m.sum() < 5 or not np.isfinite(kg[m]).all() or np.abs(lg[m]).max() > .08 or (i < len(sp) and sp[i] < 1):
            continue
        if np.abs(kg[m]).min() > 3 and len(set(np.sign(kg[m]))) == 1:
            g[i] = np.sign(kg[j])
    return g, S, A


def run(a):
    cfg, drive = a
    name, *ov = cfg.split("+")
    return [(t, p.edge_track.mode, p.edge_track.turn, r.cmd.wheel, r.track["filt_tier"]) for _i, t, _im, p, r, _l in replay(name, drive, **over(ov))]


def row(L, g, s):
    w = np.array([x[3] for x in L]); m = np.array([x[1] for x in L]); n = len(L); g, s = g[:n], s[:n]
    wrong = (g != 0) & ((w - 50) * g < -15)
    runs, k = 0, 0
    for v in wrong:
        k = k + 1 if v else 0; runs += k == 3
    u1, u2 = (g > 0) & (s > 1.0) & (s < 1.6), (g > 0) & (s > 2.1) & (s < 2.75)
    f = lambda q: f"{int((wrong & q).sum()):3}/{int(q.sum()):<4}"
    return (f"wrong {int(wrong.sum()):4}/{int((g != 0).sum()):<5} runs>=3 {runs:3} | U1 {f(u1)} U2 {f(u2)} other {f((g != 0) & ~u1 & ~u2)}"
            f"| pass {int((m == 'pass').sum()):5} hold {int((m == 'hold').sum()):4} stop {int((m == 'stop').sum()):4} tier0 {sum(x[4] == 0 for x in L):5}"), wrong


if __name__ == "__main__":
    C = [a for a in sys.argv[1:] if not a.startswith("--")]; V = "--list" in sys.argv; DR = ["1", "2", "3", "131753"]
    T = {d: truth(d) for d in DR}
    if "--live" in sys.argv:
        for d in DR[:3]:
            q = list(csv.DictReader(open(f"{D[d]}/telemetry.csv")))
            L = [(float(r["time"]), r["et_mode"], float(r["et_turn"] or 0), float(c["wheel"]), int(r["filt_tier"] or 9)) for r, c in zip(live(d), q)]
            print("LIVE", d, row(L, *T[d][:2])[0])
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(run, [(c, d) for c in C for d in DR]))
    for i, c in enumerate(C):
        print("==", c)
        for j, d in enumerate(DR):
            L = res[i * len(DR) + j]; txt, wr = row(L, *T[d][:2]); print(f"  {d:6}", txt)
            if V:
                idx = np.nonzero(wr)[0]
                for a in np.split(idx, np.nonzero(np.diff(idx) > 2)[0] + 1):
                    if len(a) >= 3:
                        print(f"      {L[a[0]][0]:6.2f}-{L[a[-1]][0]:6.2f} s {T[d][1][a[0]]:.2f} truth {T[d][0][a[0]]:+.0f} lat {100 * T[d][2][a[0]]:+.0f} cm  " + "".join(L[k][1][0] for k in range(a[0], a[-1] + 1)))
