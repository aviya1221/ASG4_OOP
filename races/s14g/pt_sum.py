"""S14g3: |X| (ground, lane widths from the camera axis) of every chain node dash_piece_guard drops, per recording.
python races/s14g/pt_sum.py races/s14g/pt/all_*.txt"""
import re, sys
for p in sys.argv[1:]:
    xs = []
    for ln in open(p):
        m = re.search(r'Z([\d.]+) X([+-][\d.]+) pos(\d+)/(\d+) <- (\d+) hops .* solid (\w+)', ln)
        if m: xs.append((abs(float(m[2])), float(m[1]), int(m[3]), int(m[4]), m[6] == 'True'))
    bins = [0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 99]
    h = [sum(1 for x in xs if (bins[k - 1] if k else 0) <= x[0] < bins[k]) for k in range(len(bins))]
    print(p[-10:-4], len(xs), 'by |X| <', dict(zip(bins, h)))
