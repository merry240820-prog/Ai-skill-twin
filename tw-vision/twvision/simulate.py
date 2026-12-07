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
