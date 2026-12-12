"""Independent checks of V3 search outputs and contribution accounting.

These bounded fixtures inspect raw method-allocation enumerations. They are
implementation checks, not the planned household experiment or a GA benchmark.
The reference helpers import no production model, flow solver or evaluator.
"""

import copy
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from kuryentipid_v3.model import parse_scenario
from kuryentipid_v3.search import SearchSettings, run_search
from tests.v3_reference import enumerate_method_reference, inspect_method_allocation


ROOT = Path(__file__).resolve().parents[1]


def shared_fixture():
    return json.loads((ROOT / "examples/v3/shared_device.json").read_text(encoding="utf-8"))


def small_settings(**changes):
    values = {"population_size": 8, "generations": 6, "elite_count": 2,
              "tournament_size": 3, "mutation_probability": Fraction(9, 50),
              "cache_capacity": 10000}
    values.update(changes)
    return SearchSettings(**values)


def exact_key(payload, units, reference):
    targets = {row["activity_id"]: int(2 * Fraction(str(row["desired_hours"])))
               for row in payload["activities"]}
    hafi = sum(Fraction(count, targets[aid])
               for aid, count in zip(reference.activity_order, units)) / len(targets)
    return hafi, -reference.optima[units].total_energy_kwh


def without_timings(result):
    record = asdict(result)
    record["work"].pop("elapsed_seconds")
    record["work"].pop("precheck_seconds")
    return record


