"""End-to-end checks of the read-only V3 diagnostic command."""

from contextlib import redirect_stdout
from dataclasses import asdict
from fractions import Fraction
import hashlib
from io import StringIO
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kuryentipid_v3.cli import DIAGNOSTIC_SCHEMA_VERSION, main
from kuryentipid_v3.decoder import PrecheckResult, decode, precheck
from kuryentipid_v3.model import MODEL_VERSION, loads_scenario, parse_scenario


ROOT = Path(__file__).resolve().parents[1]
TOY = ROOT / "examples/v3/shared_device.json"
LAPTOP = ROOT / "examples/v3/shared_laptop.json"


def exact(value):
    return Fraction(value["numerator"], value["denominator"])


def api_json(result):
    return json.loads(json.dumps(asdict(result), default=lambda value: {
        "numerator": value.numerator, "denominator": value.denominator,
    }))


class V3CliTests(unittest.TestCase):
    def run_cli(self, *args):
        run = subprocess.run(
            [sys.executable, "-B", "-m", "kuryentipid_v3", *map(str, args)],
            cwd=ROOT, text=True, encoding="utf-8", capture_output=True,
            check=False, timeout=10,
        )
        self.assertEqual(run.stderr, "")
        return run.returncode, json.loads(run.stdout)

    def run_payload(self, data, *args):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "scenario.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            before = path.read_bytes()
            result = self.run_cli(path, *args)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["scenario.json"])
            return result

    def test_default_precheck_matches_api_and_preserves_input(self):
        before = TOY.read_bytes()
        code, output = self.run_cli(TOY)
        model = loads_scenario(before.decode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(output["schema_version"], DIAGNOSTIC_SCHEMA_VERSION)
        self.assertEqual(output["model_version"], MODEL_VERSION)
        self.assertEqual(output["operation"], "precheck")
        self.assertEqual(output["status"], "FEASIBLE")
        self.assertEqual(output["result"], api_json(precheck(model)))
        self.assertEqual(output["scenario_sha256"], model.fingerprint)
        self.assertEqual(exact(output["result"]["minimum_energy_kwh"]), Fraction("0.06"))
        self.assertEqual(output["summary"]["minimum_cost_php"], "21.60")
        self.assertEqual(TOY.read_bytes(), before)

    def test_fixed_totals_match_api_with_positive_allocations_only(self):
        code, output = self.run_cli(TOY, "--totals", "b=2", "a=1")
        model = loads_scenario(TOY.read_text())
        self.assertEqual(code, 0)
        self.assertEqual(output["operation"], "decode")
        self.assertEqual(output["result"], api_json(decode(model, {"a": 1, "b": 2})))
        self.assertEqual(exact(output["result"]["total_energy_kwh"]), Fraction("0.12"))
        self.assertEqual(exact(output["result"]["hafi"]), Fraction(3, 4))
        self.assertEqual(output["summary"]["total_energy_kwh_day"], "0.120000")
        self.assertEqual(output["summary"]["projected_cost_php"], "43.20")
        allocations = output["summary"]["positive_method_allocations"]
        self.assertTrue(all(Fraction(row["hours_day"]) > 0 for row in allocations))
        self.assertEqual(sum(Fraction(row["hours_day"]) for row in allocations), Fraction(3, 2))

    def test_overbudget_fixed_totals_are_not_repaired_or_marked_input_error(self):
        code, output = self.run_cli(TOY, "--totals", "a=2", "b=2")
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "FEASIBLE")
        self.assertFalse(output["result"]["within_budget"])
        self.assertFalse(output["summary"]["within_budget"])
        self.assertEqual(output["summary"]["projected_cost_php"], "64.80")
        self.assertEqual(exact(output["result"]["hafi"]), 1)

    def test_financial_shortfall_is_a_valid_diagnostic(self):
        data = json.loads(TOY.read_text())
        data["budget_php"] = "21.59"
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "ESSENTIAL_SHORTFALL")
        self.assertEqual(exact(output["result"]["shortfall_php"]), Fraction("0.01"))
        self.assertEqual(output["summary"]["shortfall_php"], "0.01")

    def test_physical_infeasibility_has_certificate_and_no_claimed_allocation(self):
        data = json.loads(TOY.read_text())
        for resource in data["appliances"]:
            resource["available_hours_per_unit"] = "0"
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "AGGREGATE_PHYSICAL_INFEASIBLE")
        certificate = output["result"]["decode_result"]["certificate"]
        self.assertEqual(certificate["requested_units"], 2)
        self.assertEqual(certificate["delivered_units"], 0)
        self.assertEqual(certificate["cut_capacity_units"], 0)
        self.assertIsNone(output["result"]["minimum_cost_php"])
        self.assertEqual(output["summary"]["positive_method_allocations"], [])

    def test_completed_cycle_needs_no_rate_and_returns_ledger(self):
        data = json.loads(TOY.read_text())
        data.update(remaining_days=0, incurred_php="55")
        del data["rate_php_per_kwh"]
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "COMPLETED_CYCLE")
        self.assertEqual(output["summary"]["completed_cost_php"], "55.00")
        self.assertEqual(output["summary"]["completed_overrun_php"], "1.00")
        self.assertIsNone(output["result"]["decode_result"])

    def test_baseline_only_shortfall_has_no_hafi(self):
        data = json.loads(TOY.read_text())
        data.update(activities=[], appliances=[], methods=[], budget_php="100", fixed_energy_kwh_day="0.4")
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "BASELINE_ONLY_SHORTFALL")
        self.assertEqual(output["summary"]["minimum_cost_php"], "144.00")
        self.assertEqual(output["summary"]["shortfall_php"], "44.00")
        self.assertIsNone(output["summary"]["hafi"])

    def test_shared_laptop_example_precheck_and_conditional_assignment(self):
        code, essential = self.run_cli(LAPTOP)
        self.assertEqual(code, 0)
        self.assertEqual(essential["summary"]["minimum_energy_kwh_day"], "1.667000")
        self.assertEqual(essential["summary"]["minimum_cost_php"], "600.12")
        code, requested = self.run_cli(LAPTOP, "--totals", "cooling=8", "lighting=10", "study=8", "entertainment=4")
        self.assertEqual(code, 0)
        self.assertEqual(exact(requested["result"]["hafi"]), Fraction(2, 3))
        self.assertEqual(requested["summary"]["total_energy_kwh_day"], "1.795000")
        self.assertEqual(requested["summary"]["projected_cost_php"], "646.20")
        allocation = {row["method_id"]: row["hours_day"] for row in requested["summary"]["positive_method_allocations"]}
        self.assertEqual(allocation["study_laptop"], "4.0")
        self.assertEqual(allocation["entertainment_laptop"], "2.0")
        self.assertNotIn("entertainment_tv", allocation)

    def test_reject_duplicate_noninteger_missing_and_unknown_totals(self):
        cases = [
            ["a=1", "a=2", "b=1"], ["a=1.0", "b=1"], ["a=-1", "b=1"],
            ["a=+1", "b=1"], ["a=01", "b=1"], ["a=true", "b=1"],
            ["unknown=1", "b=1"], ["a=1"], ["a=0", "b=1"],
        ]
        for totals in cases:
            with self.subTest(totals=totals):
                code, output = self.run_cli(TOY, "--totals", *totals)
                self.assertEqual(code, 2)
                self.assertEqual(output["status"], "INVALID_INPUT")

    def test_command_line_usage_errors_are_json(self):
        for args in [[], [TOY, "--unknown"], [TOY, "--totals"]]:
            with self.subTest(args=args):
                code, output = self.run_cli(*args)
                self.assertEqual(code, 2)
                self.assertEqual(output["status"], "INVALID_INPUT")

    def test_invalid_files_unicode_and_json_return_no_traceback(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            invalid_utf8 = folder / "invalid-utf8.json"
            invalid_utf8.write_bytes(b"\xff")
            malformed = folder / "malformed.json"
            malformed.write_text("{")
            for path in [folder / "absent.json", folder, invalid_utf8, malformed]:
                with self.subTest(path=path.name):
                    code, output = self.run_cli(path)
                    self.assertEqual(code, 2)
                    self.assertEqual(output["status"], "INVALID_INPUT")

    def test_output_versions_do_not_make_audit_payload_raw_input(self):
        _, output = self.run_cli(TOY)
        for candidate in [output, output["normalized_input"]]:
            code, rejected = self.run_payload(candidate)
            self.assertEqual(code, 2)
            self.assertEqual(rejected["status"], "INVALID_INPUT")
        data = json.loads(TOY.read_text())
        for field in ["schema_version", "model_version"]:
            bad = dict(data)
            bad[field] = "unsupported-version"
            code, output = self.run_payload(bad)
            self.assertEqual(code, 2)

    def test_exact_small_shortfall_survives_display_rounding(self):
        data = json.loads(TOY.read_text())
        data["rate_php_per_kwh"] = "12.000000000000000000000001"
        data["budget_php"] = "21.600000000000000000000001"
        code, output = self.run_payload(data)
        self.assertEqual(code, 0)
        self.assertEqual(output["status"], "ESSENTIAL_SHORTFALL")
        self.assertGreater(exact(output["result"]["shortfall_php"]), 0)
        self.assertEqual(output["summary"]["shortfall_php"], "0.00")
        self.assertFalse(output["summary"]["within_budget"])
        self.assertIn("exact result is authoritative", output["summary"]["notice"])

    def test_invalid_surrogate_key_is_escaped_in_json_error(self):
        data = json.loads(TOY.read_text())
        data["\ud800"] = "unsupported field"
        code, output = self.run_payload(data)
        self.assertEqual(code, 2)
        self.assertEqual(output["status"], "INVALID_INPUT")
        self.assertIn("unknown field", output["result"]["error"])

    def test_software_provenance_hashes_the_actual_modules(self):
        _, output = self.run_cli(TOY)
        software = output["software"]
        self.assertEqual(software["python_version"], platform.python_version())
        expected_names = {"__init__.py", "model.py", "flow.py", "verify.py", "decoder.py", "cli.py", "__main__.py"}
        self.assertEqual(set(software["module_sha256"]), expected_names)
        for name, digest in software["module_sha256"].items():
            self.assertEqual(digest, hashlib.sha256((ROOT / "kuryentipid_v3" / name).read_bytes()).hexdigest())

    def test_computation_failure_has_exit_three(self):
        capture = StringIO()
        with patch("kuryentipid_v3.cli.precheck", return_value=PrecheckResult("COMPUTATION_FAILURE", error="injected diagnostic failure")):
            with redirect_stdout(capture):
                code = main([str(TOY)])
        output = json.loads(capture.getvalue())
        self.assertEqual(code, 3)
        self.assertEqual(output["status"], "COMPUTATION_FAILURE")
        self.assertEqual(output["result"]["error"], "injected diagnostic failure")


if __name__ == "__main__":
    unittest.main()
