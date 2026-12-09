"""S14z2: replay counts _s14o2 (base) -> _s14z2 (candidate: + detector dash_piece_guard) on every recording.

Usage: .venv/Scripts/python.exe races/s14z2/score.py   (after races/s14z2/replays.sh)
Per recording: tier 0 / hold frames / hold episodes (<= 3 frames) / stop / |d wheel| > 30 jumps, base -> cand,
and the frames where the command differs (|d wheel| > 10). Then the 231738 exit windows frame by frame."""
import csv
from pathlib import Path

D = Path(__file__).parent / "rep"


def load(p):
    return list(csv.DictReader(open(p)))


def eps(rows, mode="hold"):
    out, start = [], None
    for i, r in enumerate(rows + [{"mode": ""}]):
        if r["mode"] == mode and start is None:
            start = i
        elif r["mode"] != mode and start is not None:
            out.append(i - start)
            start = None
    return out


def counts(rows):
    w = [float(r["wheel"]) for r in rows]
    h = eps(rows)
    return (sum(r["tier"] == "0" for r in rows), sum(h), len(h), sum(n <= 3 for n in h),
            sum(r["mode"] == "stop" for r in rows), sum(abs(b - a) > 30 for a, b in zip(w, w[1:])))


def runs(frames):
    out = []
    for f in frames:
        if out and f - out[-1][1] <= 3:
            out[-1][1] = f
        else:
            out.append([f, f])
    return ", ".join(f"{a}-{b}" if b > a else f"{a}" for a, b in out)


def main():
    print("recording: tier0 / hold_fr / holds (short) / stop / jumps   base -> cand   | frames |dwheel|>10")
    for p in sorted(D.glob("s14o2_*/replay.csv")):
        rid = p.parent.name[len("s14o2_"):]
        q = D / f"s14z2_{rid}" / "replay.csv"
        if not q.exists():
            continue
        a, b = load(p), load(q)
        ca, cb = counts(a), counts(b)
        fb = {r["frame"]: r for r in b}
        diff = [int(r["frame"]) for r in a if r["frame"] in fb and abs(float(r["wheel"]) - float(fb[r["frame"]]["wheel"])) > 10]
        fmt = lambda c: f"{c[0]} / {c[1]} / {c[2]} ({c[3]}) / {c[4]} / {c[5]}"
        print(f"{rid}: {fmt(ca)} -> {fmt(cb)} | {len(diff)}: {runs(diff)[:300]}")
    rid = "20261208_231738"
    a = {r["frame"]: r for r in load(D / f"s14o2_{rid}" / "replay.csv")}
    b = {r["frame"]: r for r in load(D / f"s14z2_{rid}" / "replay.csv")}
    for lo, hi in ((655, 700), (845, 890)):
        print(f"\n231738 f{lo}-{hi}: frame  base mode/wheel/e_far/chain  ->  cand")
        for f in range(lo, hi + 1):
            ra, rb = a.get(str(f)), b.get(str(f))
            if ra and rb:
                print(f"  {f}  {ra['mode']:5s} {float(ra['wheel']):5.0f} {float(ra['e_far']):+5.2f} {ra['chain']:>2s}"
                      f"  ->  {rb['mode']:5s} {float(rb['wheel']):5.0f} {float(rb['e_far']):+5.2f} {rb['chain']:>2s}")


if __name__ == "__main__":
    main()
