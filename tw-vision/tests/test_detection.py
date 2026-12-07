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


# --- 다이–Former 사이 소선별(fan_slot) ---
from twvision import fanslot  # noqa: E402


def _slot_cfg():
    cfg = copy.deepcopy(C.DEFAULTS)
    cfg["fan_slot"].update(px_per_mm=28.6)
    return cfg


def test_fan_slot_separates_ok_flip_twist():
    cfg = _slot_cfg()
    ok = [fanslot.measure(simulate.render_wire("ok", seed=i), cfg) for i in range(30)]
    fl = [fanslot.measure(simulate.render_wire("flip", seed=i), cfg) for i in range(30)]
    tw = [fanslot.measure(simulate.render_wire("twist", seed=i), cfg) for i in range(30)]
    assert min(r.ratio for r in ok) - max(r.ratio for r in fl) > 0.15        # 뒤집힘: 평면 비율 감소
    assert max(r.width_mm for r in tw) < 0.7 * min(r.width_mm for r in ok)  # 꼬임: 폭 감소


def test_fan_slot_judge_names_bobbin():
    cfg = _slot_cfg()
    j = fanslot.SlotJudge(cfg)
    alarm_at = None
    for i in range(18 * 4):
        kind = "flip" if (i % 18 == 6 and i >= 18) else "ok"
        r, alarm = j.judge(fanslot.measure(simulate.render_wire(kind, seed=i), cfg), i)
        if alarm and alarm_at is None:
            alarm_at = (i, r.slot)
    assert alarm_at is not None and alarm_at[1] == 6
