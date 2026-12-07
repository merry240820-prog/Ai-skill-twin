"""프레임 단위 판정 → 알람 판정 (최근 N 프레임 중 M 이상 NG) + 로그/불량 이미지 저장."""
from __future__ import annotations

import csv
import time
from collections import deque
from pathlib import Path

import cv2


class Voter:
    def __init__(self, window: int, min_ng: int):
        self.q: deque = deque(maxlen=window)
        self.min_ng = min_ng

    def push(self, ng: bool) -> bool:
        self.q.append(bool(ng))
        return sum(self.q) >= self.min_ng


class Logger:
    def __init__(self, log_dir: str, save_images: bool = True):
        self.dir = Path(log_dir)
        (self.dir / "ng").mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.f = open(self.dir / f"inspect_{stamp}.csv", "w", newline="", encoding="utf-8-sig")
        self.w = csv.writer(self.f)
        self.w.writerow(["time", "camera", "frame", "frame_ok", "alarm", "edge_bump_mm",
                         "spacing_dev", "slot_z", "dia_mm", "reasons"])
        self.save_images = save_images

    def log(self, cam: str, i: int, res, alarm: bool, vis=None):
        t = time.strftime("%Y-%m-%d %H:%M:%S")
        self.w.writerow([t, cam, i, int(res.ok), int(alarm), f"{res.edge_bump_mm:.3f}",
                         f"{res.spacing_dev:.3f}", f"{res.slot_z:.2f}", f"{res.dia_mm:.2f}",
                         " / ".join(res.reasons)])
        if vis is not None and self.save_images and not res.ok:
            cv2.imwrite(str(self.dir / "ng" / f"{cam}_{i:06d}.jpg"), vis)

    def close(self):
        self.f.close()
