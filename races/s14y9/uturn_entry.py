"""S14y9: every pass of the top-right U in the pink sim: entry state, where full lock starts, the widest point, outcome.
PYTHONPATH=. python races/s14y9/uturn_entry.py CONFIG [--seed0 100] [--seeds 16] [--car real_pink]"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from app.sim import track_gen
from app.tools import pink_sim as P

S0, S1, S2 = 1.05, 1.20, 1.45       # entry window start, "entry" line, end of the U


def one(a):
    cfg, seed, car = a
    rows, orig = [], P.Watch.__call__

    def step(self, sim, frame, r):
        orig(self, sim, frame, r)
        tr, ref, v = sim.ref.track, sim.ref, sim.veh
        pose = tr.pose_at(ref.s_prev - ref.mid)
        rows.append((sim.t, ref.s_prev, 100 * ref.cte, np.degrees((v.psi - pose[2] + np.pi) % (2 * np.pi) - np.pi), v.v * 100,
                     r.cmd.wheel, (r.track or {}).get("et_mode", "?")[0], (r.track or {}).get("filt_tier"), len(self.exits), len(self.stops),
                     np.degrees(v.delta)))
    P.Watch.__call__ = step
    P.run_one((P.config_path(cfg), seed, 60.0, car, True))
    out, i = [], 0
    while i < len(rows):
        if not S0 <= rows[i][1] < S2:
            i += 1; continue
        j = i
        while j < len(rows) and S0 - .02 <= rows[j][1] < S2 and rows[j][8] == rows[i][8]:
            j += 1
        q = rows[i:j]
        ex, st = j < len(rows) and rows[j][8] > rows[i][8], q[-1][9] > q[0][9]
        if q[0][1] < S1 - .03 and len(q) > 5:
            e = next((x for x in q if x[1] >= S1), q[-1])
            lock = next((q[k] for k in range(len(q)) if all(x[5] > 95 for x in q[k:k + 8])), None)
            back = sum(x[5] < 90 for x in q if lock and x[0] > lock[0])
            out.append((seed, e[2], e[3], e[4], lock[1] if lock else np.nan, lock[2] if lock else np.nan, lock[3] if lock else np.nan, back,
                        max(x[10] for x in q), max((abs(x[2]), x[2]) for x in q)[1], "EXIT" if ex else "stop" if st else "ok",
                        "".join(x[6] for x in q)))
        i = max(j, i + 1)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cfg"); ap.add_argument("--seed0", type=int, default=100)
    ap.add_argument("--seeds", type=int, default=16); ap.add_argument("--car", default="real_pink"); a = ap.parse_args()
    with ProcessPoolExecutor(8) as ex:
        L = [x for r in ex.map(one, [(a.cfg, s, a.car) for s in range(a.seed0, a.seed0 + a.seeds)]) for x in r]
    print("seed | at s1.20: cte cm, heading deg, v | full lock from s, cte, heading, frames off lock after | max wheel deg | widest cte | outcome")
    for x in sorted(L, key=lambda x: (x[10], x[4])):
        print(f"{x[0]:4} | {x[1]:+5.1f} {x[2]:+6.1f} {x[3]:5.1f} | {x[4]:5.2f} {x[5]:+5.1f} {x[6]:+6.1f} {x[7]:3} | {x[8]:5.1f} | {x[9]:+5.1f} | {x[10]:4} {x[11][:95]}")