class IndependentSearchTests(unittest.TestCase):
    def assert_candidate(self, payload, result, candidate, reference):
        self.assertIsNotNone(candidate)
        self.assertEqual(result.activity_order, reference.activity_order)
        totals = dict(zip(result.activity_order, candidate.units))
        actual = inspect_method_allocation(payload, totals, candidate.decoded.allocation_units)
        expected = exact_key(payload, candidate.units, reference)
        self.assertEqual(candidate.fitness, expected)
        self.assertEqual(actual.total_energy_kwh, -expected[1])
        self.assertEqual(actual.hafi, expected[0])
        self.assertEqual(candidate.decoded.total_energy_kwh, actual.total_energy_kwh)
        self.assertEqual(candidate.decoded.hafi, actual.hafi)
        cost = (Fraction(str(payload["incurred_php"])) + payload["remaining_days"] *
                Fraction(str(payload["rate_php_per_kwh"])) * actual.total_energy_kwh)
        self.assertEqual(candidate.decoded.projected_cost_php, cost)
        self.assertLessEqual(cost, Fraction(str(payload["budget_php"])))
        self.assertTrue(candidate.decoded.within_budget)
        self.assertIsInstance(candidate.decoded.hafi, Fraction)
        self.assertIsInstance(candidate.decoded.total_energy_kwh, Fraction)

    def assert_repair_steps(self, payload, order, raw, clipped, final, steps, reference):
        bounds = {row["activity_id"]: (int(2 * Fraction(str(row["essential_hours"]))),
                                      int(2 * Fraction(str(row["desired_hours"]))))
                  for row in payload["activities"]}
        expected_clipped = tuple(max(bounds[aid][0], min(bounds[aid][1], count))
                                 for aid, count in zip(order, raw))
        self.assertEqual(clipped, expected_clipped)
        state = list(clipped)
        for step in steps:
            position = order.index(step.activity_id)
            self.assertEqual(step.before_units, state[position])
            self.assertEqual(step.after_units, state[position] - 1)
            self.assertGreaterEqual(step.after_units, bounds[step.activity_id][0])
            self.assertEqual(step.hafi_loss, Fraction(1, len(order) * bounds[step.activity_id][1]))
            before = tuple(state)
            if step.reason == "physical":
                self.assertNotIn(before, reference.optima)
            else:
                self.assertIn(before, reference.optima)
                before_energy = reference.optima[before].total_energy_kwh
                before_cost = (Fraction(str(payload["incurred_php"])) + payload["remaining_days"] *
                               Fraction(str(payload["rate_php_per_kwh"])) * before_energy)
                self.assertGreater(before_cost, Fraction(str(payload["budget_php"])))
            state[position] -= 1
            if step.reason == "budget":
                after_energy = reference.optima[tuple(state)].total_energy_kwh
                self.assertGreater(step.guaranteed_saving_kwh, 0)
                self.assertGreaterEqual(before_energy - after_energy, step.guaranteed_saving_kwh)
        self.assertEqual(tuple(state), final)
        self.assertLessEqual(len(steps), sum(count - bounds[aid][0] for aid, count in zip(order, clipped)))

    def test_every_logged_candidate_and_repair_chain_agrees_with_raw_reference(self):
        for capacity in ("0.5", "1"):
            payload = shared_fixture()
            payload["appliances"][0]["available_hours_per_unit"] = capacity
            reference = enumerate_method_reference(payload)
            for arm in ("ga", "random"):
                with self.subTest(capacity=capacity, arm=arm):
                    result = run_search(parse_scenario(payload), seed=11, arm=arm,
                                        settings=small_settings())
                    self.assertEqual(result.status, "FEASIBLE")
                    self.assertTrue(result.validated)
                    for candidate in result.initial_population:
                        self.assert_candidate(payload, result, candidate, reference)
                    for generation in result.generations:
                        self.assert_candidate(payload, result, generation.best, reference)
                    self.assert_candidate(payload, result, result.final_best, reference)
                    for record in result.initial_records:
                        repair = record.repair
                        self.assert_repair_steps(payload, result.activity_order, repair.raw_units,
                                                 repair.clipped_units, repair.final_units,
                                                 repair.steps, reference)
                    for proposal in result.proposals:
                        self.assertIsNone(proposal.error)
                        self.assertEqual(proposal.final_fitness,
                                         exact_key(payload, proposal.repaired_units, reference))
                        self.assert_repair_steps(payload, result.activity_order, proposal.raw_units,
                                                 proposal.clipped_units, proposal.repaired_units,
                                                 proposal.steps, reference)

    def test_default_budgets_and_paired_initialization_continue_after_initial_optimum(self):
        payload = shared_fixture()
        scenario = parse_scenario(payload)
        ga = run_search(scenario, seed=4, arm="ga")
        control = run_search(scenario, seed=4, arm="random")
        self.assertEqual(ga.initial_population, control.initial_population)
        self.assertEqual(ga.initial_records, control.initial_records)
        self.assertEqual(ga.seed_roles.initialization_seed, control.seed_roles.initialization_seed)
        self.assertNotEqual(ga.seed_roles.search_seed, control.seed_roles.search_seed)
        for result in (ga, control):
            self.assertEqual(len(result.initial_population), 50)
            self.assertEqual(len(result.generations), 101)
            self.assertEqual(len(result.proposals), 4800)
            self.assertEqual(result.work.configured_proposal_budget, 4800)
            self.assertEqual(result.work.search.attempted, 4800)
            self.assertEqual(result.work.search.completed, 4800)
            self.assertEqual(result.work.search.failures, 0)
            self.assertEqual(result.initial_best.fitness, result.final_best.fitness)
            self.assertEqual(result.attribution.first_final_best_generation, 0)
            self.assertFalse(result.attribution.search_improved_initial)
            self.assertEqual(result.attribution.hafi_gain_from_initial, 0)
            self.assertGreater(result.work.cache.hits, 0)

    def test_generation_and_contribution_logs_reconstruct_from_proposals(self):
        payload = shared_fixture()
        result = run_search(parse_scenario(payload), seed=19, settings=small_settings())
        reference = enumerate_method_reference(payload)
        initial_key = max(exact_key(payload, c.units, reference) for c in result.initial_population)
        self.assertEqual(initial_key, result.initial_best.fitness)
        self.assertEqual(result.attribution.initial_best_fitness, initial_key)
        self.assertEqual(result.attribution.repair_only_fitness, result.repaired_target.fitness)
        best = initial_key
        budget_per_generation = result.settings.population_size - result.settings.elite_count
        self.assertEqual(result.generations[0].generation, 0)
        self.assertEqual(result.generations[0].cumulative_proposals, 0)
        self.assertEqual(result.generations[0].best.fitness, initial_key)
        for generation in result.generations[1:]:
            proposals = [p for p in result.proposals if p.generation == generation.generation]
            self.assertEqual(len(proposals), budget_per_generation)
            best = max(best, *(p.final_fitness for p in proposals))
            self.assertEqual(generation.best.fitness, best)
            self.assertEqual(generation.cumulative_proposals,
                             generation.generation * budget_per_generation)
            self.assertEqual(generation.proposals_completed, budget_per_generation)
        final_key = result.final_best.fitness
        self.assertEqual(final_key, best)
        self.assertEqual(result.attribution.final_fitness, final_key)
        self.assertEqual(result.attribution.hafi_gain_from_initial, final_key[0] - initial_key[0])
        expected_energy_gain = -initial_key[1] + final_key[1] if final_key[0] == initial_key[0] else None
        self.assertEqual(result.attribution.energy_saving_at_equal_initial_hafi, expected_energy_gain)
        self.assertEqual(result.attribution.search_improved_initial, final_key > initial_key)
        self.assertEqual(result.attribution.first_final_best_generation,
                         min(g.generation for g in result.generations if g.best.fitness == final_key))

    def test_full_lexicographic_objective_prefers_energy_at_equal_hafi(self):
        payload = shared_fixture()
        payload["methods"] = [row for row in payload["methods"]
                              if row["method_id"] in ("a-cheap", "b-alternative")]
        payload["methods"][1]["average_watts"] = "120"
        # At allowance 0.15, (1,2) costs 0.15 and (2,1) costs 0.12.
        reference = enumerate_method_reference(payload)
        self.assertEqual(exact_key(payload, (1, 2), reference)[0], Fraction(3, 4))
        self.assertEqual(exact_key(payload, (2, 1), reference)[0], Fraction(3, 4))
        affordable = [exact_key(payload, key, reference) for key, value in reference.optima.items()
                      if value.total_energy_kwh <= Fraction("0.15")]
        optimum = max(affordable)
        self.assertEqual(optimum, (Fraction(3, 4), -Fraction("0.12")))
        for arm in ("ga", "random"):
            result = run_search(parse_scenario(payload), seed=2, arm=arm, settings=small_settings())
            self.assert_candidate(payload, result, result.final_best, reference)
            self.assertEqual(result.final_best.fitness, optimum)

    def test_scripted_better_proposal_records_gain_and_first_attainment(self):
        # Force a known valid proposal to exercise the accounting path. This is
        # a dependency-injection check, not evidence that random operators win.
        payload = shared_fixture()
        payload["budget_php"] = "32.40"
        payload["activities"][0].update(essential_hours="0", desired_hours="0.5")
        payload["activities"][1].update(essential_hours="0", desired_hours="1")
        payload["methods"] = [row for row in payload["methods"]
                              if row["method_id"] in ("a-cheap", "b-alternative")]
        payload["methods"][0]["average_watts"] = "120"
        payload["methods"][1]["average_watts"] = "60"
        reference = enumerate_method_reference(payload)
        settings = small_settings(population_size=2, elite_count=1, generations=3)
        for arm in ("ga", "random"):
            target = "kuryentipid_v3.search._offspring" if arm == "ga" else "kuryentipid_v3.search._sample"
            forced = ((1, 1), ((0, 0), (0, 2))) if arm == "ga" else (1, 1)
            with patch(target, return_value=forced):
                result = run_search(parse_scenario(payload), seed=0, arm=arm, settings=settings)
            self.assertEqual(result.initial_best.units, (0, 2))
            self.assertEqual(result.final_best.units, (1, 1))
            self.assert_candidate(payload, result, result.final_best, reference)
            self.assertTrue(result.attribution.search_improved_initial)
            self.assertEqual(result.attribution.hafi_gain_from_initial, Fraction(1, 4))
            self.assertIsNone(result.attribution.energy_saving_at_equal_initial_hafi)
            self.assertEqual(result.attribution.first_final_best_generation, 1)
            self.assertEqual(result.work.search.completed, 3)

    def test_work_counters_reconstruct_from_retained_records(self):
        payload = shared_fixture()
        payload["appliances"][0]["available_hours_per_unit"] = "0.5"
        result = run_search(parse_scenario(payload), seed=13, settings=small_settings())
        search = result.work.search
        self.assertEqual(search.attempted, len(result.proposals))
        self.assertEqual(search.completed, len(result.proposals))
        self.assertEqual(search.physical_proposals,
                         sum(p.initial_status == "AGGREGATE_PHYSICAL_INFEASIBLE" for p in result.proposals))
        self.assertEqual(search.budget_proposals,
                         sum(p.initial_budget_violation is True for p in result.proposals))
        self.assertEqual(search.clipped_proposals, sum(p.clipped_genes > 0 for p in result.proposals))
        for reason, field in (("physical", "physical_deletions"), ("budget", "budget_deletions"),
                              ("zero_saving", "zero_saving_deletions")):
            self.assertEqual(getattr(search, field),
                             sum(step.reason == reason for p in result.proposals for step in p.steps))
        self.assertEqual(search.distinct_raw_vectors, len({p.raw_units for p in result.proposals}))
        self.assertEqual(search.distinct_clipped_vectors, len({p.clipped_units for p in result.proposals}))
        self.assertEqual(search.distinct_final_vectors, len({p.repaired_units for p in result.proposals}))
        self.assertEqual(search.duplicate_final_candidates, search.completed - search.distinct_final_vectors)
        self.assertEqual(result.work.cache.requests, result.work.cache.hits + result.work.cache.misses)
        self.assertEqual(result.work.precheck_decoder_calls, 1)
        self.assertGreater(result.work.precheck_augmentations, 0)
        self.assertGreaterEqual(result.work.final_verifications, 1)

    def test_repeat_and_input_permutation_reproduce_decisions_without_timing_claim(self):
        payload = shared_fixture()
        original = copy.deepcopy(payload)
        scenario = parse_scenario(payload)
        for arm in ("ga", "random"):
            first = run_search(scenario, seed=7, arm=arm, settings=small_settings())
            second = run_search(scenario, seed=7, arm=arm, settings=small_settings())
            self.assertEqual(without_timings(first), without_timings(second))
            permuted = copy.deepcopy(payload)
            for field in ("activities", "appliances", "methods"):
                permuted[field].reverse()
            third = run_search(parse_scenario(permuted), seed=7, arm=arm, settings=small_settings())
            self.assertEqual(without_timings(first), without_timings(third))
        self.assertEqual(payload, original)

    def test_financial_and_physical_prechecks_skip_search_with_exact_diagnosis(self):
        financial = shared_fixture()
        financial["budget_php"] = "21.59"
        physical = shared_fixture()
        for row in physical["methods"]:
            if row["activity_id"] == "a":
                row["approved"] = False
        for payload, status in ((financial, "ESSENTIAL_SHORTFALL"),
                                (physical, "AGGREGATE_PHYSICAL_INFEASIBLE")):
            result = run_search(parse_scenario(payload), seed=0)
            self.assertEqual(result.status, status)
            self.assertEqual(result.proposals, ())
            self.assertEqual(result.initial_population, ())
            self.assertIsNone(result.final_best)
            self.assertEqual(result.work.search.attempted, 0)
            self.assertEqual(result.work.cache.requests, 0)
        self.assertEqual(run_search(parse_scenario(financial)).precheck.shortfall_php, Fraction("0.01"))

    def test_completed_and_baseline_only_states_skip_without_fake_hafi(self):
        completed = shared_fixture()
        completed.update(remaining_days=0, rate_php_per_kwh=None, incurred_php="55")
        baseline = shared_fixture()
        baseline.update(activities=[], methods=[], appliances=[], fixed_energy_kwh_day="0.1")
        for payload, status in ((completed, "COMPLETED_CYCLE"),
                                (baseline, "BASELINE_ONLY_FEASIBLE")):
            result = run_search(parse_scenario(payload), seed=0)
            self.assertEqual(result.status, status)
            self.assertEqual(result.initial_population, ())
            self.assertEqual(result.proposals, ())
            self.assertIsNone(result.final_best)
            self.assertEqual(result.work.search.attempted, 0)
        self.assertEqual(run_search(parse_scenario(completed)).work.precheck_decoder_calls, 0)
        self.assertIsNone(run_search(parse_scenario(baseline)).precheck.hafi_floor)

    def test_no_discretionary_demand_returns_only_certified_essential_plan(self):
        payload = shared_fixture()
        for row in payload["activities"]:
            row["desired_hours"] = row["essential_hours"]
        result = run_search(parse_scenario(payload), seed=0)
        self.assertEqual(result.status, "FEASIBLE")
        self.assertEqual(result.skipped_reason, "NO_DISCRETIONARY_DEMAND")
        self.assertTrue(result.validated)
        self.assertEqual(result.initial_population, ())
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.work.search.attempted, 0)
        self.assertIsNone(result.initial_best)
        self.assert_candidate(payload, result, result.final_best, enumerate_method_reference(payload))
        self.assertEqual(result.final_best.decoded.hafi, 1)
        self.assertEqual(result.final_best.decoded.hafi_floor, 1)


if __name__ == "__main__":
    unittest.main()
