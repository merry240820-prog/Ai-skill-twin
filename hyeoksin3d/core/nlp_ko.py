"""인터넷 없이 동작하는 한국어 설계 해석기 + 유형 모델(템플릿).

"가로 100 세로 60 두께 10 판에 M6 구멍 4개, 모서리 R5" 같은 문장을 설계서(core.design 형식)로 바꾼다.

유형 모델: 이름(별칭) + 매개변수(기본값, 문장에서 찾을 낱말) + 설계서 틀.
  틀 안의 문자열 "=식"(예: "=외경/2")은 매개변수로 계산한다(사칙연산만 — 코드를 실행하지 않음).
  사용자가 유형을 추가·저장할 수 있어, 자주 만드는 부품을 이름과 치수만 말해 만들 수 있다.
"""
from __future__ import annotations

import ast
import copy
import json
import math
import operator
import os
import re

from .design import DesignError

# M 나사 → 볼트 구멍(관통 구멍 '중급' 지름)
M_CLEAR = {2: 2.4, 2.5: 2.9, 3: 3.4, 4: 4.5, 5: 5.5, 6: 6.6, 8: 9.0, 10: 11.0, 12: 13.5, 14: 15.5, 16: 17.5, 20: 22.0, 24: 26.0}

NUM = r"(-?\d+(?:\.\d+)?)"
UNIT = r"\s*(mm|cm|m|밀리|센티)?"
JOIN = r"\s*(?:은|는|이|가|을|를|:|=|이고|으로|로)?\s*"


def _mm(v: str, unit: str | None) -> float:
    x = float(v)
    return x * {"cm": 10, "센티": 10, "m": 1000}.get(unit or "", 1)


