import sys; sys.path.insert(0,"races/s14y9")
from trace import replay
from app.vision.lane_detector import LaneDetector
import numpy as np
hold={}
o=LaneDetector._dash_nodes
def f(self,m):
    r=o(self,m); hold["n"]=r; return r
LaneDetector._dash_nodes=f
ids=[int(x) for x in sys.argv[2].split(",")]
for i,t,im,p,r,live in replay(sys.argv[1],"131753",float(sys.argv[3])):
    hold.setdefault("n",[])
    if i in ids:
        print("f",i,"w",round(r.det.width_model[0]/2.47,2),"tail",p.detector._turn_tail,"pts",[(int(y),int(x)) for y,x,_ in r.det.center_pts][:6])
        for n in sorted(hold["n"],key=lambda n:-n[0]): print("    yx %4d %4d  XZ %5.2f %5.2f  axis %4.0f deg  half %.2f asp %.1f"%(n[0],n[1],n[2],n[3],np.degrees(np.arctan2(n[4],n[5])),n[6],n[7]))
