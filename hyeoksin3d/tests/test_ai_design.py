"""채팅 설계: 내장 해석기 + Claude 연결(가짜 서버로 요청·응답 형식만 검사, 실제 호출 없음)."""
import json
import os
import sys

import httpx2 as httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core import ai, assembly, design, geometry as g, nlp_ko  # noqa: E402


def _apply(built):
    shapes = {i: p["shape"] for i, p in enumerate(built["parts"])}
    names = {p["name"]: i for i, p in enumerate(built["parts"])}
    mates = []
    for k, m in enumerate(built["mates"]):
        ia, ib = names[m["a"]["part"]], names[m["b"]["part"]]
        ka, fa = design.resolve_ref(shapes[ia], m["a"]["ref"])
        kb, fb = design.resolve_ref(shapes[ib], m["b"]["ref"])
        mates.append({"id": k, "type": m["type"], "aligned": m.get("aligned", False), "offset": m.get("offset", 0),
                      "ref": {"body": ia, "kind": ka, "index": fa}, "mov": {"body": ib, "kind": kb, "index": fb}})
    res = assembly.solve(mates, shapes, {0})
    return shapes, res


def test_korean_plate_with_bolt_holes_and_fillet():
    r = nlp_ko.parse("가로 100 세로 60 두께 10 판에 M6 구멍 4개, 모서리 R5")
    part = design.build(r["script"])["parts"][0]
    m = g.mass_properties(part["shape"])
    import math
    plate = 6000 - (100 - math.pi * 25) * 10 * 4 / 4 * 4 / 4  # 모서리 R5 4곳
    assert m["size"] == pytest.approx([100, 60, 10], abs=1e-6)
    holes = [g.describe(part["shape"], "face", i) for i in range(g.sub_map(part["shape"], "face").Extent())]
    assert sum(1 for d in holes if d["type"] == "원통면" and abs(d["diameter"] - 6.6) < 1e-6) == 4
    assert m["volume"] < 60000 and plate


def test_korean_assembly_pins_into_holes():
    r = nlp_ko.parse("100x60x10 판에 지름 10 구멍 4개 그리고 지름 10 길이 30 핀 4개를 구멍에 조립")
    built = design.build(r["script"])
    assert len(built["parts"]) == 5 and len(built["mates"]) == 8
    shapes, res = _apply(built)
    assert max(res.values()) < 1e-6
    centers = sorted(tuple(round(v, 3) for v in g.mass_properties(shapes[i])["center"][:2]) for i in range(1, 5))
    assert centers == [(15, 15), (15, 45), (85, 15), (85, 45)]
    assert not assembly.interference([(i, str(i), s) for i, s in shapes.items()])


def test_flange_template_and_user_template(tmp_path):
    lib = nlp_ko.Library(str(tmp_path / "t.json"))
    r = nlp_ko.parse("외경 120 내경 40 두께 12 플랜지 볼트 6개 피치원 90", lib)
    part = design.build(r["script"])["parts"][0]
    cyl = [g.describe(part["shape"], "face", i) for i in range(g.sub_map(part["shape"], "face").Extent())]
    assert sum(1 for d in cyl if d["type"] == "원통면" and abs(d["diameter"] - 11) < 1e-6) == 6
    # 사용자 유형: '모터 받침' = 판 + 중앙 구멍, 매개변수 가로·세로·높이
    tpl = nlp_ko.template_from_part("모터 받침", {"base": {"type": "box", "x": 80, "y": 50, "z": 8},
                                                  "features": [{"type": "hole", "face": "top", "x": "=가로/2", "y": "=세로/2", "d": 22}]})
    lib.save(tpl)
    lib2 = nlp_ko.Library(str(tmp_path / "t.json"))
    r = nlp_ko.parse("가로 120 세로 70 높이 10 모터 받침", lib2)
    p2 = design.build(r["script"])["parts"][0]
    assert g.mass_properties(p2["shape"])["size"] == pytest.approx([120, 70, 10], abs=1e-6)
    hole = [d for d in (g.describe(p2["shape"], "face", i) for i in range(g.sub_map(p2["shape"], "face").Extent())) if d["type"] == "원통면"][0]
    assert hole["axis_point"][:2] == pytest.approx([60, 35], abs=1e-6)
    with pytest.raises(design.DesignError):
        nlp_ko.validate_template({"name": "나쁜", "params": {}, "script": {"base": {"type": "box", "x": "=__import__('os')", "y": 1, "z": 1}}})


def test_unknown_sentence_gives_help():
    with pytest.raises(design.DesignError) as e:
        nlp_ko.parse("오늘 날씨 어때")
    assert "예:" in str(e.value)


def test_claude_request_shape_and_parsing():
    seen = {}
    script = {"reply": "판을 만들었습니다", "parts": [{"name": "판", "base": {"type": "box", "x": 50, "y": 40, "z": 5},
              "features": [{"type": "hole", "face": "top", "x": 25, "y": 20, "d": 8}]}], "mates": []}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["beta"] = request.headers.get("anthropic-beta", "")
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": ai.MODEL,
            "content": [{"type": "text", "text": json.dumps(script, ensure_ascii=False)}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 10}})

    import anthropic
    client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)), max_retries=0)
    out = ai.design("가로 50 세로 40 두께 5 판에 지름 8 구멍", client=client)
    assert seen["body"]["model"] == "claude-opus-5-5"
    assert seen["body"]["output_config"]["format"]["type"] == "json_schema"
    assert seen["body"]["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in seen["beta"]
    assert out["reply"] == "판을 만들었습니다"
    built = design.build(out["script"])
    assert g.mass_properties(built["parts"][0]["shape"])["volume"] < 50 * 40 * 5


def test_claude_refusal_and_auth_errors():
    import anthropic

    def refuse(request):
        return httpx.Response(200, json={"id": "m", "type": "message", "role": "assistant", "model": ai.MODEL, "content": [],
                                         "stop_reason": "refusal", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 0}})

    def unauthorized(request):
        return httpx.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})

    for h, word in ((refuse, "처리하지 않았습니다"), (unauthorized, "API 키")):
        c = anthropic.Anthropic(api_key="x", http_client=httpx.Client(transport=httpx.MockTransport(h)), max_retries=0)
        with pytest.raises(design.DesignError) as e:
            ai.design("판", client=c)
        assert word in str(e.value)
