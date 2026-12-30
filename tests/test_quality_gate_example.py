from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "examples/quality-gate/gate.py"
CONTRACT = ROOT / "examples/orders.contract.json"


def gate(name, *extra, contract=CONTRACT):
    return subprocess.run(
        [sys.executable, str(GATE), str(ROOT / "examples" / name),
         "--contract", str(contract), *map(str, extra)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class QualityGateExampleTests(unittest.TestCase):
    def test_complete_clean_export_continues(self):
        result = gate("orders.good.csv")
        self.assertEqual(result.returncode, 0)
        self.assertIn("CONTINUE:", result.stdout)

    def test_corrupted_export_stops_and_writes_counts_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            result = gate("orders.bad.csv", "--report", report)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("CONTINUE:", result.stdout)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertTrue(data["complete"])
            self.assertEqual(data["status"], "failed")
            self.assertEqual(data["violation_count"], 9)
            self.assertEqual(data["samples"], [])

    def test_incomplete_scan_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            result = gate("orders.good.csv", "--max-rows", 1, "--report", report)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("CONTINUE:", result.stdout)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertFalse(data["complete"])
            self.assertEqual(data["status"], "error")

    def test_no_report_blocks_without_creating_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            result = gate("not-a-fixture.csv", "--report", report)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("CONTINUE:", result.stdout)
            self.assertFalse(report.exists())

    def test_symlink_loop_blocks_without_leaking_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            loop = Path(tmp) / "PRIVATE-SYNTHETIC-PATH.csv"
            try:
                loop.symlink_to(loop.name)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {type(exc).__name__}")
            for result in (
                gate(loop),
                gate("orders.good.csv", contract=loop),
            ):
                with self.subTest(args=result.args):
                    self.assertEqual(result.returncode, 2)
                    self.assertNotIn("CONTINUE:", result.stdout)
                    self.assertIn("STOP:", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn(loop.name, result.stdout + result.stderr)

    def test_wrong_typed_report_fields_block(self):
        spec = importlib.util.spec_from_file_location("quality_gate", GATE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for version, count in (
            (True, False), (True, 0), (1.0, 0), ("1", 0),
            (1, False), (1, 0.0), (1, "0"), (1, -1),
        ):
            for returncode, status in ((0, "passed"), (1, "failed")):
                with self.subTest(version=version, count=count, status=status):
                    report = {
                        "report_version": version, "status": status,
                        "complete": True, "violation_count": count,
                    }
                    result = subprocess.CompletedProcess(
                        [], returncode, stdout=json.dumps(report), stderr="",
                    )
                    stdout, stderr = io.StringIO(), io.StringIO()
                    argv = [str(GATE), "orders.good.csv", "--contract", str(CONTRACT)]
                    with (
                        mock.patch.object(sys, "argv", argv),
                        mock.patch.object(module.subprocess, "run", return_value=result),
                        redirect_stdout(stdout),
                        redirect_stderr(stderr),
                    ):
                        self.assertEqual(module.main(), 2)
                    self.assertNotIn("CONTINUE:", stdout.getvalue())
                    self.assertIn("STOP:", stderr.getvalue())

    def test_report_write_failure_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            report.write_text("previous report", encoding="utf-8")
            result = gate("orders.good.csv", "--report", report)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("CONTINUE:", result.stdout)
            self.assertEqual(report.read_text(encoding="utf-8"), "previous report")


if __name__ == "__main__":
    unittest.main()
