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
        "type": {"type": "string", "enum": ["box", "cylinder", "tube", "profile", "revolve", "cone", "sphere", "torus"]},
        "x": _NUM, "y": _NUM, "z": _NUM, "d": _NUM, "h": _NUM, "od": _NUM, "id": _NUM, "angle": _NUM,
        "d1": _NUM, "d2": _NUM, "t": _NUM,
        "plane": {"type": "string", "enum": ["xy", "xz", "yz"]},
        "axis": {"type": "string", "enum": ["x", "y"]},
        "entities": {"type": "array", "items": _ENTITY},
    },
    "required": ["type"], "additionalProperties": False,
}
_FEATURE = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["hole", "hole_grid", "hole_circle", "pocket", "boss", "fillet", "chamfer", "shell", "add", "cut"]},
        "shape": _BASE, "at": _XYZ, "rotate": _XYZ,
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
  profile{plane:"xy"|"xz"|"yz", entities, h}(닫힌 단면을 h만큼 돌출), revolve{plane:"xz", entities, axis:"y", angle}(XZ 평면의 반단면을 Z축(스케치 Y축) 둘레로 회전; 단면은 x>=0 쪽에만),
  cone{d1,d2,h}(바닥 지름 d1, 윗면 지름 d2), sphere{d}(중심이 원점), torus{d,t}(XY 평면의 중심원 지름 d, 관 지름 t).
  entities: line{p:[x1,y1,x2,y2]}, arc{c:[x,y], r, a0, a1}(반시계, 도), circle{c,r}, rect{x,y,w,h}. 윤곽은 끝점이 정확히 이어져 닫혀야 합니다.
- features(순서는 엔진이 정리): hole{face,x,y,d,depth(0=관통)}, hole_grid{face,nx,ny,mx,my,d,depth}(가장자리에서 mx,my 떨어진 격자),
  hole_circle{face,cx,cy,pcd,n,d,start}, pocket{face,x,y,w,l,depth}, boss{face,x,y,d,h}, fillet{edges,r}, chamfer{edges,c}, shell{open,t},
  add{shape, at, rotate} / cut{shape, at, rotate}: shape(base와 같은 형식)을 부품 좌표계에서 rotate(원점 기준 X→Y→Z) 후 at만큼 옮겨 더하거나 뺀다.
  add/cut은 적은 순서대로 먼저 실행되고, 그 뒤에 구멍류 → 필렛·챔퍼 → 쉘 순서로 실행된다. add 형상은 본체와 닿거나 겹쳐야 한다(떨어지면 실패).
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


# ====================================================================== 바이브 설계
# Claude가 직접 형상을 '그리고'(설계서), 엔진이 만든 결과를 화면 사진·측정값으로 다시 보며 스스로 고친다.
# 사용자는 결과를 보고 '맞아요 / 아니에요 / 보완할게요'만 말하면 된다.

VIBE_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "verdict": {"type": "string", "enum": ["ok", "fix"]},
        "issues": {"type": "array", "items": {"type": "string"}},
        "parts": SCHEMA["properties"]["parts"],
        "mates": SCHEMA["properties"]["mates"],
    },
    "required": ["reply", "verdict", "issues", "parts", "mates"],
    "additionalProperties": False,
}

VIBE_SYSTEM = SYSTEM + """

[바이브 설계 모드]
당신이 직접 형상을 그리는 설계자입니다. 사용자는 그림을 그리지 않고 결과를 보고 '맞다/아니다/보완'만 말합니다.
- 기본 형상 + add/cut을 조합하면 거의 모든 기계 부품을 그릴 수 있습니다. 실제 제품처럼 비율·두께·여유를 갖추고,
  보이지 않는 곳(벽 두께, 체결 구멍, 모따기)까지 설계 관례대로 넣으세요. 너무 단순하게 끝내지 마세요.
- 여러 부품이면 조립 위치(position/rotate)와 mates로 실제로 맞물리게 하세요. 부품끼리 부피가 겹치면 안 됩니다(끼워맞춤 구멍은 지름을 맞추세요).
- 단계별 지시:
  · create: 요청을 설계서로 만듭니다. verdict="fix", issues=[] 로 두세요.
  · review: 엔진이 만든 결과의 화면 사진(등각·정면·윗면·우측면)과 측정값을 보고 요청과 비교합니다.
    요청대로면 verdict="ok"(parts·mates는 받은 설계서 그대로). 틀린 곳이 있으면 verdict="fix", issues에 무엇이 틀렸는지 한국어로 짧게,
    parts·mates에 고친 '전체' 설계서를 넣으세요. 사소한 미관 차이로 계속 고치지는 마세요.
  · feedback: 사용자의 말(맞다/아니다/보완 내용)을 반영해 고친 전체 설계서를 냅니다. verdict="fix".
  · error: 엔진이 설계서를 만들다 실패했습니다. 오류를 보고 실패하지 않도록 고친 전체 설계서를 냅니다. verdict="fix".
- reply: 사용자에게 보여 줄 2~6줄 한국어. 무엇을 그렸는지/무엇을 고쳤는지, 가정한 치수."""


