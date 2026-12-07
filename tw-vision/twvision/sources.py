"""영상 입력: 동영상 파일, 이미지 폴더, USB/GigE(OpenCV 인덱스) 카메라."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

import cv2
import numpy as np


def frames(source: str, step: int = 1, limit: int | None = None) -> Iterator[np.ndarray]:
    """source: '0' 같은 카메라 번호, 동영상 경로, 또는 이미지 폴더."""
    p = Path(source)
    n = 0
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.suffix.lower() in {".png", ".jpg", ".bmp", ".tif"})
        for f in files[::step]:
            img = cv2.imread(str(f))
            if img is None:
                continue
            yield img
            n += 1
            if limit and n >= limit:
                return
        return
    cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
    if not cap.isOpened():
        raise RuntimeError(f"영상 소스를 열 수 없음: {source}")
    i = 0
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                break
            if i % step == 0:
                yield img
                n += 1
                if limit and n >= limit:
                    break
            i += 1
    finally:
        cap.release()
