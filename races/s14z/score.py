"""S14z replay scoring (copied from S14u): _s14x vs _s14z.

Usage: python races/s14z/score.py s14x st555 st54 ...   (dirs races/s14u/<cand>_<rec>/replay.csv)
Overall: |d wheel| > 30 jumps, hold episodes / of them <= 3 frames / hold frames, grace frames, tier-0 frames.
Corner after the S (left corner), per pass window (frames, from the _s14x holds): hold frames, tier-0 frames,
first frame with wheel < 30 (turn-in), far-leg reads = tier-0 frames with e_far > +0.5 (a right-pointing lane
inside a left corner), and S14v windows of 225805 (no wheel > 50, no tier-0 e_far > 0).
"""
import csv
import sys
from pathlib import Path

D = Path(__file__).parent
RECS = ("175621", "225643", "225805", "164301", "152920")
# corner after the S, one window per pass: 40 frames before the _s14x hold start to 45 after
WIN = {"175621": [(636, 721), (1019, 1104), (1444, 1529)],
       "225643": [(819, 904), (1547, 1632)],
       "225805": [(471, 561), (1453, 1538)],
       "164301": [(384, 469)],
       "152920": [(879, 964)]}
S14V = [("225805", 503, 525), ("225805", 1479, 1526)]


def load(c, rec):
    return list(csv.DictReader(open(D / f"{c}_{rec}" / "replay.csv")))


def episodes(rows, mode):
    out, run = [], 0
    for r in rows:
        if r["mode"] == mode:
            run += 1
        elif run:
            out.append(run)
            run = 0
    if run:
        out.append(run)
    return out


def stats(rows):
    w = [float(r["wheel"]) for r in rows]
    h = episodes(rows, "hold")
    return dict(jumps=sum(abs(b - a) > 30 for a, b in zip(w, w[1:])), holds=len(h), short=sum(x <= 3 for x in h),
                hold_fr=sum(h), grace=sum(r["mode"] == "grace" for r in rows),
                tier0=sum(r["tier"] == "0" for r in rows))


def window(rows, lo, hi):
    ws = [r for r in rows if lo <= int(r["frame"]) <= hi]
    turn_in = next((int(r["frame"]) for r in ws if float(r["wheel"]) < 30), None)
    return dict(hold=sum(r["mode"] == "hold" for r in ws), t0=sum(r["tier"] == "0" for r in ws),
                turn_in=turn_in, far=sum(r["tier"] == "0" and float(r["e_far"]) > 0.5 for r in ws))


def main(cands):
    print("overall: jumps / holds / short / hold_fr / grace / tier0")
    for rec in RECS:
        for c in cands:
            try:
                s = stats(load(c, rec))
            except FileNotFoundError:
                continue
            print(f"  {rec} {c:>8}: " + " / ".join(str(v) for v in s.values()))
    print("corner after S per pass: hold / tier0 / turn-in frame / far-leg reads")
    tot = {c: [0, 0, 0] for c in cands}
    for rec, wins in WIN.items():
        for lo, hi in wins:
            line = f"  {rec} {lo}-{hi}:"
            for c in cands:
                try:
                    w = window(load(c, rec), lo, hi)
                except FileNotFoundError:
                    continue
                tot[c][0] += w["hold"]
                tot[c][1] += w["t0"]
                tot[c][2] += w["far"]
                line += f" | {c} {w['hold']:>2} {w['t0']:>2} {w['turn_in']} {w['far']}"
            print(line)
    print("  total hold / tier0 / far: " + " | ".join(f"{c} {v[0]} / {v[1]} / {v[2]}" for c, v in tot.items()))
    print("S14v windows (wheel > 50 frames, tier-0 e_far > 0 frames)")
    for rec, lo, hi in S14V:
        line = f"  {rec} {lo}-{hi}:"
        for c in cands:
            ws = [r for r in load(c, rec) if lo <= int(r["frame"]) <= hi]
            line += (f" | {c} {sum(float(r['wheel']) > 50 for r in ws)} "
                     f"{sum(r['tier'] == '0' and float(r['e_far']) > 0 for r in ws)}")
        print(line)


if __name__ == "__main__":
    main(sys.argv[1:] or ["s14x"])
