# TwinCAT MCP Expansion — Documentation

This repository is a fork of [eponce00/twincat-mcp](https://github.com/eponce00/twincat-mcp)
(MIT), expanded with read-only project intelligence, diagnostics, an independent
security layer, and a read-only ADS collector. The expansion currently lives in
[`../expansion/`](../expansion/) as standalone, standard-library-only Python so it
can be tested anywhere, then integrated into the upstream operation catalog.

## Who this documentation is for

- **Cursor (or any coding agent) on a Windows machine with TwinCAT XAE installed** —
  start with [cursor-handoff.md](cursor-handoff.md). It tells the agent exactly
  what exists, what is verified, what is not, and what to do next.
- **Humans** — start with [architecture.md](architecture.md), then
  [operations-reference.md](operations-reference.md).

## Index

| Doc | What it covers |
|---|---|
| [cursor-handoff.md](cursor-handoff.md) | Agent handoff: state, guardrails, next tasks in order |
| [architecture.md](architecture.md) | How upstream + expansion fit together |
| [operations-reference.md](operations-reference.md) | Every expansion operation: inputs, outputs, risk |
| [security-model.md](security-model.md) | Threat model and the security layer we built ourselves |
| [local-twincat-setup.md](local-twincat-setup.md) | XAE + Usermode Runtime + trial license + ADS route on Windows |
| [cursor-mcp-config.md](cursor-mcp-config.md) | Registering the MCP server in Cursor |
| [testing-guide.md](testing-guide.md) | Running the 47 tests, adding tests, test-first workflow |
| [example-projects.md](example-projects.md) | Sample machine, building real example projects, checkout flow |
| [integration-plan.md](integration-plan.md) | Moving `expansion/` into the upstream catalog, upstream PR path |
| [roadmap.md](roadmap.md) | Catch-up features, invented differentiators, phases |
| [troubleshooting.md](troubleshooting.md) | ADS, routes, licenses, common failures |

## Status snapshot (2026-12-16)

- Branch `phase1-readonly-intelligence`: expansion under `expansion/`, 47/47 tests
  passing on a synthetic sample machine and an ADS simulator.
- **Not yet verified** on a real TwinCAT project, a real XAE install, or a real
  runtime. That verification is the first job for the local Cursor setup.
- Nothing in the expansion writes to a PLC, downloads a configuration, or changes
  a project. All operations are read-only by design (see
  [security-model.md](security-model.md)).
- No employer code or IP belongs in this repository. Personal projects only.
