"""Meaningful boundary, work-accounting and repair-correctness checks."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from pathlib import Path
import json
import unittest
from unittest.mock import patch

from kuryentipid_v3.decoder import DecodeResult, decode, precheck
from kuryentipid_v3.model import ValidationError, parse_scenario
from kuryentipid_v3.search_support import DecoderCache, repair
from kuryentipid_v3.verify import verify_allocation


ROOT = Path(__file__).resolve().parents[1]


def toy():
    return json.loads((ROOT / "examples/v3/shared_device.json").read_text())


def raw_case(activities, devices, methods, *, budget="100", days=1, rate="1"):
    """Fixture arguments use integer half-hours, separate from production parsing."""
    return {
        "schema_version": "kuryentipid.v3.input/1", "scenario_id": "repair-test",
        "provenance": "Synthetic repair correctness fixture, not household evidence.",
        "budget_php": budget, "incurred_php": "0", "remaining_days": days,
        "rate_php_per_kwh": rate,
        "activities": [{"activity_id": name, "essential_hours": minimum / 2,
                        "desired_hours": target / 2}
                       for name, minimum, target in activities],
        "appliances": [{"appliance_id": name, "quantity": 1,
                        "available_hours_per_unit": capacity / 2,
                        "reserved_device_hours": 0, "physical_unit_ids": [name + "-1"]}
                       for name, capacity in devices],
        "methods": [{"method_id": name, "activity_id": activity, "appliance_id": device,
                     "approved": True, "max_hours_day": capacity / 2, "average_watts": watts}
                    for name, activity, device, capacity, watts in methods],
    }


def run_repair(raw, vector, *, max_entries=10000):
    scenario = parse_scenario(raw)
    check = precheck(scenario)
    assert check.status == "FEASIBLE", check
    cache = DecoderCache(scenario, max_entries=max_entries)
    return scenario, cache, repair(scenario, vector, cache, check.decode_result)


class DecoderCacheTests(unittest.TestCase):
    def test_cache_is_cold_and_counts_only_real_decoder_work(self):
        scenario = parse_scenario(toy())
        cache = DecoderCache(scenario)
        self.assertEqual(cache.stats().requests, 0)
        with patch("kuryentipid_v3.search_support.decode", wraps=decode) as solver:
            first = cache.evaluate((1, 2))
            again = cache.evaluate([1, 2])
        self.assertIs(first, again)
        self.assertEqual(solver.call_count, 1)
        stats = cache.stats()
        self.assertEqual((stats.requests, stats.hits, stats.misses, stats.entries,
                          stats.unique_vectors, stats.failures), (2, 1, 1, 1, 1, 0))
        self.assertEqual(stats.augmentations, first.augmentations)
        with self.assertRaises(FrozenInstanceError):
            stats.hits = 99

    def test_lru_hits_refresh_recency_and_evictions_are_counted(self):
        scenario = parse_scenario(toy())
        cache = DecoderCache(scenario, max_entries=2)
        with patch("kuryentipid_v3.search_support.decode", wraps=decode) as solver:
            results = [cache.evaluate(vector) for vector in
                       ((1, 1), (1, 2), (1, 1), (2, 1), (1, 1), (1, 2))]
        self.assertEqual(solver.call_count, 4)
        stats = cache.stats()
        self.assertEqual((stats.requests, stats.hits, stats.misses, stats.evictions,
                          stats.entries, stats.unique_vectors), (6, 2, 4, 2, 2, 3))
        self.assertEqual(stats.augmentations, sum(results[i].augmentations for i in (0, 1, 3, 5)))

    def test_real_physical_failures_and_overbudget_results_are_cacheable(self):
        raw = toy()
        raw["appliances"][1]["available_hours_per_unit"] = 0
        scenario = parse_scenario(raw)
        cache = DecoderCache(scenario)
        failed = cache.evaluate((2, 2))
        self.assertEqual(failed.status, "AGGREGATE_PHYSICAL_INFEASIBLE")
        self.assertIs(failed, cache.evaluate((2, 2)))
        self.assertEqual(cache.stats().failures, 0)
        scenario = parse_scenario(toy())
        cache = DecoderCache(scenario)
        over = cache.evaluate((2, 2))
        self.assertEqual(over.status, "FEASIBLE")
        self.assertFalse(over.within_budget)
        self.assertIs(over, cache.evaluate((2, 2)))

    def test_computation_failures_are_counted_and_never_cached(self):
        scenario = parse_scenario(toy())
        cache = DecoderCache(scenario)
        with patch("kuryentipid_v3.search_support.decode",
                   return_value=DecodeResult("COMPUTATION_FAILURE", 2, None, error="sentinel")) as solver:
            self.assertEqual(cache.evaluate((1, 1)).status, "COMPUTATION_FAILURE")
            self.assertEqual(cache.evaluate((1, 1)).status, "COMPUTATION_FAILURE")
        self.assertEqual(solver.call_count, 2)
        self.assertEqual((cache.stats().requests, cache.stats().misses, cache.stats().hits,
                          cache.stats().failures, cache.stats().entries), (2, 2, 0, 2, 0))

    def test_raised_or_malformed_decoder_results_are_computation_failures(self):
        scenario = parse_scenario(toy())
        bad_values = [None, DecodeResult("UNKNOWN", 2, None),
                      DecodeResult("FEASIBLE", 2, 2, augmentations=-1)]
        for value in bad_values:
            with self.subTest(value=value):
                cache = DecoderCache(scenario)
                with patch("kuryentipid_v3.search_support.decode", return_value=value):
                    self.assertEqual(cache.evaluate((1, 1)).status, "COMPUTATION_FAILURE")
                self.assertEqual(cache.stats().entries, 0)
        cache = DecoderCache(scenario)
        with patch("kuryentipid_v3.search_support.decode", side_effect=RuntimeError("sentinel")):
            result = cache.evaluate((1, 1))
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIn("sentinel", result.error)

    def test_invalid_cache_inputs_do_not_count_as_decoder_requests(self):
        scenario = parse_scenario(toy())
        cache = DecoderCache(scenario)
        for vector in ((True, 1), (1.0, 1), ("1", 1), (0, 1), (3, 1), (1,), "11", None, {"a": 1, "b": 1}):
            with self.subTest(vector=vector), self.assertRaises(ValidationError):
                cache.evaluate(vector)
        self.assertEqual(cache.stats().requests, 0)
        for limit in (0, -1, 10001, True, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValidationError):
                DecoderCache(scenario, max_entries=limit)
        self.assertEqual(DecoderCache(scenario).max_entries, 10000)
        with self.assertRaises(ValidationError):
            DecoderCache(toy())

    def test_each_arm_and_changed_scenario_has_an_independent_cold_cache(self):
        raw = toy()
        first = DecoderCache(parse_scenario(raw))
        first.evaluate((1, 1))
        second = DecoderCache(parse_scenario(raw))
        self.assertEqual(second.stats().requests, 0)
        raw["budget_php"] = "1"
        changed = DecoderCache(parse_scenario(raw))
        self.assertNotEqual(first.scenario_fingerprint, changed.scenario_fingerprint)
        self.assertFalse(changed.evaluate((1, 1)).within_budget)
        self.assertEqual(changed.stats().misses, 1)


class MonotoneRepairTests(unittest.TestCase):
    def assert_verified(self, scenario, result):
        self.assertEqual(result.status, "FEASIBLE", result.error)
        totals = dict(zip((a.activity_id for a in scenario.activities), result.final_units))
        metrics = verify_allocation(scenario, totals, dict(result.decoded.allocation_units))
        self.assertTrue(metrics.within_budget)
        self.assertEqual(metrics.hafi, result.decoded.hafi)
        self.assertEqual(metrics.total_energy_kwh, result.decoded.total_energy_kwh)
        self.assertLessEqual(len(result.steps), sum(
            z - a.essential_units for z, a in zip(result.clipped_units, scenario.activities)))
        reconstructed = dict(zip(totals, result.clipped_units))
        for step in result.steps:
            self.assertEqual(reconstructed[step.activity_id], step.before_units)
            self.assertEqual(step.after_units, step.before_units - 1)
            reconstructed[step.activity_id] = step.after_units
        self.assertEqual(reconstructed, totals)

    def test_affordable_request_is_unchanged_and_clipping_precedes_decoding(self):
        scenario, cache, result = run_repair(toy(), (1, 2))
        self.assert_verified(scenario, result)
        self.assertEqual(result.final_units, (1, 2))
        self.assertEqual(result.steps, ())
        self.assertFalse(result.initial_budget_violation)
        self.assertEqual(cache.stats().requests, 1)
        scenario, cache, result = run_repair(toy(), (-100, 999))
        self.assert_verified(scenario, result)
        self.assertEqual(result.raw_units, (-100, 999))
        self.assertEqual(result.clipped_units, (1, 2))
        self.assertEqual(result.clipped_genes, 2)

    def test_budget_repair_uses_exact_ratio_and_reaches_exact_boundary(self):
        raw = raw_case([("a", 1, 2), ("b", 1, 4)], [("a", 2), ("b", 4)],
                       [("a", "a", "a", 2, 60), ("b", "b", "b", 4, 180)], budget="0.33")
        scenario, cache, result = run_repair(raw, (2, 4))
        self.assert_verified(scenario, result)
        self.assertEqual(result.final_units, (2, 3))
        self.assertTrue(result.initial_budget_violation)
        step, = result.steps
        self.assertEqual((step.reason, step.activity_id), ("budget", "b"))
        self.assertEqual(step.hafi_loss, F(1, 8))
        self.assertEqual(step.guaranteed_saving_kwh, F(9, 100))
        self.assertEqual(result.decoded.projected_cost_php, F(33, 100))

    def test_budget_saving_uses_largest_positive_allocated_method(self):
        raw = raw_case([("a", 1, 2), ("b", 1, 2)],
                       [("cheap", 1), ("costly", 2), ("b", 2)],
                       [("a-cheap", "a", "cheap", 1, 20),
                        ("a-costly", "a", "costly", 2, 200),
                        ("b", "b", "b", 2, 160)], budget="0.17")
        scenario, cache, result = run_repair(raw, (2, 2))
        self.assert_verified(scenario, result)
        step, = result.steps
        self.assertEqual(step.activity_id, "a")
        self.assertEqual(step.guaranteed_saving_kwh, F(1, 10))
        self.assertEqual(result.final_units, (1, 2))
        original = decode(scenario, {"a": 2, "b": 2})
        self.assertGreaterEqual(original.total_energy_kwh - result.decoded.total_energy_kwh,
                                step.guaranteed_saving_kwh)

    def test_physical_cut_repair_preserves_essentials_and_uses_stable_id_ties(self):
        raw = raw_case([("a", 1, 2), ("b", 1, 2)], [("shared", 2)],
                       [("a", "a", "shared", 2, 60), ("b", "b", "shared", 2, 60)])
        scenario, cache, result = run_repair(raw, (2, 2))
        self.assert_verified(scenario, result)
        self.assertEqual(result.initial_status, "AGGREGATE_PHYSICAL_INFEASIBLE")
        self.assertIsNone(result.initial_budget_violation)
        self.assertEqual(result.final_units, (1, 1))
        self.assertEqual([s.activity_id for s in result.steps], ["a", "b"])
        self.assertTrue(all(s.reason == "physical" and s.guaranteed_saving_kwh is None for s in result.steps))
        self.assertEqual(cache.stats().requests, len(result.steps) + 1)

    def test_physical_repair_targets_the_failed_cut_not_an_unrelated_activity(self):
        raw = raw_case([("a", 1, 4), ("b", 1, 2)], [("a", 4), ("b", 1)],
                       [("a", "a", "a", 4, 60), ("b", "b", "b", 2, 60)])
        scenario, cache, result = run_repair(raw, (4, 2))
        self.assert_verified(scenario, result)
        self.assertEqual(result.final_units, (4, 1))
        self.assertEqual(result.steps[0].activity_id, "b")

    def test_method_limit_cut_is_repaired_even_with_spare_device_capacity(self):
        raw = raw_case([("a", 1, 3)], [("device", 8)], [("a", "a", "device", 1, 60)])
        scenario, cache, result = run_repair(raw, (3,))
        self.assert_verified(scenario, result)
        self.assertEqual(result.final_units, (1,))
        self.assertEqual(len(result.steps), 2)
        self.assertTrue(all(s.reason == "physical" for s in result.steps))

    def test_zero_saving_deletion_can_release_capacity_and_reduce_other_activity_cost(self):
        raw = raw_case([("a", 1, 2), ("b", 1, 1)], [("shared", 2), ("paid", 1)],
                       [("a-free", "a", "shared", 2, 0),
                        ("b-free", "b", "shared", 1, 0),
                        ("b-paid", "b", "paid", 1, 100)], budget="0")
        scenario, cache, result = run_repair(raw, (2, 1))
        self.assert_verified(scenario, result)
        self.assertEqual(result.final_units, (1, 1))
        step, = result.steps
        self.assertEqual(step.reason, "zero_saving")
        self.assertEqual(step.activity_id, "a")
        self.assertEqual(step.guaranteed_saving_kwh, 0)
        self.assertEqual(result.decoded.total_energy_kwh, 0)
        self.assertEqual(decode(scenario, {"a": 2, "b": 1}).total_energy_kwh, F(1, 20))

    def test_reaching_essentials_normally_is_a_success_not_a_fallback(self):
        raw = toy()
        raw["budget_php"] = "21.60"
        scenario, cache, result = run_repair(raw, (2, 2))
        self.assert_verified(scenario, result)
        self.assertEqual(result.final_units, (1, 1))
        self.assertEqual(len(result.steps), 2)
        self.assertIsNone(result.error)

    def test_ordering_and_cache_size_do_not_change_repair(self):
        raw = toy()
        first = run_repair(raw, (2, 2), max_entries=1)[2]
        for key in ("activities", "methods", "appliances"):
            raw[key].reverse()
        second = run_repair(raw, (2, 2))[2]
        self.assertEqual(first, second)

    def test_invalid_raw_totals_are_rejected_before_clipping(self):
        scenario = parse_scenario(toy())
        cache = DecoderCache(scenario)
        essential = precheck(scenario).decode_result
        for vector in ((True, 1), (1.5, 1), ("1", 1), (1,), "11", None, {"a": 1, "b": 1}):
            with self.subTest(vector=vector), self.assertRaises(ValidationError):
                repair(scenario, vector, cache, essential)
        self.assertEqual(cache.stats().requests, 0)

    def test_different_budget_or_capacity_cache_is_rejected(self):
        raw = toy()
        scenario = parse_scenario(raw)
        essential = precheck(scenario).decode_result
        changed = deepcopy(raw)
        changed["budget_php"] = "999"
        with self.assertRaises(ValidationError):
            repair(scenario, (1, 1), DecoderCache(parse_scenario(changed)), essential)
        changed = deepcopy(raw)
        changed["appliances"][0]["available_hours_per_unit"] = "2"
        with self.assertRaises(ValidationError):
            repair(scenario, (1, 1), DecoderCache(parse_scenario(changed)), essential)

    def test_bad_essential_witness_is_a_failure_without_using_seed_as_fallback(self):
        scenario = parse_scenario(toy())
        essential = precheck(scenario).decode_result
        corrupt = [replace(essential, total_energy_kwh=F(0)),
                   replace(essential, within_budget=False),
                   replace(essential, allocation_units=essential.allocation_units + essential.allocation_units[:1]),
                   decode(scenario, {"a": 1, "b": 2})]
        for witness in corrupt:
            with self.subTest(witness=witness):
                cache = DecoderCache(scenario)
                result = repair(scenario, (2, 2), cache, witness)
                self.assertEqual(result.status, "COMPUTATION_FAILURE")
                self.assertEqual(cache.stats().requests, 0)
                self.assertEqual(result.steps, ())
                self.assertEqual(result.final_units, (2, 2))

    def test_decoder_failure_stops_repair_without_a_successful_seed_result(self):
        scenario = parse_scenario(toy())
        essential = precheck(scenario).decode_result
        cache = DecoderCache(scenario)
        with patch("kuryentipid_v3.search_support.decode", side_effect=RuntimeError("sentinel")):
            result = repair(scenario, (2, 2), cache, essential)
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertEqual(result.final_units, (2, 2))
        self.assertEqual(result.steps, ())
        self.assertIn("sentinel", result.error)
        self.assertEqual(cache.stats().failures, 1)

    def test_false_physical_cut_with_no_optional_candidate_is_computation_failure(self):
        raw = raw_case([("a", 1, 2), ("b", 1, 2)], [("shared", 2)],
                       [("a", "a", "shared", 2, 60), ("b", "b", "shared", 2, 60)])
        scenario = parse_scenario(raw)
        essential = precheck(scenario).decode_result
        genuine = decode(scenario, {"a": 2, "b": 2})
        false = replace(genuine, certificate=replace(genuine.certificate, affected_activity_ids=("unknown",)))
        with patch("kuryentipid_v3.search_support.decode", return_value=false):
            result = repair(scenario, (2, 2), DecoderCache(scenario), essential)
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIn("no optional", result.error)


if __name__ == "__main__":
    unittest.main()
