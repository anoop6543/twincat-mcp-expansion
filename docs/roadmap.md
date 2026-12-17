# Roadmap

Strategy: take the cleanest base (eponce00's three-tool catalog architecture),
close the feature gaps against competing TwinCAT MCP servers, and invent
differentiators they do not have. Clean-room: ideas yes, code no.

## Catch-up gaps (present in competitors, missing here)

- Qualify Scope capture/status/stop/export (upstream-disabled; needs TE13xx).
- I/O and EtherCAT tree editing, scanning, linking, CoE/SDO, ESI/PDO inspection,
  topology diff, slave diagnostics, distributed-clock status.
- Motion/NC diagnostics beyond axis inventory.
- TwinSAFE read-only audit before any safety editing.
- Library manager and dependency graph.
- Offline intelligence: symbol-to-file/line, references, call graph, lint,
  semantic ST diff. *(Phase 1 covers index/symbol/lint; call graph and semantic
  diff remain.)*
- Beckhoff Infosys documentation grounding. *(Local docs search is the stand-in.)*
- Runtime depth: typed structs/arrays/enums/time, atomic sum reads,
  notifications, triggered recording, jitter/task metrics, license inventory,
  target files/logs. *(Phase 2 covers exported-data diagnostics; live typed
  reads remain.)*
- HMI/Visualization authoring and binding validation.
- Signed installer, one-click client registration, read-only/core/full profiles,
  doctor/health check. *(Doctor exists in Phase 1.)*
- CI/headless mode with JUnit output.

## Invented differentiators

- `analysis.impact` Change Impact Analyzer. *(Built, Phase 1.)*
- Deploy Flight Recorder: snapshot, verification probes, human-approved rollback.
- Commissioning Copilot: generated I/O checkout, polarity/scaling checks,
  evidence, punch list, sign-off. *(Checkout plan + punch list built, Phase 2.)*
- Cross-stack trace across TwinCAT, .NET, Temporal, database, Grafana.
- First-out fault and alarm intelligence. *(Built, Phase 2.)*
- State-machine verifier. Determinism/jitter lab. Calibration assistant.
  Motion-tuning assistant.
- TcUnit test generation and mutation testing.
- Virtual commissioning and fault injection. Golden-cycle replay.
  *(Cycle drift built, Phase 2.)*
- Fleet drift and staged rollout. Security/compliance audit.
- Typed .NET/Python ADS client generation from TMC symbols.
- Persistent/retained data manager. Recipe/parameter manager.
- As-built documentation and FAT evidence pack.
- Local knowledge grounding over manuals/schematics/BOM/incident history.
- Agent write sandbox: per-target policy, allowlists, ranges, rate limits,
  dry-run simulation, approvals, undo journal.

## Phases

1. **Phase 0** — fork hygiene, upstream sync, CI with fake workers, doctor,
   Cursor read-only profile.
2. **Phase 1** — read-only intelligence. *(Built standalone, 47 tests with
   Phase 2 + security + ADS.)*
3. **Phase 2** — diagnostics and commissioning. *(Built standalone over
   exported data + live collector.)*
4. **Phase 3** — guarded action. *(Design only; human decision required.)*
5. **Phase 4** — fleet and compliance. *(Design only.)*
