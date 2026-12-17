# Cursor Handoff

You are continuing work on the TwinCAT MCP expansion. Read this first, then
[architecture.md](architecture.md) and [security-model.md](security-model.md).

## What exists

- Upstream server (repo root): eponce00/twincat-mcp, MIT. Three public MCP tools
  (`twincat_search`, `twincat_describe`, `twincat_execute`) over a validated
  operation catalog with scoped grants. Do not redesign this; extend it.
- Expansion (`expansion/`): standalone, stdlib-only Python, read-only.
  - `impact.py` — `analysis.impact` change-impact analyzer (offline).
  - `phase1.py` — project index/symbol/lint, I/O topology/health, motion axes,
    license inventory, local docs search, doctor.
  - `phase2.py` — diagnostics over exported runtime data: first-out, task/axis/
    I/O health, Scope CSV analysis, log triage, cycle drift, I/O checkout.
  - `security.py` — our own security layer (allowlist, path confinement,
    XXE-safe XML, redaction, signed grants, hash-chained audit, rate limits).
  - `ads_client.py` — read-only ADS client. **No write methods, by design.**
  - `ads_sim.py` — AMS/TCP simulator for pipeline tests. It is not TwinCAT.
  - `runtime_collect.py` — live collector producing Phase 2 snapshots.
  - `tests/` — 47 tests, all passing. `examples/` — synthetic sample machine,
    sample runtime exports, demo outputs.
- Docs (`docs/`): this folder.

## Verified vs not verified

Verified: 47/47 unit tests; simulator pipeline end to end; secret scan clean.
Not verified: any real TwinCAT project, real XAE, real runtime, real ADS route,
upstream catalog integration. Treat simulator results as pipeline proof only,
never as runtime proof.

## Guardrails (non-negotiable)

1. **Safety tiers.** Green: local edits, local builds/tests. Yellow: human review
   for merges, shared-library changes, test-expectation changes. Red/human-only:
   downloading to a real controller, safety/interlock/E-stop changes, non-local
   deployments, production data/config/credentials.
2. **Read-only first.** New operations default to read-only, no grant. Anything
   that writes needs the grant machinery in `security.py` plus a human decision.
3. **Do not inherit trust from upstream.** Every new operation goes through our
   security gate: allowlist, path confinement, bounded output, redaction.
4. **No employer code/IP** in this repo, in example projects, or in issues/PRs.
5. **No secrets in git.** Credentials via environment variables or secure entry.
   Commit with a GitHub noreply email.
6. **Test-first.** Write the failing test, watch it fail, implement the minimum,
   refactor. Never claim done without fresh test output.
7. **Clean-room competitor features.** Feature ideas from other TwinCAT MCP
   servers are fine; copying their code is not. Honor licenses.
8. **Attribution.** Upstream is MIT; keep notices intact.

## Next tasks, in order

1. **Local verification.** Follow [local-twincat-setup.md](local-twincat-setup.md),
   run the 47 tests on Windows, then run Phase 1 against a real personal TwinCAT
   project and compare `project.index` / `io.health` / `analysis.impact` output
   against what you know is true. Log every mismatch as a test case.
2. **Real runtime collection.** Start Usermode Runtime, add the ADS route, run
   `runtime_collect.py` against it, and feed the snapshot to Phase 2 diagnostics.
3. **Example projects.** Build the projects in
   [example-projects.md](example-projects.md) (conveyor, safety gate, axis) as
   real XAE projects under `examples/` so diagnostics have realistic data.
4. **ADS symbol upload.** Implement index group `0xF00C` parsing with hardened
   length checks (runtime data is untrusted input), then collect task/slave/axis
   detail into the snapshot.
5. **Catalog integration.** Follow [integration-plan.md](integration-plan.md):
   register operations in the upstream catalog as read-only/no-grant, add
   discovery/describe/execute tests, verify the catalog count from source.
6. **Scope qualification.** Upstream Scope capture/status/stop/export are disabled
   pending qualification; qualify them against the local runtime (needs TE13xx).

## Working style

- Small commits, one concern each, conventional messages.
- Update `docs/` in the same commit as behavior changes.
- When a real-project result contradicts a synthetic-sample assumption, the real
  project wins; add a regression test from the real shape (sanitized).
