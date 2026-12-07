"""합성 영상 기반 회귀 테스트: python -m pytest -q"""
import copy

import numpy as np

from twvision import config as C, postdie, simulate
from twvision.plc import NullPLC
from twvision.decision import Voter


def _frames(flipped, view, n=8, seed=0):
    v = 17 * 1000 / 60 / 30 * 10
    return [simulate.render(i * v, flipped=flipped, view_deg=view, seed=seed + i) for i in range(n)]


def test_good_conductor_has_no_ng():
    cfg = copy.deepcopy(C.DEFAULTS)
    for view in (0, 120, 240):
        assert all(postdie.inspect(f, cfg).ok for f in _frames(None, view, seed=view))


def test_flipped_strand_detected_by_three_cameras():
    cfg = copy.deepcopy(C.DEFAULTS)
    per_cam = [[not postdie.inspect(f, cfg).ok for f in _frames(5, v, seed=50 + v)] for v in (0, 120, 240)]
    assert np.array(per_cam).any(0).all()      # 매 프레임 최소 1대는 검출


def test_diameter_and_tilt_calibration():
    cfg = copy.deepcopy(C.DEFAULTS)
    r = postdie.inspect(_frames(None, 0, n=1)[0], cfg)
    assert abs(r.dia_mm - 30.0) < 0.5 and r.edge_bump_mm < 0.2


def test_voter_and_plc():
    v = Voter(5, 3)
    assert [v.push(x) for x in (1, 0, 1, 0, 1)] == [False, False, False, False, True]
    p = NullPLC()
    p.write(0, True)
    assert p.history == [(0, True)]
