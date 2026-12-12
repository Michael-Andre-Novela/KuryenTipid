"""End-to-end audit/argument/provenance checks for the V3 search command."""

from contextlib import redirect_stdout
from dataclasses import dataclass
from fractions import Fraction
import hashlib
from io import StringIO
import json
from pathlib import Path
import platform
from subprocess import CompletedProcess
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kuryentipid_v3.model import MODEL_VERSION, loads_scenario
from kuryentipid_v3.search_cli import (
    SEARCH_SCHEMA_VERSION, _source_revision, main,
)


ROOT = Path(__file__).resolve().parents[1]
TOY = ROOT / "examples/v3/shared_device.json"


def exact(value):
    return Fraction(value["numerator"], value["denominator"])


def invoke(*args):
    run = subprocess.run(
        [sys.executable, "-B", "-m", "kuryentipid_v3.search_cli", *map(str, args)],
        cwd=ROOT, text=True, encoding="utf-8", capture_output=True,
        check=False, timeout=45,
    )
    if run.stderr:
        raise AssertionError(run.stderr)
    return run.returncode, json.loads(run.stdout)


@dataclass(frozen=True)
class FailedSearch:
    status: str = "COMPUTATION_FAILURE"
    error: str = "injected search failure"
    precheck: object = None
    final_best: object = None


