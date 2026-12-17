import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "examples" / "sample-machine"

from security import (  # noqa: E402
    AuditLog,
    GrantManager,
    RateLimiter,
    SecurityError,
    SecurityPolicy,
    parse_xml_safe,
    redact,
    secure_dispatch,
    validate_git_range,
    validate_path,
)


class SecurityTests(unittest.TestCase):
    def test_path_traversal_blocked(self):
        with self.assertRaises(SecurityError):
            validate_path(SAMPLE / ".." / ".." / "etc", [SAMPLE])

    def test_path_inside_allowed(self):
        p = validate_path(SAMPLE / "Machine.tsproj", [SAMPLE])
        self.assertTrue(str(p).endswith("Machine.tsproj"))

    def test_symlink_escape_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            outside = Path(td) / "secret.txt"
            outside.write_text("secret")
            link = SAMPLE / "evil-link"
            try:
                link.symlink_to(outside)
            except OSError:
                self.skipTest("symlinks unavailable")
            try:
                with self.assertRaises(SecurityError):
                    validate_path(link, [SAMPLE])
            finally:
                link.unlink()

    def test_xxe_rejected(self):
        xxe = """<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>
        <TcSmProject><Project>&x;</Project></TcSmProject>"""
        with self.assertRaises(SecurityError):
            parse_xml_safe(xxe)

    def test_billion_laughs_rejected(self):
        payload = '<!DOCTYPE lolz [<!ENTITY lol "lollollol">]><r>&lol;</r>'
        with self.assertRaises(SecurityError):
            parse_xml_safe(payload)

    def test_secret_redaction(self):
        out = redact({"msg": "password=hunter2 token: abc123 Authorization: Bearer xyz",
                      "nested": ["api_key=AKIA123", "normal text"]})
        blob = str(out)
        for secret in ["hunter2", "abc123", "xyz", "AKIA123"]:
            self.assertNotIn(secret, blob)
        self.assertIn("normal text", blob)
        self.assertIn("[REDACTED]", blob)

    def test_git_range_injection_blocked(self):
        for bad in ["--upload-pack=touch /tmp/x", "HEAD; rm -rf /", "$(evil)", "-x"]:
            with self.assertRaises(SecurityError):
                validate_git_range(bad)
        self.assertEqual(validate_git_range("HEAD~1..HEAD"), "HEAD~1..HEAD")

    def test_grant_scope_expiry_tamper(self):
        gm = GrantManager(secret=b"test-secret")
        token = gm.issue("workflow.deploy", target="1.2.3.4.1.1", ttl_seconds=60)
        self.assertTrue(gm.verify(token, "workflow.deploy", "1.2.3.4.1.1"))
        self.assertFalse(gm.verify(token, "workflow.deploy", "9.9.9.9.1.1"))  # wrong target
        self.assertFalse(gm.verify(token, "runtime.write_var", "1.2.3.4.1.1"))  # wrong op
        self.assertFalse(gm.verify(token[:-2] + "xx", "workflow.deploy", "1.2.3.4.1.1"))  # tamper
        expired = gm.issue("workflow.deploy", target="1.2.3.4.1.1", ttl_seconds=-1)
        self.assertFalse(gm.verify(expired, "workflow.deploy", "1.2.3.4.1.1"))
        gm.revoke(token)
        self.assertFalse(gm.verify(token, "workflow.deploy", "1.2.3.4.1.1"))

    def test_audit_chain_tamper_evident(self):
        with tempfile.TemporaryDirectory() as td:
            log = AuditLog(Path(td) / "audit.jsonl")
            log.append("project.index", {"project": "sample"}, ok=True)
            log.append("io.health", {"project": "sample"}, ok=True)
            self.assertTrue(log.verify_chain())
            text = (Path(td) / "audit.jsonl").read_text()
            (Path(td) / "audit.jsonl").write_text(text.replace("io.health", "io.hacked"))
            self.assertFalse(log.verify_chain())

    def test_rate_limiter(self):
        rl = RateLimiter(max_calls=2, window_seconds=60)
        self.assertTrue(rl.allow("project.index"))
        self.assertTrue(rl.allow("project.index"))
        self.assertFalse(rl.allow("project.index"))

    def test_secure_dispatch_blocks_unknown_and_write_ops(self):
        policy = SecurityPolicy(allowed_roots=[SAMPLE])
        with self.assertRaises(SecurityError):
            secure_dispatch("runtime.write_var", lambda args: {}, {}, policy)
        with self.assertRaises(SecurityError):
            secure_dispatch("evil.op", lambda args: {}, {}, policy)

    def test_secure_dispatch_confines_paths_and_redacts(self):
        policy = SecurityPolicy(allowed_roots=[SAMPLE])
        with self.assertRaises(SecurityError):
            secure_dispatch("project.index", lambda args: {}, {"project": "/etc"}, policy)
        out = secure_dispatch(
            "project.index",
            lambda args: {"note": "password=hunter2"},
            {"project": str(SAMPLE)},
            policy,
        )
        self.assertNotIn("hunter2", str(out))


if __name__ == "__main__":
    unittest.main()
