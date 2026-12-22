"""S14y10 line_local_rel: lamps ahead reflect on the ink, so a centre dash is grey, not black (evening drive 215836, 2026-12-21:
dash at 0.67 of the paper beside it, 78 % of the dashes missed). On a board of learnt hue a pixel is line when it is darker than
the paper AROUND it. Drawn frames: the real ones show people."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from app.tests.test_s14y7_pink_elbow import _CFG
from app.vision.lane_detector import DetectorConfig, LaneDetector

PINK_H, S0, V0 = 165, 110, 150


def _roi(ink=0.67, hue=PINK_H, sat=S0, h=150, w=640):
    """HSV scan region: even paper with one dash (rows 60-110, columns 300-316) at `ink` x the paper's V."""
    roi = np.empty((h, w, 3), np.uint8)
    roi[:] = (hue, sat, V0)
    roi[60:110, 300:316, 2] = int(ink * V0)
    return roi


def _det(rel=0.75, hue=PINK_H):
    d = LaneDetector(replace(DetectorConfig(), polarity="dark_on_light", guard_paper_hue=10, line_hue_learnt=15, line_local_rel=rel))
    d.board_hue = hue
    return d


def test_grey_dash_on_a_pink_board_is_line():
    m = _det()._local_line(_roi())
    assert (m[62:108, 302:314] > 0).all()
    m[60:110, 300:316] = 0
    assert not m.any()                              # and nothing else


def test_dash_under_the_global_threshold_only():
    assert 0.67 > DetectorConfig().line_v_rel       # the old test misses this dash


@pytest.mark.parametrize("rel,hue", [(0.0, PINK_H), (0.75, None)])
def test_off_or_white_board_changes_nothing(rel, hue):
    assert _det(rel, hue)._local_line(_roi()) is None


def test_paper_shading_is_not_ink():
    roi = _roi(ink=1.0)
    roi[..., 2] = np.linspace(90, 200, roi.shape[1]).astype(np.uint8)[None, :]      # lamp on one side
    assert not _det()._local_line(roi).any()


def test_floor_beside_the_board_stays_with_the_old_test():
    roi = _roi(ink=1.0)
    roi[:, :300] = (100, 20, 120)                   # grey floor with a dark seam
    roi[40:44, 20:240, 2] = 70
    assert not _det()._local_line(roi)[:, :240].any()


def test_whole_detector_sees_the_grey_dashes():
    """Lane drawn straight ahead, black edges and grey dashes: the grey dash becomes a dash node only with the key on."""
    seen = {}
    for rel in (0.0, 0.75):
        det = LaneDetector(replace(DetectorConfig(), polarity="dark_on_light", dash_solid_guard=True, paper_guard=True, guard_warm_dark=True,
                                   guard_paper_hue=10, line_hue_learnt=15, line_sat_delta=90, line_hue_delta=30, line_local_rel=rel))
        c = det.cfg
        hsv = np.empty((c.proc_h, c.proc_w, 3), np.uint8)
        hsv[:] = (PINK_H, S0, V0)
        cam = det.cam0
        for x0, ink in ((-1.0, 0.2), (1.0, 0.2), (0.0, 0.67)):
            for z in np.arange(0.3, 4.0, 0.01):
                if x0 == 0.0 and z % 0.5 > 0.32:
                    continue
                q = [cam.to_image(np.array([x0 + a]), np.array([z + b])) for a, b in ((-.03, 0), (.03, 0), (.03, .012), (-.03, .012))]
                cv2.fillConvexPoly(hsv, np.array([[u[0][0], u[1][0]] for u in q]).round().astype(np.int32), (PINK_H, S0, int(ink * V0)))
        img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        for k in range(20):
            det.detect(img, k / 30)
        assert det.board_hue is not None
        seen[rel] = len(det._dash_nodes((c.k_width, c.vp_y)))
    assert seen[0.0] == 0 and seen[0.75] >= 1


def test_off_by_default_and_on_in_s14y10_only():
    assert DetectorConfig().line_local_rel == 0.0
    assert DetectorConfig.overrides(_CFG.format("s14y10"))["line_local_rel"] == 0.75
    for other in ("s14y2g", "s14y7", "s14y9", "s14g8", "s14y10_hold19"):
        assert "line_local_rel" not in DetectorConfig.overrides(_CFG.format(other))
