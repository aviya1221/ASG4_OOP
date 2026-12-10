"""S14g4: chain nodes whose ring hue differs from the near paper's hue (both saturated enough), per recording.
python races/s14g/hue_sum.py S_MIN DH_MIN races/s14g/pt/ring_*.txt"""
import re, sys
smin, dhmin = float(sys.argv[1]), float(sys.argv[2])
for p in sys.argv[3:]:
    n, hit, frames = 0, 0, set()
    for ln in open(p):
        m = re.match(r'(\d+) et \S+ turn \S+ warm_paper \S+ pH (\S+) pS (\S+) (.*)', ln)
        if not m: continue
        pS = float(m[3]) if m[3] != 'nan' else 0
        for y, x, w, v, dh, rs in re.findall(r'\((\d+),(\d+) w(\S+) v(\S+) dH(\S+) rS(\S+)\)', m[4]):
            n += 1
            if dh != 'nan' and rs != 'nan' and pS >= smin and float(rs) >= smin and float(dh) >= dhmin:
                hit += 1; frames.add(int(m[1]))
    fr = sorted(frames)
    print(f"{p[-10:-4]} nodes {n} hit {hit} frames {len(fr)} {fr[:30]}")
