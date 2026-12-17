"""Phase 2 diagnostics + commissioning (standalone, read-only).

Works on exported runtime data (snapshot JSON, Scope CSV, event log text)
so it is useful offline and safe: nothing here connects to or writes to a
controller. Live ADS collection arrives in the integration phase and must
feed these same analyzers through the security gate.

Operations:
  diagnostics.first_out       first fault + cascade timeline
  diagnostics.task_health     jitter / overrun analysis per task
  diagnostics.io_live         expected topology vs live slave states
  diagnostics.axis_health     homing, following error, drive errors
  diagnostics.scope_analyze   channel stats + threshold crossings
  diagnostics.log_triage      severity counts, recurring errors
  diagnostics.cycle_compare   golden-cycle drift vs baseline
  commissioning.io_checkout   checkout plan generation + results punch list
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from phase1 import io_topology
from security import SecurityPolicy, redact, safe_read_text, secure_dispatch

PHASE2_OPS = [
    "diagnostics.first_out", "diagnostics.task_health", "diagnostics.io_live",
    "diagnostics.axis_health", "diagnostics.scope_analyze",
    "diagnostics.log_triage", "diagnostics.cycle_compare",
    "commissioning.io_checkout",
]


def _load_json(path):
    return json.loads(safe_read_text(Path(path)))


def first_out(alarms: list[dict]) -> dict:
    ordered = sorted(alarms, key=lambda a: a.get("ts", ""))
    errors = [a for a in ordered if str(a.get("severity", "")).lower() in {"error", "critical"}]
    first = errors[0] if errors else (ordered[0] if ordered else None)
    return {
        "operation": "diagnostics.first_out",
        "first_out": first,
        "cascade": ordered,
        "error_count": len(errors),
        "note": "First-out is the earliest error; later errors are usually cascade. "
                "Verify against safety logic before acting.",
    }


def task_health(snapshot: dict) -> dict:
    tasks = []
    for task in snapshot.get("tasks", []):
        samples = [float(s) for s in task.get("samples_ms", [])]
        cycle = float(task.get("cycle_ms", 0)) or None
        findings = []
        if task.get("overruns"):
            findings.append(f"{task['overruns']} cycle overrun(s) reported")
        max_ms = max(samples) if samples else None
        mean_ms = statistics.fmean(samples) if samples else None
        jitter = (max(samples) - min(samples)) if len(samples) > 1 else 0.0
        if cycle and max_ms and max_ms > cycle * 1.2:
            findings.append(f"max cycle {max_ms} ms exceeds 120% of {cycle} ms cycle")
        if cycle and jitter > cycle * 0.3:
            findings.append(f"jitter {jitter:.2f} ms exceeds 30% of cycle")
        tasks.append({
            "name": task.get("name"), "cycle_ms": cycle,
            "mean_ms": round(mean_ms, 3) if mean_ms else None,
            "max_ms": max_ms, "jitter_ms": round(jitter, 3),
            "overruns": task.get("overruns", 0),
            "healthy": not findings, "findings": findings,
        })
    return {"operation": "diagnostics.task_health", "tasks": tasks,
            "healthy": all(t["healthy"] for t in tasks)}


def io_live(project_dir, snapshot: dict) -> dict:
    topo = io_topology(project_dir)
    expected = {b["name"] for b in topo["boxes"]}
    findings = []
    seen = set()
    for slave in snapshot.get("slaves", []):
        name = slave.get("name")
        seen.add(name)
        if slave.get("state") != "OP":
            findings.append({"severity": "warning",
                             "message": f"{name} in {slave.get('state')}, expected OP"})
        if slave.get("crc_errors"):
            findings.append({"severity": "warning",
                             "message": f"{name} has {slave['crc_errors']} CRC error(s), check cabling/EMC"})
        if slave.get("lost_frames"):
            findings.append({"severity": "warning",
                             "message": f"{name} lost {slave['lost_frames']} frame(s)"})
    for missing in sorted(expected - seen):
        findings.append({"severity": "error",
                         "message": f"{missing} in project topology but absent live"})
    return {"operation": "diagnostics.io_live", "findings": findings,
            "healthy": not findings}


def axis_health(snapshot: dict, following_error_limit_mm: float = 1.0) -> dict:
    axes = []
    for axis in snapshot.get("axes", []):
        findings = []
        if not axis.get("homed"):
            findings.append("axis not homed")
        fe = axis.get("following_error_mm")
        if fe is not None and abs(float(fe)) > following_error_limit_mm:
            findings.append(f"following error {fe} mm exceeds {following_error_limit_mm} mm limit")
        if axis.get("drive_error"):
            findings.append(f"drive error {axis['drive_error']}")
        if str(axis.get("state", "")).lower() == "error":
            findings.append("axis in error state")
        axes.append({"name": axis.get("name"), "healthy": not findings, "findings": findings})
    return {"operation": "diagnostics.axis_health", "axes": axes,
            "healthy": all(a["healthy"] for a in axes)}


def scope_analyze(csv_path, threshold: float | None = None) -> dict:
    text = safe_read_text(Path(csv_path))
    rows = list(csv.DictReader(text.splitlines()))
    channels = []
    if rows:
        for name in rows[0]:
            if name.lower().startswith("time"):
                continue
            values, crossings = [], []
            prev = None
            for row in rows:
                try:
                    value = float(row[name])
                except (TypeError, ValueError):
                    continue
                values.append(value)
                if threshold is not None and prev is not None \
                        and prev < threshold <= value:
                    crossings.append({"time": row.get("time_s"), "value": value})
                prev = value
            if values:
                channels.append({
                    "name": name, "samples": len(values),
                    "min": min(values), "max": max(values),
                    "mean": round(statistics.fmean(values), 4),
                    "threshold_crossings": crossings,
                })
    return {"operation": "diagnostics.scope_analyze", "channels": channels}


_LOG_RE = re.compile(r"^(?P<ts>\S+ \S+)\s+(?P<sev>INFO|WARN|WARNING|ERROR|CRITICAL)\s+(?P<src>\S+)\s+(?P<msg>.*)$")


def log_triage(log_path) -> dict:
    counts: Counter = Counter()
    messages: Counter = Counter()
    for line in safe_read_text(Path(log_path)).splitlines():
        m = _LOG_RE.match(line.strip())
        if not m:
            continue
        counts[m.group("sev")] += 1
        if m.group("sev") in {"ERROR", "CRITICAL", "WARN", "WARNING"}:
            messages[redact(m.group("msg"))] += 1
    recurring = [{"message": msg, "count": n}
                 for msg, n in messages.most_common() if n > 1]
    return {"operation": "diagnostics.log_triage", "counts": dict(counts),
            "recurring": recurring}


def cycle_compare(baseline: dict, current: dict, drift_limit_pct: float = 15.0) -> dict:
    tasks, drift = [], False
    for name, base in baseline.items():
        cur = current.get(name)
        if not cur:
            continue
        mean_drift = (cur["mean_ms"] - base["mean_ms"]) / base["mean_ms"] * 100
        if abs(mean_drift) > drift_limit_pct:
            drift = True
        tasks.append({"name": name, "mean_drift_pct": round(mean_drift, 2),
                      "baseline_max_ms": base.get("max_ms"),
                      "current_max_ms": cur.get("max_ms")})
    return {"operation": "diagnostics.cycle_compare", "tasks": tasks,
            "drift_detected": drift}


def io_checkout_plan(project_dir) -> dict:
    topo = io_topology(project_dir)
    steps = []
    for link in topo["links"]:
        steps.append({
            "var": link["var"], "channel": link.get("channel"),
            "action": f"Actuate field device for {link['var']}, verify PLC value toggles",
            "expected": "value matches field state, no flicker for 5 s",
            "evidence": "initials + timestamp, photo optional",
        })
    for var in topo["unlinked_io_vars"]:
        steps.append({
            "var": var, "channel": None,
            "action": f"WARNING: {var} is not linked in system configuration",
            "expected": "link it or remove it before checkout",
            "evidence": "engineer decision recorded",
        })
    lines = ["# I/O checkout plan", ""]
    for i, step in enumerate(steps, 1):
        lines.append(f"{i}. [ ] {step['action']} (expected: {step['expected']}; "
                     f"evidence: {step['evidence']})")
    lines += ["", "## Sign-off", "", "Engineer: __________  Date: __________",
              "Witness: __________  Punch list attached: [ ]"]
    return {"operation": "commissioning.io_checkout", "steps": steps,
            "markdown": "\n".join(lines)}


def io_checkout_evaluate(plan: dict, results: dict) -> dict:
    punch = []
    checked = {r["var"]: r for r in results.get("results", [])}
    for step in plan["steps"]:
        result = checked.get(step["var"])
        if result is None:
            punch.append({"var": step["var"], "issue": "not checked"})
        elif result.get("observed") != result.get("expected"):
            punch.append({"var": step["var"],
                          "issue": f"observed {result.get('observed')}, expected {result.get('expected')}"})
    return {"operation": "commissioning.io_checkout.evaluate",
            "passed": not punch, "punch_list": punch}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="twincat-phase2")
    ap.add_argument("--allowed-root", action="append", default=[])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalog")
    for name in ["first-out", "task-health", "axis-health"]:
        p = sub.add_parser(name); p.add_argument("--snapshot", required=True)
    p = sub.add_parser("io-live"); p.add_argument("--project", required=True); p.add_argument("--snapshot", required=True)
    p = sub.add_parser("scope"); p.add_argument("--csv", required=True); p.add_argument("--threshold", type=float)
    p = sub.add_parser("log"); p.add_argument("--log", required=True)
    p = sub.add_parser("checkout"); p.add_argument("--project", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "catalog":
        result = {"operations": [{"operation": op, "grant": "none", "read_only": True}
                                 for op in PHASE2_OPS]}
        print(json.dumps(result, indent=2))
        return 0
    snap = _load_json(args.snapshot) if getattr(args, "snapshot", None) else None
    dispatch = {
        "first-out": ("diagnostics.first_out", lambda: first_out(snap.get("alarms", []))),
        "task-health": ("diagnostics.task_health", lambda: task_health(snap)),
        "axis-health": ("diagnostics.axis_health", lambda: axis_health(snap)),
        "io-live": ("diagnostics.io_live", lambda: io_live(args.project, snap)),
        "scope": ("diagnostics.scope_analyze", lambda: scope_analyze(args.csv, args.threshold)),
        "log": ("diagnostics.log_triage", lambda: log_triage(args.log)),
        "checkout": ("commissioning.io_checkout", lambda: io_checkout_plan(args.project)),
    }
    op, handler = dispatch[args.cmd]
    if args.allowed_root:
        gate_args = {k: getattr(args, k) for k in ("project", "snapshot", "csv", "log")
                     if getattr(args, k, None)}
        policy = SecurityPolicy(allowed_roots=args.allowed_root,
                                allowed_operations=set(PHASE2_OPS))
        result = secure_dispatch(op, lambda _a: handler(), gate_args, policy)
    else:
        result = redact(handler())
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