# ------------------------------------------------------------------ 기본 유형 모델
BUILTIN = [
    {"name": "판", "aliases": ["판재", "플레이트", "plate", "베이스", "받침"],
     "params": {"가로": {"default": 100, "keys": ["가로", "폭", "너비", "길이"]}, "세로": {"default": 60, "keys": ["세로", "깊이"]},
                "두께": {"default": 10, "keys": ["두께", "높이"]}},
     "script": {"base": {"type": "box", "x": "=가로", "y": "=세로", "z": "=두께"}}, "kind": "box"},
    {"name": "블록", "aliases": ["박스", "상자", "직육면체", "block", "box"],
     "params": {"가로": {"default": 50, "keys": ["가로", "폭", "너비", "길이"]}, "세로": {"default": 50, "keys": ["세로", "깊이"]},
                "높이": {"default": 50, "keys": ["높이", "두께"]}},
     "script": {"base": {"type": "box", "x": "=가로", "y": "=세로", "z": "=높이"}}, "kind": "box"},
    {"name": "핀", "aliases": ["축", "샤프트", "봉", "원통", "기둥", "pin", "shaft", "다월"],
     "params": {"지름": {"default": 10, "keys": ["지름", "직경", "외경", "Ø", "파이"]}, "길이": {"default": 40, "keys": ["길이", "높이"]}},
     "script": {"base": {"type": "cylinder", "d": "=지름", "h": "=길이"}}, "kind": "cylinder"},
    {"name": "파이프", "aliases": ["튜브", "부싱", "슬리브", "와셔", "칼라", "pipe", "tube"],
     "params": {"외경": {"default": 30, "keys": ["외경", "바깥지름", "바깥 지름"]}, "내경": {"default": 20, "keys": ["내경", "안지름", "안 지름", "구멍"]},
                "길이": {"default": 40, "keys": ["길이", "높이", "두께"]}},
     "script": {"base": {"type": "tube", "od": "=외경", "id": "=내경", "h": "=길이"}}, "kind": "cylinder"},
    {"name": "플랜지", "aliases": ["flange"],
     "params": {"외경": {"default": 120, "keys": ["외경", "바깥지름"]}, "내경": {"default": 40, "keys": ["내경", "안지름", "중심 구멍"]},
                "두께": {"default": 12, "keys": ["두께", "높이"]}, "볼트수": {"default": 6, "keys": ["볼트", "구멍 수", "볼트 수"]},
                "피치원": {"default": 90, "keys": ["피치원", "PCD", "pcd"]}, "볼트구멍": {"default": 11, "keys": ["볼트 구멍", "볼트구멍"]}},
     "script": {"base": {"type": "tube", "od": "=외경", "id": "=내경", "h": "=두께"},
                "features": [{"type": "hole_circle", "face": "top", "cx": "=외경/2", "cy": "=외경/2", "pcd": "=피치원", "n": "=볼트수", "d": "=볼트구멍"}]},
     "kind": "cylinder"},
    {"name": "L브래킷", "aliases": ["ㄱ자 브래킷", "엘브래킷", "앵글", "L자 브래킷", "브래킷", "bracket"],
     "params": {"가로": {"default": 60, "keys": ["가로", "길이"]}, "높이": {"default": 50, "keys": ["높이"]},
                "폭": {"default": 40, "keys": ["폭", "너비", "세로"]}, "두께": {"default": 6, "keys": ["두께"]}},
     "script": {"base": {"type": "profile", "plane": "xz", "h": "=폭", "entities": [
         {"t": "line", "p": [0, 0, "=가로", 0]}, {"t": "line", "p": ["=가로", 0, "=가로", "=두께"]},
         {"t": "line", "p": ["=가로", "=두께", "=두께", "=두께"]}, {"t": "line", "p": ["=두께", "=두께", "=두께", "=높이"]},
         {"t": "line", "p": ["=두께", "=높이", 0, "=높이"]}, {"t": "line", "p": [0, "=높이", 0, 0]}]},
         "position": [0, "=폭", 0]},
     "kind": "box"},
    {"name": "단축", "aliases": ["단 붙은 축", "계단축", "stepped shaft"],
     "params": {"큰지름": {"default": 30, "keys": ["큰 지름", "큰지름", "몸통 지름"]}, "작은지름": {"default": 20, "keys": ["작은 지름", "작은지름", "끝 지름"]},
                "큰길이": {"default": 40, "keys": ["큰 길이", "큰길이", "몸통 길이"]}, "작은길이": {"default": 30, "keys": ["작은 길이", "작은길이", "끝 길이"]}},
     "script": {"base": {"type": "revolve", "plane": "xz", "angle": 360, "entities": [
         {"t": "line", "p": [0, 0, "=큰지름/2", 0]}, {"t": "line", "p": ["=큰지름/2", 0, "=큰지름/2", "=큰길이"]},
         {"t": "line", "p": ["=큰지름/2", "=큰길이", "=작은지름/2", "=큰길이"]},
         {"t": "line", "p": ["=작은지름/2", "=큰길이", "=작은지름/2", "=큰길이+작은길이"]},
         {"t": "line", "p": ["=작은지름/2", "=큰길이+작은길이", 0, "=큰길이+작은길이"]},
         {"t": "line", "p": [0, "=큰길이+작은길이", 0, 0]}]}},
     "kind": "cylinder"},
]


# ------------------------------------------------------------------ 안전한 식 계산
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg, ast.Pow: operator.pow}


def _eval(expr: str, env: dict) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in env:
                return env[n.id]
            raise DesignError(f"유형 모델 식에 모르는 이름: {n.id}")
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise DesignError(f"유형 모델 식은 사칙연산만 쓸 수 있습니다: {expr}")
    return float(ev(ast.parse(expr.strip(), mode="eval")))


def fill(template: dict, values: dict) -> dict:
    env = {k: float(values.get(k, v.get("default", 0))) for k, v in template.get("params", {}).items()}

    def sub(o):
        if isinstance(o, str) and o.startswith("="):
            return _eval(o[1:], env)
        if isinstance(o, list):
            return [sub(x) for x in o]
        if isinstance(o, dict):
            return {k: sub(v) for k, v in o.items()}
        return o
    part = sub(copy.deepcopy(template["script"]))
    part.setdefault("name", template["name"])
    return part


