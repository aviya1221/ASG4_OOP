"""S14g4: summary of ring_trace.py outputs: chain nodes by ring warm share, the warm_paper ref.
python races/s14g/ring_sum.py races/s14g/pt/ring_*.txt"""
import re, sys
for p in sys.argv[1:]:
    ws, fr, ref = [], set(), None
    for ln in open(p):
        m = re.match(r'(\d+) et \S+ turn \S+ warm_paper (\S+)', ln)
        if not m: continue
        ref = m[2]
        for y, x, w, v in re.findall(r'\((\d+),(\d+) w([\d.na]+) v([\d.na]+)\)', ln):
            if w == 'nan': continue
            ws.append(float(w))
            if float(w) >= 0.7: fr.add(int(m[1]))
    n = len(ws)
    print(p[-10:-4], 'nodes', n, '| warm >= .3/.5/.7/.9:', *(sum(w >= t for w in ws) for t in (.3, .5, .7, .9)), '| ref', ref[:5] if ref else None,
          '| frames w>=.7:', len(fr), sorted(fr)[:25])
