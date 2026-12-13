"""S14y8: the car's path on x_pink (s, offset) and speed in the two phone videos of 2026-12-13, matched to the command
log (best overlap of "commanded" and "moving"). First, per video:
  python races/s14y6/phone_circles.py races/20261213_131806.mp4 0.3 DIR/p1.jpg      (131937.mp4 -> p2.jpg)
then PYTHONPATH=. python races/s14y8/sync_path.py DIR   -> DIR/p1_sync.npz, p2_sync.npz (input of fit_speed.py)"""
import sys,csv,numpy as np
S=sys.argv[1]
from app.sim import track_gen as T
tr=T.get_track('x_pink')
for f,d in(("p1","131753"),("p2","131926")):
    z=np.load(f"{S}/{f}.jpg.npz");t,P=z['t'],z['p'].copy()
    P=np.c_[P[:,0],100-P[:,1]]/100
    ok=np.isfinite(P[:,0])
    # drop jumps
    g=np.arange(0,t[-1],.1);X=np.full((len(g),2),np.nan)
    for i,a in enumerate(g):
        m=ok&(abs(t-a)<.2)
        if m.sum()>=3:X[i]=np.median(P[m],0)
    v=np.full(len(g),np.nan);v[2:-2]=np.hypot(*(X[4:]-X[:-4]).T)/.4
    L=[{k:float(r[k]) for k in('time','wheel','speed')} for r in csv.DictReader(open(f"races/web_manual_20261213_{d}/telemetry.csv"))]
    lt=np.array([r['time'] for r in L]);w=np.array([r['wheel'] for r in L]);sp=np.array([r['speed'] for r in L])
    best=None
    for off in np.arange(-30,40,.1):
        s=np.interp(g+off,lt,sp,left=np.nan,right=np.nan);m=np.isfinite(s)&np.isfinite(v)&(v<.6)
        if m.sum()<100:continue
        c=np.corrcoef((s[m]>1),(v[m]>.02))[0,1]
        if best is None or c>best[0]:best=(c,off,m.sum())
    off=best[1];print(f,'offset',best)
    W=np.interp(g+off,lt,w);SP=np.interp(g+off,lt,sp)
    np.savez(f"{S}/{f}_sync.npz",t=g+off,X=X,v=v,w=W,sp=SP)
    sl=0
    for i in range(0,len(g),5):
        if np.isfinite(v[i]):
            j,s,lat=tr.project(X[i]);print(f"{g[i]+off:.1f}:s{s:.2f} lat{100*lat:+.1f} w{W[i]:.0f} p{SP[i]:.0f} v{100*v[i]:.0f}",end=' | ')
    print()