# ------------------------------------------------------------------ 유형 저장소
class Library:
    def __init__(self, path: str | None = None):
        self.path = path
        self.user: list[dict] = []
        if path and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    self.user = json.load(f).get("templates", [])
            except (OSError, ValueError):
                self.user = []

    def all(self) -> list[dict]:
        names = {t["name"] for t in self.user}
        return self.user + [t for t in BUILTIN if t["name"] not in names]

    def save(self, tpl: dict):
        validate_template(tpl)
        self.user = [t for t in self.user if t["name"] != tpl["name"]] + [tpl]
        self._write()

    def delete(self, name: str):
        self.user = [t for t in self.user if t["name"] != name]
        self._write()

    def _write(self):
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"templates": self.user}, f, ensure_ascii=False, indent=2)


def validate_template(t: dict):
    if not isinstance(t, dict) or not str(t.get("name", "")).strip():
        raise DesignError("유형 모델에 이름이 필요합니다")
    if not isinstance(t.get("script"), dict) or "base" not in t["script"]:
        raise DesignError("유형 모델에 script.base(기본 형상)가 필요합니다")
    for k, v in (t.get("params") or {}).items():
        if not re.fullmatch(r"[가-힣A-Za-z_][가-힣A-Za-z0-9_]*", k):
            raise DesignError(f"매개변수 이름은 띄어쓰기 없이: {k}")
        float(v.get("default", 0))
    fill(t, {})  # 식이 모두 계산되는지 확인


def template_from_part(name: str, part_script: dict) -> dict:
    """채팅으로 만든 부품 설계서를 '치수 매개변수가 있는 유형 모델'로 저장."""
    part = copy.deepcopy(part_script)
    part.pop("name", None)
    part.pop("position", None)
    params = {}
    base = part.get("base", {})
    labels = {"x": ("가로", ["가로", "폭", "길이"]), "y": ("세로", ["세로", "깊이"]), "z": ("높이", ["높이", "두께"]),
              "d": ("지름", ["지름", "직경"]), "h": ("길이", ["길이", "높이"]), "od": ("외경", ["외경"]), "id": ("내경", ["내경"])}
    for key, (label, keys) in labels.items():
        if isinstance(base.get(key), (int, float)):
            params[label] = {"default": base[key], "keys": keys}
            base[key] = f"={label}"
    return {"name": name, "aliases": [], "params": params, "script": part, "kind": "user"}


# ------------------------------------------------------------------ 문장 해석
PART_SPLIT = re.compile(r"\n|(?<=[.!?。])\s+|\s*그리고\s*|\s*;\s*")


def _find_value(text: str, keys: list[str]) -> float | None:
    for k in sorted(keys, key=len, reverse=True):
        m = re.search(re.escape(k) + JOIN + NUM + UNIT, text, re.IGNORECASE)
        if m:
            return _mm(m.group(1), m.group(2))
        m = re.search(NUM + UNIT + r"\s*(?:짜리\s*)?" + re.escape(k), text)
        if m and k not in ("Ø", "파이"):
            return _mm(m.group(1), m.group(2))
    return None


def _match_template(seg: str, lib: Library):
    best = None
    for t in lib.all():
        for word in [t["name"], *t.get("aliases", [])]:
            i = seg.lower().find(word.lower())
            if i >= 0 and (best is None or len(word) > best[2]):
                best = (t, i, len(word))
    return best


def _count_after(seg: str, end: int) -> int:
    """부품 이름 바로 뒤의 개수만('핀 4개'). '판에 구멍 4개'의 4는 구멍 개수라 세지 않는다."""
    m = re.match(r"\s*(\d+)\s*(?:개|EA|ea|pcs)", seg[end:])
    return int(m.group(1)) if m else 1


