"""Claude로 채팅 설명 → 설계서(core.design 형식).

- 인터넷과 API 키(또는 `ant auth login`)가 있을 때만 쓴다. 없으면 내장 한국어 해석기(core.nlp_ko)를 쓴다.
- 출력은 구조화 출력(JSON 스키마)으로 고정해, 엔진이 그대로 실행할 수 있는 설계서만 받는다.
- 이전 설계서를 함께 보내면 "구멍을 2개 더", "길이를 120으로" 같은 수정도 전체 설계서로 다시 받는다.
"""
from __future__ import annotations

import json

from .design import DesignError

MODEL = "claude-opus-5-5"

_NUM = {"type": "number"}
_XYZ = {"type": "array", "items": _NUM}
_ENTITY = {
    "type": "object",
    "properties": {
        "t": {"type": "string", "enum": ["line", "arc", "circle", "rect"]},
        "p": {"type": "array", "items": _NUM}, "c": {"type": "array", "items": _NUM},
        "r": _NUM, "a0": _NUM, "a1": _NUM, "x": _NUM, "y": _NUM, "w": _NUM, "h": _NUM,
    },
    "required": ["t"], "additionalProperties": False,
}
_BASE = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["box", "cylinder", "tube", "profile", "revolve"]},
        "x": _NUM, "y": _NUM, "z": _NUM, "d": _NUM, "h": _NUM, "od": _NUM, "id": _NUM, "angle": _NUM,
        "plane": {"type": "string", "enum": ["xy", "xz", "yz"]},
        "axis": {"type": "string", "enum": ["x", "y"]},
        "entities": {"type": "array", "items": _ENTITY},
    },
    "required": ["type"], "additionalProperties": False,
}
_FEATURE = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["hole", "hole_grid", "hole_circle", "pocket", "boss", "fillet", "chamfer", "shell"]},
        "face": {"type": "string", "enum": ["top", "bottom", "front", "back", "left", "right"]},
        "open": {"type": "string", "enum": ["top", "bottom", "front", "back", "left", "right"]},
        "edges": {"type": "string", "enum": ["vertical", "top", "bottom", "all"]},
        "x": _NUM, "y": _NUM, "d": _NUM, "depth": _NUM, "nx": _NUM, "ny": _NUM, "mx": _NUM, "my": _NUM,
        "cx": _NUM, "cy": _NUM, "pcd": _NUM, "n": _NUM, "start": _NUM, "w": _NUM, "l": _NUM, "h": _NUM,
        "r": _NUM, "c": _NUM, "t": _NUM,
    },
    "required": ["type"], "additionalProperties": False,
}
_REF = {"type": "object", "properties": {"part": {"type": "string"}, "ref": {"type": "string"}},
        "required": ["part", "ref"], "additionalProperties": False}
SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "parts": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "name": {"type": "string"}, "count": _NUM, "color": {"type": "string"}, "material": {"type": "string"},
                "base": _BASE, "features": {"type": "array", "items": _FEATURE},
                "position": _XYZ, "rotate": _XYZ,
            },
            "required": ["name", "base"], "additionalProperties": False,
        }},
        "mates": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["concentric", "coincident", "distance", "parallel", "perpendicular"]},
                "a": _REF, "b": _REF, "offset": _NUM, "aligned": {"type": "boolean"},
            },
            "required": ["type", "a", "b"], "additionalProperties": False,
        }},
    },
    "required": ["reply", "parts", "mates"], "additionalProperties": False,
}

