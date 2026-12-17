# Testing Guide

## Run the suite

```powershell
cd expansion
python -m unittest discover -s tests -v
```

Expect **47 tests, OK**: 10 impact, 9 Phase 1, 12 security, 9 Phase 2, 7 ADS.
Python 3.12+, standard library only — nothing to pip install.

## Workflow: test-first, always

1. Write the failing test. Run it. Watch it fail for the right reason.
2. Implement the minimum to pass.
3. Refactor with the suite green.
4. Never claim done without fresh test output in the same session.

## What each test file guards

| File | Guards |
|---|---|
| `tests/test_impact.py` | risk classification, impacted-object graph, affected tasks, required-test derivation |
| `tests/test_phase1.py` | index/symbol/lint, I/O topology/health findings, axes, licenses, docs search ranking, doctor |
| `tests/test_security.py` | allowlist refusals, path traversal/symlink/null-byte, XXE + billion laughs, redaction, grant tamper/expiry/revocation, audit-chain tamper, rate limits |
| `tests/test_phase2.py` | first-out selection, task overrun flagging, I/O live mismatches, axis health, Scope crossings, log triage, checkout punch list |
| `tests/test_ads.py` | ADS frame parsing, invoke-id/command checks, simulator pipeline, collector snapshot shape |

## Adding real-project tests

The synthetic sample machine (`expansion/examples/sample-machine/`) is a
starting point, not proof. When real XAE projects exist:

- Sanitize before committing: no employer code, no customer names, no real
  network addresses or credentials.
- Prefer minimal repro projects that pin one behavior (e.g. a struct used by an
  FB and an HMI binding) over dumping a whole machine project.
- Every real-world mismatch found in `project.index` / `io.health` /
  `analysis.impact` becomes a regression test in the same commit as the fix.
- Simulator tests prove the pipeline; label them as such. Runtime claims need
  a real runtime run recorded in the commit or PR description.

## Security tests are not optional

Any new operation ships with: allowlist entry, path-confinement test if it
takes paths, redaction test if it returns file/log content, bounded-output
test if output scales with input size, and a refusal test for the nearest
write-shaped misuse.
