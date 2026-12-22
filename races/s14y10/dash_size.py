"""S14y10: ground size of real centre dashes (steep chains of >= 3) against the nodes that start / continue a flat tail.
PYTHONPATH=. python races/s14y10/dash_size.py"""
import sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from app.vision.lane_detector import LaneDetector
from drives import replay


def run(d):
    hold = {}; o, ft = LaneDetector._dash_nodes, LaneDetector._flat_tail
    def f(self, m):
        r = o(self, m); hold["n"] = r; return r
    def tail(i, flat, y, x, dd):
        r = ft(i, flat, y, x, dd)
        if r: hold["t"] = (i, [int(j) for j in np.nonzero(flat[i])[0]])
        return r
    LaneDetector._dash_nodes = f; LaneDetector._flat_tail = staticmethod(tail)
    real, start, nxt = [], [], []
    for i, t, im, p, r, lv in replay("s14y9", d, 60.0):
        if "n" not in hold: continue
        N = sorted(hold["n"], key=lambda n: -n[0]); det = p.detector; k = getattr(det, "_chain_n", 0); w = r.det.width_model[0] / 2.47
        if det._turn_tail is None and k >= 3 and r.det.state is not None and len(r.det.center_pts) >= 9:
            cs = {(round(a, 1), round(b, 1)) for a, b, _ in r.det.center_pts[:k]}
            real += [(n[6], n[7], n[6] * w) for n in N if (round(n[0], 1), round(n[1], 1)) in cs]
        if det._turn_tail is not None and "t" in hold:
            s, js = hold["t"]; start.append((N[s][6], N[s][7], N[s][6] * w, t, k))
            if js: nxt.append((N[js[0]][6], N[js[0]][7], N[js[0]][6] * w))
        hold.clear()
    return real, start, nxt


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: R = list(ex.map(run, ["1", "2", "3", "131753"]))
    for j, n in enumerate(("real dashes", "tail start", "tail next")):
        A = np.array([x[:3] for r in R for x in r[j]])
        print(f"{n:12} n {len(A):5} half pct 2/10/25/50/75/90/98", np.round(np.percentile(A[:, 0], [2, 10, 25, 50, 75, 90, 98]), 3), "aspect", np.round(np.percentile(A[:, 1], [2, 10, 50, 90, 98]), 1),
              "| share half < .04/.06/.08/.10:", [round(float((A[:, 0] < q).mean()), 2) for q in (.04, .06, .08, .10)])
