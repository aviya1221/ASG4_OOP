"""S14y6: race_default vs s14y4 on a pink block (board -> lap -> floor), board colour per distance, ink, flutes.
python races/s14y6/compare.py races/s14y6/<time>"""
import sys,csv,cv2,numpy as np
from collections import Counter
sys.path.insert(0,".")
from app.tools import pink_block as P
R=sys.argv[1]
def frames(s):
    c=cv2.VideoCapture(f"{R}/{s}/original.mp4"); o=[]
    while True:
        ok,f=c.read()
        if not ok: return o
        o.append(f)
B,L,F=frames("board"),frames("lap"),frames("floor")
tm=lambda s:[float(r["time"]) for r in csv.DictReader(open(f"{R}/{s}/telemetry.csv"))]
tl,tf,tb=tm("lap"),tm("floor"),tm("board")
res={}
for name in("race_default","s14y4"):
    pipe,_=P.make_pipe(name)
    for i in range(0,60): pipe.step(B[i],tb[i])
    out=[]
    for i,f in enumerate(L):
        r=pipe.step(f,tb[59]+.04+tl[i]); s=r.state
        out.append((s is not None and s.fallback_tier==0, r.track["et_mode"] if r.track else "", s.lateral_err if s else np.nan, r.cmd.wheel, r.cmd.speed, r.det.state is not None))
    print(name,"board_hue",pipe.detector.board_hue)
    fo=[]
    for i,f in enumerate(F):
        r=pipe.step(f,tb[59]+70+tf[i]); fo.append((r.track["et_mode"],r.det.state is not None))
    res[name]=out
    print("  lap modes",Counter(o[1] for o in out),"tier0",np.mean([o[0] for o in out]).round(3),"det",np.mean([o[5] for o in out]).round(3))
    print("  off board f930-1010: det",np.mean([o[5] for o in out[930:1010]]).round(2),Counter(o[1] for o in out[930:1010]))
    print("  floor: det",np.mean([x[1] for x in fo]).round(2),Counter(x[0] for x in fo),"f80-125 det",np.mean([x[1] for x in fo[80:125]]).round(2),"f180-215",np.mean([x[1] for x in fo[180:215]]).round(2))
a,b=res["race_default"],res["s14y4"]
df=[i for i in range(len(a)) if a[i][5]!=b[i][5]]; print("frames where lane found differs",len(df),"rd only",[i for i in df if a[i][5]][:60],"y4 only",[i for i in df if b[i][5]][:60])
both=[abs(x[2]-y[2]) for x,y in zip(a,b) if x[0] and y[0]]; print("centre diff both tier0 p50/95/max",np.percentile(both,[50,95,100]).round(3))
# colour per distance, flutes, ink
X=np.stack([cv2.cvtColor(f,cv2.COLOR_BGR2HSV) for f in B[::20]]); H,W=X.shape[1:3]
print("size",W,H)
for y0 in np.linspace(.56,.94,8):
    p=X[:,int(y0*H):int((y0+.05)*H),int(.2*W):int(.8*W)].reshape(-1,3).astype(float); v=p[:,2]; m=v>.7*np.median(v); ink=v<.45*np.median(v)
    h=p[m,0]; h=np.where(h<90,h+180,h); print(f"row {y0:.2f} H {np.percentile(h,[5,50,95])} S {np.percentile(p[m,1],[5,50,95])} V {np.median(v[m]):.0f} ink V/board p50/p95 {np.percentile(v[ink],50)/np.median(v[m]) if ink.any() else 0:.2f}/{np.percentile(v[ink],95)/np.median(v[m]) if ink.any() else 0:.2f}")
mean=np.mean([cv2.cvtColor(f,cv2.COLOR_BGR2HSV)[...,2].astype(np.float32) for f in B],0)
hp=(mean-cv2.GaussianBlur(mean,(0,0),12))/cv2.GaussianBlur(mean,(0,0),12)
mk=cv2.dilate((mean<.75*cv2.GaussianBlur(mean,(0,0),12)).astype(np.uint8),np.ones((15,15)))==0
for y0 in(.65,.75,.85,.92):
    q=hp[int(y0*H):int((y0+.05)*H),int(.3*W):int(.7*W)][mk[int(y0*H):int((y0+.05)*H),int(.3*W):int(.7*W)]]; print("flute/high-pass V rel p1/p50/p99 at",y0,np.percentile(q,[1,50,99]).round(3),len(q)) if len(q) else None
