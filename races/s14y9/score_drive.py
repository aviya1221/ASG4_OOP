"""S14y9: score configs on one real pink drive. U windows come from the LIVE log, not from the replay: every live full-right
hold of >= 0.8 s, from 1 s before it starts until it ends (modes.py's hand-made windows are for 131753 only).
PYTHONPATH=. python races/s14y9/score_drive.py DRIVE CONFIG ..."""
import collections, csv, sys
sys.path.insert(0, "races/s14y9")
from concurrent.futures import ProcessPoolExecutor
from trace import replay


def windows(drive):
    R = list(csv.DictReader(open(f"races/web_manual_20261213_{drive}/debug.csv")))
    out, t0 = [], None
    for r in R + [{"et_mode": "", "et_turn": "0", "time": R[-1]["time"]}]:
        on = r["et_mode"] == "hold" and float(r["et_turn"] or 0) > 0
        if on and t0 is None:
            t0 = float(r["time"])
        elif not on and t0 is not None:
            if float(r["time"]) - t0 >= 0.8:
                out.append((t0 - 1.0, float(r["time"])))
            t0 = None
    return out


def run(a):
    return [(t, p.edge_track.mode, r.track["filt_tier"], p.edge_track.turn) for _i, t, _im, p, r, _l in replay(*a)]


if __name__ == "__main__":
    drive, cfgs = sys.argv[1], sys.argv[2:]
    W = windows(drive)
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(run, [(c, drive) for c in cfgs]))
    for c, L in zip(cfgs, res):
        print("==", c.split("/")[-1], dict(collections.Counter(x[1] for x in L)), "tier0", sum(x[2] == 0 for x in L),
              "rejected", sum(x[2] == 3 for x in L))
        tot = collections.Counter()
        for a, b in W:
            q = [x for x in L if a <= x[0] <= b]
            m = collections.Counter(x[1] for x in q); tot += m; tot["n"] += len(q); tot["rej"] += sum(x[2] == 3 for x in q)
            tot["left"] += sum(x[1] == "hold" and x[3] < 0 for x in q)
            print(f"  {a:6.1f}-{b:5.1f} " + "".join({"pass": "P", "hold": "H", "grace": "g", "stop": "S", "track": "T"}[x[1]]
                  if x[3] > 0 else {"pass": "p", "hold": "h", "grace": "g", "stop": "s", "track": "t"}[x[1]] for x in q))
        print("  windows:", dict(tot))
