"""검증용 합성 영상: 다이 출구에서 본 TW 연선 측면 (양품 / 소선 1가닥 뒤집힘).

실제 불량 샘플을 확보하기 전, 알고리즘과 셋업 절차를 점검하기 위한 용도다.
파라미터는 90B 실사용 범위(선속 17mpm, 30fps, 외경 30mm, 외층 18본)에 맞췄다.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def render(t_px: float, *, w=1280, h=480, r=150, lay_px=3900.0, n=18, flipped: int | None = None,
           bump_px=7, seed=0, sign=1, view_deg=0.0) -> np.ndarray:
    """view_deg: 카메라 설치 각도(링 프레임의 0/120/240°)"""
    va = np.deg2rad(view_deg)
    rng = np.random.default_rng(seed)
    cy = h / 2 + 3 * np.sin(seed * 0.7)          # 약간의 진동
    widths = np.ones(n)
    if flipped is not None:
        widths[flipped % n] = 1.28                     # 뒤집힌 소선이 자리를 더 차지
        widths[(flipped - 1) % n] = widths[(flipped + 1) % n] = 0.86
    bounds = np.concatenate([[0], np.cumsum(widths)]) * n / widths.sum()

    def slot(u):
        u = np.mod(u, n)
        k = np.clip(np.searchsorted(bounds, u, side="right") - 1, 0, n - 1)
        f = (u - bounds[k]) / (bounds[k + 1] - bounds[k])
        return k, f

    xs = np.arange(w, dtype=np.float64)
    ys = np.arange(h, dtype=np.float64)[:, None]
    phi = np.arcsin(np.clip((ys - cy) / r, -1, 1))
    u = (sign * (phi + va) / (2 * np.pi) + (xs[None, :] - t_px) / lay_px) * n
    k, f = slot(u)
    isflip = (k == flipped % n) if flipped is not None else np.zeros_like(k, bool)
    gw = np.where(isflip, 0.17, 0.06)
    face = 150 + 80 * np.cos(phi)
    tilt = np.where(isflip, 45 * (f - 0.5), 0.0)       # 뒤집힌 면은 기울어져 반사가 비대칭
    img = np.where((f < gw) | (f > 1 - gw), 55.0, face + tilt)
    # 외곽선 (뒤집힌 소선이 가장자리에 오면 돌출)
    def edge_flip(ph):
        ke, _ = slot((sign * (ph + va) / (2 * np.pi) + (xs - t_px) / lay_px) * n)
        return (ke == flipped % n) if flipped is not None else np.zeros(w, bool)
    top = cy - r - bump_px * edge_flip(-np.pi / 2)
    bot = cy + r + bump_px * edge_flip(np.pi / 2)
    inside = (ys >= top[None, :]) & (ys <= bot[None, :])
    bg = 38 + 6 * rng.standard_normal((h, w))
    img = np.where(inside, img, bg)
    # 오염·유분 얼룩, 밝기 변동 (오검출 내성 확인용)
    gain = 1 + 0.08 * np.sin(seed * 0.31)
    img = img * gain
    for _ in range(rng.integers(0, 3)):
        cx_, cy_ = rng.integers(0, w), rng.integers(int(cy - r * 0.8), int(cy + r * 0.8))
        cv2.circle(img, (int(cx_), int(cy_)), int(rng.integers(3, 9)), float(rng.uniform(60, 110)), -1)
    img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 1.2)
    img += 4 * rng.standard_normal(img.shape)
    g = np.clip(img, 0, 255).astype(np.uint8)
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def make_sequence(out_dir: str | Path, frames=60, flipped: int | None = None, fps=30.0,
                  speed_mpm=17.0, px_per_mm=10.0, start_seed=0, view_deg=0.0) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    v_px = speed_mpm * 1000 / 60 / fps * px_per_mm    # 프레임당 이동 px
    for i in range(frames):
        img = render(i * v_px, flipped=flipped, seed=start_seed + i, view_deg=view_deg)
        cv2.imwrite(str(out / f"f{i:04d}.png"), img)
    return out


# ---------------------------------------------------------------------------
# 팬 구간(다이–Former 사이) 소선 1가닥 트리거 영상 — 위에서 반경 방향으로 본 모습
# TW 단면: 바깥 넓은 면 a, 안쪽 좁은 면 b, 두께 t (mm)
TW = {"a": 5.2, "b": 3.6, "t": 3.0}


def render_wire(kind: str = "ok", *, w=800, h=360, ppm=28.6, seed=0, glare=0.15) -> np.ndarray:
    """kind: ok(정상) / flip(뒤집힘) / twist(90° 꼬임)"""
    rng = np.random.default_rng(seed)
    a, b, t = TW["a"], TW["b"], TW["t"]
    cy = h / 2 + rng.uniform(-0.8, 0.8) * ppm           # 소선 진동
    tilt = np.deg2rad(rng.uniform(-1.0, 1.0))
    ys = np.arange(h, dtype=np.float32)[:, None]
    xs = np.arange(w, dtype=np.float32)[None, :]
    d = (ys - cy - (xs - w / 2) * np.tan(tilt)) / ppm     # 소선 중심선으로부터 거리 (mm)
    ad = np.abs(d)
    flat = 205 + rng.uniform(-15, 15)
    if kind == "ok":
        img = np.where(ad <= a / 2, flat, 0.0)
        img = np.where((ad > a / 2 - 0.15) & (ad <= a / 2), flat * 0.7, img)
    elif kind == "flip":
        slope = 70 + 50 * (a / 2 - ad) / ((a - b) / 2)  # 경사면: 반사가 꺾여 어둡다
        img = np.where(ad <= b / 2, flat, np.where(ad <= a / 2, slope, 0.0))
    else:  # twist
        img = np.where(ad <= t / 2, flat * 0.85, 0.0)
    # 표면 결(인발 자국), 잔여 정반사, 배경(멀리 있는 다른 소선·설비 반사)
    img = img * (1 + 0.04 * np.sin(xs / rng.uniform(7, 15) + rng.uniform(0, 6)))
    for _ in range(rng.integers(0, 3)):
        x0 = rng.integers(0, w)
        img[:, x0:x0 + rng.integers(5, 25)] *= 1 + glare * rng.uniform(0.5, 1.5) * (img[:, x0:x0 + 1] > 0)
    bgimg = 22 + 6 * rng.standard_normal((h, w))
    for _ in range(rng.integers(0, 3)):
        yy = rng.choice([rng.uniform(0, cy - 4.5 * ppm), rng.uniform(cy + 4.5 * ppm, h)])
        bgimg += 35 * np.exp(-((ys - yy) / rng.uniform(8, 20)) ** 2)
    img = np.where(img > 0, img, bgimg)
    img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 1.0) + 3 * rng.standard_normal((h, w))
    return cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def make_fan_sequence(out_dir: str | Path, revolutions=8, slots=18, bad: dict | None = None,
                      start_seed=0) -> Path:
    """엔코더 트리거 순서대로 저장: 프레임 i = 보빈 (i % slots) + 1.
    bad: {보빈번호(0부터): (kind, 시작 회전)} 예) {6: ("flip", 3)}"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    bad = bad or {}
    for rev in range(revolutions):
        for s in range(slots):
            kind = "ok"
            if s in bad and rev >= bad[s][1]:
                kind = bad[s][0]
            i = rev * slots + s
            cv2.imwrite(str(out / f"f{i:05d}.png"), render_wire(kind, seed=start_seed + i))
    return out