def _hole_spec(seg: str):
    # '구멍에 조립/끼워'는 뚫을 구멍이 아니라 조립 대상이다
    seg = re.sub(r"구멍(?:들)?에\s*(?:\S+\s*)?(?:조립|끼워|끼우|결합|꽂|넣)", "", seg)
    if "구멍" not in seg and not re.search(r"\bM\d", seg):
        return None
    m = re.search(r"\bM(\d+(?:\.\d+)?)", seg)
    d = None
    if m:
        d = M_CLEAR.get(float(m.group(1)) if "." in m.group(1) else int(m.group(1)), float(m.group(1)) * 1.1)
    hole_part = seg[max(0, seg.find("구멍") - 25) if "구멍" in seg else 0:]
    if d is None:
        d = _find_value(hole_part, ["지름", "직경", "Ø", "파이"])
    if d is None:
        m2 = re.search(r"Ø\s*" + NUM, seg)
        d = float(m2.group(1)) if m2 else None
    if d is None:
        return None
    n = 1
    mc = re.search(r"구멍\s*(\d+)\s*개|(\d+)\s*개(?:의)?\s*(?:[^,.\n]{0,12})?구멍|구멍[^,.\n]{0,15}?(\d+)\s*개", seg)
    if mc:
        n = int(next(x for x in mc.groups() if x))
    depth = _find_value(seg[seg.find("구멍") if "구멍" in seg else 0:], ["깊이"]) or 0
    if "관통" in seg:
        depth = 0
    margin = _find_value(seg, ["모서리에서", "가장자리에서", "끝에서", "테두리에서"])
    pcd = _find_value(seg, ["피치원", "PCD", "pcd", "원주 지름"])
    return {"d": d, "n": n, "depth": depth, "margin": margin, "pcd": pcd, "circle": bool(pcd) or "원주" in seg or "원형 배치" in seg}


def _apply_common(part: dict, seg: str, kind: str):
    feats = part.setdefault("features", [])
    base = part["base"]
    hole = _hole_spec(seg)
    if hole and base.get("type") in ("profile", "revolve"):
        part.setdefault("_notes", []).append("이 유형은 구멍 자동 배치를 아직 지원하지 않습니다 — 만든 뒤 '구멍' 도구로 넣어 주세요")
        hole = None
    if hole and not any(f.get("type") == "hole_circle" for f in feats):
        if kind == "box" and base.get("type") == "box":
            W, H = base["x"], base["y"]
            m = hole["margin"] if hole["margin"] is not None else max(hole["d"] * 1.5, min(W, H) * 0.15)
            n = hole["n"]
            if hole["circle"]:
                feats.append({"type": "hole_circle", "face": "top", "cx": W / 2, "cy": H / 2, "pcd": hole["pcd"] or min(W, H) * 0.6, "n": n, "d": hole["d"], "depth": hole["depth"]})
            elif n == 1:
                feats.append({"type": "hole", "face": "top", "x": W / 2, "y": H / 2, "d": hole["d"], "depth": hole["depth"]})
            else:
                nx, ny = {2: (2, 1), 3: (3, 1), 4: (2, 2), 6: (3, 2), 8: (4, 2), 9: (3, 3), 12: (4, 3), 16: (4, 4)}.get(n, (n, 1))
                if W < H:
                    nx, ny = ny, nx
                feats.append({"type": "hole_grid", "face": "top", "nx": nx, "ny": ny, "mx": m, "my": m, "d": hole["d"], "depth": hole["depth"]})
        elif kind == "cylinder" and base.get("type") in ("cylinder", "tube"):
            D = base.get("d") or base.get("od")
            if hole["n"] == 1 and not hole["circle"]:
                feats.append({"type": "hole", "face": "top", "x": D / 2, "y": D / 2, "d": hole["d"], "depth": hole["depth"]})
            else:
                feats.append({"type": "hole_circle", "face": "top", "cx": D / 2, "cy": D / 2, "pcd": hole["pcd"] or D * 0.7, "n": hole["n"], "d": hole["d"], "depth": hole["depth"]})
    r = _find_value(seg, ["모서리 R", "모서리R", "모서리 반지름", "모서리 둥글게", "라운드", "필렛", "R"])
    if r and kind == "box" and ("모서리" in seg or "라운드" in seg or "필렛" in seg or re.search(r"\bR\s*\d", seg)):
        feats.append({"type": "fillet", "edges": "vertical", "r": r})
    c = _find_value(seg, ["모따기 C", "모따기", "챔퍼", "C"])
    if c and ("모따기" in seg or "챔퍼" in seg or re.search(r"\bC\s*\d", seg)):
        feats.append({"type": "chamfer", "edges": "top", "c": c})
    t = _find_value(seg, ["속 두께", "살 두께", "벽 두께", "쉘 두께", "비우기 두께", "비우고 두께", "벽두께"])
    if (t or "속을 비" in seg or "속 비우" in seg) and kind == "box":
        feats.append({"type": "shell", "open": "top", "t": t or 2})


