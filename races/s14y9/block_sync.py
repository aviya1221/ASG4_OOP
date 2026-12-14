"""S14y9 car block 2026-12-14: phone / log offset from the turning rate (needs block_path.py npz in DIR/p/), then s, offset, speed, mode, wheel every 0.5 s.
PYTHONPATH=. python races/s14y9/block_sync.py DIR"""
import sys,cv2,numpy as np,csv
S=sys.argv[1]
from app.sim import track_gen as TG
tr=TG.get_track("x_pink")
for b,d in (("b1","134620"),("b2","135125"),("b3","135457")):
    L=f"races/s14y6/20261214_{d}/lap"; t=np.array([float(r["time"]) for r in csv.DictReader(open(L+"/debug.csv"))])
    c=cv2.VideoCapture(L+"/original.mp4"); pr=None; dx=[]
    while True:
        ok,f=c.read()
        if not ok: break
        g=np.float32(cv2.cvtColor(cv2.resize(f[:340],(320,85)),cv2.COLOR_BGR2GRAY))   # above the board: background
        dx.append(0 if pr is None else cv2.phaseCorrelate(pr,g,cv2.createHanningWindow((320,85),cv2.CV_32F))[0][0]); pr=g
    n=min(len(dx),len(t)); dt=np.gradient(t[:n]); yr=-np.clip(np.array(dx[:n])/dt,-600,600)
    z=np.load(f"{S}/p/{b}.npz"); X,gt=z["X"],z["t"]; h=np.full(len(gt),np.nan)
    D=X[4:]-X[:-4]; m=np.hypot(*D.T)>.012; a=np.full(len(D),np.nan); a[m]=np.arctan2(D[m,0],D[m,1]); h[2:-2]=a
    r=np.full(len(gt),np.nan); e=(h[4:]-h[:-4]+np.pi)%(2*np.pi)-np.pi; r[2:-2]=e/.4
    sm=lambda x:np.array([np.mean(yr[abs(t[:n]-q)<.2]) if (abs(t[:n]-q)<.2).any() else np.nan for q in x])
    R=[]
    for off in np.arange(-5,25,.1):
        y=sm(gt-off); k=np.isfinite(y)&np.isfinite(r)&(abs(r)<6)
        if k.sum()>150: R.append((round(np.corrcoef(y[k],r[k])[0,1],3),round(off,1)))
    R.sort(reverse=True); print(b,R[:4])
    if b=="b1": best=R[0][1]
    off={"b1":R[0][1],"b2":1.1,"b3":1.4}[b]; np.savez(f"{S}/p/{b}.npz",t=gt,X=X,v=z["v"],off=off)
    T=list(csv.DictReader(open(L+"/telemetry.csv"))); B=list(csv.DictReader(open(L+"/debug.csv")))
    print("log t : s(m) lat cm v cm/s | mode wheel speed")
    for q in np.arange(0,t[-1],.5):
        i=int(np.argmin(abs(gt-off-q))); j=int(np.argmin(abs(t-q)))
        if np.isfinite(X[i,0]):
            _,s,lat=tr.project(X[i]); p=f"s{s:.2f} {TG.spot_name('x_pink',s)[:14]} {100*lat:+.1f} v{100*z['v'][i]:.0f}"
        else: p="--"
        w=[float(x["wheel"]) for x in T if abs(float(x["time"])-q)<.25]
        print(f"{q:.1f}: {p} | {B[j]['et_mode']}{'R' if float(B[j]['et_turn'] or 0)>0 else 'L'} W{min(w):.0f}-{max(w):.0f} V{float(T[j]['speed']):.0f}",end="  ;  " if (q*2)%2==0 else "\n")
    print()
