"""설계서(JSON) → 부품 + 어셈블리.

채팅(내장 한국어 해석기 또는 Claude)이 만든 설계서를 실제 B-Rep 형상으로 만든다. 코드를 실행하지 않고
정해진 명령만 해석하므로 안전하고, 같은 설계서는 언제나 같은 결과를 낸다.

설계서 형식(길이 mm, 각도 도):
{
  "parts": [{
    "name": "베이스 플레이트", "color": "#9fb3d9", "material": "SS400", "count": 1,
    "base": {"type": "box", "x": 100, "y": 60, "z": 10}
          | {"type": "cylinder", "d": 10, "h": 30}
          | {"type": "tube", "od": 30, "id": 20, "h": 15}
          | {"type": "profile", "plane": "xy", "entities": [...스케치 엔티티...], "h": 10}
          | {"type": "revolve", "entities": [...XZ 평면 반단면...], "angle": 360}
          | {"type": "cone", "d1": 30, "d2": 10, "h": 20} | {"type": "sphere", "d": 20}
          | {"type": "torus", "d": 40, "t": 6}            # d = 중심원 지름, t = 단면(관) 지름,
    "features": [
      {"type": "hole", "face": "top", "x": 50, "y": 30, "d": 8, "depth": 0},          # depth 0 = 관통
      {"type": "hole_grid", "face": "top", "nx": 2, "ny": 2, "mx": 12, "my": 12, "d": 6.6},
      {"type": "hole_circle", "face": "top", "cx": 50, "cy": 30, "pcd": 60, "n": 6, "d": 6.6, "start": 0},
      {"type": "pocket", "face": "top", "x": 20, "y": 10, "w": 30, "l": 20, "depth": 3},
      {"type": "boss", "face": "top", "x": 50, "y": 30, "d": 24, "h": 15},
      {"type": "fillet", "edges": "vertical|top|bottom|all", "r": 5},
      {"type": "chamfer", "edges": "vertical|top|bottom|all", "c": 1},
      {"type": "shell", "open": "top", "t": 2},
      {"type": "add" | "cut", "shape": {기본 형상과 같은 형식}, "at": [x, y, z], "rotate": [rx, ry, rz]}
        # 자유 형상(바이브 설계): 부품 좌표계에서 형상을 회전(X→Y→Z, 원점 기준) 후 at만큼 옮겨 더하거나 뺀다
    ],
    "position": [0, 0, 0], "rotate": [0, 0, 0]
  }],
  "mates": [{"type": "concentric|coincident|distance|parallel",
             "a": {"part": "베이스 플레이트", "ref": "cyl:d=10"}, "b": {"part": "핀", "ref": "cyl:largest"},
             "offset": 0, "aligned": false}]
}

면 좌표(구멍·포켓·보스의 x, y): 부품 외곽 상자 기준.
  top/bottom: x=X, y=Y   front/back: x=X, y=Z   left/right: x=Y, y=Z  (모두 최소 모서리에서 잰 거리)
면 참조(메이트): top/bottom/front/back/left/right = 그 방향의 가장 바깥 평면,
  cyl:largest | cyl:smallest | cyl:<번호> | cyl:d=<지름>  = 원통면(구멍·축)
"""
from __future__ import annotations

import math

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeTorus
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from . import geometry as g
from . import sketch

FACES = {
    # 바깥 법선, 면 좌표축(u, v)의 세계 축 번호
    "top": ((0, 0, 1), 0, 1), "bottom": ((0, 0, -1), 0, 1),
    "front": ((0, -1, 0), 0, 2), "back": ((0, 1, 0), 0, 2),
    "left": ((-1, 0, 0), 1, 2), "right": ((1, 0, 0), 1, 2),
}
MAX_PARTS = 60
MAX_FEATURES = 80


class DesignError(g.GeometryError):
    pass


def _num(v, name, lo=None, hi=None):
    try:
        x = float(v)
    except (TypeError, ValueError) as e:
        raise DesignError(f"'{name}' 값이 숫자가 아닙니다: {v!r}") from e
    if not math.isfinite(x) or (lo is not None and x < lo) or (hi is not None and x > hi):
        raise DesignError(f"'{name}' 값이 범위를 벗어났습니다: {x:g}")
    return x


def _pos(v, name):
    return _num(v, name, 1e-3, 1e5)


