# Operations Reference

All expansion operations are read-only and require no grant. Inputs that name
paths are confined to allowed roots by the security gate.

## Phase 1 — offline project intelligence (`expansion/phase1.py`, `impact.py`)

| Operation | Input | Output |
|---|---|---|
| `analysis.impact` | project folder + changed files / unified diff / git range | risk (green/yellow/red), changed + impacted objects, affected tasks, reasons, required tests, deploy recommendation, rollback steps |
| `project.index` | project folder | objects, types, files, FB interfaces, references + referenced-by graph |
| `project.symbol` | project folder + symbol name | file and line of definition |
| `project.lint` | project folder | naming, unused-object, TODO/FIXME findings |
| `io.topology` | project folder | devices, boxes, links, I/O variables, unlinked I/O variables |
| `io.health` | project folder | unlinked, duplicate-link, disabled-box findings |
| `motion.axes` | project folder | NC axis inventory from system configuration |
| `license.inventory` | project folder (+ optional license folder) | licenses and library references found |
| `docs.search` | docs folder + query | ranked, line-cited matches (local Infosys stand-in) |
| `system.doctor` | project folder | project exists, objects found, `.tsproj` found, `MAIN` present, read-only status, XXE-marker check |

### `analysis.impact` risk rules

- **Green** — implementation-only or comment-only change →
  `online_change_candidate`.
- **Yellow** — interface/declaration change, ordinary GVL/shared-interface
  change, I/O-mapped global change, unknown section (no diff) →
  `human_review_before_online_change`.
- **Red** — safety/interlock/E-stop/TwinSAFE object, DUT/struct layout change,
  persistent/retain global change, I/O or system configuration change, real-time
  task configuration change → `download_human_only`.

Required tests are derived per change: build verification, TcUnit suites for
changed/impacted objects, I/O point-to-point checkout, human safety validation,
persistent-data snapshot/migration rehearsal, task timing/jitter checks,
HMI/.NET/ADS consumer contract checks for struct changes.

Known limits: reference graph is name-based word matching, not a full ST parser;
methods/properties/actions/library types are approximated; declaration vs
implementation is inferred from diff lines; no HMI/.NET consumer scanning yet.

CLI:

```powershell
python -m impact --project C:\Projects\YourMachine --git-range HEAD~1..HEAD
python -m impact --project C:\Projects\YourMachine --changed PLC\POUs\FB_X.TcPOU --format json
```

## Phase 2 — diagnostics over exported runtime data (`expansion/phase2.py`)

| Operation | Input | Output |
|---|---|---|
| `diagnostics.first_out` | snapshot alarms | earliest error + cascade timeline |
| `diagnostics.task_health` | snapshot tasks | jitter, mean/max cycle, overruns |
| `diagnostics.io_live` | project + snapshot slaves | expected topology vs live states (PREOP, CRC, lost frames, missing slaves) |
| `diagnostics.axis_health` | snapshot axes | homing, following error, drive error, error state |
| `diagnostics.scope_analyze` | Scope CSV + thresholds | channel statistics, threshold crossings |
| `diagnostics.log_triage` | event log text | severity counts, recurring messages |
| `diagnostics.cycle_compare` | snapshot + baseline | golden-cycle drift (default threshold 15%) |
| `commissioning.io_checkout` | project (+ optional results) | point-to-point checkout plan (action, expected, evidence, sign-off) and punch-list evaluation |

## Live collection (`expansion/runtime_collect.py`, `ads_client.py`)

Read-only ADS over AMS/TCP (default port 48898): `read_state()`,
`read_device_info()`, `read(index_group, index_offset, length)`. No write
methods exist. The collector emits a Phase 2 snapshot and runs diagnostics.

```powershell
python -m runtime_collect --host <target-ip> --net-id <target-ip>.1.1 --project C:\Projects\Machine
python -m runtime_collect --simulate   # local simulator, pipeline test only
```

ADS state RUN = 5, CONFIG = 15. PLC runtime AMS port is commonly 851.
Secure ADS (TLS, port 8016) is required before any non-bench use.
