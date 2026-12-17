"""Phase 1 read-only intelligence for a TwinCAT MCP server (standalone).

Operations (all read-only, offline, stdlib only):
  analysis.impact   (in impact.py)
  project.index     objects, interfaces, reference/call graph
  project.symbol    symbol -> file:line
  project.lint      naming / unused / TODO findings
  io.topology       EtherCAT devices, boxes, links, unlinked I/O vars
  io.health         unlinked / duplicate / disabled findings
  motion.axes       NC axis inventory from system configuration
  license.inventory licenses + library references found in project files
  docs.search       cited search over a local docs folder (Infosys stand-in)
  system.doctor     project sanity checks

Built standalone first; designed to register into the eponce00/twincat-mcp
operation catalog later without changing these function signatures.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from impact import analyze_project, reference_graph, scan_project
from security import (SecurityError, SecurityPolicy, parse_xml_safe, redact,
                      safe_read_text, secure_dispatch, validate_git_range)

TYPE_BY_EXT = {".tcpou": "POU", ".tcdut": "DUT", ".tcgvl": "GVL",
               ".tctto": "Task", ".tsproj": "System", ".tcio": "IO"}


def _interface(declaration: str) -> dict:
    iface = {"inputs": [], "outputs": [], "in_outs": []}
    section = None
    for line in declaration.splitlines():
        s = line.strip()
        if s.startswith("VAR_INPUT"):
            section = "inputs"
        elif s.startswith("VAR_OUTPUT"):
            section = "outputs"
        elif s.startswith("VAR_IN_OUT"):
            section = "in_outs"
        elif s.startswith("END_VAR"):
            section = None
        elif section:
            m = re.match(r"([A-Za-z_]\w*)\s*:", s)
            if m:
                iface[section].append(m.group(1))
    return iface


def index_project(project_dir) -> dict:
    root = Path(project_dir)
    objects = scan_project(root)
    dependents = reference_graph(objects)
    out = []
    for obj in sorted(objects.values(), key=lambda o: o.name):
        refs = sorted(
            name for name in objects
            if name != obj.name
            and re.search(rf"\b{re.escape(name)}\b", obj.declaration + obj.implementation)
        )
        out.append({
            "name": obj.name,
            "type": TYPE_BY_EXT.get(obj.ext, obj.ext),
            "file": obj.rel,
            "interface": _interface(obj.declaration),
            "references": refs,
            "referenced_by": sorted(dependents.get(obj.name, set())),
        })
    return {"operation": "project.index", "objects": out, "count": len(out)}


def find_symbol(project_dir, query: str) -> list[dict]:
    root = Path(project_dir)
    hits = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {
            ".tcpou", ".tcdut", ".tcgvl", ".tctto", ".tsproj", ".tcio", ".plcproj"
        }:
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(rf"\b{re.escape(query)}\b", line):
                hits.append({"symbol": query, "file": path.relative_to(root).as_posix(),
                             "line": i, "text": redact(line.strip()[:160])})
    return hits


def lint_project(project_dir) -> list[dict]:
    root = Path(project_dir)
    objects = scan_project(root)
    dependents = reference_graph(objects)
    findings = []
    for obj in objects.values():
        if obj.ext == ".tcpou" and obj.declaration.strip().startswith("FUNCTION_BLOCK") \
                and not obj.name.startswith("FB_"):
            findings.append({"severity": "warning", "object": obj.name,
                             "message": "Function block name should start with FB_"})
        if obj.ext == ".tcdut" and not obj.name.startswith(("ST_", "E_", "T_")):
            findings.append({"severity": "warning", "object": obj.name,
                             "message": "DUT name should start with ST_/E_/T_"})
        if obj.ext in {".tcpou", ".tcdut"} and not dependents.get(obj.name) \
                and obj.name not in {"MAIN"}:
            findings.append({"severity": "info", "object": obj.name,
                             "message": "Object is not referenced by any other object"})
        if re.search(r"\b(TODO|FIXME)\b", obj.declaration + obj.implementation):
            findings.append({"severity": "warning", "object": obj.name,
                             "message": "TODO/FIXME left in source"})
    return findings


def _tsproj_root(project_dir):
    for path in sorted(Path(project_dir).rglob("*.tsproj")):
        try:
            return path, parse_xml_safe(safe_read_text(path))
        except (SecurityError, OSError):
            continue
    return None, None


def io_topology(project_dir) -> dict:
    root = Path(project_dir)
    _, xml = _tsproj_root(root)
    devices, boxes, links = [], [], []
    if xml is not None:
        for dev in xml.iter("Device"):
            devices.append({"name": dev.get("Name"), "type": dev.get("Type")})
        for box in xml.iter("Box"):
            boxes.append({"name": box.get("Name"), "type": box.get("Type"),
                          "disabled": box.get("Disabled", "").lower() == "true"})
        for link in xml.iter("Link"):
            if link.get("Var"):
                links.append({"var": link.get("Var"), "channel": link.get("Channel")})
    # I/O-mapped globals from GVLs
    io_vars = []
    for obj in scan_project(root).values():
        if obj.ext == ".tcgvl":
            for m in re.finditer(r"^\s*([A-Za-z_]\w*)\s+AT\s+%[IQ]", obj.declaration, re.M):
                io_vars.append(f"{obj.name}.{m.group(1)}")
    linked = {l["var"] for l in links}
    return {
        "operation": "io.topology",
        "devices": devices,
        "boxes": boxes,
        "links": links,
        "io_vars": sorted(io_vars),
        "unlinked_io_vars": sorted(v for v in io_vars if v not in linked),
    }


def io_health(project_dir) -> dict:
    topo = io_topology(project_dir)
    findings = []
    for var in topo["unlinked_io_vars"]:
        findings.append({"severity": "warning", "message": f"Unlinked I/O variable: {var}"})
    seen = {}
    for link in topo["links"]:
        seen[link["var"]] = seen.get(link["var"], 0) + 1
    for var, n in seen.items():
        if n > 1:
            findings.append({"severity": "warning",
                             "message": f"Duplicate I/O link for {var} ({n} links)"})
    for box in topo["boxes"]:
        if box["disabled"]:
            findings.append({"severity": "info", "message": f"Disabled I/O box: {box['name']}"})
    return {"operation": "io.health", "findings": findings,
            "healthy": not any(f["severity"] == "warning" for f in findings)}


def motion_axes(project_dir) -> dict:
    _, xml = _tsproj_root(project_dir)
    axes = []
    if xml is not None:
        for axis in xml.iter("Axis"):
            axes.append({"name": axis.get("Name"), "id": axis.get("Id"),
                         "type": axis.get("Type"), "encoder": axis.get("Encoder"),
                         "drive": axis.get("Drive")})
    return {"operation": "motion.axes", "axes": axes, "count": len(axes)}


def license_inventory(project_dir, license_dir=None) -> dict:
    root = Path(project_dir)
    _, xml = _tsproj_root(root)
    licenses = []
    if xml is not None:
        for lic in xml.iter("License"):
            licenses.append({"id": lic.get("Id"), "name": lic.get("Name"), "source": "tsproj"})
    # Infer from feature markers in project text
    text = ""
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".tsproj", ".plcproj", ".tcpou"}:
            text += path.read_text(encoding="utf-8", errors="replace")
    for lid, name, marker in [
        ("TE1200", "TwinCAT 3 PLC Static Analysis", "static.?analysis"),
        ("TE13xx", "TwinCAT 3 Scope", r"\.tcscopex|Scope"),
        ("TF1700", "TwinCAT 3 CoAgent for Operations", "CoAgent"),
    ]:
        if re.search(marker, text, re.I) and lid not in {l["id"] for l in licenses}:
            licenses.append({"id": lid, "name": name, "source": "inferred"})
    libs = [{"name": m} for m in sorted(set(
        re.findall(r'PlaceholderReference\s+Include="([^"]+)"', text)))]
    found = []
    if license_dir:
        found = sorted(p.name for p in Path(license_dir).glob("*") if p.is_file())
    return {"operation": "license.inventory", "licenses": licenses,
            "library_references": libs, "license_files_found": found}


def docs_search(docs_dir, query: str, limit: int = 10) -> list[dict]:
    root = Path(docs_dir)
    terms = [t.lower() for t in re.findall(r"\w+", query)]
    hits = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".md", ".txt", ".html", ".htm"}:
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            low = line.lower()
            score = sum(1 for t in terms if t in low)
            if score:
                hits.append({"file": path.relative_to(root).as_posix(), "line": i,
                             "score": score, "text": redact(line.strip()[:200])})
    return sorted(hits, key=lambda h: -h["score"])[:limit]


def doctor(project_dir) -> dict:
    root = Path(project_dir)
    objects = scan_project(root) if root.exists() else {}
    checks = [
        {"name": "project_exists", "ok": root.exists()},
        {"name": "objects_found", "ok": len(objects) > 0, "detail": f"{len(objects)} objects"},
        {"name": "tsproj_found", "ok": _tsproj_root(root)[0] is not None},
        {"name": "main_program", "ok": "MAIN" in objects},
        {"name": "read_only", "ok": True, "detail": "Phase 1 operations never write"},
        {"name": "no_xxe_markers", "ok": not any(
            "<!DOCTYPE" in f.read_text(encoding="utf-8", errors="ignore")
            for f in root.rglob("*.tsproj"))},
    ]
    return {"operation": "system.doctor", "ok": all(c["ok"] for c in checks), "checks": checks}


CATALOG = [
    {"operation": "analysis.impact", "grant": "none", "read_only": True},
    {"operation": "project.index", "grant": "none", "read_only": True},
    {"operation": "project.symbol", "grant": "none", "read_only": True},
    {"operation": "project.lint", "grant": "none", "read_only": True},
    {"operation": "io.topology", "grant": "none", "read_only": True},
    {"operation": "io.health", "grant": "none", "read_only": True},
    {"operation": "motion.axes", "grant": "none", "read_only": True},
    {"operation": "license.inventory", "grant": "none", "read_only": True},
    {"operation": "docs.search", "grant": "none", "read_only": True},
    {"operation": "system.doctor", "grant": "none", "read_only": True},
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="twincat-phase1")
    ap.add_argument("--allowed-root", action="append", default=[],
                    help="Confine project/docs paths to this root (repeatable)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalog")
    for name in ["index", "lint", "io", "io-health", "motion", "licenses", "doctor"]:
        p = sub.add_parser(name)
        p.add_argument("--project", required=True)
    p = sub.add_parser("symbol"); p.add_argument("--project", required=True); p.add_argument("query")
    p = sub.add_parser("docs"); p.add_argument("--docs", required=True); p.add_argument("query")
    p = sub.add_parser("impact")
    p.add_argument("--project", required=True)
    p.add_argument("--changed", action="append", default=[])
    p.add_argument("--git-range")
    args = ap.parse_args(argv)

    if args.cmd == "catalog":
        result = {"operations": CATALOG}
    elif args.cmd == "index":
        result = index_project(args.project)
    elif args.cmd == "lint":
        result = {"operation": "project.lint", "findings": lint_project(args.project)}
    elif args.cmd == "io":
        result = io_topology(args.project)
    elif args.cmd == "io-health":
        result = io_health(args.project)
    elif args.cmd == "motion":
        result = motion_axes(args.project)
    elif args.cmd == "licenses":
        result = license_inventory(args.project)
    elif args.cmd == "doctor":
        result = doctor(args.project)
    elif args.cmd == "symbol":
        result = {"operation": "project.symbol", "hits": find_symbol(args.project, args.query)}
    elif args.cmd == "docs":
        result = {"operation": "docs.search", "hits": docs_search(args.docs, args.query)}
    elif args.cmd == "impact":
        diff_text, changed = None, list(args.changed)
        if args.git_range:
            import subprocess
            diff_text = subprocess.run(
                ["git", "-C", args.project, "diff", args.git_range],
                capture_output=True, text=True, check=True).stdout
            from impact import _diff_lines_by_file
            changed = changed or list(_diff_lines_by_file(diff_text))
        result = analyze_project(args.project, changed, diff_text=diff_text)
    if args.allowed_root and args.cmd not in {"catalog"}:
        op = {"index": "project.index", "lint": "project.lint", "io": "io.topology",
              "io-health": "io.health", "motion": "motion.axes",
              "licenses": "license.inventory", "doctor": "system.doctor",
              "symbol": "project.symbol", "docs": "docs.search",
              "impact": "analysis.impact"}[args.cmd]
        gate_args = {}
        if getattr(args, "project", None):
            gate_args["project"] = args.project
        if getattr(args, "docs", None):
            gate_args["docs"] = args.docs
        if getattr(args, "git_range", None):
            gate_args["gitRange"] = validate_git_range(args.git_range)
        result = secure_dispatch(op, lambda _a, r=result: r, gate_args,
                                 SecurityPolicy(allowed_roots=args.allowed_root))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
