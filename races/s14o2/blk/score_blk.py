"""S14o2 real block 232201 (_s14y2g live) vs S14o 233935 (_s14z live): counts per replay + hold list + live modes.

Usage: .venv/Scripts/python.exe races/s14o2/blk/score_blk.py
"""
import csv
import sys
from pathlib import Path

D = Path(__file__).parent
sys.path.insert(0, str(D.parent.parent / "s14o"))
from score import episodes, load  # noqa: E402

RUNS = {"232201 _s14y2g (live cfg)": D / "y2g_232201/replay.csv",
        "232201 _s14o2": D / "o2_232201/replay.csv",
        "233935 _s14z (S14o, live cfg)": D.parent.parent / "s14o/s14z_233935/replay.csv"}


def main():
    for name, p in RUNS.items():
        rows = [r for r in load(p) if r["speed"] and float(r["speed"]) > 0]   # race frames only
        w = [float(r["wheel"]) for r in rows]
        h = episodes(rows)
        t0 = sum(r["tier"] == "0" for r in rows)
        sp = [float(r["speed"]) for r in rows]
        print(f"{name}: race frames {len(rows)}, jumps {sum(abs(b - a) > 30 for a, b in zip(w, w[1:]))}, "
              f"holds {len(h)} / short {sum(n <= 3 for _, n in h)} / hold_fr {sum(n for _, n in h)}, "
              f"stop {sum(r['mode'] == 'stop' for r in rows)}, grace {sum(r['mode'] == 'grace' for r in rows)}, "
              f"tier0 {t0} ({100 * t0 / len(rows):.0f} %), speed {sum(sp) / len(sp):.1f}")
        if "232201 _s14y2g" not in name:
            continue
        print("  holds >= 4 frames: frame / rec t / len / last pass e_far / wheel / turn / sides")
        for s, n in h:
            if n < 4:
                continue
            prev = next((rows[j] for j in range(s - 1, -1, -1) if rows[j]["mode"] == "pass"), None)
            r = rows[s]
            sides = "".join("R" if float(x["turn"]) > 0 else "L" for x in rows[s:s + n])
            print(f"    f{r['frame']} t {float(r['time']):.2f} {n:>3} fr ({n / 25:.2f} s) "
                  f"e_far {float(prev['e_far']) if prev and prev['e_far'] else float('nan'):+.2f} "
                  f"wheel {float(r['wheel']):.0f} turn {r['turn']} {sides if len(set(sides)) > 1 else ''}")


if __name__ == "__main__":
    main()