SYSTEM = """당신은 개인용 3D CAD '혁신3D'의 설계 도우미입니다. 사용자의 한국어 설명을 아래 '설계서' JSON으로 바꿉니다.
엔진은 설계서만 실행하므로, 설명에 없는 치수는 일반적인 기계 설계 관례로 정하고 reply에 무엇을 가정했는지 한국어로 짧게 적으세요.

단위: 길이 mm, 각도 도. 좌표: Z가 위.
부품(parts[]):
- base: box{x,y,z}(원점 모서리에서 +X,+Y,+Z로), cylinder{d,h}(바닥 중심이 원점, +Z로), tube{od,id,h},
  profile{plane:"xy"|"xz"|"yz", entities, h}(닫힌 단면을 h만큼 돌출), revolve{plane:"xz", entities, axis:"y", angle}(XZ 평면의 반단면을 Z축(스케치 Y축) 둘레로 회전; 단면은 x>=0 쪽에만).
  entities: line{p:[x1,y1,x2,y2]}, arc{c:[x,y], r, a0, a1}(반시계, 도), circle{c,r}, rect{x,y,w,h}. 윤곽은 끝점이 정확히 이어져 닫혀야 합니다.
- features(순서는 엔진이 정리): hole{face,x,y,d,depth(0=관통)}, hole_grid{face,nx,ny,mx,my,d,depth}(가장자리에서 mx,my 떨어진 격자),
  hole_circle{face,cx,cy,pcd,n,d,start}, pocket{face,x,y,w,l,depth}, boss{face,x,y,d,h}, fillet{edges,r}, chamfer{edges,c}, shell{open,t}.
  face 좌표 x,y는 부품 외곽 상자의 최소 모서리에서 잰 거리: top/bottom은 (X,Y), front/back은 (X,Z), left/right은 (Y,Z).
  볼트 구멍은 관통 구멍 지름을 쓰세요(M3 3.4, M4 4.5, M5 5.5, M6 6.6, M8 9, M10 11, M12 13.5).
- count: 같은 부품 여러 개. position/rotate: 배치(회전은 원점 기준 X→Y→Z 순서, 그다음 이동). 부품끼리 겹치지 않게 놓으세요.
조립(mates[]): a 부품이 기준, b 부품이 움직입니다. ref는 top|bottom|front|back|left|right(그 방향의 가장 바깥 평면) 또는
  cyl:largest | cyl:smallest | cyl:d=<지름> | cyl:d=<지름>#<k>(같은 지름 원통면 중 X,Y 순서로 k번째, 0부터).
  count로 복제된 부품의 이름은 '이름 1', '이름 2', ... 입니다. 축을 구멍에 끼우기 = concentric + 바닥/면 맞춤 coincident.
이전 설계서가 주어지면 요청을 반영한 '전체' 설계서를 다시 내세요(바뀌지 않은 부분도 포함).
reply: 무엇을 만들었는지 3~6줄 한국어 요약."""


def available(api_key: str | None) -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def design(text: str, previous: dict | None = None, api_key: str | None = None, templates: list | None = None, client=None) -> dict:
    """→ {"script": {...}, "reply": str}. 실패하면 DesignError(사용자에게 보여줄 한국어 메시지)."""
    try:
        import anthropic
    except ImportError as e:
        raise DesignError("Claude 연결 모듈이 설치되어 있지 않습니다") from e

    if client is None:
        client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    user = []
    if templates:
        brief = [{"name": t["name"], "params": {k: v.get("default") for k, v in (t.get("params") or {}).items()}} for t in templates[:30]]
        user.append("사용자 유형 모델(참고): " + json.dumps(brief, ensure_ascii=False))
    if previous:
        user.append("이전 설계서:\n" + json.dumps(previous, ensure_ascii=False))
    user.append("요청: " + text)
    kwargs = dict(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": "\n\n".join(user)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    try:
        try:
            # 안전 분류기가 거절하면 서버가 자동으로 다른 모델로 다시 시도한다(기본 켜 둠)
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        except anthropic.BadRequestError as e:
            if "fallback" not in str(e).lower():
                raise
            resp = client.messages.create(**kwargs)
    except anthropic.AuthenticationError as e:
        raise DesignError("Claude API 키가 올바르지 않습니다 — 채팅창의 설정에서 키를 다시 넣어 주세요") from e
    except anthropic.PermissionDeniedError as e:
        raise DesignError("이 API 키로는 Claude를 쓸 권한이 없습니다") from e
    except anthropic.RateLimitError as e:
        raise DesignError("Claude 사용량 한도에 걸렸습니다 — 잠시 뒤 다시 시도하세요") from e
    except anthropic.APIConnectionError as e:
        raise DesignError("인터넷에 연결할 수 없습니다 — '내장 해석기'로 바꿔서 쓰세요") from e
    except anthropic.APIStatusError as e:
        raise DesignError(f"Claude 오류({e.status_code}): {e.message}") from e

    if resp.stop_reason == "refusal":
        raise DesignError("Claude가 이 요청을 처리하지 않았습니다 — 설명을 바꿔 보세요")
    if resp.stop_reason == "max_tokens":
        raise DesignError("설계가 너무 커서 응답이 잘렸습니다 — 부품을 나눠서 요청해 주세요")
    texts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
    if not texts:
        raise DesignError("Claude가 설계서를 돌려주지 않았습니다")
    try:
        data = json.loads(texts[0])
    except ValueError as e:
        raise DesignError("Claude 응답을 해석하지 못했습니다") from e
    reply = data.pop("reply", "")
    return {"script": data, "reply": reply}
