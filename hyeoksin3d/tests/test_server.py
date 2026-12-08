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


def test_vibe_loop_with_fake_claude(st, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SETTINGS_PATH", str(tmp_path / "s.json"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    server.new_doc()
    calls = []
    good = {"parts": [{"name": "브래킷", "base": {"type": "box", "x": 60, "y": 40, "z": 8},
                       "features": [{"type": "add", "shape": {"type": "box", "x": 8, "y": 40, "z": 40}, "at": [0, 0, 8]}]}], "mates": []}
    bad = {"parts": [{"name": "브래킷", "base": {"type": "torus", "d": 5, "t": 9}}], "mates": []}
    fixed = {"parts": [dict(good["parts"][0], features=good["parts"][0]["features"] + [{"type": "hole", "face": "top", "x": 35, "y": 20, "d": 9}])], "mates": []}

    def fake(stage, intent, **kw):
        calls.append((stage, kw.get("error"), len(kw.get("images") or []), list(kw.get("feedback") or [])))
        if stage == "create":
            return {"verdict": "fix", "issues": [], "reply": "그렸습니다", "script": bad}
        if stage == "error":
            assert "토러스" in kw["error"]
            return {"verdict": "fix", "issues": [], "reply": "고쳤습니다", "script": good}
        if stage == "review":
            assert kw["metrics"]["parts"][0]["size"] == [60.0, 40.0, 48.0]
            return {"verdict": "ok", "issues": [], "reply": "요청대로입니다", "script": good}
        return {"verdict": "fix", "issues": ["구멍 추가"], "reply": "구멍을 넣었습니다", "script": fixed}

    monkeypatch.setattr(server.ai, "vibe", fake)
    r = server.vibe_start(server.VibeStartReq(text="L자 브래킷 그려줘"))
    assert [c[0] for c in calls] == ["create", "error"] and r["issues"] and len(r["bodies"]) == 1
    img = [server.VibeImage(view="등각", data="aGVsbG8=")]
    r = server.vibe_review(server.VibeReviewReq(images=img))
    assert r["verdict"] == "ok" and not r["changed"] and calls[-1][2] == 1
    r = server.vibe_feedback(server.VibeFeedbackReq(kind="improve", text="윗면에 M8 구멍 하나", images=img))
    assert calls[-1][3] == ["보완: 윗면에 M8 구멍 하나"] and r["round"] == 2
    assert len(r["state"]["bodies"]) == 1  # 이전 결과는 바뀐 것으로 교체
    assert server.vibe_accept()["ok"]
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(g.GeometryError):
        server.vibe_start(server.VibeStartReq(text="판"))


def test_phone_access_gate(tmp_path, monkeypatch):
    """폰 연결: 꺼져 있으면 LAN 요청 거부, 켜면 PIN 로그인한 기기만, 키 설정은 PC에서만."""
    import asyncio
    import json as _json
    monkeypatch.setattr(server, "SETTINGS_PATH", str(tmp_path / "s.json"))
    monkeypatch.setattr(server.phone_server, "start", lambda port: None)
    monkeypatch.setattr(server.phone_server, "stop", lambda: None)
    monkeypatch.setattr(server, "phone_guard", server.phone.Guard())

    def call(method, path, client="192.168.0.23", body=None, cookie=None):
        sent = {}
        headers = [(b"content-type", b"application/json")]
        if cookie:
            headers.append((b"cookie", f"{server.PHONE_COOKIE}={cookie}".encode()))
        raw = _json.dumps(body or {}).encode()
        scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
                 "headers": headers, "client": (client, 5000), "server": ("127.0.0.1", 8770), "scheme": "http",
                 "http_version": "1.1", "root_path": ""}

        async def receive():
            return {"type": "http.request", "body": raw, "more_body": False}

        async def send(msg):
            if msg["type"] == "http.response.start":
                sent["status"] = msg["status"]
                sent["headers"] = {k.decode(): v.decode() for k, v in msg["headers"]}
            elif msg["type"] == "http.response.body":
                sent["body"] = sent.get("body", b"") + msg.get("body", b"")

        asyncio.run(server.app(scope, receive, send))
        return sent

    assert call("GET", "/api/state")["status"] == 403                       # 꺼져 있음
    assert call("GET", "/api/state", client="127.0.0.1")["status"] == 200   # PC는 항상
    info = server.set_phone(server.PhoneReq(enabled=True))
    assert info["enabled"] and len(info["pin"]) == 6
    assert call("GET", "/api/state")["status"] == 401
    assert call("GET", "/")["status"] == 303
    assert call("GET", "/phone/login")["status"] == 200
    bad = call("POST", "/api/phone/login", body={"pin": "x"})
    assert bad["status"] == 401
    ok = call("POST", "/api/phone/login", body={"pin": info["pin"]})
    assert ok["status"] == 200 and server.PHONE_COOKIE in ok["headers"]["set-cookie"]
    tok = server._load_settings()["phone_token"]
    assert call("GET", "/api/state", cookie=tok)["status"] == 200
    assert call("POST", "/api/settings", cookie=tok, body={"anthropic_api_key": "sk-evil"})["status"] == 403
    assert call("GET", "/api/phone", cookie=tok)["status"] == 403
    assert _json.loads(call("GET", "/api/settings", cookie=tok)["body"])["remote"] is True
    # PIN을 바꾸면 기존 폰 토큰은 끊긴다
    server.set_phone(server.PhoneReq(new_pin=True))
    assert call("GET", "/api/state", cookie=tok)["status"] == 401
    # 5번 틀리면 잠금
    for _ in range(5):
        call("POST", "/api/phone/login", client="192.168.0.99", body={"pin": "000000x"})
    assert call("POST", "/api/phone/login", client="192.168.0.99", body={"pin": server._load_settings()["phone_pin"]})["status"] == 429


def test_phone_server_real_socket(tmp_path):
    """실제로 LAN 포트를 열고 UDP 발견에 응답하는지."""
    import json as _json
    import socket
    import urllib.request
    from fastapi import FastAPI
    mini = FastAPI()

    @mini.get("/ping")
    def ping():
        return {"ok": 1}

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    ps = server.phone.PhoneServer(mini, "테스트")
    ps.start(port)
    try:
        assert ps.running, ps.error
        assert _json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=5).read()) == {"ok": 1}
        if ps.udp:
            u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            u.settimeout(3)
            u.sendto(b"HYEOKSIN3D?", ("127.0.0.1", port + 1))
            data, _ = u.recvfrom(512)
            assert _json.loads(data)["port"] == port
    finally:
        ps.stop()
    assert not ps.running
