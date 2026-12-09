"""S14g: counts + changed frames, base vs candidate replay. python races/s14g/diff.py BASE_DIR CAND_DIR"""
import csv, sys
def load(d): return {int(r['frame']): r for r in csv.DictReader(open(f'{d}/replay.csv'))}
def counts(R):
    m = [r['mode'] for r in R.values()]; w = [float(r['wheel']) for r in R.values()]
    jumps = sum(abs(a - b) > 30 for a, b in zip(w, w[1:]))
    full = sum(1 for r in R.values() if r['mode'] == 'pass' and float(r['wheel']) >= 95 and float(r['turn']) < 0)
    return dict(tier0=sum(r['tier'] == '0' for r in R.values()), hold=m.count('hold'), stop=m.count('stop'),
                grace=m.count('grace'), jumps=jumps)
B, C = load(sys.argv[1]), load(sys.argv[2])
print('base', counts(B)); print('cand', counts(C))
ch = [f for f in B if f in C and (B[f]['mode'], B[f]['turn'], B[f]['wheel']) != (C[f]['mode'], C[f]['turn'], C[f]['wheel'])]
print('changed frames', len(ch))
runs, cur = [], []
for f in ch:
    if cur and f - cur[-1] > 3: runs.append(cur); cur = []
    cur.append(f)
if cur: runs.append(cur)
for r in runs:
    a = [f"{B[f]['mode'][0]}{float(B[f]['turn']):+.0f}/{float(B[f]['wheel']):.0f}" for f in r[:8]]
    b = [f"{C[f]['mode'][0]}{float(C[f]['turn']):+.0f}/{float(C[f]['wheel']):.0f}" for f in r[:8]]
    print(f'  f{r[0]}-{r[-1]} ({len(r)}): base {" ".join(a)} | cand {" ".join(b)}')
