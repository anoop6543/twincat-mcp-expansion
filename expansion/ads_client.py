"""Read-only ADS client (our own, stdlib only).

Speaks AMS/TCP to a TwinCAT runtime (Beckhoff RT Linux, TwinCAT/BSD, or
Windows XAR) on port 48898. Deliberately has NO write methods: Phase 1/2
are read-only by construction, not by policy alone.

Security: frame-size cap, socket timeout, response invoke-id and command
checks, target host validation. A hostile or spoofed router response is
treated as untrusted input.
"""
from __future__ import annotations

import socket
import struct

MAX_FRAME = 1024 * 1024
CMD_DEVICE_INFO = 1
CMD_READ = 2
CMD_READ_STATE = 4
ADS_STATES = {0: "INVALID", 1: "IDLE", 2: "RESET", 3: "INIT", 4: "START",
              5: "RUN", 6: "STOP", 7: "SAVECFG", 8: "LOADCFG", 9: "POWERFAILURE",
              10: "POWERGOOD", 11: "ERROR", 12: "SHUTDOWN", 13: "SUSPEND",
              14: "RESUME", 15: "CONFIG", 16: "RECONFIG"}


class AdsError(Exception):
    pass


def parse_ams_net_id(value: str) -> bytes:
    parts = str(value).split(".")
    if len(parts) != 6:
        raise AdsError(f"Invalid AmsNetId: {value!r}")
    try:
        octets = [int(p) for p in parts]
    except ValueError as exc:
        raise AdsError(f"Invalid AmsNetId: {value!r}") from exc
    if any(o < 0 or o > 255 for o in octets):
        raise AdsError(f"Invalid AmsNetId: {value!r}")
    return bytes(octets)


def build_packet(target_net_id: bytes, target_port: int, source_net_id: bytes,
                 source_port: int, command: int, payload: bytes, invoke_id: int) -> bytes:
    header = struct.pack("<6sH6sHHHIII", target_net_id, target_port,
                         source_net_id, source_port, command, 0x0004,
                         len(payload), 0, invoke_id)
    body = header + payload
    return struct.pack("<HI", 0, len(body)) + body


def parse_packet(frame: bytes) -> dict:
    if len(frame) < 32:
        raise AdsError("AMS frame too short")
    (t_net, t_port, s_net, s_port, command, flags,
     cb_data, error, invoke) = struct.unpack("<6sH6sHHHIII", frame[:32])
    payload = frame[32:32 + cb_data]
    if len(payload) < cb_data:
        raise AdsError("AMS payload truncated")
    return {"target_port": t_port, "source_port": s_port, "command": command,
            "flags": flags, "error": error, "invoke_id": invoke, "payload": payload}


class AdsClient:
    def __init__(self, host: str, target_net_id: str, target_port: int = 851,
                 port: int = 48898, timeout: float = 5.0,
                 source_net_id: str = "127.0.0.1.1.1", source_port: int = 32905):
        if not host or any(c in host for c in " \t\r\n\x00"):
            raise AdsError(f"Invalid host: {host!r}")
        self.host, self.port, self.timeout = host, port, timeout
        self.target_net_id = parse_ams_net_id(target_net_id)
        self.target_port = target_port
        self.source_net_id = parse_ams_net_id(source_net_id)
        self.source_port = source_port
        self._invoke = 0
        self._sock: socket.socket | None = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def connect(self):
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self._sock.settimeout(self.timeout)
        return self

    def close(self):
        if self._sock:
            self._sock.close()
            self._sock = None

    def _recv_exact(self, n: int) -> bytes:
        chunks = []
        while n > 0:
            chunk = self._sock.recv(n)
            if not chunk:
                raise AdsError("Connection closed by runtime")
            chunks.append(chunk)
            n -= len(chunk)
        return b"".join(chunks)

    def _request(self, command: int, payload: bytes = b"") -> bytes:
        if self._sock is None:
            self.connect()
        self._invoke += 1
        invoke = self._invoke
        self._sock.sendall(build_packet(self.target_net_id, self.target_port,
                                        self.source_net_id, self.source_port,
                                        command, payload, invoke))
        reserved, length = struct.unpack("<HI", self._recv_exact(6))
        if length > MAX_FRAME:
            raise AdsError(f"Response frame too large: {length}")
        response = parse_packet(self._recv_exact(length))
        if response["command"] != command:
            raise AdsError("Response command mismatch")
        if response["invoke_id"] != invoke:
            raise AdsError("Response invoke-id mismatch (possible spoofing)")
        if response["error"]:
            raise AdsError(f"ADS error {response['error']}")
        return response["payload"]

    def read_state(self) -> dict:
        payload = self._request(CMD_READ_STATE)
        if len(payload) < 8:
            raise AdsError("Short ReadState response")
        error, ads_state, device_state = struct.unpack("<IHH", payload[:8])
        if error:
            raise AdsError(f"ADS ReadState error {error}")
        return {"ads_state": ads_state,
                "ads_state_name": ADS_STATES.get(ads_state, f"UNKNOWN({ads_state})"),
                "device_state": device_state}

    def read_device_info(self) -> dict:
        payload = self._request(CMD_DEVICE_INFO)
        if len(payload) < 24:
            raise AdsError("Short DeviceInfo response")
        error, major, minor, build = struct.unpack("<IBBH", payload[:8])
        if error:
            raise AdsError(f"ADS DeviceInfo error {error}")
        name = payload[8:24].split(b"\x00")[0].decode("utf-8", errors="replace")
        return {"major_version": major, "minor_version": minor,
                "build": build, "device_name": name}

    def read(self, index_group: int, index_offset: int, length: int) -> bytes:
        if length <= 0 or length > MAX_FRAME:
            raise AdsError("Invalid read length")
        payload = self._request(CMD_READ, struct.pack("<III", index_group, index_offset, length))
        if len(payload) < 8:
            raise AdsError("Short Read response")
        error, cb_read = struct.unpack("<II", payload[:8])
        if error:
            raise AdsError(f"ADS Read error {error}")
        data = payload[8:8 + cb_read]
        if len(data) < cb_read:
            raise AdsError("Read data truncated")
        return data
