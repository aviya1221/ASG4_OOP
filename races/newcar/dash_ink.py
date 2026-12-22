import cv2,sys,csv,numpy as np
from dataclasses import replace
from app.vision.lane_detector import *
from app.tools.pink_sim import config_path
c=config_path("s14y10"); cfg=replace(DetectorConfig.from_yaml(),**DetectorConfig.overrides(c))
print("line_v_rel",cfg.line_v_rel,"paper_pct",cfg.paper_pct)
N="races/newcar/20261221_215836/lap_s14y10"; R={"night TL+top":(N,[(3.8,7.2),(33.4,35.6),(67.9,69.8)]),"night left side":(N,[(2,3.8),(29.5,33.4),(65,67.9)]),"night U1..U2":(N,[(15,24.6),(47,57.5),(77.5,86.5)]),"night U2..BL":(N,[(24.6,29.5),(57.5,64)]),"noonA TL+top":("races/newcar/20261221_111534/lap_s14y10",[(3,7),(23.5,31)])}
for nm,(d,span) in R.items():
    D=LaneDetector(cfg); v=cv2.VideoCapture(d+"/original.mp4"); rows=list(csv.DictReader(open(d+"/debug.csv"))); A=[]; per=[]
    for i,r in enumerate(rows):
        ok,im=v.read()
        if not ok: break
        t=float(r["time"])
        if not any(a<=t<=b for a,b in span): continue
        D.detect(im,t)
        if D._last_polarity!="dark_on_light": continue
        g=D.preprocess(im); h=cv2.cvtColor(g,cv2.COLOR_BGR2HSV); V=h[...,2]
        lab,st,ce,y0,sol=D._cc; m=np.zeros(V.shape,bool); m[y0:y0+lab.shape[0]]=lab>0
        thr=int(D._line_hi[2]); 
        L=cv2.medianBlur(V[230:350],91).astype(float); q=(V[230:350]<0.80*L).astype(np.uint8)
        n,l2,s2,c2=cv2.connectedComponentsWithStats(q,connectivity=8)
        H=h[230:350]; pink=((H[...,0]>135)&(H[...,1]>60))
        seen=0;hit=0
        for k in range(1,n):
            x,y,w,hh,a=s2[k]
            if a<90 or a>2600 or x<60 or x+w>580 or y<3 or y+hh>117 or w>110 or a<0.3*w*hh and w>60: continue
            ring=pink[max(0,y-4):y+hh+4,max(0,x-12):x+w+12]
            if ring.mean()<0.6: continue
            p=l2==k; vv=V[230:350][p]; cov=m[230:350][p].mean()
            A.append((np.median(vv)/np.median(L[p]),np.median(vv),thr,cov,np.median(L[p]))); seen+=1; hit+=cov>0.3
        if seen: per.append(hit/seen)
    A=np.array(A)
    print(nm,"dashes",len(A),"dash V med %.0f p75 %.0f p90 %.0f"%tuple(np.percentile(A[:,1],[50,75,90])),"| ink threshold %.0f"%np.median(A[:,2]),"| paper near %.0f"%np.median(A[:,4]),"| dash/paper med %.2f p90 %.2f"%tuple(np.percentile(A[:,0],[50,90])),"| missed (<30%% in mask) %.0f%%"%(100*(A[:,3]<.3).mean()))
