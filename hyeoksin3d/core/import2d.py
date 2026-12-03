"""2D 도면(DXF) → 스케치 엔티티. 이어서 스케치 돌출/회전으로 3D를 만든다.

- 읽는 것: LINE, ARC, CIRCLE, LWPOLYLINE/POLYLINE(볼록 bulge 호 포함), SPLINE·ELLIPSE(짧은 선으로 근사),
  블록 삽입(INSERT)은 풀어서 읽는다.
- 빼는 것: 치수·문자·해칭·점, 그리고 (선택) 중심선·숨은선 선종류·레이어 — 3D 외곽이 아니므로.
- 단위: 도면 단위($INSUNITS)가 인치·cm·m면 mm로 바꾼다.
- 끝점이 아주 조금 어긋난 도면(CAD 오차)도 윤곽이 닫히도록 가까운 끝점을 하나로 붙인다.
"""
from __future__ import annotations

import math

from . import geometry as g

UNIT_MM = {0: 1.0, 1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0, 8: 0.0000254, 9: 0.0254, 10: 914.4}
UNIT_NAME = {25.4: "inch", 304.8: "feet", 10.0: "cm", 1000.0: "m", 914.4: "yard"}
SKIP_TYPES = {"DIMENSION", "TEXT", "MTEXT", "HATCH", "POINT", "LEADER", "MLEADER", "ATTDEF", "ATTRIB", "SOLID", "VIEWPORT", "IMAGE", "WIPEOUT"}
AUX_WORDS = ("CENTER", "CENTRE", "HIDDEN", "DASH", "PHANTOM", "DOT", "중심", "숨은", "치수", "DIM", "TEXT", "문자", "HATCH", "해칭")


def _is_aux(e, doc) -> bool:
    """중심선·숨은선·치수 레이어인지."""
    layer = e.dxf.get("layer", "") or ""
    lt = e.dxf.get("linetype", "BYLAYER") or "BYLAYER"
    if lt.upper() in ("BYLAYER", "BYBLOCK"):
        try:
            lt = doc.layers.get(layer).dxf.get("linetype", "CONTINUOUS")
        except Exception:
            lt = "CONTINUOUS"
    name = f"{layer} {lt}".upper()
    return any(w.upper() in name for w in AUX_WORDS)


def _flat(doc, entities, depth=0):
    for e in entities:
        t = e.dxftype()
        if t == "INSERT" and depth < 8:
            try:
                yield from _flat(doc, e.virtual_entities(), depth + 1)
            except Exception:
                continue
        elif t in ("LWPOLYLINE", "POLYLINE"):
            try:
                for sub in e.virtual_entities():
                    sub.dxf.layer = e.dxf.get("layer", "0")
                    sub.dxf.linetype = e.dxf.get("linetype", "BYLAYER")
                    yield sub
            except Exception:
                continue
        else:
            yield e