def parse(text: str, lib: Library | None = None) -> dict:
    """한국어 설명 → {"script": 설계서, "reply": 설명, "notes": [...]}"""
    lib = lib or Library()
    text = text.replace("×", "x").replace("*", "x")
    segs = [s.strip() for s in PART_SPLIT.split(text) if s and s.strip()]
    parts, notes = [], []
    current = None
    for seg in segs:
        # 한 문장에 부품이 여러 개("판과 핀 4개")면 쉼표·'과/와'로 더 나눈다
        for sub in re.split(r",\s*|(?<=[가-힣])(?:과|와)\s+(?=[^,]*?(?:" + "|".join(re.escape(w) for t in lib.all() for w in [t["name"], *t.get("aliases", [])]) + "))", seg):
            sub = sub.strip()
            if not sub:
                continue
            hit = _match_template(sub, lib)
            if hit:
                tpl, at, wlen = hit
                vals = {}
                for pname, spec in tpl.get("params", {}).items():
                    v = _find_value(sub, spec.get("keys", [pname]))
                    if v is not None:
                        vals[pname] = v
                trip = re.search(NUM + r"\s*x\s*" + NUM + r"(?:\s*x\s*" + NUM + ")?", sub)
                if trip and tpl.get("kind") == "box":
                    keys = list(tpl["params"].keys())
                    for k, v in zip(keys, [g for g in trip.groups() if g]):
                        vals.setdefault(k, float(v))
                if "Ø" in sub and tpl.get("kind") == "cylinder" and "지름" in tpl["params"]:
                    m = re.search(r"Ø\s*" + NUM, sub)
                    if m:
                        vals.setdefault("지름", float(m.group(1)))
                part = fill(tpl, vals)
                part["count"] = _count_after(sub, at + wlen)
                missing = [k for k in tpl.get("params", {}) if k not in vals]
                if missing:
                    notes.append(f"{tpl['name']}: {', '.join(missing)}은(는) 말씀이 없어 기본값을 썼습니다")
                current = (part, tpl.get("kind", "box"))
                parts.append(part)
                _apply_common(part, sub, current[1])
            elif current:
                _apply_common(current[0], sub, current[1])
    for p in parts:
        notes += p.pop("_notes", [])
    if not parts:
        raise DesignError("어떤 부품인지 알아듣지 못했습니다. 예: '가로 100 세로 60 두께 10 판에 M6 구멍 4개' "
                          f"(알고 있는 유형: {', '.join(t['name'] for t in lib.all())})")
    mates = _assembly(parts, text)
    # 겹치지 않게 옆으로 나란히 놓기(메이트가 있으면 메이트가 위치를 정한다)
    x = 0.0
    for p in parts:
        if "position" not in p:
            p["position"] = [x, 0, 0]
        x += _footprint(p) + 20
    return {"script": {"parts": parts, "mates": mates}, "reply": _describe(parts, mates), "notes": notes}


