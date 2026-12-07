"""PLC 출력: Modbus TCP 코일 쓰기 (의존성 없음). NG 코일 → 설비 정지/경광등."""
from __future__ import annotations

import socket
import struct
import threading


class ModbusCoil:
    def __init__(self, host: str, port: int = 502, unit: int = 1, timeout: float = 0.5):
        self.host, self.port, self.unit, self.timeout = host, port, unit, timeout
        self._tid = 0
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None

    def _conn(self) -> socket.socket:
        if self._sock is None:
            self._sock = socket.create_connection((self.host, self.port), self.timeout)
        return self._sock

    def write(self, addr: int, on: bool) -> bool:
        with self._lock:
            self._tid = (self._tid + 1) & 0xFFFF
            pdu = struct.pack(">BHH", 5, addr, 0xFF00 if on else 0x0000)
            mbap = struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self.unit)
            try:
                s = self._conn()
                s.sendall(mbap + pdu)
                return len(s.recv(260)) >= 12
            except OSError:
                if self._sock:
                    self._sock.close()
                self._sock = None
                return False


class NullPLC:
    """PLC 미연결 시 (테스트/시뮬레이션)."""
    def __init__(self):
        self.history: list = []

    def write(self, addr: int, on: bool) -> bool:
        self.history.append((addr, on))
        return True


def make(cfg: dict):
    p = cfg["output"]["plc"]
    return ModbusCoil(p["host"], p["port"], p["unit"]) if p.get("enabled") else NullPLC()