# ------------------------------------------------------------------ 기본 형상
def _base(b: dict):
    t = b.get("type")
    if t == "box":
        return BRepPrimAPI_MakeBox(_pos(b["x"], "가로"), _pos(b["y"], "세로"), _pos(b["z"], "높이")).Shape()
    if t == "cylinder":
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), _pos(b["d"], "지름") / 2, _pos(b["h"], "길이")).Shape()
    if t == "tube":
        od, idd, h = _pos(b["od"], "외경"), _pos(b["id"], "내경"), _pos(b["h"], "길이")
        if idd >= od:
            raise DesignError("내경이 외경보다 작아야 합니다")
        outer = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), od / 2, h).Shape()
        inner = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, -1), gp_Dir(0, 0, 1)), idd / 2, h + 2).Shape()
        return g.boolean("cut", outer, inner)
    if t == "profile":
        pl = sketch.base_plane(b.get("plane", "xy"))
        return sketch.extrude(None, pl, b["entities"], _pos(b["h"], "두께"), "new")
    if t == "revolve":
        pl = sketch.base_plane(b.get("plane", "xz"))
        return sketch.revolve(None, pl, b["entities"], b.get("axis", "y"), _num(b.get("angle", 360), "각도", 1, 360), "new")
    ax = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))
    if t == "cone":
        d1, d2 = _num(b.get("d1"), "아래 지름", 0, 1e5), _num(b.get("d2"), "위 지름", 0, 1e5)
        if d1 < 1e-3 and d2 < 1e-3:
            raise DesignError("원뿔 지름이 둘 다 0입니다")
        if abs(d1 - d2) < 1e-6:
            return BRepPrimAPI_MakeCylinder(ax, d1 / 2, _pos(b["h"], "높이")).Shape()
        return BRepPrimAPI_MakeCone(ax, d1 / 2, d2 / 2, _pos(b["h"], "높이")).Shape()
    if t == "sphere":
        return BRepPrimAPI_MakeSphere(gp_Pnt(0, 0, 0), _pos(b["d"], "지름") / 2).Shape()
    if t == "torus":
        big, small = _pos(b["d"], "중심원 지름") / 2, _pos(b["t"], "단면 지름") / 2
        if small >= big:
            raise DesignError("토러스 단면 지름은 중심원 지름보다 작아야 합니다")
        return BRepPrimAPI_MakeTorus(ax, big, small).Shape()
    raise DesignError(f"모르는 기본 형상: {t}")


# ------------------------------------------------------------------ 면 좌표
def _frame(shape, face: str):
    if face not in FACES:
        raise DesignError(f"면 이름은 top·bottom·front·back·left·right 중 하나입니다: {face}")
    n, iu, iv = FACES[face]
    lo, hi = g.bbox(shape)
    k = next(i for i in range(3) if n[i])
    level = hi[k] if n[k] > 0 else lo[k]
    return n, iu, iv, k, level, lo, hi


def _point(shape, face, x, y, inset=0.0):
    """면 좌표(x, y) → 세계 좌표(면 바로 바깥 inset 위치)."""
    n, iu, iv, k, level, lo, _ = _frame(shape, face)
    p = [0.0, 0.0, 0.0]
    p[iu] = lo[iu] + x
    p[iv] = lo[iv] + y
    p[k] = level + n[k] * inset
    return p, n


def _cyl_tool(p, direction, r, length):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*direction)), r, length).Shape()


def _hole(shape, face, x, y, d, depth):
    lo, hi = g.bbox(shape)
    span = math.dist(lo, hi) * 2 + 10
    p, n = _point(shape, face, x, y, inset=0.01)
    length = (depth + 0.01) if depth and depth > 0 else span
    return g.boolean("cut", shape, _cyl_tool(p, [-c for c in n], d / 2, length))


def _edges(shape, which: str):
    lo, hi = g.bbox(shape)
    out = []
    for i in range(g.sub_map(shape, "edge").Extent()):
        d = g.describe(shape, "edge", i)
        if which == "all":
            out.append(i)
            continue
        if d["type"] == "직선 모서리":
            s, e = d["start"], d["end"]
            if which == "vertical" and abs(s[0] - e[0]) < 1e-6 and abs(s[1] - e[1]) < 1e-6:
                out.append(i)
            elif which == "top" and abs(s[2] - hi[2]) < 1e-6 and abs(e[2] - hi[2]) < 1e-6:
                out.append(i)
            elif which == "bottom" and abs(s[2] - lo[2]) < 1e-6 and abs(e[2] - lo[2]) < 1e-6:
                out.append(i)
        elif d["type"] == "원/호" and which in ("top", "bottom"):
            z = hi[2] if which == "top" else lo[2]
            if abs(d["center"][2] - z) < 1e-6:
                out.append(i)
    if not out:
        raise DesignError(f"'{which}' 모서리를 찾지 못했습니다")
    return out