def _footprint(p: dict) -> float:
    b = p["base"]
    return float(b.get("x") or b.get("d") or b.get("od") or 50)


def _assembly(parts: list[dict], text: str) -> list[dict]:
    """'조립/끼워' 요청: 축·핀을 지름이 맞는 구멍에 동심 + 바닥 맞춤."""
    if not re.search(r"조립|끼워|끼우|결합|꽂", text):
        return []
    mates = []
    holes = []
    for p in parts:
        for f in p.get("features", []):
            if f["type"] in ("hole", "hole_grid", "hole_circle"):
                n = 1 if f["type"] == "hole" else (f.get("nx", 1) * f.get("ny", 1) if f["type"] == "hole_grid" else f.get("n", 1))
                holes += [(p["name"], f["d"], k) for k in range(int(n))]
    pins = [p for p in parts if p["base"].get("type") == "cylinder"]
    used = {}
    for pin in pins:
        d = pin["base"]["d"]
        for k in range(int(pin.get("count", 1))):
            cand = [h for h in holes if h[1] >= d - 1e-6 and h[1] <= d * 1.25 + 0.5 and used.get((h[0], h[1], h[2])) is None]
            if not cand:
                break
            h = min(cand, key=lambda h: h[1] - d)
            used[(h[0], h[1], h[2])] = True
            pin_name = pin["name"] if int(pin.get("count", 1)) == 1 else f"{pin['name']} {k + 1}"
            idx = sum(1 for key in used if key[0] == h[0] and abs(key[1] - h[1]) < 1e-6) - 1
            mates.append({"type": "concentric", "a": {"part": h[0], "ref": f"cyl:d={h[1]:g}#{idx}"}, "b": {"part": pin_name, "ref": "cyl:largest"}})
            mates.append({"type": "coincident", "aligned": True, "a": {"part": h[0], "ref": "bottom"}, "b": {"part": pin_name, "ref": "bottom"}})
    return mates


def _describe(parts, mates) -> str:
    lines = []
    for p in parts:
        b = p["base"]
        dims = {"box": lambda: f"{b['x']:g}×{b['y']:g}×{b['z']:g}", "cylinder": lambda: f"Ø{b['d']:g}×{b['h']:g}",
                "tube": lambda: f"외경 Ø{b['od']:g} / 내경 Ø{b['id']:g} × {b['h']:g}",
                "profile": lambda: f"단면 돌출 {b['h']:g}", "revolve": lambda: "회전체"}.get(b["type"], lambda: "")()
        feats = []
        for f in p.get("features", []):
            if f["type"] == "hole_grid":
                feats.append(f"Ø{f['d']:g} 구멍 {f['nx'] * f['ny']}개")
            elif f["type"] == "hole_circle":
                feats.append(f"Ø{f['d']:g} 구멍 {f['n']:g}개(피치원 Ø{f['pcd']:g})")
            elif f["type"] == "hole":
                feats.append(f"Ø{f['d']:g} 구멍")
            elif f["type"] == "fillet":
                feats.append(f"모서리 R{f['r']:g}")
            elif f["type"] == "chamfer":
                feats.append(f"모따기 C{f['c']:g}")
            elif f["type"] == "shell":
                feats.append(f"속 비우기 t{f['t']:g}")
        cnt = f" × {int(p.get('count', 1))}개" if int(p.get("count", 1)) > 1 else ""
        lines.append(f"• {p['name']} {dims}{cnt}" + (f" — {', '.join(feats)}" if feats else ""))
    if mates:
        lines.append(f"• 조립: 메이트 {len(mates)}개(축을 구멍에 동심 + 바닥 맞춤)")
    return "\n".join(lines)


__all__ = ["parse", "Library", "BUILTIN", "fill", "template_from_part", "validate_template", "M_CLEAR", "math"]
