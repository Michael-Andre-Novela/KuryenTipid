"""Verify the application boundary against independent archived expectations."""

import copy
import csv
import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from kuryentipid import planner


ROOT = Path(__file__).resolve().parents[1]


def sample(household="H01", kind="moderate_constraint"):
    def read(name):
        with (ROOT / name).open(newline="", encoding="utf-8") as stream:
            return list(csv.DictReader(stream))
    h = next(h for h in read("inputs/households.csv") if h["household_id"] == household)
    s = next(s for s in read("results/scenarios.csv") if s["scenario_id"] == f"{household}_{kind}")
    activities = []
    for row in read("inputs/activity_methods.csv"):
        if row["household_id"] != household or not row["assumed_avg_watts"]:
            continue
        activities.append({"id": row["activity_id"], "name": row["activity_id"],
            "watts": float(row["assumed_avg_watts"]),
            "minHours": float(row["essential_min_hours_day"]),
            "targetHours": float(row["desired_hours_day"]),
            "maxHours": float(row["max_method_hours_day"])})
    return {"householdId": household, "householdName": h["profile"],
        "budget": float(s["budget_php"]), "incurred": float(s["incurred_php"]),
        "days": int(s["remaining_days"]), "billingDays": int(h["billing_days"]),
        "rate": float(s["rate_php_per_kwh"]), "fixedEnergy": float(h["fixed_energy_kwh_per_day"]),
        "activities": activities, "seed": 0}


