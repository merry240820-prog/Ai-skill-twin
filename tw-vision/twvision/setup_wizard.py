"""셋업 마법사: 카메라별 위치 보정 → 피치/꼬임방향 추정 → 양품 학습(teach) → config.yaml 저장.

현장 순서
  1) 양품 생산 중(불량 없는 구간)에 실행
  2) 제품 정보(외경, 외층 소선 수, 피치) 입력
  3) 카메라마다 자동 보정 → setup_out/ 에 확인용 이미지 저장
  4) 양품 프레임으로 판정 기준(임계값) 자동 학습
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from . import config as C
from . import fanline, fanslot, postdie
from .sources import frames

FLOORS = {"edge_bump_mm": 0.25, "strand_width_dev": 0.05, "strand_contrast_z": 1.5}
MARGIN = 1.6   # 양품 최대값 대비 여유 배수


def ask(msg: str, default, yes: bool):
    if yes:
        print(f"  {msg} [{default}]")
        return default
    s = input(f"  {msg} [{default}]: ").strip()
    if not s:
        return default
    return type(default)(s) if default is not None else s


def cam_cfg(cfg: dict, cam: dict) -> dict:
    """카메라별 geometry / fan_line 설정을 공통 설정 위에 덮어쓴 사본."""
    return C._merge(cfg, {"geometry": cam.get("geometry") or {}, "fan_line": cam.get("fan_line") or {},
                          "fan_slot": cam.get("fan_slot") or {}})


def calibrate_post_die(imgs: list, cfg: dict, out: Path, cam_id: str) -> dict:
    prod = cfg["product"]
    g0 = postdie.prepare(imgs[0], {})
    geom = postdie.find_edges(g0)
    if geom is None:
        raise RuntimeError(f"{cam_id}: 연선 외곽선을 찾지 못함 — 조명/초점/화각 확인")
    slope = np.polyfit(geom.xs, (geom.top + geom.bot) / 2, 1)[0]
    angle = math.degrees(math.atan(slope))
    geo = {"axis_angle_deg": round(angle, 3), "roi": None, "flip_x": False}
    g1 = postdie.prepare(imgs[0], geo)
    gm = postdie.find_edges(g1)
    dia_px = float(np.median(gm.bot - gm.top))
    margin = int(0.25 * dia_px)
    y0 = max(0, int(gm.top.min()) - margin)
    y1 = min(g1.shape[0], int(gm.bot.max()) + margin)
    geo["roi"] = [0, y0, int(g1.shape[1]), y1 - y0]
    geo["px_per_mm"] = round(dia_px / prod["conductor_dia_mm"], 4)
    tmp = C._merge(cfg, {"geometry": geo})
    lay, sign = postdie.estimate_lay(imgs[: min(6, len(imgs))], tmp)
    geo["lay_sign"] = sign
    geo["lay_length_est_mm"] = round(lay, 1)
    print(f"  {cam_id}: 축 기울기 {angle:+.2f}°, 외경 {dia_px:.0f}px → {geo['px_per_mm']:.2f}px/mm, "
          f"추정 피치 {lay:.0f}mm, 꼬임 {'S' if sign > 0 else 'Z'}(sign {sign:+d})")
    vis = postdie.draw(imgs[0], postdie.inspect(imgs[0], C._merge(cfg, {"geometry": geo})), C._merge(cfg, {"geometry": geo}))
    cv2.imwrite(str(out / f"{cam_id}_calib.jpg"), vis)
    return geo


def calibrate_fan_slot(imgs: list, cfg: dict, out: Path, cam_id: str) -> dict:
    """공칭 폭으로 px/mm 산출, 소선 주변으로 ROI 설정."""
    sc = cfg["fan_slot"]
    raw = C._merge(cfg, {"fan_slot": {"px_per_mm": 1.0, "roi": None, "width_nom_mm": 0.0}})
    rs = [fanslot.measure(im, raw) for im in imgs]
    rs = [r for r in rs if r.valid]
    if not rs:
        raise RuntimeError(f"{cam_id}: 소선을 찾지 못함 — 트리거 타이밍/조명/초점 확인")
    w_px = float(np.median([r.width_mm for r in rs]))
    cy = float(np.median([r.center_px for r in rs]))
    h, w = imgs[0].shape[:2]
    if sc.get("wire_vertical"):
        h, w = w, h
    half = int(w_px * 1.6)
    y0, y1 = max(0, int(cy) - half), min(h, int(cy) + half)
    geo = {"px_per_mm": round(w_px / sc["width_nom_mm"], 3),
           "roi": None if sc.get("wire_vertical") else [0, y0, int(w), y1 - y0]}
    print(f"  {cam_id}: 소선 폭 {w_px:.0f}px → {geo['px_per_mm']:.1f}px/mm "
          f"({1000 / geo['px_per_mm']:.0f}µm/px), ROI y {y0}~{y1}")
    cc = C._merge(cfg, {"fan_slot": geo})
    cv2.imwrite(str(out / f"{cam_id}_calib.jpg"), fanslot.draw(imgs[0], fanslot.measure(imgs[0], cc), cc))
    return geo


def teach_fan_slot(cfg: dict, cam_imgs: dict) -> dict:
    """보빈별 기준값(폭, 평면 비율)과 임계값."""
    n = int(cfg["fan_slot"]["slots"])
    per = {}
    ratios, widths = [], []
    for cam in cfg["cameras"]:
        cc = cam_cfg(cfg, cam)
        for i, img in enumerate(cam_imgs[cam["id"]]):
            r = fanslot.measure(img, cc)
            if not r.valid:
                continue
            s = (i + int(cam.get("slot_offset", 0))) % n
            per.setdefault(s, []).append((r.width_mm, r.ratio))
            ratios.append(r.ratio)
            widths.append(r.width_mm)
    slots = {s: {"width_mm": round(float(np.median([v[0] for v in vs])), 4),
                 "ratio": round(float(np.median([v[1] for v in vs])), 4), "n": len(vs)}
             for s, vs in sorted(per.items())}
    dr = [abs(v[1] - slots[s]["ratio"]) for s, vs in per.items() for v in vs]
    dw = [abs(v[0] - slots[s]["width_mm"]) / slots[s]["width_mm"] for s, vs in per.items() for v in vs]
    sc = cfg["fan_slot"]
    gap = 0.5 * (1 - sc["narrow_nom_mm"] / sc["width_nom_mm"])     # 정상↔뒤집힘 비율 차의 절반
    th_r = round(min(max(0.06, MARGIN * max(dr or [0])), gap), 4)
    th_w = round(max(0.08, MARGIN * max(dw or [0])), 4)
    if MARGIN * max(dr or [0]) > gap:
        print("  ⚠ 양품 편차가 커서 뒤집힘과 구분 여유가 작음 — 편광·차광·초점 재점검 권장")
    stats = {"core_ratio_dev": {"n": len(dr), "mean": round(float(np.mean(dr or [0])), 4), "max": round(float(max(dr or [0])), 4)},
             "width_dev": {"n": len(dw), "mean": round(float(np.mean(dw or [0])), 4), "max": round(float(max(dw or [0])), 4)},
             "slots": slots, "ratio_mean": round(float(np.mean(ratios)), 4), "width_mean": round(float(np.mean(widths)), 4)}
    th = dict(cfg["thresholds"], core_ratio_dev=th_r, width_dev=th_w)
    return {"stats": stats, "thresholds": th}


def teach(cfg: dict, cam_imgs: dict) -> dict:
    """양품 프레임에서 특징값 분포를 구하고 임계값을 정한다."""
    loose = C._merge(cfg, {"thresholds": {"edge_bump_mm": 1e9, "strand_width_dev": 1e9, "strand_contrast_z": 1e9}})
    vals = {"edge_bump_mm": [], "strand_width_dev": [], "strand_contrast_z": []}
    for cam in cfg["cameras"]:
        cc = cam_cfg(loose, cam)
        insp = postdie.inspect if cfg["mode"] == "post_die" else fanline.inspect
        for img in cam_imgs[cam["id"]]:
            r = insp(img, cc)
            if not r.valid:
                continue
            vals["edge_bump_mm"].append(r.edge_bump_mm)
            vals["strand_width_dev"].append(r.spacing_dev)
            vals["strand_contrast_z"].append(r.slot_z)
    stats, th = {}, {}
    for k, v in vals.items():
        v = np.array(v) if v else np.zeros(1)
        stats[k] = {"n": int(len(v)), "mean": round(float(v.mean()), 4),
                    "p99": round(float(np.percentile(v, 99)), 4), "max": round(float(v.max()), 4)}
        th[k] = round(max(FLOORS[k], MARGIN * float(v.max())), 4)
    return {"stats": stats, "thresholds": th}


def run(cfg_path: str, yes: bool = False, n_frames: int = 40, out_dir: str = "setup_out") -> dict:
    cfg = C.load(cfg_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    print("\n[1/4] 제품·라인 정보")
    prod = cfg["product"]
    cfg["mode"] = ask("검사 위치 fan_slot(다이–Former 사이, 권장) / post_die(다이 출구) / fan_line", cfg["mode"], yes)
    if cfg["mode"] == "fan_slot":
        sc = cfg["fan_slot"]
        sc["slots"] = int(ask("케이지 보빈(소선) 수", int(sc["slots"]), yes))
        sc["width_nom_mm"] = float(ask("TW 바깥 넓은 면 폭 a (mm)", float(sc["width_nom_mm"]), yes))
        sc["narrow_nom_mm"] = float(ask("TW 안쪽 좁은 면 폭 b (mm)", float(sc["narrow_nom_mm"]), yes))
        n_frames = max(n_frames, sc["slots"] * 5)          # 최소 5회전
    prod["conductor_dia_mm"] = float(ask("검사 위치 연선 외경 (mm)", float(prod["conductor_dia_mm"]), yes))
    prod["strands_outer"] = int(ask("검사 층 TW 소선 수", int(prod["strands_outer"]), yes))
    prod["lay_length_mm"] = float(ask("꼬임 피치 (mm)", float(prod["lay_length_mm"]), yes))
    cfg["line"]["speed_mpm"] = float(ask("선속 (m/min)", float(cfg["line"]["speed_mpm"]), yes))

    print("\n[2/4] 카메라 영상 수집 (양품 생산 중)")
    cam_imgs = {}
    for cam in cfg["cameras"]:
        cam["source"] = str(ask(f"{cam['id']} 영상 소스(카메라 번호/영상/폴더)", str(cam["source"]), yes))
        cam_imgs[cam["id"]] = list(frames(cam["source"], limit=n_frames))
        if not cam_imgs[cam["id"]]:
            raise RuntimeError(f"{cam['id']}: 프레임 없음")
        cv2.imwrite(str(out / f"{cam['id']}_raw.jpg"), cam_imgs[cam["id"]][0])
        print(f"  {cam['id']}: {len(cam_imgs[cam['id']])} 프레임")

    print("\n[3/4] 위치 보정")
    for cam in cfg["cameras"]:
        imgs = cam_imgs[cam["id"]]
        if cfg["mode"] == "fan_slot":
            cam["fan_slot"] = calibrate_fan_slot(imgs, cfg, out, cam["id"])
        elif cfg["mode"] == "post_die":
            cam["geometry"] = calibrate_post_die(imgs, cfg, out, cam["id"])
        else:
            fl = cam.get("fan_line") or {}
            h, w = imgs[0].shape[:2]
            p1 = fl.get("p1") or [int(w * 0.1), int(h * 0.5)]
            p2 = fl.get("p2") or [int(w * 0.9), int(h * 0.5)]
            if not yes:
                print(f"  {cam['id']}_raw.jpg 를 보고 다이 입구 바로 앞, 소선들을 가로지르는 선의 양 끝 좌표 입력")
                p1 = [int(v) for v in ask("시작점 x,y", f"{p1[0]},{p1[1]}", yes).split(",")]
                p2 = [int(v) for v in ask("끝점 x,y", f"{p2[0]},{p2[1]}", yes).split(",")]
            cam["fan_line"] = {"p1": p1, "p2": p2, "slots": prod["strands_outer"]}
            cc = cam_cfg(cfg, cam)
            cv2.imwrite(str(out / f"{cam['id']}_calib.jpg"), fanline.draw(imgs[0], fanline.inspect(imgs[0], cc), cc))
            print(f"  {cam['id']}: 측정선 {p1} → {p2}")

    print("\n[4/4] 양품 학습 (판정 기준 자동 설정)")
    t = teach_fan_slot(cfg, cam_imgs) if cfg["mode"] == "fan_slot" else teach(cfg, cam_imgs)
    cfg["teach"] = t["stats"]
    cfg["thresholds"] = t["thresholds"]
    for k, v in t["thresholds"].items():
        if k not in t["stats"]:
            continue
        s = t["stats"][k]
        print(f"  {k:18s} 양품 최대 {s['max']:.3f} → 임계값 {v:.3f}")
    C.save(cfg, cfg_path)
    _report(cfg, out)
    print(f"\n완료: {cfg_path} 저장, 확인 이미지/보고서는 {out}/")
    return cfg


def _report(cfg: dict, out: Path) -> None:
    lines = ["# 셋업 결과", "", f"- 모드: {cfg['mode']}", f"- 제품: 외경 {cfg['product']['conductor_dia_mm']}mm, "
             f"외층 {cfg['product']['strands_outer']}본, 피치 {cfg['product']['lay_length_mm']}mm", "",
             "| 특징 | 양품 평균 | 양품 최대 | 임계값 |", "|---|---:|---:|---:|"]
    for k, v in cfg["thresholds"].items():
        s = (cfg.get("teach") or {}).get(k)
        if not isinstance(s, dict):
            continue
        lines.append(f"| {k} | {s.get('mean', '-')} | {s.get('max', '-')} | {v} |")
    lines += ["", "| 카메라 | 소스 | 보정값 |", "|---|---|---|"]
    for cam in cfg["cameras"]:
        lines.append(f"| {cam['id']} | {cam['source']} | {cam.get('fan_slot') or cam.get('geometry') or cam.get('fan_line')} |")
    slots = (cfg.get("teach") or {}).get("slots")
    if slots:
        lines += ["", "| 보빈 | 폭 mm | 평면 비율 | 학습 수 |", "|---:|---:|---:|---:|"]
        lines += [f"| {int(k) + 1} | {v['width_mm']} | {v['ratio']} | {v['n']} |" for k, v in slots.items()]
    (out / "setup_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
