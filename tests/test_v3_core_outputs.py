"""Independent output-verifier checks, including deliberate corrupted records."""

import copy
from fractions import Fraction
import json
from pathlib import Path
import unittest

from experiments.v3.reference import enumerate_reference
from experiments.v3.run_core import execute_one
from experiments.v3.verify_outputs import (
    AuditError, canonical_hash, inspect_allocation, normalized_input_hash,
    rational, verify_candidate, verify_precheck, verify_reference, verify_run_record,
)
from kuryentipid_v3.cli import _exact_json
from kuryentipid_v3.model import parse_scenario


ROOT = Path(__file__).resolve().parents[1]


class IndependentCoreOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((ROOT / "examples/v3/shared_device.json").read_text())
        cls.scenario = parse_scenario(cls.raw)
        cls.reference = _exact_json(enumerate_reference(cls.scenario))
        cls.wrapper = {"scenario_id": cls.raw["scenario_id"],
                       "scenario_sha256": cls.scenario.fingerprint,
                       "reference": cls.reference}
        cls.ga = execute_one(cls.raw, cls.raw["scenario_id"], 2, "ga", "a"*40, "b"*64)
        cls.control = execute_one(cls.raw, cls.raw["scenario_id"], 2, "random", "a"*40, "b"*64)

    def test_independent_normalized_hash_matches_model_without_importing_it(self):
        self.assertEqual(normalized_input_hash(self.raw), self.scenario.fingerprint)
        permuted = copy.deepcopy(self.raw)
        for field in ("activities", "methods", "appliances"):
            permuted[field].reverse()
        self.assertEqual(normalized_input_hash(permuted), self.scenario.fingerprint)

    def test_full_primary_records_pass_independent_arithmetic_and_accounting(self):
        self.assertEqual(verify_reference(self.raw, self.wrapper), 2)
        for record in (self.ga, self.control):
            checked = verify_run_record(self.raw, record, record["initial_records"], self.reference)
            self.assertEqual(checked["allocations_checked"], 153)
            self.assertTrue(checked["optimum_matched"])
            self.assertTrue(checked["hafi_optimum_matched"])

    def test_paired_control_reuses_exact_initial_records(self):
        self.assertEqual(self.ga["initial_records"], self.control["initial_records"])
        control = copy.deepcopy(self.control)
        control["initial_records"] = None
        control["initial_records_reuse_of"] = self.ga["run_id"]
        self.assertEqual(control["initial_records_sha256"], canonical_hash(self.ga["initial_records"]))
        self.assertTrue(verify_run_record(self.raw, control, self.ga["initial_records"], self.reference)["optimum_matched"])

    def test_altered_hafi_or_cost_is_rejected_from_raw_matrix(self):
        for field in ("hafi", "projected_cost_php", "total_energy_kwh"):
            altered = copy.deepcopy(self.ga["final_best"])
            altered["decoded"][field]["numerator"] += 1
            with self.subTest(field=field), self.assertRaises(AuditError):
                verify_candidate(self.raw, altered)

    def test_shared_resource_overuse_and_duplicate_method_are_rejected(self):
        allocation = [[row["method_id"], 0] for row in self.raw["methods"]]
        for row in allocation:
            if row[0] in ("a-cheap", "b-cheap"):
                row[1] = 2
        with self.assertRaisesRegex(AuditError, "shared device"):
            inspect_allocation(self.raw, [2,2], allocation)
        with self.assertRaisesRegex(AuditError, "duplicate"):
            inspect_allocation(self.raw, [1,1], allocation + [allocation[0]])

    def test_false_initial_digest_or_rng_proposal_is_rejected(self):
        altered = copy.deepcopy(self.ga)
        altered["initial_records_sha256"] = "0"*64
        with self.assertRaisesRegex(AuditError, "initial record digest"):
            verify_run_record(self.raw, altered, altered["initial_records"], self.reference)
        altered = copy.deepcopy(self.ga)
        altered["initial_records"][2]["repair"]["raw_units"][0] += 1
        altered["initial_records_sha256"] = canonical_hash(altered["initial_records"])
        with self.assertRaisesRegex(AuditError, "declared RNG"):
            verify_run_record(self.raw, altered, altered["initial_records"], self.reference)

    def test_missing_proposals_or_generation_are_rejected(self):
        cases = []
        a = copy.deepcopy(self.ga); a["proposal_count"] = 4799; cases.append(a)
        a = copy.deepcopy(self.ga); a["generations"].pop(); cases.append(a)
        a = copy.deepcopy(self.ga); a["work"]["search"]["attempted"] = 4799; cases.append(a)
        for altered in cases:
            with self.assertRaises(AuditError):
                verify_run_record(self.raw, altered, altered["initial_records"], self.reference)

    def test_fabricated_contribution_is_rejected(self):
        altered = copy.deepcopy(self.ga)
        altered["attribution"]["hafi_gain_from_initial"] = {"numerator": 1, "denominator": 10}
        with self.assertRaisesRegex(AuditError, "hafi_gain_from_initial"):
            verify_run_record(self.raw, altered, altered["initial_records"], self.reference)
        altered = copy.deepcopy(self.ga)
        altered["attribution"]["first_final_best_generation"] = 99
        with self.assertRaisesRegex(AuditError, "first final-fitness"):
            verify_run_record(self.raw, altered, altered["initial_records"], self.reference)

    def test_incomplete_or_false_reference_is_not_accepted(self):
        altered = copy.deepcopy(self.wrapper)
        altered["reference"]["visited_vectors"] -= 1
        with self.assertRaisesRegex(AuditError, "visit all vectors"):
            verify_reference(self.raw, altered)
        limited = copy.deepcopy(self.wrapper)
        limited["reference"] = _exact_json(enumerate_reference(self.scenario, max_vectors=3))
        with self.assertRaisesRegex(AuditError, "incomplete"):
            verify_reference(self.raw, limited)
        altered = copy.deepcopy(self.wrapper)
        altered["reference"]["optimum_fitness"][0]["numerator"] += 1
        with self.assertRaisesRegex(AuditError, "optimum does not match"):
            verify_reference(self.raw, altered)

    def test_genuine_financial_shortfall_is_a_valid_skipped_reference(self):
        raw = copy.deepcopy(self.raw)
        raw["budget_php"] = "21.59"
        scenario = parse_scenario(raw)
        reference = _exact_json(enumerate_reference(scenario))
        self.assertEqual(reference["status"], "CERTIFIED_INFEASIBLE")
        self.assertEqual(verify_reference(raw, {"scenario_id":raw["scenario_id"],
                         "scenario_sha256":scenario.fingerprint, "reference":reference}), 1)
        self.assertEqual(rational(reference["precheck"]["shortfall_php"]), Fraction("0.01"))

    def test_physical_cut_is_reconstructed_from_raw_inputs(self):
        raw = copy.deepcopy(self.raw)
        for method in raw["methods"]:
            if method["activity_id"] == "a":
                method["approved"] = False
        scenario = parse_scenario(raw)
        reference = _exact_json(enumerate_reference(scenario))
        self.assertEqual(reference["status"], "CERTIFIED_INFEASIBLE")
        self.assertEqual(verify_reference(raw, {"scenario_id":raw["scenario_id"],
                         "scenario_sha256":scenario.fingerprint, "reference":reference}), 0)
        forged = copy.deepcopy(reference["precheck"])
        forged["decode_result"]["certificate"]["cut_edges"][0]["capacity_units"] += 1
        with self.assertRaisesRegex(AuditError, "cut edges"):
            verify_precheck(raw, forged)

    def test_zero_discretionary_service_has_no_jain_index(self):
        raw = copy.deepcopy(self.raw)
        for activity in raw["activities"]:
            activity["essential_hours"] = "0"
        metrics = inspect_allocation(raw, [0,0], [[m["method_id"],0] for m in raw["methods"]])
        self.assertEqual(metrics["hafi"], 0)
        self.assertEqual(metrics["normalized_gain_above_floor"], 0)
        self.assertEqual(metrics["discretionary_min"], 0)
        self.assertIsNone(metrics["jain_index"])

    def test_nonexact_numeric_record_is_rejected(self):
        for value in (True, 0.1, {"numerator":1,"denominator":0}, {"numerator":1.0,"denominator":2}):
            with self.subTest(value=value), self.assertRaises(AuditError):
                rational(value)


if __name__ == "__main__":
    unittest.main()