def _client(api_key, client):
    import anthropic
    if client is not None:
        return client
    return anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()


def _stream_json(client, *, system, content, schema, effort="high", max_tokens=32000):
    """구조화 출력 요청(긴 출력이라 스트리밍) → dict. 오류는 DesignError(한국어)."""
    import anthropic
    kwargs = dict(model=MODEL, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": content}],
                  output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
    try:
        try:
            with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs) as st:
                resp = st.get_final_message()
        except anthropic.BadRequestError as e:
            if "fallback" not in str(e).lower():
                raise
            with client.messages.stream(**kwargs) as st:
                resp = st.get_final_message()
    except anthropic.AuthenticationError as e:
        raise DesignError("Claude API 키가 올바르지 않습니다 — 채팅창의 설정에서 키를 다시 넣어 주세요") from e
    except anthropic.PermissionDeniedError as e:
        raise DesignError("이 API 키로는 Claude를 쓸 권한이 없습니다") from e
    except anthropic.RateLimitError as e:
        raise DesignError("Claude 사용량 한도에 걸렸습니다 — 잠시 뒤 다시 시도하세요") from e
    except anthropic.APIConnectionError as e:
        raise DesignError("인터넷에 연결할 수 없습니다 — 바이브 설계는 인터넷이 필요합니다") from e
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
        return json.loads(texts[-1])
    except ValueError as e:
        raise DesignError("Claude 응답을 해석하지 못했습니다") from e


def vibe(stage: str, intent: str, *, script: dict | None = None, images: list | None = None, metrics: dict | None = None,
         feedback: list | None = None, error: str | None = None, api_key: str | None = None,
         templates: list | None = None, client=None) -> dict:
    """stage: create | review | feedback | error → {"verdict", "issues", "reply", "script"}"""
    try:
        import anthropic  # noqa: F401
    except ImportError as e:
        raise DesignError("Claude 연결 모듈이 설치되어 있지 않습니다") from e
    content: list = []
    text = [f"단계: {stage}", f"사용자의 원래 요청: {intent}"]
    if feedback:
        text.append("사용자 피드백 기록(오래된 것부터):\n" + "\n".join(f"- {f}" for f in feedback))
    if templates:
        brief = [{"name": t["name"], "params": {k: v.get("default") for k, v in (t.get("params") or {}).items()}} for t in templates[:30]]
        text.append("사용자 유형 모델(참고): " + json.dumps(brief, ensure_ascii=False))
    if script:
        text.append("현재 설계서:\n" + json.dumps(script, ensure_ascii=False))
    if metrics:
        text.append("엔진 측정값(mm, mm³):\n" + json.dumps(metrics, ensure_ascii=False))
    if error:
        text.append("엔진 오류: " + error)
    content.append({"type": "text", "text": "\n\n".join(text)})
    for im in (images or [])[:6]:
        content.append({"type": "text", "text": f"[화면: {im.get('view', '')}]"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": im.get("media_type", "image/jpeg"), "data": im["data"]}})
    content.append({"type": "text", "text": {
        "create": "요청대로 설계서를 만드세요.",
        "review": "사진과 측정값이 요청과 맞는지 꼼꼼히 확인하세요(형상, 치수, 구멍 수·위치, 조립 상태, 겹침).",
        "feedback": "마지막 사용자 피드백을 반영해 고친 전체 설계서를 내세요.",
        "error": "오류가 나지 않도록 고친 전체 설계서를 내세요.",
    }.get(stage, "")})
    data = _stream_json(_client(api_key, client), system=VIBE_SYSTEM, content=content, schema=VIBE_SCHEMA)
    return {"verdict": data.get("verdict", "fix"), "issues": data.get("issues") or [], "reply": data.get("reply", ""),
            "script": {"parts": data.get("parts") or [], "mates": data.get("mates") or []}}
