"""Our own security layer for the TwinCAT MCP expansion.

Design rule: do not inherit trust from the original server. Every operation
that reaches TwinCAT data passes through here first, even read-only ones.

Protections:
- Operation allowlist: Phase 1 is read-only; write/deploy operations are
  refused outright until a later phase adds them behind grants.
- Path confinement: project/docs paths must resolve inside an allowed root;
  traversal and symlink escapes are rejected.
- XML hardening: DOCTYPE/ENTITY (XXE, billion laughs) rejected before parse;
  size limits on every file read.
- Secret redaction at the output boundary (passwords, tokens, keys, auth).
- Input validation: git ranges, operation names, argument shapes.
- Signed scoped grants (HMAC, operation + target + expiry + revocation) for
  future write operations; a grant is not authentication, the host still
  owns user consent.
- Hash-chained audit log: tampering with history breaks verification.
- Rate limiting per operation and bounded output size.
Stdlib only, no network, no shell.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

READ_ONLY_OPS = {
    "analysis.impact", "project.index", "project.symbol", "project.lint",
    "io.topology", "io.health", "motion.axes", "license.inventory",
    "docs.search", "system.doctor",
    "diagnostics.first_out", "diagnostics.task_health", "diagnostics.io_live",
    "diagnostics.axis_health", "diagnostics.scope_analyze",
    "diagnostics.log_triage", "diagnostics.cycle_compare",
    "commissioning.io_checkout",
}
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_OUTPUT_CHARS = 200_000


class SecurityError(Exception):
    pass


@dataclass
class SecurityPolicy:
    allowed_roots: list
    max_file_bytes: int = MAX_FILE_BYTES
    max_output_chars: int = MAX_OUTPUT_CHARS
    allowed_operations: set = field(default_factory=lambda: set(READ_ONLY_OPS))
    audit_log: object = None
    rate_limiter: object = None


def validate_path(path, allowed_roots) -> Path:
    raw = str(path)
    if "\x00" in raw:
        raise SecurityError("Path contains null byte")
    resolved = Path(raw).expanduser().resolve()
    roots = [Path(r).expanduser().resolve() for r in allowed_roots]
    if not any(resolved == root or root in resolved.parents for root in roots):
        raise SecurityError(f"Path escapes allowed roots: {raw}")
    return resolved


def safe_read_text(path, policy: SecurityPolicy | None = None) -> str:
    p = Path(path)
    limit = policy.max_file_bytes if policy else MAX_FILE_BYTES
    size = p.stat().st_size
    if size > limit:
        raise SecurityError(f"File too large ({size} > {limit} bytes): {p.name}")
    data = p.read_bytes()
    if b"\x00" in data[:8192]:
        raise SecurityError(f"Binary file refused: {p.name}")
    return data.decode("utf-8", errors="replace")


def parse_xml_safe(text: str):
    if len(text.encode("utf-8", errors="ignore")) > MAX_FILE_BYTES:
        raise SecurityError("XML too large")
    if re.search(r"<!DOCTYPE|<!ENTITY|SYSTEM\s+[\"']|%\w+;", text, re.I):
        raise SecurityError("XML with DOCTYPE/ENTITY/external references refused (XXE protection)")
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise SecurityError(f"Invalid XML: {exc}") from exc


_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(password|passwd|pwd|token|api[_-]?key|secret|credential)\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bAuthorization\s*:\s*(Bearer|Basic)\s+\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
]


def redact(value):
    if isinstance(value, str):
        out = value
        for pattern in _SECRET_PATTERNS:
            out = pattern.sub("[REDACTED]", out)
        return out
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if re.search(r"(?i)password|token|secret|api[_-]?key", str(k))
                    else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


_GIT_RANGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^:-]*(\.\.\.?[A-Za-z0-9][A-Za-z0-9._/~^:-]*)?$")


def validate_git_range(value: str) -> str:
    if not value or value.startswith("-") or not _GIT_RANGE_RE.match(value):
        raise SecurityError(f"Invalid git range: {value!r}")
    return value


class GrantManager:
    """HMAC-signed, scoped, expiring, revocable grants for future write ops."""

    def __init__(self, secret: bytes | None = None):
        if secret is None:
            env = os.environ.get("TWINCAT_MCP_GRANT_SECRET")
            if not env:
                raise SecurityError("Set TWINCAT_MCP_GRANT_SECRET or pass a secret")
            secret = env.encode()
        self._secret = secret
        self._revoked: set[str] = set()

    def _sign(self, payload: bytes) -> str:
        return base64.urlsafe_b64encode(
            hmac.new(self._secret, payload, hashlib.sha256).digest()).decode()

    def issue(self, operation: str, target: str, ttl_seconds: int = 900) -> str:
        body = {"op": operation, "target": target, "jti": uuid.uuid4().hex,
                "exp": int(time.time()) + int(ttl_seconds)}
        payload = base64.urlsafe_b64encode(json.dumps(body, sort_keys=True).encode()).decode()
        return f"{payload}.{self._sign(payload.encode())}"

    def verify(self, token: str, operation: str, target: str) -> bool:
        try:
            payload, sig = token.rsplit(".", 1)
            if not hmac.compare_digest(sig, self._sign(payload.encode())):
                return False
            body = json.loads(base64.urlsafe_b64decode(payload.encode()))
        except Exception:
            return False
        return (
            body.get("op") == operation
            and body.get("target") == target
            and body.get("exp", 0) > time.time()
            and body.get("jti") not in self._revoked
            and token not in self._revoked
        )

    def revoke(self, token: str) -> None:
        self._revoked.add(token)
        try:
            payload = token.rsplit(".", 1)[0]
            self._revoked.add(json.loads(base64.urlsafe_b64decode(payload.encode()))["jti"])
        except Exception:
            pass


class AuditLog:
    """Append-only JSONL with a SHA-256 hash chain."""

    def __init__(self, path):
        self.path = Path(path)

    def _last_hash(self) -> str:
        if not self.path.exists():
            return "GENESIS"
        lines = self.path.read_text(encoding="utf-8").strip().splitlines()
        return json.loads(lines[-1])["hash"] if lines else "GENESIS"

    def append(self, operation: str, args: dict, ok: bool) -> dict:
        entry = {"ts": int(time.time()), "operation": operation,
                 "args": redact(args), "ok": ok, "prev": self._last_hash()}
        entry["hash"] = hashlib.sha256(
            json.dumps(entry, sort_keys=True).encode()).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def verify_chain(self) -> bool:
        if not self.path.exists():
            return True
        prev = "GENESIS"
        for line in self.path.read_text(encoding="utf-8").strip().splitlines():
            entry = json.loads(line)
            if entry.get("prev") != prev:
                return False
            claimed = entry.pop("hash")
            actual = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
            if claimed != actual:
                return False
            prev = claimed
        return True


class RateLimiter:
    def __init__(self, max_calls: int = 120, window_seconds: int = 60):
        self.max_calls = max_calls
        self.window = window_seconds
        self._hits: dict[str, list[float]] = {}

    def allow(self, operation: str) -> bool:
        now = time.time()
        hits = [t for t in self._hits.get(operation, []) if now - t < self.window]
        if len(hits) >= self.max_calls:
            self._hits[operation] = hits
            return False
        hits.append(now)
        self._hits[operation] = hits
        return True


def secure_dispatch(operation: str, handler, args: dict, policy: SecurityPolicy):
    """Single gate every operation passes through."""
    if operation not in policy.allowed_operations:
        raise SecurityError(
            f"Operation not allowed in this phase (read-only allowlist): {operation}")
    if policy.rate_limiter is not None and not policy.rate_limiter.allow(operation):
        raise SecurityError(f"Rate limit exceeded for {operation}")
    for key in ("project", "projectPath", "docs", "docsPath", "snapshot", "csv", "log"):
        if key in args and args[key]:
            args = {**args, key: str(validate_path(args[key], policy.allowed_roots))}
    if args.get("gitRange"):
        validate_git_range(args["gitRange"])
    try:
        result = handler(args)
    except Exception:
        if policy.audit_log is not None:
            policy.audit_log.append(operation, args, ok=False)
        raise
    result = redact(result)
    encoded = json.dumps(result, default=str)
    if len(encoded) > policy.max_output_chars:
        result = {"truncated": True,
                  "note": f"Output bounded at {policy.max_output_chars} chars",
                  "preview": encoded[: policy.max_output_chars]}
    if policy.audit_log is not None:
        policy.audit_log.append(operation, args, ok=True)
    return result


def integrity_manifest(root) -> dict:
    root = Path(root)
    manifest = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.parts and "__pycache__" not in path.parts:
            manifest[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return manifest
