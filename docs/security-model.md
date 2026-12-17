# Security Model

Principle: **do not inherit trust assumptions from the original server.** The
expansion implements and tests its own security layer (`expansion/security.py`,
`expansion/SECURITY.md`) around every operation.

## Threats considered

- A malicious or corrupted TwinCAT project (XXE, billion laughs, path tricks,
  misleading names) fed to offline analysis.
- Prompt-injected instructions in project files, docs, or logs trying to make
  the agent write, deploy, or exfiltrate.
- Secrets sitting in project files, configs, or logs leaking through tool output.
- A hostile or buggy runtime returning malformed ADS frames.
- An agent (or a compromised client) attempting operations beyond read-only.
- Supply-chain risk from dependencies.

## Controls implemented and tested

- **Operation allowlist.** Phase 1/2 read-only operations only; write/deploy/
  ADS-write operations are refused outright in the current phase.
- **Path confinement.** Project/docs/snapshot/CSV/log paths must resolve inside
  allowed roots. `../` traversal, symlink escapes, and null-byte paths rejected.
- **XML hardening.** DOCTYPE/ENTITY/external references rejected before parsing;
  4 MiB file-size cap; binary files refused.
- **Secret redaction at the output boundary.** Passwords, tokens, API keys,
  Authorization headers, private keys, GitHub/AWS-style tokens; dictionary keys
  containing password/token/secret/api-key are redacted.
- **Input validation.** Git ranges pattern-checked; subprocess is argv-based,
  never shell-based.
- **Signed scoped grants** (for future write operations): HMAC token bound to one
  operation, one target, expiry, revocation. Tamper, wrong operation/target,
  expiry, and revocation are tested. Secret from `TWINCAT_MCP_GRANT_SECRET`;
  Windows DPAPI storage is integration-phase work.
- **Hash-chained audit log.** Append-only JSONL; tampering breaks verification.
- **Rate limiting** per operation. **Bounded output** with explicit truncation
  markers.
- **Integrity manifest.** `expansion/MANIFEST.json` holds SHA-256 hashes of
  shipped files.
- **ADS client hardening.** 1 MiB frame cap, socket timeout, response command
  and invoke-id checks, host validation, truncation checks. No write methods.
- **Stdlib only, no network** in Phase 1/2 analyzers. Live ADS is separate and
  explicit.

## Limits, stated plainly

- Analysis output is advisory, never a safety verdict.
- Future write operations still need: target allowlists, value-range policy,
  two-person approval for red operations, and a write journal with undo.
- Grant-secret management on Windows (DPAPI) is not done yet.
- Fork integration must pin and audit upstream dependencies separately.
- ADS symbol-upload parsing (index group `0xF00C`) must treat nested length
  fields as untrusted input.
- Plain ADS (48898) is bench-only. Secure ADS (8016, TLS) before non-bench use.
  Never expose ADS or RDP to the public internet; use Tailscale/VPN.
