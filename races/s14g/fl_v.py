"""S14g4: HSV around points of a proc frame. python races/s14g/fl_v.py RUN FRAME x,y [x,y ...]"""
import sys
import cv2, numpy as np
sys.path.insert(0, '.')
from app.vision.lane_detector import LaneDetector, DetectorConfig
run, f = sys.argv[1], int(sys.argv[2])
cap = cv2.VideoCapture(f'{run}/original.mp4'); cap.set(cv2.CAP_PROP_POS_FRAMES, f); ok, fr = cap.read()
det = LaneDetector(DetectorConfig()); proc = det.preprocess(fr)
hsv = cv2.cvtColor(proc, cv2.COLOR_BGR2HSV)
print('proc', proc.shape)
for a in sys.argv[3:]:
    x, y = map(int, a.split(','))
    p = hsv[max(y - 4, 0):y + 5, max(x - 4, 0):x + 5].reshape(-1, 3)
    print(a, 'H S V median', np.median(p, axis=0))
