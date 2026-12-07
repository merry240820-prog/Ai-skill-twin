"""사용법
  python -m twvision setup  [-c config.yaml] [--yes]       # 셋업 마법사 (보정 + 양품 학습)
  python -m twvision run    [-c config.yaml] [--show]      # 검사 실행
  python -m twvision demo   [--out demo] [--mode fan_slot|post_die]  # 합성 영상으로 셋업→OK/NG 검사 시연
"""
from __future__ import annotations

import argparse
import copy
from pathlib import Path

from . import config as C
from . import runner, setup_wizard, simulate


def demo_fan(out: str) -> int:
    """다이–Former 사이 소선별 검사 시연: 18보빈, 양품 / 7번 보빈 뒤집힘 / 12번 보빈 90° 꼬임."""
    o = Path(out)
    print("합성 트리거 영상 생성 (18보빈, 회전마다 18장)")
    simulate.make_fan_sequence(o / "golden", revolutions=6, start_seed=0)
    simulate.make_fan_sequence(o / "ok", revolutions=8, start_seed=10_000)
    simulate.make_fan_sequence(o / "flip", revolutions=8, bad={6: ("flip", 3)}, start_seed=20_000)
    simulate.make_fan_sequence(o / "twist", revolutions=8, bad={11: ("twist", 5)}, start_seed=30_000)
    cfg = copy.deepcopy(C.DEFAULTS)
    cfg["cameras"] = [{"id": "CAM1", "source": str(o / "golden"), "slot_offset": 0}]
    cfg["output"]["log_dir"] = str(o / "logs")
    cpath = str(o / "config.yaml")
    C.save(cfg, cpath)
    setup_wizard.run(cpath, yes=True, n_frames=18 * 6, out_dir=str(o / "setup_out"))
    expect = {"ok": None, "flip": (7, 3), "twist": (12, 5)}
    good = True
    for case, exp in expect.items():
        cfg = C.load(cpath)
        cfg["cameras"][0]["source"] = str(o / case)
        cfg["output"]["log_dir"] = str(o / "logs" / case)
        p = str(o / f"config_{case}.yaml")
        C.save(cfg, p)
        name = {"ok": "양품", "flip": "7번 보빈 뒤집힘(3회전째부터)", "twist": "12번 보빈 90° 꼬임(5회전째부터)"}[case]
        print(f"\n== 검사: {name} ==")
        r = runner.run(p)
        cam = r["cameras"]["CAM1"]
        if exp is None:
            good &= not r["alarm"]
        else:
            ok = r["alarm"] and cam.get("bobbin") == exp[0]
            if ok:
                revs = cam["first_alarm"] // 18 - exp[1] + 1
                print(f"  → {cam['bobbin']}번 보빈 지목, 불량 시작 후 {revs}회전째 알람")
            good &= bool(ok)
    print("\n시연 결과:", "통과 (양품 무알람, 뒤집힘·꼬임 보빈 번호까지 검출)" if good else "실패")
    return 0 if good else 1


def demo(out: str) -> int:
    o = Path(out)
    print("합성 영상 생성 (카메라 3대 × 양품/불량)")
    cams = [("CAM1", 0), ("CAM2", 120), ("CAM3", 240)]
    for cid, ang in cams:
        simulate.make_sequence(o / "golden" / cid, 40, view_deg=ang, start_seed=ang)
        simulate.make_sequence(o / "ok" / cid, 60, view_deg=ang, start_seed=1000 + ang)
        simulate.make_sequence(o / "ng" / cid, 60, flipped=7, view_deg=ang, start_seed=2000 + ang)
    cfg = copy.deepcopy(C.DEFAULTS)
    cfg["mode"] = "post_die"
    cfg["decision"] = {"window": 5, "min_ng": 3}
    cfg["cameras"] = [{"id": c, "source": str(o / "golden" / c), "angle_deg": a} for c, a in cams]
    cfg["output"]["log_dir"] = str(o / "logs")
    cpath = str(o / "config.yaml")
    C.save(cfg, cpath)
    setup_wizard.run(cpath, yes=True, out_dir=str(o / "setup_out"))
    results = {}
    for case in ("ok", "ng"):
        cfg = C.load(cpath)
        for cam in cfg["cameras"]:
            cam["source"] = str(o / case / cam["id"])
        cfg["output"]["log_dir"] = str(o / "logs" / case)
        p = str(o / f"config_{case}.yaml")
        C.save(cfg, p)
        print(f"\n== 검사: {'양품' if case == 'ok' else '불량(소선 1가닥 뒤집힘)'} 영상 ==")
        results[case] = runner.run(p)
    good = (not results["ok"]["alarm"]) and results["ng"]["alarm"]
    print("\n시연 결과:", "통과 (양품 무알람, 불량 검출)" if good else "실패")
    return 0 if good else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="twvision", description="90B 연선기 TW 선재 뒤집힘 비전검사")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("-c", "--config", default="config.yaml")
    s.add_argument("--yes", action="store_true", help="모든 질문에 기본값 사용")
    s.add_argument("--frames", type=int, default=40)
    s.add_argument("--out", default="setup_out")
    r = sub.add_parser("run")
    r.add_argument("-c", "--config", default="config.yaml")
    r.add_argument("--show", action="store_true")
    r.add_argument("--limit", type=int)
    d = sub.add_parser("demo")
    d.add_argument("--out", default="demo")
    d.add_argument("--mode", default="fan_slot", choices=["fan_slot", "post_die"])
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        setup_wizard.run(a.config, yes=a.yes, n_frames=a.frames, out_dir=a.out)
        return 0
    if a.cmd == "run":
        return 1 if runner.run(a.config, show=a.show, limit=a.limit)["alarm"] else 0
    return demo_fan(a.out) if a.mode == "fan_slot" else demo(a.out)


if __name__ == "__main__":
    raise SystemExit(main())
