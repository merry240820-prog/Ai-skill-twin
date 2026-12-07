"""사용법
  python -m twvision setup  [-c config.yaml] [--yes]       # 셋업 마법사 (보정 + 양품 학습)
  python -m twvision run    [-c config.yaml] [--show]      # 검사 실행
  python -m twvision demo   [--out demo]                   # 합성 영상으로 셋업→OK/NG 검사 전 과정 시연
"""
from __future__ import annotations

import argparse
import copy
from pathlib import Path

from . import config as C
from . import runner, setup_wizard, simulate


def demo(out: str) -> int:
    o = Path(out)
    print("합성 영상 생성 (카메라 3대 × 양품/불량)")
    cams = [("CAM1", 0), ("CAM2", 120), ("CAM3", 240)]
    for cid, ang in cams:
        simulate.make_sequence(o / "golden" / cid, 40, view_deg=ang, start_seed=ang)
        simulate.make_sequence(o / "ok" / cid, 60, view_deg=ang, start_seed=1000 + ang)
        simulate.make_sequence(o / "ng" / cid, 60, flipped=7, view_deg=ang, start_seed=2000 + ang)
    cfg = copy.deepcopy(C.DEFAULTS)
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
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        setup_wizard.run(a.config, yes=a.yes, n_frames=a.frames, out_dir=a.out)
        return 0
    if a.cmd == "run":
        return 1 if runner.run(a.config, show=a.show, limit=a.limit)["alarm"] else 0
    return demo(a.out)


if __name__ == "__main__":
    raise SystemExit(main())
