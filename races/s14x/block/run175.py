import cv2, sys
sys.path.insert(0, ".")
sys.path.insert(0, "races/s14x/block")
import reg
anchor = cv2.imread("races/s14x/block/anchor.png")
reg.analyse("races/20261208_175635.mp4", anchor, reg.Hb, -14, "races/s14x/block/phone_175635.csv",
            board_poly=((256, 174), (1414, 177), (1446, 1024), (166, 1002)))
