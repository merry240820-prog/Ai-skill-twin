"""설정 파일(config.yaml) 로드/저장."""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

DEFAULTS: dict = {
    "line": {
        "name": "90B",
        "speed_mpm": 17.0,          # 작업 선속 (m/min)
    },
    "cameras": [
        # 기본: 케이지(18/24/30)마다 1대, 다이–Former 사이 12시 위치 소선을 위에서 촬영
        {"id": "CAM1", "source": "0", "slot_offset": 0},
    ],
    "mode": "fan_slot",             # fan_slot: 다이–Former 사이 소선별(엔코더 트리거, 기본)
                                    # post_die: 다이 출구 연선 / fan_line: 팬 측면 측정선(참고용)
    "product": {
        "conductor_dia_mm": 30.0,   # 검사 위치에서의 연선 외경
        "strands_outer": 18,        # 검사 층 소선 수
        "lay_length_mm": 390.0,     # 꼬임 피치 (실측 250~330mm 범위면 그 값으로)
    },
    "geometry": {
        "axis_angle_deg": 0.0,      # 영상에서 연선 축의 기울기
        "roi": None,                # [x, y, w, h] — None이면 전체 화면
        "px_per_mm": None,          # 셋업에서 자동 산출
        "flip_x": False,            # 영상 진행 방향 반대일 때
    },
    "fan_slot": {
        "slots": 18,                # 케이지 보빈(소선) 수 = 1회전당 트리거 수
        "px_per_mm": None,          # 셋업에서 공칭 폭으로 산출
        "width_nom_mm": 5.2,        # TW 바깥 넓은 면 폭 a
        "narrow_nom_mm": 3.6,       # TW 안쪽 좁은 면 폭 b
        "roi": None,
        "wire_vertical": False,     # 영상에서 소선이 세로로 지나가면 True
    },
    "fan_line": {
        "p1": None,                 # 다이 입구 팬을 가로지르는 측정선 [x, y]
        "p2": None,
        "slots": 18,
    },
    "thresholds": {                 # teach 단계에서 학습값 + 하한값 중 큰 값으로 채워짐
        "edge_bump_mm": 0.3,        # 외곽선 돌출
        "strand_width_dev": 0.08,   # 소선 폭 편차 (기준 폭 대비 비율)
        "strand_contrast_z": 2.0,   # 소선 밝기 이상 (z)
        "core_ratio_dev": 0.12,     # fan_slot: 밝은 평면 폭/전체 폭 비율 편차 (뒤집힘)
        "width_dev": 0.15,          # fan_slot: 전체 폭 편차 비율 (90° 꼬임)
    },
    "decision": {
        "window": 3,                # 최근 N 프레임(fan_slot: 같은 보빈 N회전) 중
        "min_ng": 2,                # M 이상 NG면 알람
    },
    "output": {
        "plc": {"enabled": False, "host": "192.168.0.10", "port": 502, "unit": 1,
                "coil_ng": 0, "coil_alive": 1},
        "save_ng_images": True,
        "log_dir": "logs",
    },
    "teach": None,                  # 양품 학습 통계 (자동 생성)
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: str | Path) -> dict:
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _merge(DEFAULTS, data or {})


def save(cfg: dict, path: str | Path) -> None:
    Path(path).write_text(
        yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