class V3SearchCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_toy = TOY.read_bytes()
        cls.ga_code, cls.ga = invoke(TOY)
        cls.random_code, cls.random = invoke(TOY, "--arm", "random", "--seed", "0")

    def run_payload(self, data, *args):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / "scenario.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            before = path.read_bytes()
            result = invoke(path, *args)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual([p.name for p in folder.iterdir()], ["scenario.json"])
            return result

    def test_default_ga_runs_full_budget_and_has_exact_readable_result(self):
        output = self.ga
        self.assertEqual(self.ga_code, 0)
        self.assertEqual(output["schema_version"], SEARCH_SCHEMA_VERSION)
        self.assertEqual(output["model_version"], MODEL_VERSION)
        self.assertEqual(output["operation"], "search")
        self.assertEqual(output["arm"], "ga")
        self.assertEqual(output["seed"], 0)
        self.assertEqual(output["status"], "FEASIBLE")
        self.assertEqual(len(output["result"]["initial_population"]), 50)
        self.assertEqual(len(output["result"]["proposals"]), 4800)
        final = output["result"]["final_best"]["decoded"]
        self.assertEqual(exact(final["hafi"]), Fraction(3, 4))
        self.assertEqual(exact(final["total_energy_kwh"]), Fraction("0.12"))
        self.assertEqual(output["summary"]["projected_cost_php"], "43.20")
        self.assertTrue(output["summary"]["within_budget"])
        self.assertFalse(output["summary"]["global_optimality_certified"])
        self.assertEqual(sum(Fraction(row["hours_day"]) for row in output["summary"]["activity_hours_day"]), Fraction(3, 2))
        self.assertGreaterEqual(output["elapsed_validation_and_search_seconds"], 0)
        self.assertIn("excludes", output["timing_scope"])

    def test_original_input_fingerprint_and_module_provenance(self):
        output = self.ga
        self.assertEqual(TOY.read_bytes(), self.original_toy)
        self.assertEqual(output["original_input_json"], self.original_toy.decode("utf-8"))
        self.assertEqual(output["input_file_sha256"], hashlib.sha256(self.original_toy).hexdigest())
        self.assertEqual(output["scenario_sha256"], loads_scenario(output["original_input_json"]).fingerprint)
        self.assertEqual(output["software"]["python_version"], platform.python_version())
        package = ROOT / "kuryentipid_v3"
        expected = {
            path.relative_to(package).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(package.rglob("*.py"))
        }
        self.assertEqual(output["software"]["module_sha256"], expected)
        for name in ("search.py", "search_support.py", "search_cli.py", "decoder.py"):
            self.assertIn(name, expected)

    def test_random_control_is_labeled_and_retains_matching_initial_population(self):
        self.assertEqual(self.random_code, 0)
        self.assertEqual(self.random["arm"], "random")
        self.assertEqual(self.random["status"], "FEASIBLE")
        self.assertEqual(len(self.random["result"]["proposals"]), 4800)
        self.assertEqual(self.random["result"]["initial_population"], self.ga["result"]["initial_population"])
        self.assertEqual(self.random["result"]["initial_best"], self.ga["result"]["initial_best"])
        self.assertFalse(self.random["summary"]["global_optimality_certified"])

    def test_seed_replays_final_result(self):
        code, replay = invoke(TOY, "--seed", "0")
        self.assertEqual(code, 0)
        for field in ("initial_population", "initial_best", "final_best", "seed_roles"):
            self.assertEqual(replay["result"][field], self.ga["result"][field])

    def test_shortfall_is_valid_diagnostic_without_search(self):
        data = json.loads(TOY.read_text())
        data["budget_php"] = "21.59"
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "ESSENTIAL_SHORTFALL")
        self.assertEqual(output["result"]["proposals"], [])
        self.assertEqual(output["result"]["initial_population"], [])
        self.assertIsNone(output["result"]["final_best"])
        self.assertEqual(exact(output["result"]["precheck"]["shortfall_php"]), Fraction("0.01"))
        self.assertEqual(output["summary"]["shortfall_php"], "0.01")

    def test_completed_and_baseline_cases_skip_search(self):
        data = json.loads(TOY.read_text())
        data.update(remaining_days=0, incurred_php="55")
        del data["rate_php_per_kwh"]
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "COMPLETED_CYCLE")
        self.assertEqual(output["result"]["proposals"], [])
        self.assertEqual(output["summary"]["completed_overrun_php"], "1.00")
        data = json.loads(TOY.read_text())
        data.update(activities=[], appliances=[], methods=[], fixed_energy_kwh_day="0.1")
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "BASELINE_ONLY_FEASIBLE")
        self.assertEqual(output["result"]["proposals"], [])
        self.assertIsNone(output["summary"]["hafi"])

    def test_physical_failure_is_a_diagnostic_with_no_search_plan(self):
        data = json.loads(TOY.read_text())
        for device in data["appliances"]:
            device["available_hours_per_unit"] = "0"
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "AGGREGATE_PHYSICAL_INFEASIBLE")
        self.assertIsNone(output["result"]["final_best"])
        self.assertEqual(output["result"]["proposals"], [])
        self.assertEqual(output["summary"]["positive_method_allocations"], [])

    def test_bad_command_arguments_return_json_input_errors(self):
        cases = [[], [TOY, "--unknown"], [TOY, "--arm", "pso"], [TOY, "--seed"]]
        cases.extend([TOY, "--seed", seed] for seed in ["-1", "1.0", "true", "+1", "00", str(2**64), "9" * 5000])
        cases.extend([TOY, "--source-commit", value] for value in ["main", "1" * 39, "g" * 40])
        for args in cases:
            with self.subTest(args=[str(x)[:80] for x in args]):
                code, output = invoke(*args)
                self.assertEqual(code, 2)
                self.assertEqual(output["status"], "INVALID_INPUT")

    def test_invalid_file_or_unicode_has_no_traceback(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            bad_utf8 = folder / "bad.json"
            bad_utf8.write_bytes(b"\xff")
            bad_json = folder / "bad-json.json"
            bad_json.write_text("{")
            for path in [folder / "absent.json", folder, bad_utf8, bad_json]:
                with self.subTest(path=path.name):
                    code, output = invoke(path)
                    self.assertEqual(code, 2)
                    self.assertEqual(output["status"], "INVALID_INPUT")
        data = json.loads(TOY.read_text())
        data["\ud800"] = 0
        code, output = self.run_payload(data)
        self.assertEqual(code, 2)
        self.assertEqual(output["status"], "INVALID_INPUT")

    def test_decimal_tokens_and_line_endings_survive_raw_audit(self):
        raw = TOY.read_text().replace('"rate_php_per_kwh": "12"', '"rate_php_per_kwh": 12.000000000000000000000001')
        raw = raw.replace('"budget_php": "54.00"', '"budget_php": 21.600000000000000000000001')
        raw = raw.replace("\n", "\r\n")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "scenario.json"
            path.write_bytes(raw.encode("utf-8"))
            code, output = invoke(path)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "ESSENTIAL_SHORTFALL")
        self.assertEqual(output["original_input_json"], raw)
        self.assertEqual(output["input_file_sha256"], hashlib.sha256(raw.encode("utf-8")).hexdigest())
        self.assertGreater(exact(output["result"]["precheck"]["shortfall_php"]), 0)
        self.assertEqual(output["summary"]["shortfall_php"], "0.00")
        self.assertFalse(output["summary"]["within_budget"])

    def test_declared_commit_is_recorded_without_claiming_verification(self):
        data = json.loads(TOY.read_text())
        data["budget_php"] = "1"
        commit = "ABCDEF0123" * 4
        code, output = self.run_payload(data, "--source-commit", commit)
        self.assertEqual(code, 0)
        revision = output["software"]["source_revision"]
        self.assertEqual(revision["commit"], commit.lower())
        self.assertEqual(revision["origin"], "declared")
        self.assertFalse(revision["verified"])
        self.assertIsNone(revision["worktree_dirty"])

    def test_no_git_checkout_does_not_probe_ancestor_repositories(self):
        with TemporaryDirectory() as directory:
            with patch("kuryentipid_v3.search_cli.subprocess.run", side_effect=AssertionError("must not invoke Git")):
                revision = _source_revision(Path(directory), None)
        self.assertEqual(revision["origin"], "unknown")
        self.assertIsNone(revision["commit"])
        self.assertFalse(revision["verified"])

    def test_actual_checkout_provenance_reports_dirty_worktree(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            values = [str(root) + "\n", "a" * 40 + "\n", " M kuryentipid_v3/search.py\n"]
            with patch("kuryentipid_v3.search_cli.subprocess.run", side_effect=[CompletedProcess([], 0, stdout=value) for value in values]):
                revision = _source_revision(root, None)
        self.assertEqual(revision["origin"], "local_git")
        self.assertEqual(revision["commit"], "a" * 40)
        self.assertTrue(revision["worktree_dirty"])
        self.assertFalse(revision["verified"])

    def test_failed_git_inspection_is_explicitly_unknown(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            with patch("kuryentipid_v3.search_cli.subprocess.run", side_effect=OSError("no Git")):
                revision = _source_revision(root, None)
        self.assertEqual(revision["origin"], "unknown")

    def test_computation_failure_keeps_its_status_and_exit_code(self):
        capture = StringIO()
        with patch("kuryentipid_v3.search_cli.run_search", return_value=FailedSearch()):
            with redirect_stdout(capture):
                code = main([str(TOY)])
        output = json.loads(capture.getvalue())
        self.assertEqual(code, 3)
        self.assertEqual(output["status"], "COMPUTATION_FAILURE")
        self.assertEqual(output["result"]["error"], "injected search failure")
        self.assertNotIn("positive_method_allocations", output["summary"])

    def test_provenance_failure_is_not_mislabeled_as_input_or_household_failure(self):
        capture = StringIO()
        with patch("kuryentipid_v3.search_cli._software", side_effect=OSError("unreadable source")):
            with redirect_stdout(capture):
                code = main([str(TOY)])
        output = json.loads(capture.getvalue())
        self.assertEqual(code, 3)
        self.assertEqual(output["status"], "COMPUTATION_FAILURE")
        self.assertIn("source provenance", output["result"]["error"])


if __name__ == "__main__":
    unittest.main()
