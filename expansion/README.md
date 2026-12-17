# analysis.impact prototype

Read-only TwinCAT change-impact analysis, built as the first invented
feature for an expanded eponce00/twincat-mcp. Pure Python stdlib, offline,
no XAE, no PLC connection, no writes.

## What it does
Given changed files (and optionally a git diff), it parses
.TcPOU/.TcDUT/.TcGVL/.TcTTO/.tsproj XML, builds the object reference graph,
finds transitive dependents and affected tasks, classifies risk, and
recommends tests + a deploy path + rollback steps.

Risk rules (Viswa's green/yellow/red tiers):
- **Green:** implementation-only or comment-only change -> online-change candidate
- **Yellow:** interface/declaration, GVL, I/O-mapped globals, or unknown
  section (no diff) -> human review before online change
- **Red:** safety/interlock/E-stop objects, DUT/struct layout, persistent/
  retain globals, I/O/system config, real-time task config ->
  download, human-only

## Run it
```powershell
python -m impact --project examples\sample-machine --changed PLC\DUTs\ST_MotorConfig.TcDUT
python -m impact --project C:\Projects\Machine --git-range HEAD~1..HEAD --format json
python -m impact --project C:\Projects\Machine --diff-file change.patch
```

## Test it
```powershell
python -m unittest discover -s tests -v   # 10 tests, synthetic sample machine
```

## Files
- `impact.py` — analyzer + CLI (`analyze_project()` is the library entry)
- `operation-contract.json` — catalog contract for twincat_execute integration
- `examples/sample-machine/` — synthetic TwinCAT project (MAIN, FB_Conveyor,
  FB_SafetyGate, ST_MotorConfig, GVL_IO, GVL_Retain, PlcTask, tsproj)
- `examples/demo-red-struct.md`, `examples/demo-green-impl.md` — sample output

## Known limits (prototype)
- Reference graph is name-based (word match), not a full ST parser; methods,
  properties, actions, and library types are approximated.
- Declaration vs implementation is inferred from diff lines, not XML section
  tracking. No diff supplied = yellow by design.
- No HMI/.NET consumer scanning yet; DUT changes flag it as a required check.
- Next: real-project trial on a copy, XML section-aware diff, symbol-level
  (not just object-level) impact, then register in the fork's catalog.

## Phase 1 standalone (phase1.py + security.py)
Operations: analysis.impact, project.index, project.symbol, project.lint,
io.topology, io.health, motion.axes, license.inventory, docs.search,
system.doctor. All read-only, offline, behind our own security layer
(see SECURITY.md). 31 tests total.

```powershell
python -m phase1 catalog
python -m phase1 --allowed-root C:\Projects index --project C:\Projects\Machine
python -m phase1 io-health --project examples\sample-machine
python -m phase1 docs --docs C:\Docs\InfosysExport "ADS sum read"
```

## Phase 2 diagnostics (phase2.py)
Read-only analyzers over exported runtime data: diagnostics.first_out,
task_health, io_live, axis_health, scope_analyze, log_triage,
cycle_compare, commissioning.io_checkout (plan + punch-list evaluation).
40 tests total. Live ADS collection is integration-phase and must feed
these analyzers through the security gate.

```powershell
python -m phase2 first-out --snapshot snapshot.json
python -m phase2 --allowed-root C:\Projects io-live --project C:\Projects\Machine --snapshot snapshot.json
python -m phase2 checkout --project C:\Projects\Machine
```
