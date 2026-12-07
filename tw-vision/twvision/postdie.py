"""다이 출구(post-die) 검사: 고정 카메라로 직진하는 연선 외층을 본다.

연선기에서 케이지(보빈·Former)는 회전하지만, 다이를 빠져나온 연선은 회전하지 않고
캡스턴 쪽으로 직진만 한다. 그래서 카메라를 돌릴 필요 없이 다이 뒤에 고정 설치하면
나선(helix) 무늬가 일정한 속도로 흘러가는 영상이 된다.

뒤집힌 TW 소선의 영상상 특징 3가지를 프레임마다 계산한다.
  1) edge_bump_mm   : 뒤집힌 소선은 제 자리에 안 들어가 바깥으로 솟는다 → 외곽선 돌출
  2) spacing_dev    : 이웃 소선이 밀려 홈(경계) 간격이 불규칙해진다
  3) slot_z         : 좁은 면이 바깥을 향해 보이는 면 폭·밝기가 다른 소선과 다르다
     (같은 프레임 안의 다른 소선과 비교하는 자기참조 방식이라 조명 변화에 강함)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class Geometry:
    top: np.ndarray          # 각 열의 상단 외곽선 y (피팅값)
    bot: np.ndarray
    top_raw: np.ndarray      # 실제 검출 외곽선
    bot_raw: np.ndarray
    xs: np.ndarray


@dataclass
class Result:
    ok: bool
    edge_bump_mm: float = 0.0
    spacing_dev: float = 0.0
    slot_z: float = 0.0
    dia_mm: float = 0.0
    reasons: list = field(default_factory=list)
    geom: Geometry | None = None
    grooves: list = field(default_factory=list)   # 원본(ROI) 좌표 x — 중심선 위치
    bad_slots: list = field(default_factory=list)
    valid: bool = True


def prepare(img: np.ndarray, gcfg: dict) -> np.ndarray:
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    if gcfg.get("flip_x"):
        g = cv2.flip(g, 1)
    ang = float(gcfg.get("axis_angle_deg") or 0.0)
    if abs(ang) > 0.05:
        h, w = g.shape
        m = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
        g = cv2.warpAffine(g, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    roi = gcfg.get("roi")
    if roi:
        x, y, w, h = [int(v) for v in roi]
        g = g[y:y + h, x:x + w]
    return g


def _robust_line(xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    keep = np.isfinite(ys)
    for _ in range(3):
        if keep.sum() < 8:
            break
        a, b = np.polyfit(xs[keep], ys[keep], 1)
        r = ys - (a * xs + b)
        mad = np.median(np.abs(r[keep])) + 0.5
        keep = np.isfinite(ys) & (np.abs(r) < 3.5 * mad)
    a, b = np.polyfit(xs[keep], ys[keep], 1)
    return a * xs + b


def _first_peak(a: np.ndarray, thr: float) -> np.ndarray:
    """열마다 위에서부터 thr을 처음 넘는 지점 근처의 국소 최대 위치(sub-pixel)."""
    hh, ww = a.shape
    over = a > thr
    first = np.where(over.any(0), over.argmax(0), hh // 2)
    out = np.empty(ww, np.float32)
    for j in range(ww):
        i0 = first[j]
        i1 = min(hh - 1, i0 + 6)
        i = i0 + int(np.argmax(a[i0:i1 + 1, j]))
        if 0 < i < hh - 1:
            y0, y1, y2 = a[i - 1, j], a[i, j], a[i + 1, j]
            den = y0 - 2 * y1 + y2
            out[j] = i + (0.5 * (y0 - y2) / den if den < 0 else 0)
        else:
            out[j] = i
    return out


def find_edges(g: np.ndarray, step: int = 2) -> Geometry | None:
    """열마다 위/아래 외곽선을 찾고 직선으로 피팅."""
    h, w = g.shape
    blur = cv2.GaussianBlur(g, (0, 0), 2.0).astype(np.float32)
    gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3)
    xs = np.arange(0, w, step)
    col = gy[:, xs]
    # 연선 안쪽의 홈(골)도 강한 엣지라서 '최대값'이 아니라 '바깥에서 처음 만나는 강한 엣지'를 쓴다.
    # 밝은 연선/어두운 배경과 그 반대(역광) 모두 대응: 부호 두 경우 중 강한 쪽.
    best = None
    for sgn in (1.0, -1.0):
        up = sgn * col[: h // 2]                 # 위 → 아래로 스캔
        dn = (-sgn * col[h // 2:])[::-1]         # 아래 → 위로 스캔
        score = np.median(up.max(0)) + np.median(dn.max(0))
        if best is None or score > best[0]:
            best = (score, sgn, up, dn)
    score, _, up, dn = best
    if score < 8:            # 대비가 너무 약함 → 연선 없음/조명 불량
        return None
    thr_u = 0.45 * np.median(up.max(0))
    thr_d = 0.45 * np.median(dn.max(0))
    t = _first_peak(up, thr_u)
    b = (h - 1) - _first_peak(dn, thr_d)
    xs_f = xs.astype(np.float32)
    top = _robust_line(xs_f, t)
    bot = _robust_line(xs_f, b)
    if np.median(bot - top) < 20:
        return None
    return Geometry(top=top, bot=bot, top_raw=t, bot_raw=b, xs=xs_f)


def unwrap_profile(g: np.ndarray, geom: Geometry, lay_px: float, lay_sign: int,
                   phi_max_deg: float = 60.0, n_phi: int = 48):
    """원통 표면을 (축방향 x, 원주각 φ)로 펼친 뒤 나선 기울기만큼 행을 밀어 1D 프로파일로 만든다.
    반환: profile(정규화), x0(프로파일 인덱스 0이 원본 x 몇에 해당하는지), count"""
    h, w = g.shape
    xs_full = np.arange(w, dtype=np.float32)
    top = np.interp(xs_full, geom.xs, geom.top)
    bot = np.interp(xs_full, geom.xs, geom.bot)
    cy, r = (top + bot) / 2, (bot - top) / 2
    phis = np.deg2rad(np.linspace(-phi_max_deg, phi_max_deg, n_phi)).astype(np.float32)
    map_y = (cy[None, :] + r[None, :] * np.sin(phis)[:, None]).astype(np.float32)
    map_x = np.repeat(xs_full[None, :], n_phi, 0)
    un = cv2.remap(g.astype(np.float32), map_x, map_y, cv2.INTER_LINEAR)
    un = (un - un.mean(1, keepdims=True)) / (un.std(1, keepdims=True) + 1e-3)
    shifts = lay_sign * phis / (2 * np.pi) * lay_px
    smin = int(np.floor(shifts.min()))
    length = w + int(np.ceil(shifts.max())) - smin + 1
    acc = np.zeros(length, np.float32)
    cnt = np.zeros(length, np.float32)
    for row, s in zip(un, shifts):
        off = s - smin
        i0 = int(np.floor(off))
        f = off - i0
        acc[i0:i0 + w] += row * (1 - f)
        cnt[i0:i0 + w] += 1 - f
        acc[i0 + 1:i0 + 1 + w] += row * f
        cnt[i0 + 1:i0 + 1 + w] += f
    prof = np.where(cnt > 0, acc / np.maximum(cnt, 1e-6), 0)
    return prof, smin, cnt / n_phi


def contrast(prof: np.ndarray, cnt: np.ndarray) -> float:
    m = cnt > 0.2
    return float(prof[m].std()) if m.sum() > 10 else 0.0


def _smooth(x: np.ndarray, sigma: float) -> np.ndarray:
    k = max(3, int(sigma * 6) | 1)
    return cv2.GaussianBlur(x.reshape(1, -1).astype(np.float32), (k, 1), sigma).ravel()


def analyze_profile(prof: np.ndarray, cnt: np.ndarray, sp: float):
    """홈(어두운 골) 위치를 찾아 소선 슬롯별 특징을 계산."""
    valid = np.where(cnt > 0.2)[0]
    if len(valid) < 2.5 * sp:
        return None
    a, b = valid[0], valid[-1]
    p = _smooth(prof, max(1.0, sp / 25))[a:b + 1]
    p = p - _smooth(p, sp * 1.5)          # 저주파 조명 성분 제거
    n = len(p)
    # 기대 주기에서의 위상 추정 → 홈 위치 초기값
    xs = np.arange(n)
    c = np.sum(p * np.cos(2 * np.pi * xs / sp))
    s = np.sum(p * np.sin(2 * np.pi * xs / sp))
    phase = np.arctan2(s, c)                 # 밝은 면의 위상
    x0 = ((phase + np.pi) / (2 * np.pi)) * sp  # 어두운 홈 = 밝은 면 + 반주기
    guess = np.arange(x0 % sp, n, sp)
    grooves = []
    half = 0.35 * sp
    for gx in guess:
        lo, hi = int(max(0, gx - half)), int(min(n - 1, gx + half))
        if hi - lo < 3:
            continue
        grooves.append(lo + int(np.argmin(p[lo:hi + 1])))
    lo_q, hi_q = np.percentile(p, [5, 95])
    lvl = 0.5 * (lo_q + hi_q)
    rng = max(hi_q - lo_q, 1e-3)
    # 홈 중심 = 최저점을 포함한 '어두운 구간'의 중앙 (홈 바닥이 평평해도 정확)
    centers = []
    for gi in sorted(set(grooves)):
        i0 = gi
        while i0 > 0 and p[i0 - 1] < lvl:
            i0 -= 1
        i1 = gi
        while i1 < n - 1 and p[i1 + 1] < lvl:
            i1 += 1
        if i0 == 0 or i1 == n - 1:       # 프로파일 끝에 걸린 홈은 제외
            continue
        centers.append(0.5 * (i0 + i1))
    grooves = np.array(sorted(set(centers)))
    if len(grooves) < 3:
        return None
    widths = np.diff(grooves) / sp
    slots = []
    for g0, g1 in zip(grooves[:-1], grooves[1:]):
        seg = p[int(g0):int(g1) + 1]
        bright = seg > lvl
        face = float(bright.mean())                      # 밝은 면 비율 (뒤집히면 좁아짐)
        idx = np.where(bright)[0]
        if len(idx) > 4:                                 # 면의 기울기 (뒤집힌 면은 반사가 비대칭)
            core = idx[len(idx) // 5: len(idx) - len(idx) // 5]
            slope = float(np.polyfit(core / sp, seg[core] / rng, 1)[0]) if len(core) > 2 else 0.0
        else:
            slope = 0.0
        slots.append((face, float(seg.mean()) / rng, slope))
    slots = np.array(slots)
    med = np.median(slots, 0)
    mad = np.median(np.abs(slots - med), 0) * 1.4826 + np.array([0.03, 0.04, 0.08])
    z = np.abs(slots - med) / mad
    slot_z = z.max(1)
    return {
        "grooves": grooves + a,
        "spacing_dev": float(np.max(np.abs(widths - np.median(widths)))),
        "slot_z": slot_z,
    }


def inspect(img: np.ndarray, cfg: dict) -> Result:
    gcfg, prod, th = cfg["geometry"], cfg["product"], cfg["thresholds"]
    g = prepare(img, gcfg)
    geom = find_edges(g)
    if geom is None:
        return Result(ok=True, valid=False, reasons=["연선 미검출(조명/ROI 확인)"])
    dia_px = float(np.median(geom.bot - geom.top))
    ppm = float(gcfg.get("px_per_mm") or dia_px / prod["conductor_dia_mm"])
    # 1) 외곽선 돌출
    rt = cv2.medianBlur((geom.top - geom.top_raw).astype(np.float32).reshape(1, -1), 5).ravel()
    rb = cv2.medianBlur((geom.bot_raw - geom.bot).astype(np.float32).reshape(1, -1), 5).ravel()
    bump_mm = float(max(rt.max(), rb.max(), 0) / ppm)
    # 2,3) 펼친 프로파일
    lay_px = prod["lay_length_mm"] * ppm
    sign = int(gcfg.get("lay_sign") or 1)
    sp = lay_px / prod["strands_outer"]
    prof, x0, cnt = unwrap_profile(g, geom, lay_px, sign)
    ana = analyze_profile(prof, cnt, sp)
    res = Result(ok=True, edge_bump_mm=bump_mm, dia_mm=dia_px / ppm, geom=geom)
    if ana:
        res.spacing_dev = ana["spacing_dev"]
        res.slot_z = float(ana["slot_z"].max())
        res.grooves = [float(x + x0) for x in ana["grooves"]]
        res.bad_slots = [int(i) for i in np.where(ana["slot_z"] > th["strand_contrast_z"])[0]]
    if bump_mm > th["edge_bump_mm"]:
        res.reasons.append(f"외곽 돌출 {bump_mm:.2f}mm")
    if res.spacing_dev > th["strand_width_dev"]:
        res.reasons.append(f"소선 간격 편차 {res.spacing_dev:.2f}")
    if res.slot_z > th["strand_contrast_z"]:
        res.reasons.append(f"소선 면 이상 z={res.slot_z:.1f}")
    res.ok = not res.reasons
    return res


def estimate_lay(frames: list, cfg: dict) -> tuple[float, int]:
    """양품 영상에서 꼬임 피치와 꼬임 방향(S/Z)을 추정: 펼친 프로파일의 대비가 최대가 되는 값."""
    prod, gcfg = cfg["product"], cfg["geometry"]
    best = (0.0, prod["lay_length_mm"], 1)
    for sign in (1, -1):
        for lay in np.linspace(0.6, 1.5, 37) * prod["lay_length_mm"]:
            score = 0.0
            for img in frames:
                g = prepare(img, gcfg)
                geom = find_edges(g)
                if geom is None:
                    continue
                ppm = float(gcfg.get("px_per_mm") or np.median(geom.bot - geom.top) / prod["conductor_dia_mm"])
                prof, _, cnt = unwrap_profile(g, geom, lay * ppm, sign, n_phi=32)
                score += contrast(prof, cnt)
            if score > best[0]:
                best = (score, float(lay), sign)
    return best[1], best[2]


def draw(img: np.ndarray, res: Result, cfg: dict) -> np.ndarray:
    """결과 오버레이(ROI 좌표 기준, 회전 보정된 화면)."""
    g = prepare(img, cfg["geometry"])
    vis = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    col = (0, 200, 0) if res.ok else (0, 0, 255)
    if res.geom is not None:
        gm = res.geom
        for arr in (gm.top, gm.bot):
            pts = np.stack([gm.xs, arr], 1).astype(np.int32)
            cv2.polylines(vis, [pts], False, (255, 200, 0), 1)
        cy = float(np.median((gm.top + gm.bot) / 2))
        for gx in res.grooves:
            if 0 <= gx < vis.shape[1]:
                cv2.circle(vis, (int(gx), int(cy)), 4, (0, 255, 255), -1)
    label = "OK" if res.ok else "NG  " + " / ".join(res.reasons)
    if not res.valid:
        label = "NO TARGET  " + " ".join(res.reasons)
    cv2.rectangle(vis, (0, 0), (vis.shape[1], 34), (0, 0, 0), -1)
    cv2.putText(vis, _ascii(label), (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, col, 2)
    txt = f"bump {res.edge_bump_mm:.2f}mm  spacing {res.spacing_dev:.2f}  z {res.slot_z:.1f}  D {res.dia_mm:.1f}mm"
    cv2.putText(vis, txt, (8, vis.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    return vis


def _ascii(s: str) -> str:
    rep = {"외곽 돌출": "EDGE BUMP", "소선 간격 편차": "SPACING", "소선 면 이상": "FACE"}
    for k, v in rep.items():
        s = s.replace(k, v)
    return s.encode("ascii", "ignore").decode()
