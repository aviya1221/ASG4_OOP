"""S14g: opposite-side accepted reads during a fallback (the ones reach rules would drop) per run."""
import csv, glob, os
import numpy as np
for p in sorted(glob.glob('races/s14g/ev/*.csv')):
    R = list(csv.DictReader(open(p)))
    opp = [r for r in R if np.sign(float(r['ef'])) == -float(r['turn0']) and r['mode0'] in ('grace', 'track', 'hold')]
    ends = [r for r in opp if r['mode1'] == 'pass']
    flips = [r for r in R if r['flipped'] == '1']
    print(f"== {os.path.basename(p)[:-4]}: opp-in-fallback {len(opp)}, ended fallback {len(ends)}, flips {len(flips)}")
    for r in ends + flips:
        print(f"   f{r['frame']} {r['mode0']}->{r['mode1']} turn {float(r['turn0']):+.0f}->{float(r['turn1']):+.0f} ef {float(r['ef']):+.2f} lat {float(r['lat']):+.2f} flip {r['flipped']} wheel {r['wheel']}")
