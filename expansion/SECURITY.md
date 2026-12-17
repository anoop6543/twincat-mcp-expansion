# Security model — we do not inherit trust from the original

Every operation passes through `security.secure_dispatch` before it runs.
Phase 1 is read-only by allowlist: write/deploy/ADS-write operations are
refused outright, not merely gated, until a later phase adds them behind
signed grants and human confirmation.

## Protections implemented (with attack tests in tests/test_security.py)
- **Operation allowlist** — only the 10 Phase 1 read-only operations exist.
- **Path confinement** — project/docs paths must resolve inside an allowed
  root; `../` traversal and symlink escapes are rejected.
- **XML hardening** — DOCTYPE/ENTITY/external references rejected before
  parsing (XXE and billion-laughs), 4 MiB file-size cap, binary refusal.
- **Secret redaction** at the output boundary: passwords, tokens, API keys,
  Authorization headers, private keys, GitHub/AWS-style tokens.
- **Input validation** — git ranges are pattern-checked (no option or shell
  injection); subprocess calls use argv lists, never a shell.
- **Signed scoped grants** for future write ops: HMAC token bound to one
  operation + one target + expiry, revocable, tamper-evident. A grant is
  not authentication; the MCP host still owns user consent.
- **Hash-chained audit log** — every dispatched operation appends a
  SHA-256-chained JSONL entry; editing history breaks `verify_chain()`.
- **Rate limiting** per operation and **bounded output** size.
- **Integrity manifest** — `MANIFEST.json` holds SHA-256 of every shipped
  file so tampering with the package is detectable.
- **No network, no shell, no eval/pickle, stdlib only** — verified by scan.

## Threats explicitly not solved yet
- A malicious TwinCAT project can still contain misleading names/comments;
  analysis output is advisory, never a safety verdict.
- ADS/runtime operations (later phases) need target allowlists, value-range
  policy, two-person approval for red ops, and a write journal with undo.
- Grant secret management on Windows (DPAPI) is integration-phase work;
  today it comes from `TWINCAT_MCP_GRANT_SECRET`.
- Dependency/supply-chain risk is minimized by stdlib-only, but the fork
  integration must pin and audit upstream dependencies separately.

## Reporting
Found an issue in this layer? Treat it as red-tier: stop, do not deploy,
fix with a failing attack test first, then re-run the full suite.
