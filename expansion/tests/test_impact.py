import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "examples" / "sample-machine"

from impact import analyze_project  # noqa: E402


def diff_for(path, removed, added):
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
        f"@@ -1 +1 @@\n-{removed}\n+{added}\n"
    )


class ImpactTests(unittest.TestCase):
    def test_implementation_only_change_is_green_with_dependents(self):
        path = "PLC/POUs/FB_Conveyor.TcPOU"
        result = analyze_project(
            SAMPLE,
            [path],
            diff_text=diff_for(path, "bRunning := bStart;", "bRunning := bStart AND NOT bJam;"),
        )
        self.assertEqual(result["risk"], "green")
        self.assertEqual(result["changed_objects"], ["FB_Conveyor"])
        self.assertIn("MAIN", result["impacted_objects"])
        self.assertEqual(result["deploy_recommendation"], "online_change_candidate")
        self.assertTrue(any("TcUnit" in t for t in result["required_tests"]))

    def test_interface_change_is_yellow(self):
        path = "PLC/POUs/FB_Conveyor.TcPOU"
        result = analyze_project(
            SAMPLE,
            [path],
            diff_text=diff_for(path, "bStart : BOOL;", "bStart : BOOL; bReset : BOOL;"),
        )
        self.assertEqual(result["risk"], "yellow")
        self.assertTrue(any("interface" in r.lower() for r in result["reasons"]))

    def test_unknown_section_change_defaults_yellow(self):
        result = analyze_project(SAMPLE, ["PLC/POUs/FB_Conveyor.TcPOU"])
        self.assertEqual(result["risk"], "yellow")

    def test_struct_layout_change_is_red_and_transitive(self):
        path = "PLC/DUTs/ST_MotorConfig.TcDUT"
        result = analyze_project(
            SAMPLE,
            [path],
            diff_text=diff_for(path, "nSpeed : INT;", "nSpeed : DINT; nAccel : INT;"),
        )
        self.assertEqual(result["risk"], "red")
        self.assertIn("FB_Conveyor", result["impacted_objects"])
        self.assertIn("MAIN", result["impacted_objects"])  # transitive via FB_Conveyor
        self.assertNotIn("PlcTask", result["impacted_objects"])  # tasks reported separately
        self.assertEqual(result["deploy_recommendation"], "download_human_only")

    def test_persistent_gvl_change_is_red(self):
        path = "PLC/GVLs/GVL_Retain.TcGVL"
        result = analyze_project(
            SAMPLE, [path], diff_text=diff_for(path, "nCycleCount : UDINT;", "nCycleCount : ULINT;")
        )
        self.assertEqual(result["risk"], "red")
        self.assertTrue(any("persistent" in r.lower() or "retain" in r.lower() for r in result["reasons"]))

    def test_safety_object_change_is_red_human_only(self):
        path = "PLC/POUs/FB_SafetyGate.TcPOU"
        result = analyze_project(
            SAMPLE, [path], diff_text=diff_for(path, "bOk := bEStopOk;", "bOk := bEStopOk AND bGateClosed;")
        )
        self.assertEqual(result["risk"], "red")
        self.assertTrue(any("safety" in r.lower() for r in result["reasons"]))

    def test_io_config_change_is_red_with_checkout(self):
        path = "Machine.tsproj"
        result = analyze_project(
            SAMPLE, [path], diff_text=diff_for(path, 'Link="GVL_IO.bStart"', 'Link="GVL_IO.bStop"')
        )
        self.assertEqual(result["risk"], "red")
        self.assertTrue(any("I/O checkout" in t for t in result["required_tests"]))

    def test_task_change_is_red(self):
        path = "PLC/PlcTask.TcTTO"
        result = analyze_project(
            SAMPLE, [path], diff_text=diff_for(path, "<CycleTime>10000</CycleTime>", "<CycleTime>5000</CycleTime>")
        )
        self.assertEqual(result["risk"], "red")
        self.assertIn("PlcTask", result["affected_tasks"])

    def test_comment_only_change_is_green(self):
        path = "PLC/POUs/FB_Conveyor.TcPOU"
        result = analyze_project(
            SAMPLE, [path], diff_text=diff_for(path, "// conveyor logic", "// conveyor logic v2")
        )
        self.assertEqual(result["risk"], "green")
        self.assertTrue(any("comment" in r.lower() for r in result["reasons"]))

    def test_cli_json_and_markdown(self):
        path = "PLC/DUTs/ST_MotorConfig.TcDUT"
        out = subprocess.run(
            [sys.executable, "-m", "impact", "--project", str(SAMPLE),
             "--changed", path, "--format", "json"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        data = json.loads(out.stdout)
        self.assertEqual(data["operation"], "analysis.impact")
        self.assertIn(data["risk"], {"green", "yellow", "red"})

        out = subprocess.run(
            [sys.executable, "-m", "impact", "--project", str(SAMPLE),
             "--changed", path, "--format", "markdown"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        self.assertIn("analysis.impact", out.stdout)
        self.assertIn("Rollback", out.stdout)


if __name__ == "__main__":
    unittest.main()
