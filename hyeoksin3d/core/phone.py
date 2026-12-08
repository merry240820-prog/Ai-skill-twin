"""폰 연결 — 같은 Wi-Fi의 안드로이드 앱(또는 폰 브라우저)이 PC의 혁신3D에 접속한다.

- 계산은 PC가 하고, 폰은 화면만 쓴다. 꺼 두면(기본) PC 밖에서는 아무것도 열리지 않는다.
- 켜면 0.0.0.0:<port>에 같은 앱을 하나 더 띄우고, 6자리 PIN으로 로그인한 기기만 쿠키 토큰으로 접속한다.
- UDP <port+1>에서 "HYEOKSIN3D?"에 응답해 폰 앱이 PC를 자동으로 찾게 한다.
"""
from __future__ import annotations

import ipaddress
import json
import secrets
import socket
import threading
import time

DISCOVER_MAGIC = b"HYEOKSIN3D?"
MAX_FAILS = 5
LOCK_SECONDS = 300


def new_pin() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def is_local(host: str | None) -> bool:
    if not host:
        return False
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return host == "localhost"


def lan_ips() -> list[str]:
    """이 PC의 사설망 IPv4 주소(폰에 보여 줄 접속 주소)."""
    out = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.0.1", 9))  # 실제로 보내지 않는다 — 기본 경로의 내 주소만 얻는다
        out.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            out.append(info[4][0])
    except OSError:
        pass
    seen, good = set(), []
    for ip in out:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_private and not a.is_loopback and not a.is_link_local and ip not in seen:
            seen.add(ip)
            good.append(ip)
    return good


class Guard:
    """PIN 로그인 시도 제한(IP마다 5번 틀리면 5분 잠금)."""

    def __init__(self):
        self.fails: dict[str, list] = {}
        self.lock = threading.Lock()

    def locked(self, ip: str) -> int:
        with self.lock:
            n, until = self.fails.get(ip, [0, 0])
            return max(0, int(until - time.time()))

    def fail(self, ip: str):
        with self.lock:
            n, until = self.fails.get(ip, [0, 0])
            n += 1
            self.fails[ip] = [0, time.time() + LOCK_SECONDS] if n >= MAX_FAILS else [n, until]

    def ok(self, ip: str):
        with self.lock:
            self.fails.pop(ip, None)


class PhoneServer:
    """같은 FastAPI 앱을 LAN 쪽 포트에 하나 더 띄우고, 발견(UDP) 응답기를 돌린다."""

    def __init__(self, app, name: str):
        self.app, self.name = app, name
        self.server = None
        self.thread = None
        self.udp = None
        self.port = None
        self.error = ""

    @property
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive() and self.server and self.server.started)

    def start(self, port: int):
        import uvicorn
        if self.thread and self.thread.is_alive():
            if self.port == port:
                return
            self.stop()
        self.error = ""
        self.port = port
        cfg = uvicorn.Config(self.app, host="0.0.0.0", port=port, log_level="warning")
        self.server = uvicorn.Server(cfg)

        def run():
            try:
                self.server.run()
            except BaseException as e:  # 포트 사용 중 등
                self.error = f"폰 연결 포트 {port}를 열 수 없습니다: {e}"
            if not self.server.started and not self.error:
                self.error = f"폰 연결 포트 {port}를 열 수 없습니다 — 다른 프로그램이 쓰고 있을 수 있습니다"

        self.thread = threading.Thread(target=run, name="phone-http", daemon=True)
        self.thread.start()
        self._start_udp(port + 1)
        t0 = time.time()
        while time.time() - t0 < 5 and self.thread.is_alive() and not self.server.started:
            time.sleep(0.05)

    def _start_udp(self, uport: int):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", uport))
            s.settimeout(1.0)
        except OSError as e:
            self.error = self.error or f"PC 자동 찾기(UDP {uport})를 켤 수 없습니다: {e}"
            return
        self.udp = s

        def loop():
            while self.udp is s:
                try:
                    data, addr = s.recvfrom(256)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if data.strip() == DISCOVER_MAGIC:
                    reply = json.dumps({"app": "Hyeoksin3D", "name": self.name, "port": self.port}, ensure_ascii=False)
                    try:
                        s.sendto(reply.encode("utf-8"), addr)
                    except OSError:
                        pass

        threading.Thread(target=loop, name="phone-udp", daemon=True).start()

    def stop(self):
        if self.server:
            self.server.should_exit = True
        if self.thread:
            self.thread.join(5)
        self.thread = self.server = None
        if self.udp:
            s, self.udp = self.udp, None
            try:
                s.close()
            except OSError:
                pass


LOGIN_HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>혁신3D 연결</title>
<style>
:root{color-scheme:light dark}
body{margin:0;min-height:100vh;display:grid;place-items:center;font:15px/1.5 "Segoe UI","Malgun Gothic",system-ui,sans-serif;background:#13254a;color:#e9efff}
.box{width:min(340px,calc(100vw - 32px));background:#fff;color:#0f1b33;border-radius:16px;padding:24px;box-shadow:0 12px 40px rgba(0,0,0,.35)}
h1{margin:0 0 4px;font-size:20px}p{margin:0 0 16px;color:#44526b;font-size:13px}
input{width:100%;box-sizing:border-box;font:600 28px/1 ui-monospace,Consolas,monospace;letter-spacing:.35em;text-align:center;padding:12px;border:1px solid #c5cedd;border-radius:10px;outline:none}
input:focus{border-color:#1f4fd1;box-shadow:0 0 0 3px #e6edfd}
button{width:100%;margin-top:12px;padding:12px;border:0;border-radius:10px;background:#1f4fd1;color:#fff;font:700 15px inherit;cursor:pointer}
.err{color:#dc2626;font-size:13px;min-height:20px;margin-top:8px}
</style></head><body><form class="box" id="f">
<h1>혁신3D에 연결</h1><p>PC의 혁신3D → 채팅 설계 ⚙ 설정 → <b>폰 연결</b>에 보이는 6자리 PIN을 넣으세요.</p>
<input id="pin" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]*" autofocus>
<button>연결</button><div class="err" id="err"></div></form>
<script>
document.getElementById('f').onsubmit=async(e)=>{e.preventDefault();const err=document.getElementById('err');err.textContent='';
const r=await fetch('/api/phone/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:document.getElementById('pin').value.trim()})});
const d=await r.json().catch(()=>({}));if(r.ok){location.href='/';}else{err.textContent=d.error||'연결하지 못했습니다';}};
</script></body></html>"""