class PlannerTests(unittest.TestCase):
    def test_archived_pilot_seed_zero_regression(self):
        with (ROOT / "results/ga_independent_runs.csv").open(newline="") as stream:
            expected = {r["scenario_id"]: r for r in csv.DictReader(stream) if r["seed"] == "0"}
        for household in ("H01", "H02", "H03"):
            for kind in ("full_desired", "moderate_constraint", "tight_constraint"):
                with self.subTest(household=household, kind=kind):
                    result = planner.calculate(sample(household, kind))
                    saved = expected[f"{household}_{kind}"]
                    plan = result["plan"]
                    self.assertEqual(result["status"], "FEASIBLE")
                    self.assertEqual(plan["allocationHours"], [g / 2 for g in json.loads(saved["allocation_half_hours"])])
                    self.assertAlmostEqual(plan["hafi"], float(saved["hafi"]), places=6)
                    self.assertAlmostEqual(plan["energy"], float(saved["daily_kwh"]), places=6)
                    self.assertAlmostEqual(plan["cost"], float(saved["projected_total_php"]), places=6)
                    self.assertTrue(plan["withinBudget"])
                    self.assertTrue(plan["essentialProtected"])
                    self.assertLessEqual(plan["cost"], plan["budget"])

    def test_shortfalls_do_not_invoke_ga(self):
        for household, shortfall in (("H01", 15.41), ("H02", 24.05), ("H03", 32.76)):
            with self.subTest(household=household), patch.object(planner.core, "ga_run") as ga:
                result = planner.calculate(sample(household, "essential_shortfall"))
                self.assertEqual(result["status"], "ESSENTIAL_SHORTFALL")
                self.assertAlmostEqual(result["plan"]["shortfall"], shortfall)
                for field in ("allocationHours", "hafi", "energy", "cost", "initialHafi", "repairOnlyHafi", "firstGeneration"):
                    self.assertIsNone(result["plan"][field])
                ga.assert_not_called()

    def test_incurred_cost_above_budget_is_a_shortfall(self):
        payload = sample()
        payload.update(incurred=400, days=15)
        result = planner.calculate(payload)
        self.assertEqual(result["status"], "ESSENTIAL_SHORTFALL")
        self.assertAlmostEqual(result["plan"]["shortfall"], 400 + 15 * 12 * 0.627 - 310.46)

    def test_strict_numeric_types_and_ranges(self):
        cases = [("rate", 0), ("rate", -1), ("rate", "12"), ("rate", float("inf")),
                 ("rate", float("nan")), ("budget", True), ("budget", None),
                 ("budget", -1), ("incurred", -1), ("fixedEnergy", -1),
                 ("days", 0), ("days", 1.5), ("days", 31), ("days", True),
                 ("billingDays", 367), ("seed", -1), ("seed", 2**32),
                 ("seed", 1.0), ("budget", 1e100), ("budget", 10**1000)]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                payload = sample()
                payload[field] = value
                with self.assertRaises(planner.InputError) as caught:
                    planner.calculate(payload)
                self.assertTrue(caught.exception.errors)
                self.assertTrue(all(set(e) == {"field", "message"} for e in caught.exception.errors))

    def test_invalid_activities_and_service_cap(self):
        changes = [("minHours", 4.25), ("minHours", 9), ("targetHours", 13),
                   ("targetHours", 0), ("maxHours", 25), ("watts", 0),
                   ("watts", True), ("name", "  "), ("id", "")]
        for field, value in changes:
            with self.subTest(field=field, value=value):
                payload = sample()
                payload["activities"][0][field] = value
                with self.assertRaises(planner.InputError):
                    planner.calculate(payload)
        for activities in ([], "not a list", [sample()["activities"][0]] * 21):
            with self.subTest(activities=type(activities).__name__):
                payload = sample()
                payload["activities"] = activities
                with self.assertRaises(planner.InputError):
                    planner.calculate(payload)
        payload = sample()
        payload["activities"][1]["id"] = payload["activities"][0]["id"]
        with self.assertRaises(planner.InputError):
            planner.calculate(payload)

    def test_non_grid_availability_is_supported(self):
        payload = sample()
        payload["activities"][0]["maxHours"] = 8.25
        self.assertEqual(planner.calculate(payload)["status"], "FEASIBLE")

    def test_seed_repeatability_and_no_payload_mutation(self):
        payload = sample("H02")
        untouched = copy.deepcopy(payload)
        first, second = planner.calculate(payload), planner.calculate(payload)
        self.assertEqual(first["plan"], second["plan"])
        self.assertEqual(first["provenance"]["requestSha256"], second["provenance"]["requestSha256"])
        self.assertEqual(payload, untouched)

    def test_prospective_rate_preserves_incurred_spending(self):
        payload = sample("H02")
        payload.update(incurred=365.85, days=15, seed=10000, previousAllocationHours=[4.5, 6, 5, 3])
        unchanged = planner.calculate(payload, recalculate=True)
        self.assertAlmostEqual(unchanged["comparison"]["continueCost"], 731.7)
        self.assertTrue(unchanged["comparison"]["equivalentAllocation"])
        self.assertEqual(unchanged["plan"]["allocationHours"], [5, 5.5, 5, 3])
        self.assertEqual(unchanged["comparison"]["projectedCostDifference"], 0)
        payload["rate"] = 14.4
        updated = planner.calculate(payload, recalculate=True)
        self.assertEqual(updated["input"]["incurred"], 365.85)
        self.assertAlmostEqual(updated["comparison"]["continueCost"], 804.87)
        self.assertAlmostEqual(updated["plan"]["cost"], 729.81)
        self.assertAlmostEqual(updated["plan"]["hafi"], 0.5)

    def test_joint_shock_shortfall_preserves_continuation(self):
        payload = sample("H03")
        payload.update(incurred=565.29, days=15, rate=14.4, previousAllocationHours=[5, 5, 7, 4])
        with patch.object(planner.core, "ga_run") as ga:
            result = planner.calculate(payload, recalculate=True)
            self.assertEqual(result["status"], "ESSENTIAL_SHORTFALL")
            self.assertAlmostEqual(result["plan"]["shortfall"], 45.99)
            self.assertAlmostEqual(result["comparison"]["continueCost"], 1181.97)
            self.assertIsNone(result["comparison"]["projectedCostDifference"])
            ga.assert_not_called()

    def test_recalculation_rejects_missing_or_incompatible_old_plan(self):
        for previous in (None, [4, 5], [4.25, 5, 3], [3, 5, 3], [9, 5, 3], [True, 5, 3]):
            with self.subTest(previous=previous):
                payload = sample()
                if previous is not None:
                    payload["previousAllocationHours"] = previous
                with self.assertRaises(planner.InputError):
                    planner.calculate(payload, recalculate=True)

    def test_exact_boundary_not_float_tolerance_defines_shortfall(self):
        payload = sample()
        payload["budget"] = 225.7199999999
        with patch.object(planner.core, "ga_run") as ga:
            result = planner.calculate(payload)
            self.assertEqual(result["status"], "ESSENTIAL_SHORTFALL")
            self.assertGreater(result["plan"]["shortfall"], 0)
            ga.assert_not_called()

    def test_invalid_solver_result_is_not_reported_as_infeasibility(self):
        for result in (None, {"best": [0, 10, 6], "init_hafi": 0.5, "first_gen": 1},
                       {"best": [16, 10, 6], "init_hafi": 0.5, "first_gen": 1}):
            with self.subTest(result=result), patch.object(planner.core, "ga_run", return_value=result):
                with self.assertRaises(planner.SolverError):
                    planner.calculate(sample())

    def test_all_minimum_targets_equal_one_is_finite(self):
        payload = sample()
        for activity in payload["activities"]:
            activity["minHours"] = activity["targetHours"]
        payload["budget"] = 400
        result = planner.calculate(payload)
        self.assertEqual(result["profile"]["hafiFloor"], 1)
        self.assertEqual(result["plan"]["hafi"], 1)
        json.dumps(result, allow_nan=False)

    def test_engine_fingerprint_and_provenance(self):
        result = planner.calculate(sample())
        self.assertEqual(hashlib.sha256((ROOT / "run_ga_study_v2.py").read_bytes()).hexdigest(), planner.EXPECTED_ENGINE_SHA256)
        self.assertEqual(result["provenance"]["engineSha256"], planner.EXPECTED_ENGINE_SHA256)
        settings = result["provenance"]["gaSettings"]
        self.assertEqual((settings["population"], settings["generations"], settings["tournamentSize"], settings["elites"]), (50, 100, 3, 2))
        self.assertEqual(settings["mutationProbability"], 0.18)
        self.assertEqual(len(result["provenance"]["requestSha256"]), 64)


if __name__ == "__main__":
    unittest.main()
