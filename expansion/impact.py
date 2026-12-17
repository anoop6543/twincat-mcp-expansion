"""analysis.impact prototype for a TwinCAT MCP server.

Read-only change-impact analysis for TwinCAT 3 projects. Given changed
files (and optionally a unified git diff), it builds the object reference
graph from .TcPOU/.TcDUT/.TcGVL/.TcTTO/.tsproj XML, finds transitive
dependents, classifies risk green/yellow/red, and recommends tests and a
deploy path. It never writes to a PLC or to the project.

Designed to slot into eponce00/twincat-mcp as a new catalog operation
`analysis.impact` behind the existing twincat_search/describe/execute tools.
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

EXTS = {".tcpou", ".tcdut", ".tcgvl", ".tctto", ".tsproj", ".tcio"}
SAFETY_RE = re.compile(r"safety|twinsafe|e-?stop|interlock|fsOE", re.I)
DECL_LINE_RE = re.compile(r"^\s*[A-Za-z_]\w*\s*(AT\s+%[IQM]\*)?\s*:\s*[^=].*;\s*$")
RISK_ORDER = {"green": 0, "yellow": 1, "red": 2}


def _cdata(text: str, tag: str) -> str:
    m = re.search(rf"<{tag}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{tag}>", text, re.S)
    return m.group(1) if m else ""


class TcObject:
    def __init__(self, path: Path, root: Path):
        self.path = path
        self.rel = path.relative_to(root).as_posix()
        self.ext = path.suffix.lower()
        self.text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'<(?:POU|DUT|GVL|Task)\s+Name="([^"]+)"', self.text)
        self.name = m.group(1) if m else path.stem
        self.declaration = _cdata(self.text, "Declaration")
        self.implementation = _cdata(self.text, "ST")
        self.pou_calls = re.findall(r"<PouCall>\s*<Name>([^<]+)</Name>", self.text)


def scan_project(root: Path) -> dict[str, TcObject]:
    objects = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in EXTS and path.stat().st_size <= 4 * 1024 * 1024:
            obj = TcObject(path, root)
            objects[obj.name] = obj
    return objects


def reference_graph(objects: dict[str, TcObject]) -> dict[str, set[str]]:
    """dependents[name] = objects that reference name."""
    dependents: dict[str, set[str]] = {name: set() for name in objects}
    for obj in objects.values():
        haystack = obj.declaration + "\n" + obj.implementation + "\n" + obj.text
        for name in objects:
            if name != obj.name and re.search(rf"\b{re.escape(name)}\b", haystack):
                dependents[name].add(obj.name)
    return dependents


def _diff_lines_by_file(diff_text: str | None) -> dict[str, list[str]]:
    per_file: dict[str, list[str]] = {}
    if not diff_text:
        return per_file
    current = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            m = re.search(r" b/(.+)$", line)
            current = m.group(1).strip() if m else None
            if current:
                per_file.setdefault(current, [])
        elif current and line[:1] in "+-" and not line.startswith(("+++", "---")):
            per_file[current].append(line[1:])
    return per_file


def _is_comment(line: str) -> bool:
    s = line.strip()
    return not s or s.startswith("//") or s.startswith("(*") or s.startswith("*")


def _classify(obj: TcObject | None, rel: str, lines: list[str] | None):
    """Return (risk, reasons, categories)."""
    reasons, cats = [], set()
    name = obj.name if obj else Path(rel).stem
    ext = Path(rel).suffix.lower()
    content = (obj.declaration + obj.implementation) if obj else ""

    if lines is not None and lines and all(_is_comment(l) for l in lines):
        return "green", [f"{name}: comment-only change"], {"comment"}

    if ext in {".tsproj", ".tcio"}:
        return "red", [f"{name}: I/O / system configuration change"], {"io"}
    if ext == ".tctto":
        return "red", [f"{name}: real-time task configuration change (cycle/priority/call)"], {"task"}
    if SAFETY_RE.search(name) or SAFETY_RE.search(content):
        return "red", [f"{name}: safety-related object (safety/interlock/E-stop) — human-only"], {"safety"}
    if ext == ".tcdut":
        return "red", [f"{name}: DUT/struct layout change affects memory layout and all consumers"], {"dut"}
    if ext == ".tcgvl":
        if re.search(r"\b(PERSISTENT|RETAIN)\b", content) or (
            lines and any(re.search(r"\b(PERSISTENT|RETAIN)\b", l) for l in lines)
        ):
            return "red", [f"{name}: persistent/retain global change — data migration risk"], {"retain"}
        if re.search(r"AT\s+%[IQ]", content):
            return "yellow", [f"{name}: I/O-mapped global variable list change"], {"io", "gvl"}
        return "yellow", [f"{name}: global variable list (shared interface) change"], {"gvl"}

    # POU and everything else
    if lines is None:
        return "yellow", [f"{name}: changed section unknown (no diff supplied) — human review"], {"unknown"}
    decl = [l for l in lines if DECL_LINE_RE.match(l) or re.search(
        r"\b(VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|FUNCTION_BLOCK|PROGRAM|METHOD|PROPERTY)\b", l)]
    impl = [l for l in lines if ":=" in l]
    if decl:
        return "yellow", [f"{name}: interface/declaration change — callers must be rechecked"], {"interface"}
    if impl:
        return "green", [f"{name}: implementation-only change, interface unchanged"], {"implementation"}
    return "yellow", [f"{name}: change could not be classified — human review"], {"unknown"}


def analyze_project(project_dir, changed_files, diff_text=None) -> dict:
    root = Path(project_dir)
    objects = scan_project(root)
    dependents = reference_graph(objects)
    by_rel = {o.rel: o for o in objects.values()}
    diff_map = _diff_lines_by_file(diff_text)

    changed_objects, reasons, categories = [], [], set()
    risk = "green"
    for rel in changed_files:
        rel = rel.replace("\\", "/")
        obj = by_rel.get(rel) or next(
            (o for o in objects.values() if o.rel.endswith("/" + rel) or rel.endswith(o.rel)), None
        )
        lines = None
        if diff_text is not None:
            lines = diff_map.get(rel)
            if lines is None:
                lines = next((v for k, v in diff_map.items() if k.endswith(rel) or rel.endswith(k)), [])
        r, why, cats = _classify(obj, rel, lines)
        if RISK_ORDER[r] > RISK_ORDER[risk]:
            risk = r
        reasons.extend(why)
        categories |= cats
        changed_objects.append(obj.name if obj else Path(rel).stem)

    # Transitive dependents
    impacted, queue = set(), list(changed_objects)
    while queue:
        cur = queue.pop()
        for dep in dependents.get(cur, set()):
            if dep not in impacted and dep not in changed_objects:
                queue.append(dep)
                # Tasks are reported under affected_tasks, not as impacted objects.
                if dep not in objects or objects[dep].ext != ".tctto":
                    impacted.add(dep)

    affected_tasks = sorted(
        o.name for o in objects.values()
        if o.ext == ".tctto"
        and (o.name in changed_objects or any(c in changed_objects or c in impacted for c in o.pou_calls))
    )

    tests = []
    if categories != {"comment"}:
        tests.append("engineering.build_verify with expected symbols/types")
        fb = sorted(set(changed_objects) | impacted)
        tests.append(f"TcUnit suites for: {', '.join(fb)}")
    else:
        tests.append("Build only (comment-only change)")
    if "io" in categories:
        tests.append("I/O checkout: point-to-point verification of changed links")
    if "safety" in categories:
        tests.append("Safety validation by a human: E-stop/interlock function test with evidence")
    if "retain" in categories:
        tests.append("Persistent-data check: snapshot, migration and restore rehearsal")
    if "task" in categories:
        tests.append("Task timing check: cycle time, jitter and overrun counters")
    if "dut" in categories:
        tests.append("Consumer contract check: HMI/.NET/ADS clients of changed struct")

    deploy = {
        "green": "online_change_candidate",
        "yellow": "human_review_before_online_change",
        "red": "download_human_only",
    }[risk]

    return {
        "operation": "analysis.impact",
        "risk": risk,
        "changed_files": list(changed_files),
        "changed_objects": sorted(set(changed_objects)),
        "impacted_objects": sorted(impacted),
        "affected_tasks": affected_tasks,
        "reasons": reasons,
        "required_tests": tests,
        "deploy_recommendation": deploy,
        "rollback": [
            "Keep the previous boot project and a persistent-data snapshot before deploying.",
            "If verification fails, restore the previous boot project (human-approved) and restart.",
            "Re-run the required tests above after any rollback.",
        ],
        "grant_required": False,
        "read_only": True,
    }


def render_markdown(result: dict) -> str:
    lines = [
        f"## analysis.impact — risk: **{result['risk'].upper()}**",
        "",
        f"- Changed objects: {', '.join(result['changed_objects']) or 'none'}",
        f"- Impacted objects: {', '.join(result['impacted_objects']) or 'none'}",
        f"- Affected tasks: {', '.join(result['affected_tasks']) or 'none'}",
        f"- Deploy recommendation: `{result['deploy_recommendation']}`",
        "",
        "### Reasons",
        *[f"- {r}" for r in result["reasons"]],
        "",
        "### Required tests",
        *[f"- {t}" for t in result["required_tests"]],
        "",
        "### Rollback",
        *[f"- {r}" for r in result["rollback"]],
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="analysis.impact", description=__doc__)
    ap.add_argument("--project", required=True, help="TwinCAT project/solution folder")
    ap.add_argument("--changed", action="append", default=[], help="Changed file (repeatable)")
    ap.add_argument("--diff-file", help="Unified git diff file")
    ap.add_argument("--git-range", help="e.g. HEAD~1..HEAD (run inside --project repo)")
    ap.add_argument("--format", choices=["json", "markdown"], default="markdown")
    args = ap.parse_args(argv)

    changed, diff_text = list(args.changed), None
    if args.diff_file:
        diff_text = Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
        changed = changed or list(_diff_lines_by_file(diff_text))
    if args.git_range:
        from security import validate_git_range
        validate_git_range(args.git_range)
        diff_text = subprocess.run(
            ["git", "-C", args.project, "diff", args.git_range],
            capture_output=True, text=True, check=True,
        ).stdout
        changed = changed or list(_diff_lines_by_file(diff_text))
    if not changed:
        ap.error("provide --changed, --diff-file, or --git-range")

    result = analyze_project(args.project, changed, diff_text=diff_text)
    print(json.dumps(result, indent=2) if args.format == "json" else render_markdown(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
