"""서버 엔드포인트 함수를 HTTP 없이 직접 호출해서 검사한다(추가 테스트 패키지 불필요)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import server  # noqa: E402
from core import geometry as g  # noqa: E402


@pytest.fixture()
def st():
    server.drag_state.clear()
    return server.open_sample()


def _face(body, pred):
    shape = server.doc.body(body).shape
    for i in range(g.sub_map(shape, "face").Extent()):
        if pred(g.describe(shape, "face", i)):
            return i
    raise AssertionError("face not found")


def _drag(body, m):
    return server.DragReq(body=body, matrix=m)


def test_drag_respects_concentric_mate(st):
    base, pin = [b["id"] for b in st["bodies"]]
    hole = _face(base, lambda d: d["type"] == "원통면" and abs(d["diameter"] - 10) < 1e-6)
    side = _face(pin, lambda d: d["type"] == "원통면" and abs(d["diameter"] - 9.8) < 1e-6)
    r = server.operation(server.Op(op="mate", kind="concentric", params={
        "ref": {"body": base, "kind": "face", "index": hole}, "mov": {"body": pin, "kind": "face", "index": side}}))
    assert r["mates"][0]["ok"]
    # 옆으로 끌면(축에 수직) 다시 축에 붙어 거의 안 움직이고, 축 방향(Z)으로 끌면 그대로 움직인다
    side_move = server.drag_preview(_drag(pin, [1, 0, 0, 20, 0, 1, 0, 0, 0, 0, 1, 0]))["moves"]
    assert abs(side_move.get(pin, [0] * 12)[3]) < 1e-6
    up = server.drag_preview(_drag(pin, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 15]))["moves"][pin]
    assert up[11] == pytest.approx(15)
    server.drag_commit(_drag(pin, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 15]))
    m = server.mass(pin)
    assert m["center"][0] == pytest.approx(40, abs=1e-6) and m["center"][1] == pytest.approx(25, abs=1e-6)
    with pytest.raises(g.GeometryError):  # 고정 부품은 끌 수 없다
        server.drag_preview(_drag(base, [1, 0, 0, 5, 0, 1, 0, 0, 0, 0, 1, 0]))


def test_sketch_and_section_endpoints(st):
    base = st["bodies"][0]["id"]
    top = _face(base, lambda d: d["type"] == "평면" and d["normal"] == [0, 0, 1] and abs(d["center"][2] - 12) < 1e-6)
    pl = server.sketch_plane(server.SketchPlaneReq(body=base, face=top))
    assert pl["reference"]["polys"]
    v0 = server.mass(base)["volume"]
    server.operation(server.Op(op="sketch_extrude", body=base, params={
        "plane": pl, "entities": [{"t": "rect", "x": 2, "y": 2, "w": 6, "h": 4}], "depth": 3, "mode": "boss"}))
    assert server.mass(base)["volume"] == pytest.approx(v0 + 72, rel=1e-6)
    sec = server.drawing_section(server.SectionReq(parent="top", orient="h", pos=25, label="A"))
    assert sec["name"] == "단면 A-A" and sec["hatch"] and sec["bbox"][3] > sec["bbox"][1]


def test_chat_local_builds_and_assembles(st, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SETTINGS_PATH", str(tmp_path / "s.json"))
    monkeypatch.setattr(server, "library", server.nlp_ko.Library(str(tmp_path / "t.json")))
    server.new_doc()
    r = server.chat(server.ChatReq(text="100x60x10 판에 지름 10 구멍 4개 그리고 지름 10 길이 30 핀 4개를 구멍에 조립", engine="local"))
    assert r["engine"] == "local" and len(r["bodies"]) == 5
    s = r["state"]
    assert len(s["mates"]) == 8 and all(m["ok"] for m in s["mates"])
    assert s["history"][-1]["kind"] == "chat"
    # 두 번째 대화는 추가, '새로 만들'이면 이전 채팅 결과를 지우고 새로
    r2 = server.chat(server.ChatReq(text="지름 20 길이 50 축", engine="local"))
    assert len(r2["state"]["bodies"]) == 6
    r3 = server.chat(server.ChatReq(text="새로 만들어줘: 외경 120 내경 40 두께 12 플랜지", engine="local"))
    assert [b["name"] for b in r3["state"]["bodies"]] == ["플랜지"]
    # 채팅 결과를 유형 모델로 저장 → 이름만으로 다시 만들기
    server.template_from_chat(server.TemplateFromChatReq(name="내 플랜지"))
    names = [t["name"] for t in server.get_templates()]
    assert "내 플랜지" in names
    r4 = server.chat(server.ChatReq(text="외경 150 내 플랜지", engine="local"))
    assert any(b["name"] == "내 플랜지" for b in r4["state"]["bodies"])


def test_chat_claude_needs_key(st, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SETTINGS_PATH", str(tmp_path / "s.json"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(g.GeometryError) as e:
        server.chat(server.ChatReq(text="판", engine="claude"))
    assert "API 키" in str(e.value)
    s = server.set_settings(server.SettingsReq(engine="auto", anthropic_api_key="sk-ant-test-1234567890"))
    assert s["has_key"] and s["key_hint"].startswith("sk-ant-") and "1234567890" not in s["key_hint"][:10]
    s = server.set_settings(server.SettingsReq(anthropic_api_key=""))
    assert not s["has_key"]


def test_bundle_export_zip(st):
    import io
    import zipfile
    ids = [b["id"] for b in st["bodies"]]
    d = server.make_drawing(server.DrawReq(bodies=[ids[0]]))
    prims = [{"t": "line", "p": [10, 10, 100, 10], "s": "thick"}, {"t": "text", "x": 50, "y": 50, "str": "도면", "h": 3.5, "s": "thin"}]
    resp = server.export_bundle(server.BundleReq(parts=[server.BundlePart(body=ids[0], sheet=d["sheet"], prims=prims),
                                                        server.BundlePart(body=ids[1])]))
    z = zipfile.ZipFile(io.BytesIO(resp.body))
    names = set(z.namelist())
    assert {"베이스 브래킷/베이스 브래킷.step", "베이스 브래킷/베이스 브래킷.stl", "베이스 브래킷/베이스 브래킷_도면.pdf",
            "베이스 브래킷/베이스 브래킷_도면.dxf", "가이드 핀/가이드 핀.step", "가이드 핀/가이드 핀.stl", "조립품.step", "설명.txt"} <= names
    assert z.read("베이스 브래킷/베이스 브래킷_도면.pdf")[:4] == b"%PDF"