def read_dxf(path: str, skip_aux: bool = True) -> dict:
    """DXF → {"entities": [...], "bbox": [...], "units": "mm", "counts": {...}}  (엔티티는 스케치 형식, mm)."""
    import ezdxf
    from ezdxf import recover

    try:
        doc = ezdxf.readfile(path)
    except Exception:
        try:
            doc, _ = recover.readfile(path)
        except Exception as e:
            raise g.GeometryError("DXF 파일을 읽을 수 없습니다 — AutoCAD 등에서 DXF(R2000 이상)로 저장해 주세요") from e
    k = UNIT_MM.get(int(doc.header.get("$INSUNITS", 4) or 4), 1.0)
    out, counts = [], {"line": 0, "arc": 0, "circle": 0, "curve": 0, "skipped": 0, "aux": 0}
    for e in _flat(doc, doc.modelspace()):
        t = e.dxftype()
        if t in SKIP_TYPES:
            counts["skipped"] += 1
            continue
        if skip_aux and _is_aux(e, doc):
            counts["aux"] += 1
            continue
        try:
            if t == "LINE":
                s, q = e.dxf.start, e.dxf.end
                if math.hypot(q.x - s.x, q.y - s.y) > 1e-9:
                    out.append({"t": "line", "p": [s.x * k, s.y * k, q.x * k, q.y * k]})
                    counts["line"] += 1
            elif t == "CIRCLE":
                c = e.dxf.center
                out.append({"t": "circle", "c": [c.x * k, c.y * k], "r": e.dxf.radius * k})
                counts["circle"] += 1
            elif t == "ARC":
                c = e.dxf.center
                a0, a1 = e.dxf.start_angle, e.dxf.end_angle
                if (e.dxf.get("extrusion", (0, 0, 1))[2] or 1) < 0:  # 뒤집힌 좌표계(OCS)
                    a0, a1 = 180 - a1, 180 - a0
                    c = type(c)(-c.x, c.y, c.z)
                out.append({"t": "arc", "c": [c.x * k, c.y * k], "r": e.dxf.radius * k, "a0": a0 % 360, "a1": a1 % 360})
                counts["arc"] += 1
            elif t in ("SPLINE", "ELLIPSE"):
                pts = [(p.x * k, p.y * k) for p in e.flattening(0.02)]
                for a, b in zip(pts, pts[1:]):
                    if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                        out.append({"t": "line", "p": [a[0], a[1], b[0], b[1]]})
                counts["curve"] += 1
            else:
                counts["skipped"] += 1
        except Exception:
            counts["skipped"] += 1
    if not out:
        raise g.GeometryError("도면에서 선·원·호를 찾지 못했습니다(치수·문자·중심선만 있는 도면일 수 있습니다)")
    _weld(out)
    xs, ys = [], []
    for e in out:
        if e["t"] == "line":
            xs += [e["p"][0], e["p"][2]]
            ys += [e["p"][1], e["p"][3]]
        else:
            xs += [e["c"][0] - e["r"], e["c"][0] + e["r"]]
            ys += [e["c"][1] - e["r"], e["c"][1] + e["r"]]
    note = ""
    size = max(max(xs) - min(xs), max(ys) - min(ys))
    if k > 1 and size > 5000 and size / k <= 5000:
        # 단위 머리글이 m·cm 등으로 잘못 적힌 도면이 흔하다(기본값이 m인 프로그램) — 부품 크기로 보아 mm로 읽는다
        out = _scale(out, 1 / k)
        xs, ys = [x / k for x in xs], [y / k for y in ys]
        note = f"도면 단위 표기({UNIT_NAME.get(k, k)})대로면 {size / 1000:g} m가 되어 mm로 읽었습니다"
        k = 1.0
    return {"entities": out, "bbox": [min(xs), min(ys), max(xs), max(ys)], "units": "mm", "scale_to_mm": k, "counts": counts, "note": note}


def _scale(ents: list, f: float) -> list:
    for e in ents:
        if e["t"] == "line":
            e["p"] = [v * f for v in e["p"]]
        else:
            e["c"] = [v * f for v in e["c"]]
            e["r"] *= f
    return ents


def _ends(e):
    if e["t"] == "line":
        return [e["p"][0], e["p"][1]], [e["p"][2], e["p"][3]]
    (cx, cy), r = e["c"], e["r"]
    a0, a1 = math.radians(e["a0"]), math.radians(e["a1"])
    return [cx + r * math.cos(a0), cy + r * math.sin(a0)], [cx + r * math.cos(a1), cy + r * math.sin(a1)]


def _weld(ents):
    """서로 아주 가까운(도면 크기의 0.01%) 선 끝점을 하나로 맞춰 윤곽이 닫히게 한다. 호는 기준점으로만 쓴다."""
    pts = []
    for e in ents:
        if e["t"] in ("line", "arc"):
            pts += _ends(e)
    if not pts:
        return
    span = max(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts), 1e-6)
    tol = span * 1e-4
    anchors: list = [p for e in ents if e["t"] == "arc" for p in _ends(e)]

    def snap(x, y):
        for a in anchors:
            if math.hypot(a[0] - x, a[1] - y) <= tol:
                return a
        anchors.append([x, y])
        return anchors[-1]

    for e in ents:
        if e["t"] == "line":
            a = snap(e["p"][0], e["p"][1])
            b = snap(e["p"][2], e["p"][3])
            e["p"] = [a[0], a[1], b[0], b[1]]
