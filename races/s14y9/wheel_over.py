"""S14y9: how far a single wheel goes past the edge line on the pink track (the referee counts an exit only when both front
or both rear wheels are out). Per lap and per U-turn pass: the widest wheel, cm past the line (negative = inside).
PYTHONPATH=. python races/s14y9/wheel_over.py CONFIG ... [--seeds 32]"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from app.tools import pink_sim as P
from app.sim import track_gen

U = ("top-right U", "bottom-right U")


def one(a):
    cfg, seed = a
    rows, orig = [], P.Watch.__call__

    def step(self, sim, frame, r):
        orig(self, sim, frame, r)
        tr, ref = sim.ref.track, sim.ref
        lats, W = tr.lateral_many(sim.veh.wheels(), ref.hint, with_width=True)
        over = np.abs(lats) - W
        rows.append((ref.laps, track_gen.spot_name(tr.id, ref.s_prev), 100 * float(over.max()), int((over > 0).sum()), len(self.exits), len(self.stops)))
    P.Watch.__call__ = step
    P.run_one((P.config_path(cfg), seed, 60.0, "real_pink", True))
    laps, passes = [], []
    n = max(x[0] for x in rows)
    for k in range(n):                                   # whole laps only
        q = [x for x in rows if x[0] == k]
        clean = q[-1][4] == q[0][4] and q[-1][5] == q[0][5]
        laps.append((clean, max(x[2] for x in q)))
        if clean:
            passes += [(u, max([x[2] for x in q if x[1] == u], default=-9.0)) for u in U]
            passes.append(("elsewhere", max(x[2] for x in q if x[1] not in U)))
    return laps, passes


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cfgs", nargs="+"); ap.add_argument("--seeds", type=int, default=32); a = ap.parse_args()
    for c in a.cfgs:
        with ProcessPoolExecutor(8) as ex:
            R = list(ex.map(one, [(c, s) for s in range(a.seeds)]))
        L = [x for r in R for x in r[0]]; Q = [x for r in R for x in r[1]]
        cl = np.array([m for ok, m in L if ok])
        print(f"== {c.split('/')[-1]}: laps {len(L)}, no exit and no stop {len(cl)}, of them no wheel past the line {(cl <= 0).sum()}, "
              f"<= 1 cm {(cl <= 1).sum()}, <= 2 cm {(cl <= 2).sum()}; widest wheel median {np.median(cl):+.1f} max {cl.max():+.1f} cm")
        for u in (*U, "elsewhere"):
            m = np.array([v for n, v in Q if n == u])
            print(f"   {u:<15} passes {len(m)}, wheel past the line {(m > 0).sum()}, median {np.median(m):+.1f}, p90 {np.percentile(m, 90):+.1f}, max {m.max():+.1f} cm")
