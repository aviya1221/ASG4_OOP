"""tier / mode counts of races/s14y2/<name>/replay.csv: python races/s14z/tiers.py s14x_094344 sd60_094344 ..."""
import csv, sys, collections
from pathlib import Path
for n in sys.argv[1:]:
    r = list(csv.DictReader(open(Path(__file__).parent / n / "replay.csv")))
    t, m = collections.Counter(x["tier"] for x in r), collections.Counter(x["mode"] for x in r)
    run, eps = 0, []
    for x in r:
        if x["mode"] == "hold":
            run += 1
        elif run:
            eps.append(run); run = 0
    print(f"{n:>22}: n {len(r)} tier0 {t['0']} t1 {t['1']} t2 {t['2']} t3 {t['3']} | pass {m['pass']} grace {m['grace']} "
          f"hold {m['hold']} stop {m['stop']} | holds>12fr {sum(e > 12 for e in eps)} longest {max(eps, default=0)}")
