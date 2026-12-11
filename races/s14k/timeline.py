import csv,sys,numpy as np
R='races/web_manual_20261208_152920'
d=list(csv.DictReader(open(R+'/debug.csv'))); tl={int(x['frame']):x for x in csv.DictReader(open(R+'/telemetry.csv'))}
p=list(csv.DictReader(open('races/s14k/phone_152924.csv'))); pt=np.array([float(x['rec_t']) for x in p]); ps=np.array([float(x['s_m']) for x in p]); pl=np.array([float(x['lat_m']) for x in p])
def f(x,k):
    try: return float(x[k])
    except: return float('nan')
for lo,hi in [tuple(map(float,a.split('-'))) for a in sys.argv[1:]]:
    print('== %.1f-%.1f'%(lo,hi)); print('  t     s    plat  wheel spd   e     e_far  conf tier mode turn')
    for x in d:
        t=float(x['time'])
        if lo<=t<hi and int(x['frame'])%3==0:
            T=tl.get(int(x['frame']),{}); j=np.argmin(abs(pt-t))
            print('%5.2f %5.2f %+5.1f %5.1f %4.1f %+5.2f %+5.2f %4.2f %s %-5s %s'%(t,ps[j] if abs(pt[j]-t)<0.3 else np.nan,pl[j]*100 if abs(pt[j]-t)<0.3 else np.nan,f(T,'wheel'),f(T,'speed'),f(x,'lateral_err'),f(x,'e_far'),f(x,'confidence'),x['tier'],x['et_mode'],x['et_turn']))
