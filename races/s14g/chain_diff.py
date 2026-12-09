"""S14g3: frames where the detector's dash chain differs, base vs candidate replay (chain / tier / n_centre).
python races/s14g/chain_diff.py BASE_DIR CAND_DIR"""
import csv, sys
def load(d): return {int(r['frame']): r for r in csv.DictReader(open(f'{d}/replay.csv'))}
B, C = load(sys.argv[1]), load(sys.argv[2])
ch = [f for f in B if f in C and (B[f]['chain'], B[f]['tier'], B[f]['n_centre']) != (C[f]['chain'], C[f]['tier'], C[f]['n_centre'])]
print('chain-changed frames', len(ch), 'of', len(B))
runs, cur = [], []
for f in ch:
    if cur and f - cur[-1] > 3: runs.append(cur); cur = []
    cur.append(f)
if cur: runs.append(cur)
for r in runs:
    print(f'  f{r[0]}-{r[-1]} ({len(r)}) ' + ' '.join(f"{f}:{B[f]['chain']}/{B[f]['tier']}>{C[f]['chain']}/{C[f]['tier']}" for f in r[:6]))
