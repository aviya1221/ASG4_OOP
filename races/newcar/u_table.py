"""S14y10: every right hold >= 0.4 s of a pink drive (the U-turns): how long the hold is, when the lane's own dashes are first
seen again and how long the hold runs on after that. s14y10 with the two hold rules off (old) / on (new), open-loop replay, + the live log.
"First dash" = the first frame of the hold with a dash that fits the geometry of hold_start_votes (one frame, no votes), measured in
the replay with the rules off, so the same frame counts for old and new.
PYTHONPATH=. .venv/Scripts/python.exe races/newcar/u_table.py [DRIVE/lap folder ...]"""
import csv, sys; sys.path.insert(0, "races/s14y10")
import cv2, numpy as np
from concurrent.futures import ProcessPoolExecutor
from drives import pipeline
from app.vision.lane_detector import DetectorConfig
OFF = dict(det=dict(hold_start_votes=0), edge=dict(hold_width_ratio=0.0))


def run(a):
    b, on = a
    p = pipeline("s14y10", **({} if on else OFF)); D = p.detector; seen = {}; cut = D._cut_solid_links
    from dataclasses import replace
    geo = replace(D.cfg, hold_start_votes=1)

    def spy(link, y, x, m, dash=None):
        r = cut(link, y, x, m, dash)
        if dash is not None and D.hold_turn and D.stable_width:      # any dash that fits, refused or not
            c, D.cfg, h = D.cfg, geo, list(D._hold_hits)
            seen["fit"] = bool(D._hold_starts(np.ones(len(y), bool), y, x, m, *dash).any())
            D.cfg = c; D._hold_hits.clear(); D._hold_hits.extend(h)
        return r
    D._cut_solid_links = spy
    v = cv2.VideoCapture(b + "/original.mp4"); L = []
    for i, r in enumerate(csv.DictReader(open(b + "/debug.csv"))):
        ok, im = v.read()
        if not ok: break
        seen.clear(); q = p.step(im, float(r["time"]))
        L.append((i, float(r["time"]), p.edge_track.mode, p.edge_track.turn, seen.get("fit", False), r["et_mode"], float(r["et_turn"] or 0)))
    return L


def holds(L, m, s):
    out, a = [], None
    for k, x in enumerate(L):
        h = x[m] == "hold" and x[s] > 0
        if h and a is None: a = k
        if not h and a is not None: out.append((a, k)); a = None
    return out


if __name__ == "__main__":
    B = sys.argv[1:] or ["races/newcar/20261221_111534/lap_s14y10"]
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(run, [(b, o) for b in B for o in (0, 1)]))
    for n, b in enumerate(B):
        old, new = R[2 * n], R[2 * n + 1]; t = [x[1] for x in old]; print("==", b); H = {"new": holds(new, 2, 3), "live": holds(old, 5, 6)}
        print("   U hold from | first dash after | hold ends old: frame, total, after the dash | new | live")
        for a, z in holds(old, 2, 3):
            if t[z] - t[a] < .4: continue
            f = next((k for k in range(a, z) if old[k][4]), None); row = [f"f{old[a][0]:<5} t {t[a]:5.2f} | " + (f"f{old[f][0]} {t[f] - t[a]:.2f} s" if f is not None else "none      ")]
            for nm, hs in (("old", [(a, z)]), ("new", H["new"]), ("live", H["live"])):
                q = next(((p, e) for p, e in hs if p < z and e > a), None)
                L = new if nm == "new" else old
                row.append("-" if q is None else f"{nm} f{old[q[1]][0]} {t[q[1]] - t[q[0]]:.2f} s, " + (f"{t[q[1]] - t[f]:+.2f} s" if f is not None else "-") + (" -> " + (L[q[1]][5] if nm == "live" else L[q[1]][2])))
            print("  ", " | ".join(row))