def _feature(shape, f: dict):
    t = f.get("type")
    face = f.get("face", "top")
    if t == "hole":
        return _hole(shape, face, _num(f["x"], "x"), _num(f["y"], "y"), _pos(f["d"], "지름"), _num(f.get("depth", 0), "깊이", 0))
    if t == "hole_grid":
        _, iu, iv, _, _, lo, hi = _frame(shape, face)
        w, h = hi[iu] - lo[iu], hi[iv] - lo[iv]
        nx, ny = int(_num(f.get("nx", 2), "nx", 1, 50)), int(_num(f.get("ny", 2), "ny", 1, 50))
        mx, my = _num(f.get("mx", 10), "mx", 0), _num(f.get("my", f.get("mx", 10)), "my", 0)
        xs = [w / 2] if nx == 1 else [mx + (w - 2 * mx) * i / (nx - 1) for i in range(nx)]
        ys = [h / 2] if ny == 1 else [my + (h - 2 * my) * j / (ny - 1) for j in range(ny)]
        d, depth = _pos(f["d"], "지름"), _num(f.get("depth", 0), "깊이", 0)
        for x in xs:
            for y in ys:
                shape = _hole(shape, face, x, y, d, depth)
        return shape
    if t == "hole_circle":
        n = int(_num(f.get("n", 4), "개수", 1, 120))
        pcd, cx, cy = _pos(f["pcd"], "피치원"), _num(f["cx"], "cx"), _num(f["cy"], "cy")
        a0 = math.radians(_num(f.get("start", 0), "시작각"))
        d, depth = _pos(f["d"], "지름"), _num(f.get("depth", 0), "깊이", 0)
        for i in range(n):
            a = a0 + 2 * math.pi * i / n
            shape = _hole(shape, face, cx + pcd / 2 * math.cos(a), cy + pcd / 2 * math.sin(a), d, depth)
        return shape
    if t == "pocket":
        n, iu, iv, k, level, lo, _ = _frame(shape, face)
        size = [0.0, 0.0, 0.0]
        corner = [0.0, 0.0, 0.0]
        size[iu], size[iv] = _pos(f["w"], "포켓 가로"), _pos(f["l"], "포켓 세로")
        depth = _pos(f["depth"], "포켓 깊이")
        size[k] = depth + 0.01
        corner[iu], corner[iv] = lo[iu] + _num(f["x"], "x"), lo[iv] + _num(f["y"], "y")
        corner[k] = level - depth if n[k] > 0 else level - 0.01
        tool = BRepPrimAPI_MakeBox(gp_Pnt(*corner), *size).Shape()
        return g.boolean("cut", shape, tool)
    if t == "boss":
        p, n = _point(shape, face, _num(f["x"], "x"), _num(f["y"], "y"), inset=-0.01)
        return g.boolean("union", shape, _cyl_tool(p, n, _pos(f["d"], "보스 지름") / 2, _pos(f["h"], "보스 높이") + 0.01))
    if t == "fillet":
        return g.fillet(shape, _edges(shape, f.get("edges", "vertical")), _pos(f["r"], "필렛 반지름"))
    if t == "chamfer":
        return g.chamfer(shape, _edges(shape, f.get("edges", "top")), _pos(f["c"], "챔퍼"))
    if t == "shell":
        n, _, _, k, level, _, _ = _frame(shape, f.get("open", "top"))
        faces = [i for i in range(g.sub_map(shape, "face").Extent())
                 if (d := g.describe(shape, "face", i)).get("normal") and abs(d["normal"][k] - n[k]) < 1e-6
                 and abs(d["center"][k] - level) < 1e-6]
        return g.shell(shape, faces, _pos(f["t"], "두께"))
    if t in ("add", "cut"):
        tool = _base(f.get("shape") or {})
        for axis, ang in zip("xyz", _vec3(f.get("rotate"), "회전")):
            if abs(ang) > 1e-9:
                tool = g.rotate(tool, axis, ang, [0, 0, 0])
        at = _vec3(f.get("at"), "위치")
        if any(abs(v) > 1e-12 for v in at):
            tool = g.translate(tool, *at)
        return g.boolean("union" if t == "add" else "cut", shape, tool)
    raise DesignError(f"모르는 형상 작업: {t}")


def _vec3(v, name):
    v = list(v or [])[:3]
    v += [0] * (3 - len(v))
    return [_num(x, name) for x in v]


