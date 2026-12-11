"""Boundary and faulty-witness checks for the V3 exact decoder."""

from dataclasses import replace
from fractions import Fraction as F
import unittest
from unittest.mock import patch

from kuryentipid_v3.decoder import decode, precheck
from kuryentipid_v3.flow import FlowResult, solve_min_cost_flow
from kuryentipid_v3.model import ValidationError, parse_scenario
from kuryentipid_v3.verify import VerificationError, verify_allocation


def one_activity():
    return {
        "schema_version": "kuryentipid.v3.input/1",
        "scenario_id": "decoder-boundary",
        "provenance": "Synthetic decoder correctness fixture.",
        "budget_php": "20", "incurred_php": "0", "remaining_days": 30,
        "rate_php_per_kwh": "12",
        "activities": [{"activity_id": "study", "essential_hours": "0.5", "desired_hours": "1"}],
        "appliances": [
            {"appliance_id": name, "quantity": 1, "available_hours_per_unit": "1",
             "reserved_device_hours": "0", "physical_unit_ids": [name + "-1"]}
            for name in ("cheap", "expensive")
        ],
        "methods": [
            {"method_id": name, "activity_id": "study", "appliance_id": name,
             "approved": True, "max_hours_day": "1", "average_watts": watts}
            for name, watts in (("cheap", "60"), ("expensive", "120"))
        ],
    }


class DecoderBoundaryTests(unittest.TestCase):
    def test_fixed_totals_feasibility_is_distinct_from_affordability(self):
        scenario = parse_scenario(one_activity())
        result = decode(scenario, {"study": 2})
        self.assertEqual(result.status, "FEASIBLE")
        self.assertEqual(result.total_energy_kwh, F(3, 50))
        self.assertEqual(result.projected_cost_php, F(108, 5))
        self.assertFalse(result.within_budget)
        check = precheck(scenario)
        self.assertEqual(check.status, "FEASIBLE")
        self.assertEqual(check.minimum_cost_php, F(54, 5))
        self.assertEqual(check.shortfall_php, 0)

    def test_totals_reject_missing_extra_boolean_offgrid_and_out_of_bounds(self):
        scenario = parse_scenario(one_activity())
        for totals in ({}, {"study": 1, "extra": 0}, {"study": True}, {"study": 1.0},
                       {"study": "1"}, {"study": 0}, {"study": 3}, [1], None):
            with self.subTest(totals=totals), self.assertRaises(ValidationError):
                decode(scenario, totals)

    def test_completed_cycle_does_not_invoke_decoder(self):
        raw = one_activity()
        raw.update(remaining_days=0, incurred_php="21")
        raw.pop("rate_php_per_kwh")
        scenario = parse_scenario(raw)
        with patch("kuryentipid_v3.decoder.decode") as solver:
            result = precheck(scenario)
        solver.assert_not_called()
        self.assertEqual(result.status, "COMPLETED_CYCLE")
        self.assertEqual(result.completed_cost_php, 21)
        self.assertEqual(result.completed_overrun_php, 1)
        self.assertIsNone(result.minimum_energy_kwh)
        self.assertIsNone(result.daily_allowance_kwh)
        with self.assertRaises(ValidationError):
            decode(scenario, {"study": 1})

    def test_baseline_only_has_no_hafi_and_counts_both_components_once(self):
        raw = one_activity()
        raw.update(activities=[], appliances=[], methods=[], fixed_energy_kwh_day="0.1",
                   committed_energy_kwh_day="0.05", budget_php="54")
        result = precheck(parse_scenario(raw))
        self.assertEqual(result.status, "BASELINE_ONLY_FEASIBLE")
        self.assertEqual(result.minimum_energy_kwh, F(3, 20))
        self.assertEqual(result.minimum_cost_php, 54)
        self.assertIsNone(result.hafi_floor)
        self.assertIsNone(result.decode_result.hafi)
        raw["budget_php"] = "53.99"
        result = precheck(parse_scenario(raw))
        self.assertEqual(result.status, "BASELINE_ONLY_SHORTFALL")
        self.assertEqual(result.shortfall_php, F(1, 100))

    def test_physical_failure_precedes_exhausted_budget(self):
        raw = one_activity()
        raw["incurred_php"] = "999"
        for method in raw["methods"]:
            method["approved"] = False
        result = precheck(parse_scenario(raw))
        self.assertEqual(result.status, "AGGREGATE_PHYSICAL_INFEASIBLE")
        self.assertIsNone(result.minimum_energy_kwh)
        self.assertIsNone(result.shortfall_php)
        self.assertEqual(result.decode_result.certificate.unserved_units, 1)

    def test_fixed_and_committed_energy_are_not_deducted_twice(self):
        raw = one_activity()
        raw.update(fixed_energy_kwh_day="0.1", committed_energy_kwh_day="0.2",
                   budget_php="118.8")
        result = precheck(parse_scenario(raw))
        self.assertEqual(result.minimum_energy_kwh, F(33, 100))
        self.assertEqual(result.minimum_cost_php, F(594, 5))
        self.assertEqual(result.status, "FEASIBLE")

    def test_flow_exception_is_a_computation_failure(self):
        with patch("kuryentipid_v3.decoder.solve_min_cost_flow", side_effect=RuntimeError("sentinel")):
            result = precheck(parse_scenario(one_activity()))
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.shortfall_php)
        self.assertIn("sentinel", result.error)

    def test_corrupted_flow_cost_cannot_be_accepted(self):
        def corrupt(*args):
            result = solve_min_cost_flow(*args)
            return replace(result, total_cost=result.total_cost + 1)
        with patch("kuryentipid_v3.decoder.solve_min_cost_flow", side_effect=corrupt):
            result = decode(parse_scenario(one_activity()), {"study": 1})
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.allocation_units or None)

    def test_valid_but_nonminimal_assignment_is_rejected(self):
        def nonminimal(arcs, source, sink, requested):
            used = {"demand:study", "method:expensive", "route:expensive", "capacity:expensive"}
            flows = tuple((arc.arc_id, int(arc.arc_id in used)) for arc in arcs)
            cost = sum(arc.cost for arc in arcs if arc.arc_id in used)
            return FlowResult(1, cost, flows, (source,), ("demand:study",), 1, 1)
        with patch("kuryentipid_v3.decoder.solve_min_cost_flow", side_effect=nonminimal):
            result = decode(parse_scenario(one_activity()), {"study": 1})
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIn("negative-cost cycle", result.error)

    def test_invalid_cut_is_not_reported_as_physical_failure(self):
        raw = one_activity()
        raw["methods"] = []
        def corrupt(*args):
            return replace(solve_min_cost_flow(*args), cut_capacity=1)
        with patch("kuryentipid_v3.decoder.solve_min_cost_flow", side_effect=corrupt):
            result = precheck(parse_scenario(raw))
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.shortfall_php)

    def test_independent_verifier_rejects_wrong_matrix(self):
        scenario = parse_scenario(one_activity())
        for allocation in ({"cheap": 1}, {"cheap": True, "expensive": 0},
                           {"cheap": 0, "expensive": 0}, {"cheap": 3, "expensive": 0}):
            with self.subTest(allocation=allocation), self.assertRaises(VerificationError):
                verify_allocation(scenario, {"study": 1}, allocation)

    def test_wrong_scenario_type_is_an_input_error(self):
        with self.assertRaises(ValidationError):
            decode(one_activity(), {"study": 1})
        with self.assertRaises(ValidationError):
            precheck(one_activity())


if __name__ == "__main__":
    unittest.main()
