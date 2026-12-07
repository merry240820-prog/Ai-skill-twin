"""다이 입구(팬 구간) 검사: Former를 지나 다이로 모이는 소선들을 가로지르는 측정선 1개로 본다.

이 구간의 소선은 케이지와 함께 회전한다. 그래서
  - 카메라는 고정하고, 케이지 축 엔코더(1회전당 N펄스)로 스트로브 조명 + 카메라 트리거를 건다.
    매번 같은 회전각에서 찍히므로 회전체가 '멈춘 것처럼' 보인다 (노출 50µs 이하 권장).
  - 측정선 위에서 각 소선의 겉보기 폭과 밝기를 잰다. 뒤집힌 TW는 넓은 면 대신 옆면/좁은 면이
    보여 폭·반사가 다른 소선과 달라진다 → 같은 프레임 안 다른 소선과 비교(자기참조).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class FanResult:
    ok: bool
    count: int = 0
    width_z: float = 0.0
    slot_z: float = 0.0
    reasons: list = field(default_factory=list)
    runs: list = field(default_factory=list)
    valid: bool = True
    edge_bump_mm: float = 0.0
    spacing_dev: float = 0.0
    dia_mm: float = 0.0


def sample_line(g: np.ndarray, p1, p2, band: int = 4) -> np.ndarray:
    p1, p2 = np.array(p1, float), np.array(p2, float)
    n = int(np.linalg.norm(p2 - p1))
    t = np.linspace(0, 1, n)
    d = (p2 - p1) / max(n, 1)
    nrm = np.array([-d[1], d[0]])
    rows = []
    for o in range(-band, band + 1):
        pts = p1[None] + t[:, None] * (p2 - p1)[None] + o * nrm[None]
        mx = pts[:, 0].astype(np.float32).reshape(1, -1)
        my = pts[:, 1].astype(np.float32).reshape(1, -1)
        rows.append(cv2.remap(g.astype(np.float32), mx, my, cv2.INTER_LINEAR).ravel())
    return np.mean(rows, 0)


def inspect(img: np.ndarray, cfg: dict) -> FanResult:
    fc, th = cfg["fan_line"], cfg["thresholds"]
    if not fc.get("p1") or not fc.get("p2"):
        return FanResult(ok=True, valid=False, reasons=["측정선 미설정 (setup 필요)"])
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    prof = sample_line(g, fc["p1"], fc["p2"])
    k = max(3, (len(prof) // 60) | 1)
    base = cv2.blur(prof.reshape(1, -1).astype(np.float32), (k * 4 + 1, 1)).ravel()
    hi = prof > base + 0.15 * (np.percentile(prof, 95) - np.percentile(prof, 5))
    runs, i = [], 0
    while i < len(hi):
        if hi[i]:
            j = i
            while j + 1 < len(hi) and hi[j + 1]:
                j += 1
            if j - i >= 2:
                runs.append((i, j, float(prof[i:j + 1].mean())))
            i = j + 1
        else:
            i += 1
    res = FanResult(ok=True, count=len(runs), runs=runs)
    if len(runs) < 4:
        res.valid = False
        res.reasons.append("소선 미검출")
        return res
    w = np.array([r[1] - r[0] + 1 for r in runs], float)
    m = np.array([r[2] for r in runs])
    zw = np.abs(w - np.median(w)) / (np.median(np.abs(w - np.median(w))) * 1.4826 + 1.0)
    zm = np.abs(m - np.median(m)) / (np.median(np.abs(m - np.median(m))) * 1.4826 + 3.0)
    res.width_z, res.slot_z = float(zw.max()), float(np.maximum(zw, zm).max())
    if res.slot_z > th["strand_contrast_z"]:
        res.reasons.append(f"소선 폭/반사 이상 z={res.slot_z:.1f}")
    exp = int(fc.get("slots") or 0)
    if exp and abs(len(runs) - exp) > max(1, exp // 6):
        res.reasons.append(f"소선 수 {len(runs)}/{exp}")
    res.ok = not res.reasons
    return res


def draw(img: np.ndarray, res: FanResult, cfg: dict) -> np.ndarray:
    vis = img.copy() if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    fc = cfg["fan_line"]
    if fc.get("p1") and fc.get("p2"):
        p1, p2 = np.array(fc["p1"], float), np.array(fc["p2"], float)
        cv2.line(vis, tuple(p1.astype(int)), tuple(p2.astype(int)), (255, 200, 0), 2)
        n = np.linalg.norm(p2 - p1)
        for a, b, _ in res.runs:
            q = p1 + (p2 - p1) * ((a + b) / 2 / n)
            cv2.circle(vis, tuple(q.astype(int)), 6, (0, 255, 255), 2)
    col = (0, 200, 0) if res.ok else (0, 0, 255)
    label = ("OK" if res.ok else "NG") + f"  wires {res.count}  z {res.slot_z:.1f}"
    cv2.rectangle(vis, (0, 0), (vis.shape[1], 44), (0, 0, 0), -1)
    cv2.putText(vis, label, (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 1.0, col, 2)
    return vis
