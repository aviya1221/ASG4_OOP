# counts per config on 131753: U windows + whole drive
import sys; sys.path.insert(0,"races/s14y9")
from trace import replay
import collections
W=[("TR1",17.6,18.9),("BR1",30.0,31.6),("TR2",47.6,48.9),("BR2",60.0,61.8)]
from concurrent.futures import ProcessPoolExecutor
def run(a):
    cfg,drive=a
    L=[]
    for i,t,im,p,r,live in replay(cfg,drive):
        L.append((t,p.edge_track.mode,r.track["filt_tier"],p.edge_track.turn,r.cmd.wheel,r.cmd.speed))
    return L
if __name__=="__main__":
    cs=sys.argv[1:]
    with ProcessPoolExecutor(6) as ex: res=list(ex.map(run,[(c,"131753") for c in cs]))
    for c,L in zip(cs,res):
        m=collections.Counter(x[1] for x in L); print("==",c.split("/")[-1],dict(m),"filt tier0",sum(x[2]==0 for x in L),"rejected",sum(x[2]==3 for x in L))
        for n,a,b in W:
            q=[x for x in L if a<=x[0]<=b]; s="".join({"pass":"P","hold":"H","grace":"g","stop":"S","track":"T"}[x[1]] if x[3]>0 else {"pass":"p","hold":"h","grace":"g","stop":"s","track":"t"}[x[1]] for x in q)
            print(f"  {n} rej {sum(x[2]==3 for x in q):2}/{len(q)} pass {sum(x[1]=='pass' for x in q):2}  {s}")
