"""S14y9 car block 2026-12-14: per-drive live-log stats (pass / hold share, wheel jumps), then the frames around the wrong-side flips.
PYTHONPATH=. python races/s14y9/block_stats.py LAP_DIR..."""
import csv,sys,glob,os,numpy as np
def L(d):
    D=list(csv.DictReader(open(d+"/debug.csv"))); T=list(csv.DictReader(open(d+"/telemetry.csv"))); n=min(len(D),len(T)); return D[:n],T[:n]
for d in sys.argv[1:]:
    try: D,T=L(d)
    except Exception as e: print(d,e); continue
    f=lambda r,k:float(r.get(k) or 0)
    m=np.array([r["et_mode"] for r in D]); w=np.array([f(r,"wheel") for r in T]); s=np.array([f(r,"speed") for r in T]); t=np.array([f(r,"time") for r in D]); dt=np.array([f(r,"det_tier") if r["det_tier"] else 9 for r in D])
    k=s>1; vl=np.array([f(r,"vis_left")+f(r,"vis_right") for r in D]); h=k&(m=="hold")
    print(os.path.relpath(d)[-40:],"drive s %.0f fps %.0f"%(t[-1],len(t)/t[-1]),"| pass %.0f%% hold %.0f%% det tier0 %.0f%%"%(100*(m[k]=="pass").mean(),100*h.sum()/k.sum(),100*(dt[k]==0).mean()),"speed %.1f"%s[k].mean(),"full lock %.0f%%"%(100*((w[k]<2)|(w[k]>98)).mean()),"|dw|>20/s %.2f"%((abs(np.diff(w))[k[1:]]>20).sum()/(k.sum()/len(k)*t[-1])),"edge visible in hold %.0f%%"%(100*(vl[h]>0).mean() if h.any() else 0),"ms p50/p95 %.0f/%.0f"%(np.percentile([f(r,"ms_total") for r in D],50),np.percentile([f(r,"ms_total") for r in D],95)))
def win(d,a,b):
    D,T=L(d)
    for r,q in zip(D,T):
        if a<=float(r["time"])<=b: print(r["time"][:6],r["et_mode"],"turn",r["et_turn"][:2],"wheel",q["wheel"][:5],"lat",r["lateral_err"][:6],"ef",r["e_far"][:6],"ftier",r["filt_tier"],"fc",r["filt_conf"][:4],"dt",r["det_tier"],"vis",r["vis_left"],r["vis_centre"],r["vis_right"],"w",r["lane_width"][:5])
B="races/s14y6/20261214_"
for d,a,b in (("134620",16.9,17.5),("134620",46.2,46.7),("135457",38.0,38.8),("135125",53.6,54.7),("134620",14.8,15.7)): print("==",d,a); win(B+d+"/lap",a,b)
