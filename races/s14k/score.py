import csv,numpy as np,sys
for n in ['k','k2A','k2B','k2C']:
    out=[n]
    r=list(csv.DictReader(open(f'races/s14k/rep_{n}_152920/replay.csv')))
    w=np.array([float(x['wheel']) for x in r]); ef=np.array([float(x['e_far']) for x in r]); sp=np.array([float(x['speed']) for x in r]); md=np.array([x['mode'] for x in r])
    away=((w>=85)&(ef<=-0.3)|(w<=15)&(ef>=0.3))&(md=='pass')
    out.append(f'152920: away {away.sum()} fr; hold speed {sp[md=="hold"].mean():.1f}; speed {sp.mean():.1f}')
    r=list(csv.DictReader(open(f'races/s14k/rep_{n}_113511/replay.csv')))
    t=np.array([float(x['time']) for x in r]); w=np.array([float(x['wheel']) for x in r]); sp=np.array([float(x['speed']) for x in r])
    m=((t>=21)&(t<28))|((t>=46)&(t<53))
    out.append(f'113511 S entry: wheel med {np.median(w[m]):.1f} <=12 {100*(w[m]<=12).mean():.0f}% speed {sp[m].mean():.1f}')
    print(' | '.join(out))
