"""Lap / segment comparison of two phone paths on x_home (S14x block vs 16:42 best)."""
import sys
sys.path.insert(0, ".")
import numpy as np
from app.sim import track_gen
from app.tools.board_screen import TRACK, spot_signs
tr = track_gen.get_track(TRACK)
L = tr.length
spots = track_gen.SPOTS[tr.id]
signs = spot_signs(tr)
print("track length", round(L, 3), "spots", [(n, round(a, 2), round(b, 2)) for n, a, b in spots])
# segments: spots + gaps between them
bounds = sorted({0.0, L, *[a for _, a, _ in spots], *[b for _, _, b in spots]})
def seg_name(s):
    for n, a, b in spots:
        if a <= s < b: return n
    for i in range(len(bounds) - 1):
        if bounds[i] <= s < bounds[i + 1]: return f"gap {bounds[i]:.2f}-{bounds[i+1]:.2f}"

def laps(csv):
    d = np.loadtxt(csv, delimiter=",", skiprows=1)
    t, s, lat = d[:, 0], d[:, 1], d[:, 2]
    # unwrap s
    su = s.copy(); off = 0
    for i in range(1, len(s)):
        if s[i] - s[i - 1] < -L / 2: off += L
        elif s[i] - s[i - 1] > L / 2: off -= L
        su[i] = s[i] + off
    return t, s, su, lat

for name, csv in (("16:42 best", "races/s14x/block/phone_164305.csv"), ("17:56 s14x", "races/s14x/block/phone_175635.csv")):
    t, s, su, lat = laps(csv)
    # lap crossings of s = 0 (start line): interpolate times where su crosses k*L
    ks = np.arange(np.ceil(su[0] / L), np.floor(su[-1] / L) + 1)
    tc = [float(np.interp(k * L, su, t)) for k in ks]
    print(f"\n== {name}: rec t {t[0]:.1f}-{t[-1]:.1f}, start-line crossings {np.round(tc, 2)}, laps {np.round(np.diff(tc), 2)}")
    # per-lap segment times + max outward / inward (cm)
    names = [n for n, _, _ in spots]
    for li in range(len(ks) - 1):
        a, b = ks[li] * L, ks[li + 1] * L
        out = []
        for i in range(len(bounds) - 1):
            lo, hi = a + bounds[i], a + bounds[i + 1]
            ta, tb = np.interp(lo, su, t), np.interp(hi, su, t)
            sel = (su >= lo) & (su < hi)
            nm = seg_name(bounds[i] + 1e-6)
            sg = signs.get(nm, 0.0)
            o = 100 * np.max(lat[sel] * sg) if sel.any() and sg else np.nan
            ii = 100 * np.max(-lat[sel] * sg) if sel.any() and sg else np.nan
            ab = 100 * np.max(np.abs(lat[sel])) if sel.any() else np.nan
            out.append(f"{nm[:14]:>14} {tb-ta:4.2f}s out{o:+5.1f} in{ii:+5.1f} |{ab:4.1f}|")
        print(f" lap {li+1} ({tc[li]:.1f}-{tc[li+1]:.1f}):")
        for o in out: print("   ", o)
