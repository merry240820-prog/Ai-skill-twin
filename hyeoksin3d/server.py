"""혁신3D 로컬 서버.

`python server.py` 를 실행하면 브라우저(가능하면 앱 창 모드)로 http://127.0.0.1:8765 가 열린다.
서버는 127.0.0.1 에만 열린다. 설정에서 '폰 연결'을 켰을 때만 같은 Wi-Fi의 폰 앱이 PIN으로 로그인해 접속할 수 있다.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from collections import OrderedDict
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import geometry as g  # noqa: E402
from core import stepio  # noqa: E402
from core import ai, assembly, design, drawing, fea, import2d, nlp_ko, phone, sketch  # noqa: E402
from core.document import PALETTE, Body  # noqa: E402
from core.geometry import make_compound  # noqa: E402
from core.document import Document  # noqa: E402

APP_NAME = "혁신3D"
VERSION = "0.8.1"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("HYEOKSIN3D_DATA") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share"), "Hyeoksin3D")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
library = nlp_ko.Library(os.path.join(DATA_DIR, "templates.json"))
chat_state: dict = {"script": None, "bodies": []}  # 마지막 채팅 설계서와 그것으로 만든 바디들
app = FastAPI(title=APP_NAME, version=VERSION)
doc = Document()
doc.new()
lock = threading.Lock()  # OCCT 작업은 한 번에 하나씩
mesh_cache: OrderedDict = OrderedDict()  # (body id, rev, quality) -> 메시


# ---------------------------------------------------------------- 폰 연결: PC 밖에서 온 요청은 PIN 로그인한 기기만
phone_guard = phone.Guard()
PHONE_COOKIE = "h3d_phone"
PC_ONLY = ("/api/phone", "/api/settings")  # API 키·폰 연결 설정은 PC 화면에서만 바꾼다


@app.middleware("http")
async def _phone_gate(request: Request, call_next):
    host = request.client.host if request.client else None
    if phone.is_local(host):
        return await call_next(request)
    s = _load_settings()
    if not s.get("phone_enabled"):
        return JSONResponse({"error": "PC에서 폰 연결이 꺼져 있습니다"}, status_code=403)
    path = request.url.path
    if path in ("/phone/login", "/api/phone/login"):
        return await call_next(request)
    tok = request.cookies.get(PHONE_COOKIE) or request.headers.get("x-hyeoksin3d-token")
    if not tok or not s.get("phone_token") or not secrets_equal(tok, s["phone_token"]):
        if path == "/" or path.endswith(".html"):
            return RedirectResponse("/phone/login", status_code=303)
        return JSONResponse({"error": "PIN으로 다시 로그인해 주세요"}, status_code=401)
    if request.method != "GET" and any(path.startswith(p) for p in PC_ONLY):
        return JSONResponse({"error": "이 설정은 PC 화면에서만 바꿀 수 있습니다"}, status_code=403)
    if path == "/api/phone":
        return JSONResponse({"error": "PC 화면에서만 볼 수 있습니다"}, status_code=403)
    return await call_next(request)


def secrets_equal(a: str, b: str) -> bool:
    import hmac
    return hmac.compare_digest(a.encode(), b.encode())


@app.exception_handler(g.GeometryError)
def _geom_error(_, exc: g.GeometryError):
    return JSONResponse({"error": str(exc)}, status_code=400)


def state() -> dict:
    done, redo = doc.timeline()
    return {
        "app": APP_NAME, "version": VERSION,
        "name": doc.name, "revision": doc.revision,
        "history": done, "redo": redo,
        "bodies": [{"id": b.id, "rev": b.rev, "name": b.name, "color": b.color, "visible": b.visible, "fixed": b.fixed}
                   for b in doc.bodies],
        "mates": doc.mate_list(),
    }


# ---------------------------------------------------------------- 조회
@app.get("/api/state")
def get_state():
    return state()


@app.get("/api/mesh/{body_id}")
def get_mesh(body_id: int, quality: float = 1.0, rev: int = 0):
    with lock:
        b = doc.body(body_id)
        if rev and rev != b.rev:
            raise HTTPException(409, "형상이 바뀌었습니다 — 다시 불러오세요")
        key = (b.id, b.rev, quality)
        if key not in mesh_cache:
            mesh_cache[key] = g.tessellate(b.shape, quality)
            while len(mesh_cache) > 64:
                mesh_cache.popitem(last=False)
        mesh_cache.move_to_end(key)
        return JSONResponse(mesh_cache[key], headers={"Cache-Control": "private, max-age=31536000, immutable"})


# ---------------------------------------------------------------- 파일
async def _save_upload(file: UploadFile) -> str:
    name = file.filename or "model.step"
    if not name.lower().endswith((".step", ".stp")):
        raise g.GeometryError("STEP(.step, .stp) 파일만 열 수 있습니다")
    fd, path = tempfile.mkstemp(suffix=".step")
    with os.fdopen(fd, "wb") as f:
        f.write(await file.read())
    return path


@app.post("/api/open")
async def open_file(file: UploadFile = File(...)):
    path = await _save_upload(file)
    try:
        with lock:
            chat_state.update(script=None, bodies=[])
            vibe_state.update(intent='', script=None, feedback=[], bodies=[], round=0)
            doc.open_step(path, file.filename)
    finally:
        os.remove(path)
    return state()


@app.post("/api/import")
async def import_file(file: UploadFile = File(...)):
    path = await _save_upload(file)
    try:
        with lock:
            doc.import_step(path, file.filename)
    finally:
        os.remove(path)
    return state()


@app.post("/api/sample")
def open_sample():
    with lock:
        chat_state.update(script=None, bodies=[])
        vibe_state.update(intent='', script=None, feedback=[], bodies=[], round=0)
        doc.open_step(os.path.join(HERE, "samples", "bracket.step"), "bracket.step")
    return state()


@app.post("/api/import2d")
async def import_2d(file: UploadFile = File(...), skip_aux: bool = True):
    """2D 도면(DXF) → 스케치 엔티티(mm). 화면에서 스케치로 열어 돌출/회전으로 3D를 만든다."""
    name = file.filename or "drawing.dxf"
    if not name.lower().endswith(".dxf"):
        if name.lower().endswith(".dwg"):
            raise g.GeometryError("DWG는 바로 읽을 수 없습니다 — AutoCAD 등에서 '다른 이름으로 저장 → DXF'로 바꿔 주세요")
        raise g.GeometryError("2D 도면은 DXF(.dxf) 파일만 불러올 수 있습니다")
    fd, path = tempfile.mkstemp(suffix=".dxf")
    with os.fdopen(fd, "wb") as f:
        f.write(await file.read())
    try:
        r = import2d.read_dxf(path, skip_aux)
    finally:
        os.remove(path)
    r["name"] = name
    return r


@app.post("/api/new")
def new_doc():
    with lock:
        chat_state.update(script=None, bodies=[])
        vibe_state.update(intent='', script=None, feedback=[], bodies=[], round=0)
        doc.new()
    return state()


def _out_name(ext: str) -> str:
    stem = doc.name.rsplit(".", 1)[0] if doc.name != "새 문서" else "model"
    return f"{stem}_edited.{ext}"


def _download(data: bytes, name: str, mime: str):
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


def _tmp_export(fn, suffix):
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    try:
        fn(path)
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.remove(path)


@app.get("/api/export/step")
def export_step(visible_only: bool = False):
    parts = doc.parts(visible_only)
    if not parts:
        raise g.GeometryError("저장할 바디가 없습니다")
    with lock:
        data = _tmp_export(lambda p: stepio.write_step(parts, p), ".step")
    return _download(data, _out_name("step"), "application/step")


@app.get("/api/export/stl")
def export_stl():
    if not doc.bodies:
        raise g.GeometryError("저장할 바디가 없습니다")
    with lock:
        data = _tmp_export(lambda p: g.write_stl([b.shape for b in doc.bodies], p), ".stl")
    return _download(data, _out_name("stl"), "model/stl")


# ---------------------------------------------------------------- 측정
class Pick(BaseModel):
    body: int
    kind: str  # face | edge | vertex
    index: int


class MeasureReq(BaseModel):
    picks: list[Pick]


@app.post("/api/measure")
def measure(req: MeasureReq):
    with lock:
        if len(req.picks) == 1:
            p = req.picks[0]
            return {"single": g.describe(doc.body(p.body).shape, p.kind, p.index)}
        if len(req.picks) == 2:
            a, b = req.picks
            return {
                "a": g.describe(doc.body(a.body).shape, a.kind, a.index),
                "b": g.describe(doc.body(b.body).shape, b.kind, b.index),
                "pair": g.measure(doc.body(a.body).shape, a.kind, a.index,
                                  doc.body(b.body).shape, b.kind, b.index),
            }
    raise g.GeometryError("요소를 1~2개 선택하세요")


@app.get("/api/mass/{body_id}")
def mass(body_id: int, density: float = 7.85):
    """density 단위는 g/cm³."""
    with lock:
        return g.mass_properties(doc.body(body_id).shape, density * 1e-3)


# ---------------------------------------------------------------- 어셈블리 · 시뮬레이션
@app.get("/api/interference")
def interference():
    with lock:
        bodies = [(b.id, b.name, b.shape) for b in doc.bodies if b.visible]
    return {"hits": assembly.interference(bodies)}


@app.get("/api/materials")
def materials():
    return [{"key": k, "name": v[0], "E": v[1], "nu": v[2], "yield": v[3], "density": v[4]} for k, v in fea.MATERIALS.items()]


class SimReq(BaseModel):
    body: int
    fixed: list[int]
    loads: list[dict]
    material: dict
    density: str = "normal"


@app.post("/api/sim/static")
def simulate(req: SimReq):
    with lock:
        b = doc.body(req.body)
        shape, rev = b.shape, b.rev
    result = fea.static_analysis(shape, req.fixed, req.loads, req.material, req.density)  # 무거운 계산은 잠금 밖에서
    result["body"], result["rev"] = req.body, rev
    return result


# ---------------------------------------------------------------- 도면
class DrawReq(BaseModel):
    bodies: list[int] | None = None  # 비우면 보이는 바디 전부(조립도)
    sheet: str = "A3"
    scale: list[int] | None = None  # [분자, 분모], 비우면 자동
    views: list[str] = ["front", "top", "right", "iso"]
    hidden: bool = True


@app.post("/api/drawing")
def make_drawing(req: DrawReq):
    with lock:
        bodies = [b for b in doc.bodies if (b.id in req.bodies if req.bodies else b.visible)]
        if not bodies:
            raise g.GeometryError("도면으로 만들 바디가 없습니다")
        shape = bodies[0].shape if len(bodies) == 1 else make_compound([b.shape for b in bodies])
        names = [b.name for b in bodies]
    d = drawing.make_drawing(shape, req.sheet, tuple(req.scale) if req.scale else None, tuple(req.views), req.hidden)
    d["part"] = names[0] if len(names) == 1 else f"{doc.name.rsplit('.', 1)[0]} 조립도"
    d["date"] = drawing.today()
    return d


class SectionReq(BaseModel):
    bodies: list[int] | None = None
    parent: str
    orient: str  # 'h' | 'v'
    pos: float
    flip: bool = False
    spacing: float = 1.5  # 빗금 간격(모델 mm)
    label: str = "A"


@app.post("/api/drawing/section")
def drawing_section(req: SectionReq):
    with lock:
        bodies = [b for b in doc.bodies if (b.id in req.bodies if req.bodies else b.visible)]
        if not bodies:
            raise g.GeometryError("도면으로 만들 바디가 없습니다")
        shape = bodies[0].shape if len(bodies) == 1 else make_compound([b.shape for b in bodies])
    return drawing.section_view(shape, req.parent, req.orient, req.pos, req.flip, req.spacing, req.label)


class ExportReq(BaseModel):
    sheet: dict
    prims: list[dict]
    title: str = "drawing"


@app.post("/api/drawing/export/{fmt}")
def export_drawing(fmt: str, req: ExportReq):
    if fmt not in ("pdf", "dxf"):
        raise HTTPException(400, "pdf 또는 dxf")
    fn = drawing.export_pdf if fmt == "pdf" else drawing.export_dxf
    data = _tmp_export(lambda p: fn(req.model_dump(), p), "." + fmt)
    return _download(data, f"{req.title}.{fmt}", "application/pdf" if fmt == "pdf" else "image/vnd.dxf")


# ---------------------------------------------------------------- 스케치
class SketchPlaneReq(BaseModel):
    body: int | None = None
    face: int | None = None
    base: str | None = None  # 'xy' | 'xz' | 'yz'


@app.post("/api/sketch/plane")
def sketch_plane(req: SketchPlaneReq):
    with lock:
        if req.body is not None and req.face is not None:
            pl = sketch.plane_from_face(doc.body(req.body).shape, req.face)
            pl["body"] = req.body
            return pl
    return sketch.base_plane(req.base or "xy")


# ---------------------------------------------------------------- 부품 끌기(메이트를 지키며)
drag_state: dict = {}


def _trsf(m: list[float]):
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    t.SetValues(*m)  # 3×4 행 우선
    return t


def _mat(t) -> list[float]:
    return [t.Value(r, c) for r in (1, 2, 3) for c in (1, 2, 3, 4)]


class DragReq(BaseModel):
    body: int
    matrix: list[float]  # 끌기 시작 위치 기준 3×4 변환


def _drag_solve(req: DragReq):
    from OCP.TopLoc import TopLoc_Location
    start = drag_state.get("start")
    if not start or drag_state.get("body") != req.body or drag_state.get("rev") != doc.revision:
        start = {b.id: b.shape for b in doc.bodies}
        drag_state.update(start=start, body=req.body, rev=doc.revision)
    b = doc.body(req.body)
    if b.fixed:
        raise g.GeometryError(f"'{b.name}'은(는) 고정 부품입니다 — 고정을 해제하면 움직일 수 있습니다")
    shapes = dict(start)
    shapes[req.body] = start[req.body].Moved(TopLoc_Location(_trsf(req.matrix)))
    live = [m for m in doc.mates if m["ref"]["body"] in shapes and m["mov"]["body"] in shapes]
    if live:
        # 끄는 부품은 잠시 '기준'으로 두고 나머지를 맞춘 뒤, 끄는 부품 자신도 메이트에 맞춘다
        assembly.solve(live, shapes, {x.id for x in doc.bodies if x.fixed})
    out = {}
    for bid, sh in shapes.items():
        if sh is start[bid]:
            continue
        rel = sh.Location().Transformation().Multiplied(start[bid].Location().Transformation().Inverted())
        out[bid] = _mat(rel)
    return shapes, out


@app.post("/api/drag/preview")
def drag_preview(req: DragReq):
    with lock:
        _, out = _drag_solve(req)
    return {"moves": out}


@app.post("/api/drag/commit")
def drag_commit(req: DragReq):
    with lock:
        shapes, out = _drag_solve(req)
        for bid in out:
            doc.body(bid).set_shape(shapes[bid])
        drag_state.clear()
        doc.commit(f"부품 끌기 · {doc.body(req.body).name}", "move")
    return state()



# ---------------------------------------------------------------- 설정(채팅 엔진, Claude API 키)
def _load_settings() -> dict:
    import json
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_settings(s: dict):
    import json
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


phone_server = phone.PhoneServer(app, APP_NAME)


def _phone_info() -> dict:
    s = _load_settings()
    port = int(s.get("phone_port", 8770))
    return {"enabled": bool(s.get("phone_enabled")), "port": port, "pin": s.get("phone_pin", ""),
            "running": phone_server.running, "error": phone_server.error,
            "urls": [f"http://{ip}:{port}" for ip in phone.lan_ips()]}


def phone_autostart():
    """앱이 켜질 때 폰 연결이 켜져 있으면 바로 연다."""
    s = _load_settings()
    if s.get("phone_enabled"):
        phone_server.start(int(s.get("phone_port", 8770)))


@app.get("/api/phone")
def get_phone():
    return _phone_info()


class PhoneReq(BaseModel):
    enabled: bool | None = None
    new_pin: bool = False
    port: int | None = None


@app.post("/api/phone")
def set_phone(req: PhoneReq):
    s = _load_settings()
    if req.port is not None:
        if not 1024 <= req.port <= 65000:
            raise g.GeometryError("포트는 1024~65000 사이로 정하세요")
        s["phone_port"] = req.port
    if req.new_pin or not s.get("phone_pin"):
        # PIN을 바꾸면 이미 로그인한 폰도 모두 끊긴다
        s["phone_pin"], s["phone_token"] = phone.new_pin(), phone.new_token()
    if req.enabled is not None:
        s["phone_enabled"] = req.enabled
    _save_settings(s)
    if s.get("phone_enabled"):
        phone_server.start(int(s.get("phone_port", 8770)))
    else:
        phone_server.stop()
    return _phone_info()


class PhoneLoginReq(BaseModel):
    pin: str


@app.get("/phone/login")
def phone_login_page():
    return HTMLResponse(phone.LOGIN_HTML, headers={"Cache-Control": "no-store"})


@app.post("/api/phone/login")
def phone_login(req: PhoneLoginReq, request: Request):
    ip = request.client.host if request.client else "?"
    wait = phone_guard.locked(ip)
    if wait:
        return JSONResponse({"error": f"여러 번 틀려서 잠겼습니다 — {wait}초 뒤에 다시 하세요"}, status_code=429)
    s = _load_settings()
    if not s.get("phone_pin") or not secrets_equal((req.pin or "").strip(), s["phone_pin"]):
        phone_guard.fail(ip)
        return JSONResponse({"error": "PIN이 맞지 않습니다"}, status_code=401)
    phone_guard.ok(ip)
    r = JSONResponse({"ok": True})
    r.set_cookie(PHONE_COOKIE, s["phone_token"], max_age=60 * 60 * 24 * 30, httponly=True, samesite="strict")
    return r


@app.get("/api/settings")
def get_settings(request: Request = None):
    s = _load_settings()
    key = s.get("anthropic_api_key") or ""
    remote = bool(request and request.client and not phone.is_local(request.client.host))
    return {"engine": s.get("engine", "auto"), "has_key": bool(key or os.environ.get("ANTHROPIC_API_KEY")), "remote": remote,
            "key_hint": (key[:7] + "…" + key[-4:]) if len(key) > 12 else ""}


class SettingsReq(BaseModel):
    engine: str | None = None
    anthropic_api_key: str | None = None  # 빈 문자열이면 지운다


@app.post("/api/settings")
def set_settings(req: SettingsReq):
    s = _load_settings()
    if req.engine in ("auto", "local", "claude"):
        s["engine"] = req.engine
    if req.anthropic_api_key is not None:
        k = req.anthropic_api_key.strip()
        if k:
            s["anthropic_api_key"] = k
        else:
            s.pop("anthropic_api_key", None)
    _save_settings(s)
    return get_settings()


# ---------------------------------------------------------------- 채팅 설계
class ChatReq(BaseModel):
    text: str
    engine: str | None = None  # auto | local | claude
    new: bool = False  # 이전 채팅 결과를 지우고 새로


def _add_design(built: dict, replace_ids: list[int]) -> tuple[list[int], list[str]]:
    """설계서 결과를 문서에 바디·메이트로 넣는다(이전 채팅 결과는 지움)."""
    warnings = []
    for bid in replace_ids:
        if any(b.id == bid for b in doc.bodies):
            doc.bodies = [b for b in doc.bodies if b.id != bid]
            doc.mates = [m for m in doc.mates if bid not in (m["ref"]["body"], m["mov"]["body"])]
    ids, by_name = [], {}
    for i, p in enumerate(built["parts"]):
        b = Body(p["name"], p["shape"], p.get("color") or PALETTE[(len(doc.bodies) + i) % len(PALETTE)])
        doc.bodies.append(b)
        ids.append(b.id)
        by_name[p["name"]] = b
    if built["mates"] and ids:
        first = by_name[built["parts"][0]["name"]]
        first.fixed = True
    for m in built["mates"]:
        try:
            a, bb = by_name[m["a"]["part"]], by_name[m["b"]["part"]]
            ka, fa = design.resolve_ref(a.shape, m["a"]["ref"])
            kb, fb = design.resolve_ref(bb.shape, m["b"]["ref"])
            doc.mates.append({"id": next(doc._mate_ids), "type": m["type"], "offset": float(m.get("offset", 0) or 0),
                              "aligned": bool(m.get("aligned")), "ref": {"body": a.id, "kind": ka, "index": fa},
                              "mov": {"body": bb.id, "kind": kb, "index": fb}})
        except (KeyError, g.GeometryError) as e:
            warnings.append(f"메이트 하나를 건너뜀: {e}")
    return ids, warnings


@app.post("/api/chat")
def chat(req: ChatReq):
    text = (req.text or "").strip()
    if not text:
        raise g.GeometryError("설명을 입력하세요")
    settings = _load_settings()
    engine = req.engine or settings.get("engine", "auto")
    key = settings.get("anthropic_api_key") or None
    has_claude = bool(key or os.environ.get("ANTHROPIC_API_KEY"))
    fresh = req.new or any(w in text for w in ("새로 만들", "처음부터", "다시 만들", "새 설계"))
    if engine == "claude" or (engine == "auto" and has_claude):
        if not has_claude and engine == "claude":
            raise g.GeometryError("Claude를 쓰려면 채팅창 설정에서 API 키를 넣어 주세요(또는 '내장 해석기' 선택)")
        prev = None if fresh else chat_state["script"]
        out = ai.design(text, prev, key, library.all())
        used, notes, replace = "claude", [], (chat_state["bodies"] if prev or fresh else [])
    else:
        out = nlp_ko.parse(text, library)
        used, notes = "local", out.get("notes", [])
        replace = chat_state["bodies"] if fresh else []
    built = design.build(out["script"])  # 무거운 계산은 잠금 밖에서
    with lock:
        ids, warns = _add_design(built, replace)
        chat_state["script"] = out["script"] if used == "claude" or fresh or not chat_state["script"] else {
            "parts": (chat_state["script"]["parts"] + out["script"]["parts"]),
            "mates": (chat_state["script"].get("mates", []) + out["script"].get("mates", []))}
        chat_state["bodies"] = (ids if replace or used == "claude" else chat_state["bodies"] + ids)
        doc.commit(f"채팅 설계 · {text[:24]}", "chat")
        bad = [m for m in doc.mate_list() if not m["ok"]]
    if bad:
        warns.append(f"풀리지 않은 메이트 {len(bad)}개 — 메이트 목록에서 확인하세요")
    return {"state": state(), "reply": out["reply"], "notes": notes + warns, "engine": used,
            "bodies": ids, "script": out["script"]}


# ---------------------------------------------------------------- 바이브 설계 (Claude가 그리고 스스로 검토)
vibe_state: dict = {"intent": "", "script": None, "feedback": [], "bodies": [], "round": 0, "accepted": False}
VIBE_REPAIRS = 2  # 엔진 오류가 나면 Claude에게 고치게 하는 횟수


def _claude_key():
    settings = _load_settings()
    key = settings.get("anthropic_api_key") or None
    if not (key or os.environ.get("ANTHROPIC_API_KEY")):
        raise g.GeometryError("바이브 설계는 Claude API가 필요합니다 — 채팅창 ⚙ 설정에서 API 키를 넣어 주세요")
    return key


def _vibe_build(out: dict, key, call) -> tuple[dict, list[str]]:
    """설계서를 만들고, 엔진 오류가 나면 Claude에게 오류를 보여 주고 고치게 한다."""
    fixes = []
    for attempt in range(VIBE_REPAIRS + 1):
        try:
            return design.build(out["script"]), fixes
        except g.GeometryError as e:
            if attempt == VIBE_REPAIRS:
                raise
            fixes.append(f"엔진 오류 자동 수정: {e}")
            out.update(call("error", script=out["script"], error=str(e)))


def _vibe_apply(out: dict, built: dict, label: str):
    with lock:
        ids, warns = _add_design(built, vibe_state["bodies"])
        vibe_state.update(script=out["script"], bodies=ids, accepted=False)
        vibe_state["round"] += 1
        chat_state.update(script=out["script"], bodies=ids)  # '유형으로 저장'·채팅과 공유
        doc.commit(f"바이브 설계 {vibe_state['round']} · {label[:20]}", "chat")
        bad = [m for m in doc.mate_list() if not m["ok"]]
    if bad:
        warns.append(f"풀리지 않은 메이트 {len(bad)}개")
    return ids, warns


def _vibe_metrics() -> dict:
    with lock:
        bodies = [b for b in doc.bodies if b.id in vibe_state["bodies"]]
        parts = []
        for b in bodies:
            lo, hi = g.bbox(b.shape)
            mp = g.mass_properties(b.shape)
            parts.append({"name": b.name, "size": [round(hi[k] - lo[k], 2) for k in range(3)],
                          "min": [round(v, 2) for v in lo], "volume": round(mp["volume"], 1),
                          "faces": g.sub_map(b.shape, "face").Extent()})
        clash = assembly.interference([(b.id, b.name, b.shape) for b in bodies]) if len(bodies) > 1 else []
        mates = [{"type": m["type"], "ok": m["ok"]} for m in doc.mate_list() if m["bodies"][0] in vibe_state["bodies"]]
    return {"parts": parts, "overlaps": [{"a": c["a_name"], "b": c["b_name"], "volume": round(c["volume"], 2)} for c in clash],
            "mates": mates}


def _vibe_caller(key):
    def call(stage, **kw):
        return ai.vibe(stage, vibe_state["intent"], feedback=vibe_state["feedback"], api_key=key, templates=library.all(), **kw)
    return call


class VibeImage(BaseModel):
    view: str = ""
    data: str
    media_type: str = "image/jpeg"


class VibeStartReq(BaseModel):
    text: str


@app.post("/api/vibe/start")
def vibe_start(req: VibeStartReq):
    text = (req.text or "").strip()
    if not text:
        raise g.GeometryError("무엇을 그릴지 설명해 주세요")
    key = _claude_key()
    vibe_state.update(intent=text, feedback=[], round=0, script=None)
    call = _vibe_caller(key)
    out = call("create")
    built, fixes = _vibe_build(out, key, call)
    _, warns = _vibe_apply(out, built, text)
    return {"state": state(), "reply": out["reply"], "issues": fixes, "notes": warns, "bodies": vibe_state["bodies"],
            "script": vibe_state["script"], "round": vibe_state["round"]}


class VibeReviewReq(BaseModel):
    images: list[VibeImage] = []


@app.post("/api/vibe/review")
def vibe_review(req: VibeReviewReq):
    """화면 사진 + 측정값을 Claude에게 보여 주고 스스로 검토하게 한다. 틀렸으면 고쳐서 다시 만든다."""
    if not vibe_state["script"]:
        raise g.GeometryError("검토할 바이브 설계가 없습니다")
    key = _claude_key()
    call = _vibe_caller(key)
    out = call("review", script=vibe_state["script"], images=[i.model_dump() for i in req.images], metrics=_vibe_metrics())
    if out["verdict"] == "ok" or out["script"] == vibe_state["script"] or not out["script"]["parts"]:
        return {"verdict": "ok", "changed": False, "reply": out["reply"], "issues": out["issues"], "state": state(),
                "bodies": vibe_state["bodies"], "script": vibe_state["script"], "round": vibe_state["round"]}
    built, fixes = _vibe_build(out, key, call)
    _, warns = _vibe_apply(out, built, "자체 검토 수정")
    return {"verdict": "fix", "changed": True, "reply": out["reply"], "issues": out["issues"] + fixes, "notes": warns,
            "state": state(), "bodies": vibe_state["bodies"], "script": vibe_state["script"], "round": vibe_state["round"]}


class VibeFeedbackReq(BaseModel):
    kind: str = "improve"  # no | improve
    text: str = ""
    images: list[VibeImage] = []


@app.post("/api/vibe/feedback")
def vibe_feedback(req: VibeFeedbackReq):
    if not vibe_state["intent"]:
        raise g.GeometryError("먼저 무엇을 그릴지 말해 주세요")
    key = _claude_key()
    t = (req.text or "").strip()
    if req.kind == "no":
        fb = "아니다(틀렸다)" + (f": {t}" if t else " — 요청을 다시 읽고 처음부터 다르게 설계하세요")
    else:
        fb = "보완: " + (t or "더 실제 제품답게 다듬어 주세요")
    vibe_state["feedback"].append(fb)
    call = _vibe_caller(key)
    out = call("feedback", script=vibe_state["script"], images=[i.model_dump() for i in req.images], metrics=_vibe_metrics())
    built, fixes = _vibe_build(out, key, call)
    _, warns = _vibe_apply(out, built, fb)
    return {"state": state(), "reply": out["reply"], "issues": out["issues"] + fixes, "notes": warns,
            "bodies": vibe_state["bodies"], "script": vibe_state["script"], "round": vibe_state["round"]}


@app.post("/api/vibe/accept")
def vibe_accept():
    if not vibe_state["script"]:
        raise g.GeometryError("확정할 바이브 설계가 없습니다")
    vibe_state["accepted"] = True
    vibe_state["feedback"].append("맞다(확정)")
    return {"ok": True, "round": vibe_state["round"], "bodies": vibe_state["bodies"]}


# ---------------------------------------------------------------- 유형 모델(템플릿)
@app.get("/api/templates")
def get_templates():
    user = {t["name"] for t in library.user}
    return [{"name": t["name"], "aliases": t.get("aliases", []), "builtin": t["name"] not in user,
             "params": {k: v.get("default") for k, v in (t.get("params") or {}).items()}, "template": t}
            for t in library.all()]


class TemplateReq(BaseModel):
    template: dict


@app.post("/api/templates")
def save_template(req: TemplateReq):
    library.save(req.template)
    return get_templates()


class TemplateFromChatReq(BaseModel):
    name: str
    part: int = 0


@app.post("/api/templates/from_chat")
def template_from_chat(req: TemplateFromChatReq):
    sc = chat_state.get("script")
    if not sc or not sc.get("parts"):
        raise g.GeometryError("채팅으로 만든 부품이 없습니다")
    part = sc["parts"][min(max(req.part, 0), len(sc["parts"]) - 1)]
    library.save(nlp_ko.template_from_part(req.name.strip(), part))
    return get_templates()


@app.delete("/api/templates/{name}")
def delete_template(name: str):
    library.delete(name)
    return get_templates()


# ---------------------------------------------------------------- 일괄 내보내기(2D·3D·STL)
class BundlePart(BaseModel):
    body: int
    sheet: dict | None = None
    prims: list[dict] | None = None


class BundleReq(BaseModel):
    parts: list[BundlePart]
    assembly: bool = True


@app.post("/api/export/bundle")
def export_bundle(req: BundleReq):
    """부품마다 STEP(3D)·STL(3D 프린팅)·DXF/PDF(2D 도면) + 전체 조립 STEP을 zip 하나로."""
    import io
    import re as _re
    import zipfile
    if not req.parts:
        raise g.GeometryError("내보낼 부품이 없습니다")
    buf = io.BytesIO()
    used = set()
    with lock:
        items = [(p, doc.body(p.body)) for p in req.parts]
        everything = doc.parts(False)
    lines = [f"{APP_NAME} {VERSION} 일괄 내보내기 — {doc.name}", ""]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p, b in items:
            stem = _re.sub(r'[\\/:*?"<>|]', "_", b.name).strip() or f"part{b.id}"
            while stem in used:
                stem += "_"
            used.add(stem)
            one = [{"name": b.name, "shape": b.shape, "color": b.color}]
            z.writestr(f"{stem}/{stem}.step", _tmp_export(lambda f: stepio.write_step(one, f), ".step"))
            z.writestr(f"{stem}/{stem}.stl", _tmp_export(lambda f: g.write_stl([b.shape], f), ".stl"))
            files = [f"{stem}.step (3D)", f"{stem}.stl (3D 프린팅)"]
            if p.prims and p.sheet:
                d = {"sheet": p.sheet, "prims": p.prims, "title": stem}
                z.writestr(f"{stem}/{stem}_도면.pdf", _tmp_export(lambda f: drawing.export_pdf(d, f), ".pdf"))
                z.writestr(f"{stem}/{stem}_도면.dxf", _tmp_export(lambda f: drawing.export_dxf(d, f), ".dxf"))
                files += [f"{stem}_도면.pdf (2D)", f"{stem}_도면.dxf (2D, CAD)"]
            lines.append(f"[{b.name}] " + ", ".join(files))
        if req.assembly and len(everything) > 1:
            z.writestr("조립품.step", _tmp_export(lambda f: stepio.write_step(everything, f), ".step"))
            lines += ["", f"조립품.step — 부품 {len(everything)}개(위치·이름·색 포함)"]
        z.writestr("설명.txt", "\n".join(lines) + "\n")
    stem = (doc.name.rsplit(".", 1)[0] if doc.name != "새 문서" else "혁신3D") + "_내보내기.zip"
    return _download(buf.getvalue(), stem, "application/zip")

# ---------------------------------------------------------------- 편집
class Op(BaseModel):
    op: str
    body: int | None = None
    tool: int | None = None
    kind: str | None = None
    faces: list[int] = []
    edges: list[int] = []
    point: list[float] | None = None
    params: dict = {}


def _shape_op(o: Op):
    """바디 하나의 형상을 바꾸는 작업 → (새 형상, 기록 이름, 종류)."""
    p, s = o.params, doc.body(o.body).shape
    if o.op == "translate":
        return g.translate(s, p.get("dx", 0), p.get("dy", 0), p.get("dz", 0)), "이동", "move"
    if o.op == "rotate":
        return g.rotate(s, p.get("axis", "z"), p.get("angle", 0)), f"회전 {p.get('angle', 0):g}°", "rotate"
    if o.op == "scale":
        sx, sy, sz = p.get("sx", 1), p.get("sy", 1), p.get("sz", 1)
        new = g.scale(s, sx) if sx == sy == sz else g.scale_xyz(s, sx, sy, sz)
        return new, "크기", "scale"
    if o.op == "mirror":
        return g.mirror(s, p.get("plane", "yz"), p.get("offset", 0)), "대칭", "mirror"
    if o.op == "fillet":
        return g.fillet(s, o.edges, p["radius"]), f"필렛 R{p['radius']:g}", "fillet"
    if o.op == "chamfer":
        return g.chamfer(s, o.edges, p["distance"]), f"챔퍼 C{p['distance']:g}", "chamfer"
    if o.op == "hole":
        new = g.hole(s, o.faces[0], o.point, p["diameter"], p.get("depth", 0))
        return new, f"구멍 Ø{p['diameter']:g}" + (f"×{p['depth']:g}" if p.get("depth") else " 관통"), "hole"
    if o.op == "push_pull":
        return g.push_pull(s, o.faces[0], p["distance"]), f"돌출/컷 {p['distance']:+g}", "extrude"
    if o.op == "offset_faces":
        d = p["distance"]
        return g.offset_faces(s, {f: d for f in o.faces}), f"면 이동 {d:+g}", "offset"
    if o.op == "set_diameter":
        return g.set_diameter(s, o.faces[0], p["diameter"]), f"지름 → Ø{p['diameter']:g}", "diameter"
    if o.op == "set_distance":
        return g.set_face_distance(s, o.faces[0], o.faces[1], p["distance"]), f"거리 → {p['distance']:g}", "distance"
    if o.op == "shell":
        return g.shell(s, o.faces, p["thickness"]), f"쉘 t{p['thickness']:g}", "shell"
    if o.op == "delete_faces":
        return g.delete_faces(s, o.faces), f"면 삭제 ×{len(o.faces)}", "delete_faces"
    raise HTTPException(400, f"모르는 작업: {o.op}")


@app.post("/api/op")
def operation(o: Op):
    p = o.params
    with lock:
        if o.op == "primitive":
            doc.add_primitive(o.kind, p)
        elif o.op == "boolean":
            doc.boolean(o.kind, o.body, o.tool, bool(p.get("keep_tool")))
        elif o.op == "delete_body":
            doc.delete_body(o.body)
        elif o.op == "copy_body":
            doc.copy_body(o.body, p.get("dx", 0), p.get("dy", 0), p.get("dz", 0))
        elif o.op == "pattern_linear":
            s = doc.body(o.body).shape
            copies = g.pattern_linear(s, int(p["count"]), p.get("dx", 0), p.get("dy", 0), p.get("dz", 0))
            doc.pattern(o.body, copies, bool(p.get("merge")), f"선형 패턴 ×{int(p['count'])}")
        elif o.op == "pattern_circular":
            s = doc.body(o.body).shape
            copies = g.pattern_circular(s, int(p["count"]), p.get("axis", "z"), p.get("angle", 360),
                                        [p.get("cx", 0), p.get("cy", 0), p.get("cz", 0)])
            doc.pattern(o.body, copies, bool(p.get("merge")), f"원형 패턴 ×{int(p['count'])}")
        elif o.op == "props":
            doc.set_props(o.body, p.get("name"), p.get("color"), p.get("visible"))
        elif o.op == "undo":
            doc.undo()
        elif o.op == "redo":
            doc.redo()
        elif o.op == "goto":
            doc.goto(int(p["index"]))
        elif o.op == "mate":
            a, b = p["ref"], p["mov"]
            doc.add_mate(o.kind, a, b, float(p.get("offset", 0)), bool(p.get("aligned")))
        elif o.op == "delete_mate":
            doc.delete_mate(int(p["id"]))
        elif o.op == "edit_mate":
            doc.edit_mate(int(p["id"]), p.get("offset"), p.get("aligned"))
        elif o.op == "fix":
            doc.set_fixed(o.body, bool(p.get("fixed", True)))
        elif o.op == "rebuild":
            doc.rebuild()
        elif o.op == "sketch_revolve":
            pl, ents = p["plane"], p["entities"]
            target = doc.body(o.body) if o.body is not None else None
            mode = p.get("mode", "new") if target is not None else "new"
            new = sketch.revolve(target.shape if target else None, pl, ents, p.get("axis", "y"), float(p.get("angle", 360)), mode)
            if mode == "new":
                from core.document import Body, PALETTE
                n = sum(1 for b in doc.bodies if b.name.startswith("회전 바디")) + 1
                doc.bodies.append(Body(f"회전 바디{n}", new, PALETTE[len(doc.bodies) % len(PALETTE)]))
                doc.commit(f"스케치 회전 {float(p.get('angle', 360)):g}°", "sketch")
            else:
                doc.replace_shape(target.id, new, f"스케치 회전 {float(p.get('angle', 360)):g}°", "sketch")
        elif o.op == "sketch_extrude":
            pl, ents = p["plane"], p["entities"]
            target = doc.body(o.body) if o.body is not None else None
            mode = p.get("mode", "boss")
            if target is None and mode != "new":
                mode = "new"
            new = sketch.extrude(target.shape if target else None, pl, ents, float(p.get("depth", 10)), mode,
                                 bool(p.get("reverse")), bool(p.get("through")), bool(p.get("both")))
            label = {"boss": "스케치 돌출", "cut": "스케치 컷", "new": "스케치 새 바디"}[mode]
            if mode == "new":
                from core.document import Body, PALETTE
                n = sum(1 for b in doc.bodies if b.name.startswith("스케치 바디")) + 1
                doc.bodies.append(Body(f"스케치 바디{n}", new, PALETTE[len(doc.bodies) % len(PALETTE)]))
                doc.commit(label, "sketch")
            else:
                doc.replace_shape(target.id, new, label, "sketch")
        else:
            new, label, kind = _shape_op(o)
            doc.replace_shape(o.body, new, label, kind)
    return state()


# ---------------------------------------------------------------- 화면
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "web")), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "web", "index.html"), headers={"Cache-Control": "no-cache"})


def _open_window(url: str):
    """Edge/Chrome이 있으면 주소창 없는 앱 창으로, 없으면 기본 브라우저로 연다."""
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        shutil.which("google-chrome") or "", shutil.which("chromium") or "", shutil.which("microsoft-edge") or "",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1500,920"])
                return
            except OSError:
                pass
    webbrowser.open(url)


def main():
    import uvicorn
    port = int(os.environ.get("HYEOKSIN3D_PORT", "8765"))
    url = f"http://127.0.0.1:{port}"
    print(f"{APP_NAME} {VERSION} — {url}  (종료: Ctrl+C)")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: _open_window(url)).start()
    phone_autostart()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
