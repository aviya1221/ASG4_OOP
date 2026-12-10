"""S14g5: per recording, frames where _s14g5 differs from _s14g3 (replays from regress_matrix, races/s15d/replay).
python races/s14g5/cmp.py [ID ...]   prints per recording: frames with a shorter chain, changed tier / mode / turn,
the changed windows, and right-turn hold frames in the 235216 Y windows."""
import csv, sys
from pathlib import Path

import os
R = Path(os.environ.get('REP', 'races/s15d/replay'))
B, C = os.environ.get('BASE', 's14g3'), os.environ.get('CAND', 's14g5')
RB = Path(os.environ.get('REPB', 'races/s15d/replay'))
ids = sys.argv[1:] or ['225643', '225805', '175621', '093559', '095802', '233935', '204940', '094344', '231738',
                       '174552', '172838', '212528', '235216']


def load(c, i, root=None):
    with open((root or R) / f'{c}_{i}' / 'replay.csv', newline='') as f:
        return {int(r['frame']): r for r in csv.DictReader(f)}


for i in ids:
    try:
        a, b = load(B, i, RB), load(C, i)
    except FileNotFoundError:
        print(i, 'missing'); continue
    fs = sorted(set(a) & set(b))
    shorter = [f for f in fs if int(b[f]['chain']) < int(a[f]['chain'])]
    ch = [f for f in fs if (a[f]['tier'], a[f]['mode'], a[f]['turn']) != (b[f]['tier'], b[f]['mode'], b[f]['turn'])]
    win = []
    for f in ch:
        if win and f - win[-1][1] <= 3: win[-1][1] = f
        else: win.append([f, f])
    print(f'{i}: frames {len(fs)}, chain shorter {len(shorter)}, tier/mode/turn changed {len(ch)}; windows: '
          + ' '.join(f'{lo}-{hi}' for lo, hi in win[:25]) + (' ...' if len(win) > 25 else ''))
    if i == '235216':
        for name, lo, hi in (('Y1', 505, 600), ('Y3', 1540, 1625), ('all', 0, 10 ** 6)):
            for c, d in ((B, a), (C, b)):
                rh = sum(1 for f in range(lo, hi) if f in d and d[f]['mode'] == 'hold' and float(d[f]['turn'] or 0) > 0)
                print(f'   {name} {lo}-{hi} {c}: right-turn hold frames {rh}')
