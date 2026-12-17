# Architecture

## Two layers

```
Cursor / Claude / VS Code (MCP client)
        |
        v
Upstream server (repo root, eponce00/twincat-mcp)
  twincat_search / twincat_describe / twincat_execute
  validated operation catalog, scoped expiring grants,
  CONFIRM for high-impact ops, job receipts, cancellation
        |
        +--> XAE automation (build, deploy, PLC objects, HMI)
        +--> ADS (read/write/record, Secure ADS routes)
        |
Expansion (expansion/, this fork's addition)
  read-only operations behind our own security gate
        |
        +--> Offline: project XML (.TcPOU/.TcDUT/.TcGVL/.TcTTO/.tsproj/.tcio)
        +--> Exported runtime data: snapshot JSON, Scope CSV, event logs
        +--> Live: read-only ADS client (ads_client.py) -> snapshot -> Phase 2
```

## Why standalone first

The expansion was built outside the upstream catalog so it could be test-driven
without a Windows/XAE dependency, with its own security layer rather than
inherited trust assumptions. Integration (see
[integration-plan.md](integration-plan.md)) registers each operation in the
catalog; the operation implementations and tests move as-is.

## Design rules

- **Three public tools stay three.** New capability = new catalog operations,
  never new top-level MCP tools. This keeps the client's tool surface small and
  the governance surface auditable.
- **Read-only by default.** Phase 1/2 operations need no grant and cannot write.
  The allowlist in `security.py` refuses write/deploy/ADS-write operations
  outright in the current phase.
- **Offline before live.** Anything computable from project files or exported
  data is computed there first; live ADS is explicit and separate.
- **Stdlib only** in the expansion. No dependency supply-chain surface.
- **Bounded everything.** File-size caps, output truncation with explicit
  markers, socket timeouts, frame-size caps, rate limits.
- **Advisory output.** Analysis results inform a human; they are never a safety
  verdict. A malicious or sloppy project can contain misleading names/comments.

## Data shapes

- **Snapshot JSON** (Phase 2 input, collector output): `tasks`, `slaves`, `axes`,
  `alarms`, plus ADS state/device info when collected live. Sample:
  `expansion/examples/sample-runtime/snapshot.json`.
- **Operation contract**: `expansion/operation-contract.json` shows the catalog
  entry shape for `analysis.impact` (read-only, no grant).
- **Audit log**: append-only JSONL, SHA-256 hash-chained; `verify_chain()`
  detects tampering.
