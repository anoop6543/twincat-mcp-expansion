import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "examples" / "sample-machine"
RUNTIME = ROOT / "examples" / "sample-runtime"

from phase2 import (  # noqa: E402
    axis_health,
    cycle_compare,
    first_out,
    io_live,
    io_checkout_evaluate,
    io_checkout_plan,
    log_triage,
    scope_analyze,
    task_health,
)


class Phase2Tests(unittest.TestCase):
    def setUp(self):
        self.snap = json.loads((RUNTIME / "snapshot.json").read_text())

    def test_first_out(self):
        result = first_out(self.snap["alarms"])
        self.assertEqual(result["first_out"]["source"], "FB_SafetyGate")
        self.assertEqual(result["cascade"][0]["source"], "FB_SafetyGate")
        self.assertGreaterEqual(result["error_count"], 2)

    def test_task_health_flags_overruns_and_jitter(self):
        result = task_health(self.snap)
        plc = next(t for t in result["tasks"] if t["name"] == "PlcTask")
        self.assertFalse(plc["healthy"])
        self.assertGreater(plc["max_ms"], 10)
        self.assertTrue(any("overrun" in f.lower() for f in plc["findings"]))
        motion = next(t for t in result["tasks"] if t["name"] == "MotionTask")
        self.assertTrue(motion["healthy"])

    def test_io_live_vs_topology(self):
        result = io_live(SAMPLE, self.snap)
        msgs = " ".join(f["message"] for f in result["findings"])
        self.assertIn("EL2008", msgs)
        self.assertIn("PREOP", msgs)
        self.assertIn("EL1008", msgs)  # crc errors

    def test_axis_health(self):
        result = axis_health(self.snap)
        lift = next(a for a in result["axes"] if a["name"] == "Axis_Lift")
        self.assertFalse(lift["healthy"])
        msgs = " ".join(lift["findings"]).lower()
        self.assertIn("homed", msgs)
        self.assertIn("following error", msgs)
        self.assertIn("0xf302", msgs)

    def test_scope_analyze(self):
        result = scope_analyze(RUNTIME / "scope.csv", threshold=25.0)
        vel = next(c for c in result["channels"] if c["name"].endswith("Vel"))
        self.assertEqual(vel["max"], 40.0)
        self.assertEqual(len(vel["threshold_crossings"]), 1)

    def test_log_triage(self):
        result = log_triage(RUNTIME / "eventlog.txt")
        self.assertEqual(result["counts"]["ERROR"], 2)
        self.assertTrue(any("EL2008" in r["message"] and r["count"] == 2
                            for r in result["recurring"]))

    def test_io_checkout_plan_and_evaluate(self):
        plan = io_checkout_plan(SAMPLE)
        vars_ = {s["var"] for s in plan["steps"]}
        self.assertIn("GVL_IO.bStart", vars_)
        self.assertIn("sign-off", plan["markdown"].lower())
        results = json.loads((RUNTIME / "checkout-results.json").read_text())
        verdict = io_checkout_evaluate(plan, results)
        self.assertFalse(verdict["passed"])
        self.assertTrue(any(p["var"] == "GVL_IO.bEStopOk" for p in verdict["punch_list"]))

    def test_cycle_compare_drift(self):
        baseline = {"PlcTask": {"mean_ms": 10.0, "max_ms": 10.5}}
        current = {"PlcTask": {"mean_ms": 12.0, "max_ms": 15.0}}
        result = cycle_compare(baseline, current)
        self.assertTrue(result["drift_detected"])
        self.assertGreater(result["tasks"][0]["mean_drift_pct"], 15)

    def test_cli_catalog_phase2(self):
        out = subprocess.run([sys.executable, "-m", "phase2", "catalog"],
                             cwd=ROOT, capture_output=True, text=True, check=True)
        ops = {o["operation"] for o in json.loads(out.stdout)["operations"]}
        self.assertTrue({"diagnostics.first_out", "diagnostics.task_health",
                         "diagnostics.io_live", "diagnostics.axis_health",
                         "diagnostics.scope_analyze", "diagnostics.log_triage",
                         "commissioning.io_checkout", "diagnostics.cycle_compare"} <= ops)


if __name__ == "__main__":
    unittest.main()
