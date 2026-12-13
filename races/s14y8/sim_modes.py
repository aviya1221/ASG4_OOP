"""S14y8: same table as uturn_modes.py but from the sim (x_pink, real_pink): every hold in the two right U-turns.
PYTHONPATH=. python races/s14y8/sim_modes.py CONFIG_OR_PROFILE [seeds] [duration]"""
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np


def run(a):
    cfg, seed, dur = a
    from app.control.pd_image import PDImageConfig
    from app.control.selector import SelectorConfig
    from app.sim import track_gen as T
    from app.tools.pink_sim import Watch, config_path
    from app.training import benchmark as B
    from app.vision.bev import SanityConfig
    from app.vision.edge_track import EdgeTrackConfig
    from app.vision.lane_detector import DetectorConfig
    p = config_path(cfg)
    w, rows = Watch(True), []

    def step(sim, frame, r):
        w(sim, frame, r)
        k = r.track or {}
        rows.append((sim.t, float(sim.ref.s_prev), 100 * sim.ref.cte, 100 * sim.veh.v, k.get("et_mode", ""), k.get("et_turn", 0)))
    B.run_full("x_pink", seed, B.RunSpec(PDImageConfig.from_yaml(p), duration_s=dur, car="real_pink", edge_cfg=EdgeTrackConfig.from_yaml(p),
               sel_cfg=SelectorConfig.from_yaml(p, "pd"), san_cfg=SanityConfig.from_yaml(p),
               det_over=tuple(sorted(DetectorConfig.overrides(p).items()))), on_step=step)
    out, i = [], 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and rows[j + 1][4] == rows[i][4]:
            j += 1
        a, b = rows[i], rows[j]
        if a[4] == "hold" and b[0] - a[0] > 0.15:
            out.append((seed, a[0], b[0] - a[0], a[1], b[1], a[2], b[2], a[3], b[3], a[5], rows[min(j + 1, len(rows) - 1)][4], T.spot_name("x_pink", a[1])))
        i = j + 1
    return out, len(w.laps)


if __name__ == "__main__":
    cfg, n, dur = sys.argv[1], int((sys.argv[2:] + [8])[0]), float((sys.argv[3:] + [60])[0])
    from app.training.benchmark import _worker_init
    with ProcessPoolExecutor(8, initializer=_worker_init) as ex:
        res = list(ex.map(run, [(cfg, s, dur) for s in range(n)]))
    print(cfg, "laps", sum(r[1] for r in res))
    for o in (x for r in res for x in r[0]):
        print("seed %d t %5.1f (%4.2f s)  s %.2f-%.2f  lat %+.1f -> %+.1f cm  v %.0f -> %.0f  turn %+.0f  then %-5s %s" % o)
