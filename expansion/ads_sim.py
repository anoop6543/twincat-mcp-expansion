"""Minimal ADS runtime simulator for offline testing.

Implements just enough AMS/TCP (ReadState, DeviceInfo, Read) to prove the
collector + diagnostics pipeline over a real socket before a Beckhoff RT
Linux target is available. This is NOT TwinCAT and must never be presented
as a real runtime test.
"""
from __future__ import annotations

import socket
import struct
import threading

from ads_client import CMD_DEVICE_INFO, CMD_READ, CMD_READ_STATE, parse_packet


class AdsSimulator:
    def __init__(self, port: int = 48898, ads_state: int = 5):
        self.port = port
        self.ads_state = ads_state
        self.memory = bytes(range(256)) * 4
        self._server: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> int:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", self.port))
        self._server.listen(5)
        self._server.settimeout(0.5)
        self.port = self._server.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self.port

    def stop(self):
        self._stop.set()
        if self._server:
            self._server.close()

    def _serve(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()
            except (socket.timeout, OSError):
                continue
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket):
        with conn:
            while True:
                header = self._recv_exact(conn, 6)
                if header is None:
                    return
                _, length = struct.unpack("<HI", header)
                frame = self._recv_exact(conn, length)
                if frame is None:
                    return
                request = parse_packet(frame)
                payload = self._respond(request)
                # Swap source/target, set response flag
                t_net, t_port, s_net, s_port = struct.unpack("<6sH6sH", frame[:16])
                resp_header = struct.pack(
                    "<6sH6sHHHIII", s_net, s_port, t_net, t_port,
                    request["command"], 0x0005, len(payload), 0,
                    request["invoke_id"])
                body = resp_header + payload
                conn.sendall(struct.pack("<HI", 0, len(body)) + body)

    @staticmethod
    def _recv_exact(conn, n):
        chunks = []
        while n > 0:
            chunk = conn.recv(n)
            if not chunk:
                return None
            chunks.append(chunk)
            n -= len(chunk)
        return b"".join(chunks)

    def _respond(self, request: dict) -> bytes:
        command = request["command"]
        if command == CMD_READ_STATE:
            return struct.pack("<IHH", 0, self.ads_state, 0)
        if command == CMD_DEVICE_INFO:
            name = b"TwinCAT-SIM".ljust(16, b"\x00")
            return struct.pack("<IBBH", 0, 3, 1, 4026) + name
        if command == CMD_READ:
            _, offset, length = struct.unpack("<III", request["payload"][:12])
            data = self.memory[offset:offset + length]
            return struct.pack("<II", 0, len(data)) + data
        return struct.pack("<I", 0x701)  # ADS error: service not supported
