"""다이–Former 사이(팬 구간) 소선별 검사 — 연선 전에 뒤집힘을 잡는다.

배치
  - 카메라는 고정. 케이지 12시 방향(위) 소선을 위에서 반경 방향으로 내려다본다.
  - 케이지 축 엔코더: Z(원점) 펄스 + 소선 수만큼 분주한 트리거 → 소선이 12시에 올 때마다 1장.
    프레임 번호 → 보빈(소선) 번호가 정해지므로 '몇 번 보빈이 뒤집혔는지'까지 알려준다.
  - 스트로브 노출 20µs 이하(75RPM, 반경 200mm에서 흔들림 1px 이하).
  - 알루미늄 난반사 대책: 교차 편광(조명 편광필름 + 렌즈 편광필터), 확산 조명,
    카메라 주변 흑색 무광 후드·차광막(흑막) → 주변 반사광 차단.

원리 (TW 단면 = 사다리꼴: 바깥 넓은 면 a, 안쪽 좁은 면 b, 두께 t)
  정상   : 위에서 보면 넓은 평면 a 가 통째로 밝게 보인다 (밝은 폭 ≈ 전체 폭)
  뒤집힘 : 좁은 면 b 만 평평하게 밝고, 양쪽 경사면이 어둡게 보인다 (밝은 폭 ≈ b/a ≈ 0.7)
  90° 꼬임: 옆면(두께 t)이 보여 전체 폭 자체가 줄어든다
  → 전체 폭 W, 밝은 평면 폭 Wc, 비율 Wc/W 를 소선마다 재고,
    같은 회전의 다른 소선들(자기참조)·학습한 같은 보빈 기준값과 비교한다.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class SlotResult:
    ok: bool
    slot: int = -1
    width_mm: float = 0.0        # 전체 폭
    core_mm: float = 0.0         # 밝은 평면 폭
    ratio: float = 0.0           # core / width
    center_px: float = 0.0
    reasons: list = field(default_factory=list)
    valid: bool = True
    # runner/logger 공통 필드
    edge_bump_mm: float = 0.0
    spacing_dev: float = 0.0
    slot_z: float = 0.0
    dia_mm: float = 0.0
    edges: tuple = ()


def measure(img: np.ndarray, cfg: dict) -> SlotResult:
    """트리거된 1장에서 소선 1가닥의 폭 프로파일을 잰다 (소선은 영상 가로 방향)."""
    sc = cfg["fan_slot"]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    roi = sc.get("roi")
    if roi:
        x, y, w, h = [int(v) for v in roi]
        g = g[y:y + h, x:x + w]
    if sc.get("wire_vertical"):
        g = cv2.rotate(g, cv2.ROTATE_90_CLOCKWISE)
    # 소선 방향으로 평균 → 폭 방향 1D 프로파일 (가로 중앙 70%만 사용: 끝단 비네팅 제외)
    h, w = g.shape
    band = g[:, int(w * 0.15): int(w * 0.85)].astype(np.float32)
    prof = np.median(band, axis=1)
    prof = cv2.GaussianBlur(prof.reshape(-1, 1), (1, 7), 1.5).ravel()
    bg = float(np.percentile(prof, 10))
    top = float(np.percentile(prof, 98))
    if top - bg < 25:
        return SlotResult(ok=True, valid=False, reasons=["소선 미검출(트리거/조명 확인)"])
    ppm = float(sc.get("px_per_mm") or 28.6)
    # 전체 폭: 배경 대비 25% 레벨 넘는 가장 긴 구간 (주변 반사 조각은 무시)
    lvl_w = bg + 0.25 * (top - bg)
    on = prof > lvl_w
    best, i = (0, 0, 0), 0
    while i < h:
        if on[i]:
            j = i
            while j + 1 < h and on[j + 1]:
                j += 1
            if j - i > best[0]:
                best = (j - i, i, j)
            i = j + 1
        else:
            i += 1
    _, a, b = best
    if b - a < 0.3 * (sc.get("width_nom_mm", 5.0) * ppm):
        return SlotResult(ok=True, valid=False, reasons=["소선 폭 과소(트리거 위치 확인)"])
    seg = prof[a:b + 1]
    # 밝은 평면: 구간 최대의 80% 이상 (경사면은 반사가 꺾여 어둡다)
    lvl_c = bg + 0.80 * (float(seg.max()) - bg)
    core = seg > lvl_c
    idx = np.where(core)[0]
    c0, c1 = (idx[0], idx[-1]) if len(idx) else (0, 0)
    width = (b - a + 1) / ppm
    core_w = (c1 - c0 + 1) / ppm if len(idx) else 0.0
    return SlotResult(ok=True, width_mm=width, core_mm=core_w, ratio=core_w / max(width, 1e-6),
                      center_px=(a + b) / 2, dia_mm=width, edges=(a, b, a + c0, a + c1))


class SlotJudge:
    """소선(보빈)별 판정. 같은 회전의 다른 소선 중앙값 + 학습한 보빈 기준값과 비교."""

    def __init__(self, cfg: dict):
        sc, th = cfg["fan_slot"], cfg["thresholds"]
        self.n = int(sc["slots"])
        self.teach = {int(k): v for k, v in ((cfg.get("teach") or {}).get("slots") or {}).items()}
        self.ratio_tol = float(th.get("core_ratio_dev", 0.12))
        self.width_tol = float(th.get("width_dev", 0.15))
        self.recent = deque(maxlen=max(self.n, 4))           # 최근 1회전 값
        self.hist = defaultdict(lambda: deque(maxlen=int(cfg["decision"]["window"])))
        self.min_ng = int(cfg["decision"]["min_ng"])

    def judge(self, r: SlotResult, frame_idx: int, offset: int = 0) -> tuple[SlotResult, bool]:
        r.slot = (frame_idx + offset) % self.n
        if not r.valid:
            return r, False
        self.recent.append((r.width_mm, r.ratio))
        ref_w = float(np.median([x[0] for x in self.recent]))
        ref_r = float(np.median([x[1] for x in self.recent]))
        t = self.teach.get(r.slot)
        if t:                                                   # 보빈 기준값 우선
            ref_w, ref_r = t["width_mm"], t["ratio"]
        dr = abs(r.ratio - ref_r)
        dw = abs(r.width_mm - ref_w) / max(ref_w, 1e-6)
        r.slot_z, r.spacing_dev = dr / max(self.ratio_tol, 1e-6), dw
        if dr > self.ratio_tol:
            r.reasons.append(f"{r.slot + 1}번 보빈 평면 폭 비율 {r.ratio:.2f} (기준 {ref_r:.2f}) — 뒤집힘 의심")
        if dw > self.width_tol:
            r.reasons.append(f"{r.slot + 1}번 보빈 폭 {r.width_mm:.2f}mm (기준 {ref_w:.2f}) — 꼬임 의심")
        r.ok = not r.reasons
        h = self.hist[r.slot]
        h.append(not r.ok)
        return r, sum(h) >= self.min_ng                         # 같은 보빈이 연속 회전에서 NG


def inspect(img: np.ndarray, cfg: dict) -> SlotResult:
    """판정 없이 측정만 (셋업/학습용)."""
    return measure(img, cfg)


def draw(img: np.ndarray, r: SlotResult, cfg: dict) -> np.ndarray:
    sc = cfg["fan_slot"]
    g = img.copy() if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    roi = sc.get("roi")
    ox, oy = (int(roi[0]), int(roi[1])) if roi else (0, 0)
    if r.edges:
        a, b, c0, c1 = r.edges
        for yy, col in ((a, (255, 200, 0)), (b, (255, 200, 0)), (c0, (0, 255, 255)), (c1, (0, 255, 255))):
            cv2.line(g, (ox, oy + int(yy)), (g.shape[1], oy + int(yy)), col, 1)
    colr = (0, 200, 0) if r.ok else (0, 0, 255)
    cv2.rectangle(g, (0, 0), (g.shape[1], 34), (0, 0, 0), -1)
    txt = f"{'OK' if r.ok else 'NG'}  bobbin {r.slot + 1}  W {r.width_mm:.2f}mm  flat {r.core_mm:.2f}mm  ratio {r.ratio:.2f}"
    cv2.putText(g, txt, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, colr, 2)
    return g
