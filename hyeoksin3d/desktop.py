"""혁신3D Windows 데스크톱 실행 파일의 진입점.

- 계산 엔진(127.0.0.1의 내부 서버)은 별도 프로세스로 띄운다 — 무거운 계산 중에도 창이 멈추지 않는다.
  창은 Windows 11에 기본 포함된 Edge WebView2로 연다. 창을 닫으면 엔진도 함께 끝난다.
- 저장은 Windows '다른 이름으로 저장' 창으로 한다.
- `Hyeoksin3D.exe 파일.step` 처럼 STEP 파일을 넘기면(탐색기에서 더블클릭) 바로 연다.
- `Hyeoksin3D.exe --selftest 결과.txt` 는 창 없이 핵심 기능을 점검하고 종료한다(빌드 검증용).
"""
from __future__ import annotations

import base64
import os
import socket
import sys
import threading
import time
import traceback

APP = "혁신3D"
APP_ID = "Hyeoksin3D"


def _data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, APP_ID)
    os.makedirs(d, exist_ok=True)
    return d


def _setup_stdio():
    # 창 모드 exe에는 콘솔이 없어 stdout/stderr가 None이다 → 로그 파일로 보낸다
    if sys.stdout is None or sys.stderr is None:
        f = open(os.path.join(_data_dir(), "hyeoksin3d.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve(port: int):
    import uvicorn

    import server
    cfg = uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning", log_config=None, access_log=False)
    srv = uvicorn.Server(cfg)
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(300):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return srv
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("내부 서버가 시작되지 않았습니다")


LOADING_HTML = """<!doctype html><html><head><meta charset="utf-8"></head>
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#f3f4f6;color:#374151;font-family:'Malgun Gothic',sans-serif">
<div style="text-align:center"><div style="font-size:30px;font-weight:700;color:#2563eb">혁신3D</div>
<p style="margin-top:14px">3D 엔진을 불러오는 중입니다… 처음 실행할 때는 10~30초 걸릴 수 있습니다.</p></div></body></html>"""


def _backend_cmd(port: int, open_path: str | None = None) -> list[str]:
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--server", str(port)]
    else:
        cmd = [sys.executable, os.path.abspath(__file__), "--server", str(port)]
    cmd += ["--parent", str(os.getpid())]
    if open_path:
        cmd += ["--open", open_path]
    return cmd


def _engine_log_path() -> str:
    return os.path.join(_data_dir(), "hyeoksin3d-engine.log")


def _start_backend(port: int, open_path: str | None = None):
    """계산 엔진(서버)을 별도 프로세스로 띄운다 — 무거운 계산 중에도 창이 '응답 없음'이 되지 않게."""
    import subprocess
    log = open(_engine_log_path(), "w", encoding="utf-8")
    flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW: 검은 콘솔 창을 띄우지 않음
    # 엔진의 출력·로그는 항상 UTF-8로(영문 Windows 기본 인코딩은 한글을 못 써서 엔진이 죽는다)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return subprocess.Popen(_backend_cmd(port, open_path), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                            creationflags=flags, env=env)


def _log_tail(n: int = 40) -> str:
    try:
        with open(_engine_log_path(), encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-n:]) or "(로그 비어 있음)"
    except OSError as e:
        return f"(로그를 읽을 수 없음: {e})"


def _parent_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT = 아직 살아 있음
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _wait_port(port: int, timeout: float = 180, proc=None):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"계산 엔진이 종료됐습니다(코드 {proc.returncode}). 엔진 로그:\n{_log_tail()}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"계산 엔진이 {int(timeout)}초 안에 시작하지 않았습니다. 엔진 로그:\n{_log_tail()}")


def run_server(port: int, open_path: str | None, parent: int | None = None):
    """--server 모드: 계산 엔진만 돈다. 창(부모)이 사라지면 함께 끝난다."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    print(f"[엔진] 시작 port={port} parent={parent}", flush=True)

    if parent:
        def watch_parent():
            while _parent_alive(parent):
                time.sleep(2)
            print("[엔진] 창이 닫혀 종료합니다", flush=True)
            os._exit(0)

        threading.Thread(target=watch_parent, daemon=True).start()
    import uvicorn

    t0 = time.time()
    import server
    print(f"[엔진] 모듈 로드 {time.time() - t0:.1f}초", flush=True)
    if open_path and os.path.isfile(open_path):
        try:
            server.doc.open_step(open_path, os.path.basename(open_path))
        except Exception:
            traceback.print_exc()
    try:
        server.phone_autostart()  # 설정에서 '폰 연결'을 켜 둔 경우에만 LAN 쪽 포트를 연다
    except Exception:
        traceback.print_exc()
    uvicorn.run(server.app, host="127.0.0.1", port=port, log_level="warning", log_config=None, access_log=False)


class Bridge:
    """화면(JavaScript)에서 window.pywebview.api.* 로 부르는 Windows 기능."""

    def __init__(self):
        # 밑줄(_)로 시작해야 pywebview가 화면(JavaScript)에 넘기지 않는다.
        # 창 객체를 그냥 속성으로 두면 pywebview가 그 안을 끝까지 훑다가 창이 '응답 없음'으로 멈춘다.
        self._window = None

    def save_file(self, name: str, b64: str):
        import webview
        ext = os.path.splitext(name)[1].lower()
        kinds = {".step": "STEP 파일 (*.step;*.stp)", ".stl": "STL 파일 (*.stl)", ".pdf": "PDF 문서 (*.pdf)",
                 ".dxf": "DXF 도면 (*.dxf)", ".svg": "SVG 그림 (*.svg)", ".png": "PNG 그림 (*.png)"}
        types = (kinds.get(ext, "모든 파일 (*.*)"), "모든 파일 (*.*)")
        mode = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
        res = self._window.create_file_dialog(mode, save_filename=name, file_types=types)
        if not res:
            return None
        path = res if isinstance(res, str) else res[0]
        if ext and not path.lower().endswith(ext):
            path += ext
        with open(path, "wb") as f:
            f.write(base64.b64decode(b64))
        return path


def selftest(out_path: str) -> int:
    """창 없이 엔진 전체를 점검한다. 성공하면 0."""
    lines = []
    ok = True

    def check(name, fn):
        nonlocal ok
        t = time.time()
        try:
            msg = fn()
            lines.append(f"OK   {name} ({time.time() - t:.1f}s) {msg or ''}")
        except Exception:
            ok = False
            lines.append(f"FAIL {name}\n{traceback.format_exc()}")

    import tempfile
    tmp = tempfile.mkdtemp()
    state = {}

    def geom():
        from core import geometry as g
        s = g.make_primitive("box", {"dx": 100, "dy": 10, "dz": 10})
        state["s"] = s
        top = [i for i in range(6) if g.describe(s, "face", i)["normal"] == [0, 0, 1]][0]
        h = g.hole(s, top, [50, 5, 10], 4)
        return f"volume={g.mass_properties(h)['volume']:.2f}"

    def step():
        from core import stepio
        p = os.path.join(tmp, "t.step")
        stepio.write_step([{"name": "시험 부품", "shape": state["s"], "color": "#ff8800"}], p)
        parts = stepio.read_step(p)
        assert parts[0]["name"] == "시험 부품", parts[0]["name"]
        return parts[0]["color"]

    def fea_():
        from core import fea
        from core import geometry as g
        s = state["s"]
        fx = [i for i in range(6) if g.describe(s, "face", i)["normal"] == [-1, 0, 0]][0]
        tip = [i for i in range(6) if g.describe(s, "face", i)["normal"] == [1, 0, 0]][0]
        r = fea.static_analysis(s, [fx], [{"faces": [tip], "type": "force", "value": 100, "dir": "-z"}], {"E": 210000, "nu": 0.3, "yield": 275}, "coarse")
        assert abs(r["max_disp"] - 0.1905) / 0.1905 < 0.03, r["max_disp"]
        return f"disp={r['max_disp']:.4f}mm (이론 0.1905)"

    def draw():
        from core import drawing
        d = drawing.make_drawing(state["s"], "A3")
        prims = {"sheet": d["sheet"], "prims": [{"t": "line", "p": [10, 10, 50, 10], "s": "thick"},
                                                {"t": "text", "x": 30, "y": 30, "str": "Ø10 도면", "h": 3.5, "a": "middle", "s": "dim"}]}
        drawing.export_pdf(prims, os.path.join(tmp, "a.pdf"))
        drawing.export_dxf(prims, os.path.join(tmp, "a.dxf"))
        return f"views={len(d['views'])} dims={len(d['dims'])} font={drawing._font_path()}"

    def srv():
        import json
        import urllib.request
        port = _free_port()
        proc = _start_backend(port)
        try:
            _wait_port(port, 120, proc)
            st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=10).read())
            js = urllib.request.urlopen(f"http://127.0.0.1:{port}/static/app.js", timeout=10).read()
            assert st["app"] == APP and len(js) > 1000
        finally:
            proc.terminate()
            try:
                proc.wait(15)
            except Exception:
                proc.kill()
        return f"별도 프로세스 엔진 version={st['version']}"

    def gui():
        import webview  # noqa: F401
        return "pywebview import ok"

    def sketch_():
        from core import geometry as g
        from core import sketch
        s = state["s"]
        top = [i for i in range(6) if g.describe(s, "face", i)["normal"] == [0, 0, 1]][0]
        pl = sketch.plane_from_face(s, top)
        r = sketch.extrude(s, pl, [{"t": "rect", "x": 10, "y": 2, "w": 20, "h": 6}, {"t": "circle", "c": [20, 5], "r": 2}], 5, "boss")
        add = g.mass_properties(r)["volume"] - g.mass_properties(s)["volume"]
        assert abs(add - (120 - 3.14159265 * 4) * 5) < 1e-3, add
        return f"추가 부피={add:.2f}"

    def section_():
        from core import drawing
        v = drawing.section_view(state["s"], "front", "v", 50, False, 1.0, "A")
        assert v["hatch"], "해칭 없음"
        return f"해칭 {len(v['hatch'])}선"

    def mate_():
        from core import assembly
        from core import geometry as g
        a = g.make_primitive("box", {"dx": 20, "dy": 20, "dz": 5})
        b = g.translate(g.make_primitive("box", {"dx": 5, "dy": 5, "dz": 5}), 50, 50, 50)
        fa = [i for i in range(6) if g.describe(a, "face", i)["normal"] == [0, 0, 1]][0]
        fb = [i for i in range(6) if g.describe(b, "face", i)["normal"] == [0, 0, -1]][0]
        shapes = {1: a, 2: b}
        res = assembly.solve([{"id": 1, "type": "coincident", "ref": {"body": 1, "kind": "face", "index": fa}, "mov": {"body": 2, "kind": "face", "index": fb}}], shapes, {1})
        assert max(res.values()) < 1e-6
        return f"z={g.mass_properties(shapes[2])['bbox_min'][2]:.3f}"

    def chat_():
        from core import design, nlp_ko
        lib = nlp_ko.Library(os.path.join(tmp, "templates.json"))
        out = nlp_ko.parse("100x60x10 판에 지름 10 구멍 4개, 지름 10 길이 30 핀 4개를 구멍에 조립", lib)
        built = design.build(out["script"])
        assert len(built["parts"]) == 5 and len(built["mates"]) == 8, (len(built["parts"]), len(built["mates"]))
        return f"부품 {len(built['parts'])} · 메이트 {len(built['mates'])}"

    def dxf_():
        import ezdxf
        from core import import2d, sketch
        d = ezdxf.new()
        d.header["$INSUNITS"] = 4
        m = d.modelspace()
        for a, b in [((0, 0), (15, 0)), ((15, 0), (15, 20)), ((15, 20), (10, 20)), ((10, 20), (10, 60)), ((10, 60), (0, 60)), ((0, 60), (0, 0))]:
            m.add_line(a, b)
        p = os.path.join(tmp, "half.dxf")
        d.saveas(p)
        r = import2d.read_dxf(p)
        from core import geometry as g
        solid = sketch.revolve(None, sketch.base_plane("xz"), r["entities"], "y", 360, "new")
        vol = g.mass_properties(solid)["volume"]
        expect = 3.14159265 * (15 ** 2 * 20 + 10 ** 2 * 40)
        assert abs(vol - expect) / expect < 1e-3, vol
        return f"요소 {len(r['entities'])} → 회전 부피 {vol:.0f} (이론 {expect:.0f})"

    def claude_():
        import anthropic
        from core import ai
        assert ai.SCHEMA["required"] == ["reply", "parts", "mates"]
        return f"anthropic {anthropic.__version__}"

    for name, fn in [("형상 엔진", geom), ("STEP 입출력", step), ("응력 해석", fea_), ("도면", draw), ("스케치 돌출", sketch_),
                     ("단면도", section_), ("메이트", mate_), ("채팅 설계(내장 해석기)", chat_), ("2D 도면(DXF) 읽기", dxf_),
                     ("Claude 연결 모듈", claude_), ("내부 서버", srv), ("창(WebView2)", gui)]:
        check(name, fn)
    lines.append("RESULT " + ("PASS" if ok else "FAIL"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# 실제 창(WebView2) 안에서 돌리는 점검 시나리오. 결과는 window.__gt 에 남긴다.
GUI_JS = r"""
(async () => {
  const R = [], errs = [];
  window.addEventListener('error', (e) => errs.push(String(e.message)));
  window.addEventListener('unhandledrejection', (e) => errs.push(String(e.reason)));
  const ok = (name, cond, info = '') => R.push([cond ? 'OK  ' : 'FAIL', name, String(info)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f, ms = 30000) => { const t = Date.now(); while (Date.now() - t < ms) { try { if (f()) return true; } catch (e) {} await sleep(100); } return false; };
  try {
    const cv = document.querySelector('canvas.main');
    ok('WebGL 3D 캔버스', cv && (cv.getContext('webgl2') || cv.getContext('webgl')), navigator.userAgent.match(/Edg\/[\d.]+/)?.[0] || '');
    ok('Windows 저장 창 연결', !!(window.pywebview && window.pywebview.api && window.pywebview.api.save_file));
    ok('이름 표시', document.querySelector('.brand b').textContent.includes('혁신3D'));
    document.querySelector('#btn-sample').click();
    ok('예제 열기', await until(() => window.__datum.views.size === 2));
    await sleep(1500);
    // 화면에 실제로 모델이 그려졌는지(배경과 다른 화소 비율)
    const img = new Image(); img.src = cv.toDataURL('image/png'); await img.decode();
    const c2 = document.createElement('canvas'); c2.width = 200; c2.height = 120;
    const g2 = c2.getContext('2d'); g2.drawImage(img, 0, 0, 200, 120);
    const d = g2.getImageData(0, 0, 200, 120).data; let filled = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200 && Math.abs(d[i] - d[i + 2]) + Math.abs(d[i + 1] - d[i + 2]) < 60 && d[i] < 200) filled++;
    ok('3D 모델 그려짐', filled > 600, `${filled} 화소`);
    window.__datum.runCmd('mass');
    ok('질량 특성', await until(() => document.querySelector('#mres')?.textContent.includes('g'), 20000), document.querySelector('#mres')?.textContent.slice(0, 40));
    window.__datum.setTool(null);
    window.__datum.runCmd('sketch');
    ok('스케치 창', await until(() => !document.querySelector('#sketch').hidden && document.querySelector('#sk-svg').childElementCount > 10));
    document.querySelector('#sk-close').click();
    window.__datum.runCmd('drawing');
    ok('도면 만들기', await until(() => document.querySelectorAll('#d-svg line').length > 100, 60000), `${document.querySelectorAll('#d-svg line').length} 선`);
    const prims = window.__drPrims();
    const r = await fetch('/api/drawing/export/pdf', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sheet: window.__dr().sheet, prims: prims.map(({ dim, note, view, ...p }) => p), title: 't' }) });
    const pdf = new Uint8Array(await r.arrayBuffer());
    ok('도면 PDF 생성', r.ok && pdf[0] === 0x25 && pdf[1] === 0x50, `${pdf.length} 바이트`);
    document.querySelector('#d-close').click();
    document.querySelector('#btn-chat').click();
    ok('채팅 창', await until(() => !document.querySelector('#chat').hidden));
    document.querySelector('#c-engine [data-v=local]').click();
    document.querySelector('#c-text').value = '100x60x10 판에 지름 10 구멍 4개, 지름 10 길이 30 핀 4개를 구멍에 조립';
    document.querySelector('#c-send').click();
    ok('채팅 설계 → 3D 조립', await until(() => window.__datum.state.bodies.length >= 7 && window.__datum.state.mates.filter((m) => m.ok).length >= 8, 60000),
      `바디 ${window.__datum.state.bodies.length} · 메이트 ${window.__datum.state.mates.length}`);
    document.querySelector('#c-engine [data-v=auto]').click();
  } catch (e) { errs.push('시나리오 오류: ' + e.message); }
  ok('화면 오류 없음', errs.length === 0, errs.join(' | '));
  window.__gt = R;
})();
"""


def guitest(out_path: str) -> int:
    """실제 프로그램 창을 띄워 화면까지 점검한다(빌드 서버에서 사용)."""
    import json

    import webview
    port = _free_port()
    proc = _start_backend(port)
    _wait_port(port, 180, proc)
    res = {"lines": ["FAIL 창이 열리지 않았습니다"], "code": 1}
    bridge = Bridge()  # 실제 실행과 똑같이 창 객체를 연결한 상태로 점검한다
    win = webview.create_window(APP, f"http://127.0.0.1:{port}/", js_api=bridge, width=1400, height=900)
    bridge._window = win

    def run():
        try:
            t0 = time.time()
            while time.time() - t0 < 90:
                try:
                    if win.evaluate_js("!!(window.__datum && window.__datum.state && document.querySelector('canvas.main'))"):
                        break
                except Exception:
                    pass
                time.sleep(0.5)
            else:
                res["lines"] = ["FAIL 화면이 90초 안에 뜨지 않았습니다"]
                return
            win.evaluate_js(GUI_JS)
            t0 = time.time()
            while time.time() - t0 < 300:
                raw = win.evaluate_js("window.__gt ? JSON.stringify(window.__gt) : ''")
                if raw:
                    rows = json.loads(raw)
                    res["lines"] = [f"{a} {b} {c}".rstrip() for a, b, c in rows]
                    res["code"] = 0 if all(a.startswith("OK") for a, _, _ in rows) else 1
                    return
                time.sleep(1)
            res["lines"] = ["FAIL 점검이 5분 안에 끝나지 않았습니다"]
        except Exception:
            res["lines"] = ["FAIL " + traceback.format_exc()]
        finally:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n".join(res["lines"] + ["RESULT " + ("PASS" if res["code"] == 0 else "FAIL")]) + "\n")
            win.destroy()

    try:
        webview.start(run, gui="edgechromium" if sys.platform == "win32" else None, private_mode=True)
    finally:
        proc.terminate()
    return res["code"]


def main():
    _setup_stdio()
    here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    os.chdir(here)
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        out = sys.argv[i + 1] if len(sys.argv) > i + 1 else os.path.join(_data_dir(), "selftest.txt")
        sys.exit(selftest(out))
    if "--guitest" in sys.argv:
        i = sys.argv.index("--guitest")
        out = sys.argv[i + 1] if len(sys.argv) > i + 1 else os.path.join(_data_dir(), "guitest.txt")
        sys.exit(guitest(out))

    if "--server" in sys.argv:
        i = sys.argv.index("--server")
        op = sys.argv[sys.argv.index("--open") + 1] if "--open" in sys.argv else None
        par = int(sys.argv[sys.argv.index("--parent") + 1]) if "--parent" in sys.argv else None
        run_server(int(sys.argv[i + 1]), op, par)
        return

    import webview

    port = _free_port()
    # 탐색기에서 STEP 파일로 연 경우
    open_path = next((a for a in sys.argv[1:] if a.lower().endswith((".step", ".stp")) and os.path.isfile(a)), None)
    proc = _start_backend(port, open_path)

    bridge = Bridge()
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass
    win = webview.create_window(APP, html=LOADING_HTML, js_api=bridge, width=1500, height=930,
                                min_size=(1100, 700), background_color="#F3F4F6", text_select=False)
    bridge._window = win

    def boot():
        try:
            _wait_port(port, 180, proc)
            win.load_url(f"http://127.0.0.1:{port}/")
        except Exception as e:
            win.load_html(LOADING_HTML.replace("3D 엔진을 불러오는 중입니다… 처음 실행할 때는 10~30초 걸릴 수 있습니다.", f"시작하지 못했습니다: {e}"))

    try:
        webview.start(boot, gui="edgechromium" if sys.platform == "win32" else None, private_mode=False,
                      storage_path=os.path.join(_data_dir(), "webview"))
    finally:
        try:
            proc.terminate()
        except Exception:
            pass


if __name__ == "__main__":
    main()
