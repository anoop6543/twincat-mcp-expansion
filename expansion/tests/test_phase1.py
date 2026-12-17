import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "examples" / "sample-machine"
DOCS = ROOT / "examples" / "sample-docs"

from phase1 import (  # noqa: E402
    doctor,
    docs_search,
    index_project,
    io_health,
    io_topology,
    license_inventory,
    lint_project,
    motion_axes,
    find_symbol,
)


class Phase1Tests(unittest.TestCase):
    def test_index_objects_interfaces_and_graph(self):
        idx = index_project(SAMPLE)
        names = {o["name"] for o in idx["objects"]}
        self.assertTrue({"MAIN", "FB_Conveyor", "FB_SafetyGate", "ST_MotorConfig"} <= names)
        fb = next(o for o in idx["objects"] if o["name"] == "FB_Conveyor")
        self.assertIn("bStart", fb["interface"]["inputs"])
        self.assertIn("bRunning", fb["interface"]["outputs"])
        self.assertIn("MAIN", fb["referenced_by"])
        self.assertIn("ST_MotorConfig", fb["references"])

    def test_find_symbol_file_line(self):
        hits = find_symbol(SAMPLE, "FB_Conveyor")
        self.assertTrue(hits)
        self.assertTrue(any(h["file"].endswith("FB_Conveyor.TcPOU") and h["line"] >= 1 for h in hits))

    def test_lint_flags_nothing_critical_on_sample(self):
        findings = lint_project(SAMPLE)
        self.assertIsInstance(findings, list)
        self.assertFalse(any(f["severity"] == "error" for f in findings))

    def test_io_topology_and_health(self):
        topo = io_topology(SAMPLE)
        boxes = {b["name"] for b in topo["boxes"]}
        self.assertTrue({"EK1100", "EL1008", "EL2008"} <= boxes)
        self.assertIn("GVL_IO.bSensorOk", topo["unlinked_io_vars"])
        health = io_health(SAMPLE)
        msgs = " ".join(f["message"] for f in health["findings"]).lower()
        self.assertIn("unlinked", msgs)
        self.assertIn("duplicate", msgs)
        self.assertIn("disabled", msgs)

    def test_motion_axes(self):
        axes = motion_axes(SAMPLE)
        names = {a["name"] for a in axes["axes"]}
        self.assertEqual(names, {"Axis_Conveyor", "Axis_Lift"})

    def test_license_inventory(self):
        inv = license_inventory(SAMPLE)
        ids = {l["id"] for l in inv["licenses"]}
        self.assertTrue({"TF5000", "TE2000"} <= ids)
        libs = {l["name"] for l in inv["library_references"]}
        self.assertIn("Tc2_Standard", libs)

    def test_docs_search_cited(self):
        hits = docs_search(DOCS, "ADS sum read")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["file"], "ads-notes.md")
        self.assertGreaterEqual(hits[0]["line"], 1)

    def test_doctor(self):
        report = doctor(SAMPLE)
        self.assertTrue(report["ok"])
        self.assertTrue(any(c["name"] == "objects_found" and c["ok"] for c in report["checks"]))

    def test_cli_catalog(self):
        out = subprocess.run(
            [sys.executable, "-m", "phase1", "catalog"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        ops = {o["operation"] for o in json.loads(out.stdout)["operations"]}
        self.assertTrue(
            {"analysis.impact", "project.index", "project.symbol", "project.lint",
             "io.topology", "io.health", "motion.axes", "license.inventory",
             "docs.search", "system.doctor"} <= ops
        )


if __name__ == "__main__":
    unittest.main()
