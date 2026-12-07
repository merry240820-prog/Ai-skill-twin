"""검사 실행: 카메라마다 스레드 1개, 어느 카메라든 알람이면 PLC NG 코일 ON."""
from __future__ import annotations

import threading
import time

import cv2

from . import config as C
from . import decision, fanline, fanslot, plc, postdie
from .setup_wizard import cam_cfg
from .sources import frames


def run(cfg_path: str, show: bool = False, limit: int | None = None, quiet: bool = False) -> dict:
    cfg = C.load(cfg_path)
    out = cfg["output"]
    log = decision.Logger(out["log_dir"], out.get("save_ng_images", True))
    io = plc.make(cfg)
    pc = cfg["output"]["plc"]
    io.write(pc["coil_ng"], False)
    lock = threading.Lock()
    summary = {c["id"]: {"frames": 0, "ng_frames": 0, "alarms": 0, "first_alarm": None} for c in cfg["cameras"]}
    alarm_on = {"v": False}
    mode = cfg["mode"]
    insp, draw = {"post_die": (postdie.inspect, postdie.draw), "fan_line": (fanline.inspect, fanline.draw),
                  "fan_slot": (fanslot.measure, fanslot.draw)}[mode]

    def worker(cam):
        cc = cam_cfg(cfg, cam)
        voter = decision.Voter(cfg["decision"]["window"], cfg["decision"]["min_ng"])
        judge = fanslot.SlotJudge(cc) if mode == "fan_slot" else None
        s = summary[cam["id"]]
        t0 = time.time()
        for i, img in enumerate(frames(cam["source"], limit=limit)):
            res = insp(img, cc)
            if judge:                                   # 소선(보빈)별: 같은 보빈이 연속 회전에서 NG
                res, alarm = judge.judge(res, i, int(cam.get("slot_offset", 0)))
            else:
                alarm = voter.push(res.valid and not res.ok)
            need_vis = show or (not res.ok and out.get("save_ng_images"))
            vis = draw(img, res, cc) if need_vis else None
            with lock:
                s["frames"] += 1
                s["ng_frames"] += int(res.valid and not res.ok)
                log.log(cam["id"], i, res, alarm, vis)
                if alarm:
                    s["alarms"] += 1
                    if s["first_alarm"] is None:
                        s["first_alarm"] = i
                        if judge:
                            s["bobbin"] = res.slot + 1
                    if not alarm_on["v"]:
                        alarm_on["v"] = True          # 래치: 작업자가 확인 후 재시작
                        io.write(pc["coil_ng"], True)
                        if not quiet:
                            print(f"[ALARM] {cam['id']} frame {i}: {' / '.join(res.reasons)}")
            if show and vis is not None:
                cv2.imshow(cam["id"], vis)
                if cv2.waitKey(1) == 27:
                    break
        s["fps"] = round(s["frames"] / max(time.time() - t0, 1e-6), 1)

    th = [threading.Thread(target=worker, args=(c,), daemon=True) for c in cfg["cameras"]]
    for t in th:
        t.start()
    for t in th:
        t.join()
    log.close()
    if show:
        cv2.destroyAllWindows()
    if not quiet:
        for k, v in summary.items():
            print(f"  {k}: {v}")
        print("  결과:", "NG 알람 발생" if alarm_on["v"] else "정상")
    return {"alarm": alarm_on["v"], "cameras": summary}
