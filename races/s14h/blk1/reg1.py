"""S14h block 1, board #1 (home): phone 20261209_235055 (portrait, turned cw) -> x_home path, as races/s14x/block/reg.py
with an anchor frame of this video (phone t 2 s). python races/s14h/blk1/reg1.py [overlay|run OFFSET]"""
import sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, "."); sys.path.insert(0, "races/s14x/block")
import reg
from app.tools import trace_track as T

CUR = ((1686, 200), (1610, 1070), (382, 1060), (302, 200))   # same corner roles as reg.CUR (paper corners)
reg.Hb, _ = T.homography_corners(CUR, T.HOME_ASPECT)
POLY = (CUR[3], CUR[0], CUR[1], CUR[2])
anchor = cv2.imread("races/s14h/blk1/anchor1.png")
if sys.argv[1] == "overlay":
    v = anchor.copy()
    for P, col in ((reg.track.xy, (0, 0, 255)), (reg.track.left_edge, (0, 200, 0)), (reg.track.right_edge, (255, 0, 0))):
        cv2.polylines(v, [reg.to_img(np.asarray(P)).astype(np.int32)], True, col, 2)
    cv2.imwrite("races/s14h/blk1/overlay1.jpg", cv2.resize(v, (960, 540)))
else:
    reg.analyse("races/20261209_235055.mp4", anchor, reg.Hb, float(sys.argv[2]), "races/s14h/blk1/phone_235055.csv",
                rotate="cw", board_poly=POLY)