def _place(shape, part: dict):
    for axis, ang in zip("xyz", _vec3(part.get("rotate"), "회전")):
        if abs(ang) > 1e-9:
            shape = g.rotate(shape, axis, ang, [0, 0, 0])
    px, py, pz = _vec3(part.get("position"), "위치")
    if any(abs(v) > 1e-12 for v in (px, py, pz)):
        shape = g.translate(shape, px, py, pz)
    return shape


# 형상 작업 순서: 구멍·포켓·보스 → 모서리 다듬기 → 속 비우기 (CAD 관례, 순서가 바뀌면 필렛·쉘이 실패하기 쉽다)
_ORDER = {"add": -1, "cut": -1, "hole": 0, "hole_grid": 0, "hole_circle": 0, "pocket": 0, "boss": 0, "fillet": 1, "chamfer": 1, "shell": 2}


def build_part(part: dict):
    feats = part.get("features") or []
    if len(feats) > MAX_FEATURES:
        raise DesignError("형상 작업이 너무 많습니다")
    shape = _base(part.get("base") or {})
    for f in sorted(feats, key=lambda f: _ORDER.get(f.get("type"), 0)):
        try:
            shape = _feature(shape, f)
        except g.GeometryError as e:
            raise DesignError(f"'{part.get('name', '부품')}'의 {f.get('type')} 작업 실패: {e}") from e
    return _place(shape, part)


def build(script: dict) -> dict:
    """설계서 → {"parts": [{name, shape, color, material}], "mates": [...], "warnings": [...]}"""
    parts_in = script.get("parts") or []
    if not parts_in:
        raise DesignError("만들 부품이 없습니다")
    out, warnings = [], []
    for p in parts_in:
        count = int(_num(p.get("count", 1), "개수", 1, MAX_PARTS))
        shape = build_part(p)
        name = (p.get("name") or "부품").strip()[:40]
        for k in range(count):
            out.append({"name": name if count == 1 else f"{name} {k + 1}", "base_name": name, "shape": shape,
                        "color": p.get("color"), "material": p.get("material")})
        if len(out) > MAX_PARTS:
            raise DesignError("부품이 너무 많습니다")
    return {"parts": out, "mates": script.get("mates") or [], "warnings": warnings}


# ------------------------------------------------------------------ 메이트 참조 → 면 번호
def resolve_ref(shape, ref: str):
    ref = (ref or "").strip().lower()
    if ref in FACES:
        n, _, _, k, level, _, _ = _frame(shape, ref)
        best = None
        for i in range(g.sub_map(shape, "face").Extent()):
            d = g.describe(shape, "face", i)
            if d["type"] == "평면" and abs(d["normal"][k] - n[k]) < 1e-6 and abs(d["center"][k] - level) < 1e-6:
                if best is None or d["area"] > best[1]:
                    best = (i, d["area"])
        if best is None:
            raise DesignError(f"'{ref}' 평면을 찾지 못했습니다")
        return "face", best[0]
    if ref.startswith("cyl"):
        cyl = [(i, g.describe(shape, "face", i)) for i in range(g.sub_map(shape, "face").Extent())]
        cyl = [(i, d) for i, d in cyl if d["type"] == "원통면"]
        if not cyl:
            raise DesignError("원통면(구멍·축)이 없습니다")
        cyl.sort(key=lambda t: -t[1]["radius"])
        arg = ref.split(":", 1)[1] if ":" in ref else "largest"
        if arg == "largest":
            return "face", cyl[0][0]
        if arg == "smallest":
            return "face", cyl[-1][0]
        if arg.startswith("d="):
            # cyl:d=10 → 지름 10에 가장 가까운 원통면, cyl:d=10#2 → 그런 원통면 중 세 번째(X, Y 순서)
            spec, _, nth = arg[2:].partition("#")
            want = float(spec)
            tol = max(0.05, want * 0.02)
            same = [(i, d) for i, d in cyl if abs(d["diameter"] - want) <= tol]
            if not same:
                i, d = min(cyl, key=lambda t: abs(t[1]["diameter"] - want))
                if abs(d["diameter"] - want) > max(0.5, want * 0.1):
                    raise DesignError(f"지름 {want:g} 원통면을 찾지 못했습니다")
                return "face", i
            same.sort(key=lambda t: (round(t[1]["axis_point"][0], 3), round(t[1]["axis_point"][1], 3), round(t[1]["axis_point"][2], 3)))
            k = int(nth) if nth else 0
            if k >= len(same):
                raise DesignError(f"지름 {want:g} 원통면이 {len(same)}개뿐입니다")
            return "face", same[k][0]
        k = int(arg)
        return "face", cyl[min(k, len(cyl) - 1)][0]
    raise DesignError(f"면 참조를 이해하지 못했습니다: {ref}")
