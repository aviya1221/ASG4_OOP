"""S14o: home board's other side (black, untuned layout) with _crawl_s14z, vs the 17:56 home block (175621).

Usage: .venv/Scripts/python.exe races/s14o/score.py
Overall (race frames only): |d wheel| > 30 jumps, hold episodes / <= 3 frames / hold frames, grace, tier 0 (share),
mean speed. Then every hold episode >= 4 frames: start frame, rec t, length, last trusted e_far, wheel, turn.
"""
import csv
from pathlib import Path

D = Path(__file__).parent
RUNS = {"233935 (other side)": D / "s14z_233935/replay.csv",
        "175621 (home, 17:56)": D.parent / "s14z/s14z_175621/replay.csv"}


def load(p):
    return list(csv.DictReader(open(p)))


def episodes(rows, mode="hold"):
    out, start = [], None
    for i, r in enumerate(rows + [{"mode": ""}]):
        if r["mode"] == mode and start is None:
            start = i
        elif r["mode"] != mode and start is not None:
            out.append((start, i - start))
            start = None
    return out


def main():
    for name, p in RUNS.items():
        rows = load(p)
        w = [float(r["wheel"]) for r in rows]
        h = episodes(rows)
        t0 = sum(r["tier"] == "0" for r in rows)
        sp = [float(r["speed"]) for r in rows if r["speed"]]
        print(f"{name}: frames {len(rows)}, jumps {sum(abs(b - a) > 30 for a, b in zip(w, w[1:]))}, "
              f"holds {len(h)} / short {sum(n <= 3 for _, n in h)} / hold_fr {sum(n for _, n in h)}, "
              f"grace {sum(r['mode'] == 'grace' for r in rows)}, tier0 {t0} ({100 * t0 / len(rows):.0f} %), "
              f"speed {sum(sp) / len(sp):.1f}")
        if "233935" not in name:
            continue
        print("  holds >= 4 frames: frame / rec t / len / last trusted e_far / wheel / turn")
        for s, n in h:
            if n < 4:
                continue
            prev = next((rows[j] for j in range(s - 1, -1, -1) if rows[j]["mode"] == "pass"), None)
            r = rows[s]
            print(f"    f{r['frame']} t {float(r['time']):.2f} {n:>3} fr ({n / 25:.2f} s) "
                  f"e_far {float(prev['e_far']) if prev and prev['e_far'] else float('nan'):+.2f} "
                  f"wheel {float(r['wheel']):.0f} turn {r['turn']}")


if __name__ == "__main__":
    main()
