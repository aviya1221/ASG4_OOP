"""S14g6 (b): hold durations on the hold_s clock (time since the last PASS frame) per fallback episode.
An episode = frames between two PASS frames that contain a hold; it 'relocks' if a PASS frame ends it.
python races/s14g6/holds.py <replay dir> [<replay dir> ...]   (or --live races/web_manual_x for debug.csv et_mode)"""
import csv, sys
from pathlib import Path
import numpy as np


def episodes(rows, mode_k):
    out, last_pass, start, has_hold, has_stop, f0 = [], None, None, False, False, None
    for r in rows:
        m, t, f = r[mode_k], float(r["time"]), int(r["frame"])
        if m == "pass":
            if start is not None and has_hold and last_pass is not None:
                out.append((f0, f, t - last_pass, has_stop, True))
            last_pass, start, has_hold, has_stop = t, None, False, False
        else:
            if start is None:
                start, f0 = t, f
            has_hold |= m == "hold"
            has_stop |= m == "stop"
    if start is not None and has_hold and last_pass is not None:
        out.append((f0, int(rows[-1]["frame"]), float(rows[-1]["time"]) - last_pass, has_stop, False))
    return out


args = sys.argv[1:]
live = args and args[0] == "--live"
paths = args[1:] if live else args
allc = []
for p in paths:
    p = Path(p)
    rows = list(csv.DictReader(open(p / ("debug.csv" if live else "replay.csv"), newline="")))
    rows = [r for r in rows if r.get("et_mode" if live else "mode")]
    eps = episodes(rows, "et_mode" if live else "mode")
    clean = [e for e in eps if e[4] and not e[3]]
    allc += [(p.name, *e) for e in clean]
    d = np.array([e[2] for e in clean]) if clean else np.zeros(1)
    print(f"{p.name}: episodes {len(eps)} relocked {len(clean)} p95 {np.percentile(d, 95):.2f} max {d.max():.2f} s;"
          f" with stop / unended: {[(e[0], e[1], round(e[2], 2), 'stop' if e[3] else 'end') for e in eps if not (e[4] and not e[3])]}")
d = np.array([e[3] for e in allc])
print(f"ALL relocked n {len(d)}: p50 {np.median(d):.2f} p90 {np.percentile(d, 90):.2f} p95 {np.percentile(d, 95):.2f} "
      f"p99 {np.percentile(d, 99):.2f} max {d.max():.2f}")
for e in sorted(allc, key=lambda e: -e[3])[:25]:
    print(f"  {e[0]} f{e[1]}-{e[2]} {e[3]:.2f} s")
