import cv2, sys
sys.path.insert(0, ".")
sys.path.insert(0, "races/s14x/block")
import reg
from app.tools import trace_track as T
CUR = ((1382, 162), (1429, 1000), (96, 984), (220, 149))      # ref TL, TR, BR, BL in the 16:42 anchor (rotated cw)
Hb, _ = T.homography_corners(CUR, T.HOME_ASPECT)
anchor = cv2.imread("races/s14x/block/anchor164.png")
reg.Hb = Hb
v = anchor.copy()
import numpy as np
for P, col in ((reg.track.xy, (0, 0, 255)), (reg.track.left_edge, (0, 200, 0)), (reg.track.right_edge, (255, 0, 0))):
    cv2.polylines(v, [reg.to_img(np.asarray(P)).astype(np.int32)], True, col, 2)
cv2.imwrite("races/s14x/block/overlay_anchor164.jpg", cv2.resize(v, (960, 540)))
reg.analyse("races/20261208_164305.mp4", anchor, Hb, -4, "races/s14x/block/phone_164305.csv", rotate="cw",
            board_poly=((220, 149), (1382, 162), (1429, 1000), (96, 984)))
