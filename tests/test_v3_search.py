"""Operator, failure and API boundaries for the V3 search implementation."""

from dataclasses import replace
from fractions import Fraction
import json
from pathlib import Path
import random
import unittest
from unittest.mock import patch

from kuryentipid_v3.decoder import decode
from kuryentipid_v3.model import ValidationError, parse_scenario
from kuryentipid_v3.search import (
    Candidate, SearchSettings, _offspring, _ranking, _tournament, run_search,
)
from kuryentipid_v3.search_support import repair
from kuryentipid_v3.verify import VerificationError, verify_allocation


ROOT = Path(__file__).resolve().parents[1]


def scenario():
    return parse_scenario(json.loads((ROOT / "examples/v3/shared_device.json").read_text()))


def candidate(s, units):
    return Candidate(units, decode(s, dict(zip((a.activity_id for a in s.activities), units))))


class ScriptedRng:
    """Predetermined draws inspect operator semantics, not solver performance."""
    def __init__(self, ranges, steps=()):
        self.ranges = iter(ranges)
        self.steps = iter(steps)
        self.limits = []

    def randrange(self, stop):
        value = next(self.ranges)
        if not 0 <= value < stop:
            raise AssertionError((value, stop))
        self.limits.append(stop)
        return value

    def choice(self, choices):
        value = next(self.steps)
        if value not in choices:
            raise AssertionError((value, choices))
        return value


class SearchOperatorTests(unittest.TestCase):
    def test_equal_tournament_keeps_first_drawn_with_replacement(self):
        s = scenario()
        smaller, larger = candidate(s, (1, 2)), candidate(s, (2, 1))
        self.assertEqual(smaller.fitness, larger.fitness)
        rng = ScriptedRng((1, 0, 1))
        winner = _tournament([smaller, larger], rng, 3)
        self.assertIs(winner, larger)
        self.assertEqual(rng.limits, [2, 2, 2])

    def test_canonical_retention_uses_units_only_after_exact_fitness(self):
        s = scenario()
        low = candidate(s, (1, 1))
        middle_a, middle_b = candidate(s, (1, 2)), candidate(s, (2, 1))
        self.assertEqual(sorted([low, middle_b, middle_a], key=_ranking),
                         [middle_a, middle_b, low])

    def test_uniform_crossover_and_signed_mutation_precede_clipping(self):
        s = scenario()
        first, second = candidate(s, (2, 1)), candidate(s, (1, 2))
        settings = SearchSettings(population_size=2, generations=1, elite_count=1,
                                  tournament_size=1, mutation_probability=Fraction(1))
        rng = ScriptedRng((0, 1, 0, 1, 0, 0), (-2, 2))
        child, parents = _offspring([first, second], rng, settings)
        self.assertEqual(parents, ((2, 1), (1, 2)))
        self.assertEqual(child, (0, 4))
        self.assertEqual(rng.limits, [2, 2, 2, 2, 1, 1])

    def test_mutation_uses_exact_nine_out_of_fifty_probability(self):
        s = scenario()
        parents = [candidate(s, (1, 2)), candidate(s, (2, 1))]
        settings = SearchSettings(tournament_size=1)
        rng = ScriptedRng((0, 1, 0, 0, 9, 8), (-1,))
        child, _ = _offspring(parents, rng, settings)
        self.assertEqual(child, (1, 1))
        self.assertEqual(rng.limits[-2:], [50, 50])

    def test_mutation_probability_zero_never_requests_a_step(self):
        s = scenario()
        parents = [candidate(s, (1, 2)), candidate(s, (2, 1))]
        rng = ScriptedRng((0, 1, 0, 1, 0, 0))
        settings = SearchSettings(tournament_size=1, mutation_probability=Fraction(0))
        child, _ = _offspring(parents, rng, settings)
        self.assertEqual(child, (1, 1))


class SearchFailureAndBoundaryTests(unittest.TestCase):
    def test_settings_validate_types_bounds_and_exact_probability(self):
        cases = ({"population_size": True}, {"population_size": 1},
                 {"generations": -1}, {"elite_count": 0}, {"elite_count": 50},
                 {"tournament_size": 0}, {"mutation_probability": 0.18},
                 {"mutation_probability": Fraction(51, 50)},
                 {"cache_capacity": 0}, {"cache_capacity": 10001})
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                SearchSettings(**kwargs)

    def test_run_rejects_invalid_public_arguments(self):
        s = scenario()
        for seed in (True, -1, 1.0, "0", 2**64):
            with self.subTest(seed=seed), self.assertRaises(ValidationError):
                run_search(s, seed=seed)
        for kwargs in ({"arm": "pso"}, {"settings": {}}, {"arm": None}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                run_search(s, **kwargs)
        with self.assertRaises(ValidationError):
            run_search({})

    def test_zero_generation_custom_run_keeps_initialization_attribution(self):
        result = run_search(scenario(), settings=SearchSettings(generations=0))
        self.assertEqual(result.status, "FEASIBLE")
        self.assertEqual(result.settings_profile, "custom")
        self.assertEqual(result.work.initial.completed, 50)
        self.assertEqual(result.work.search.attempted, 0)
        self.assertEqual(result.final_best, result.initial_best)
        self.assertEqual(result.attribution.first_final_best_generation, 0)
        self.assertFalse(result.attribution.search_improved_initial)

    def test_initialization_failure_preserves_error_and_never_falls_back(self):
        def failing(*args, **kwargs):
            r = repair(*args, **kwargs)
            return replace(r, status="COMPUTATION_FAILURE", error="injected repair failure")
        with patch("kuryentipid_v3.search.repair", side_effect=failing):
            result = run_search(scenario())
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.final_best)
        self.assertFalse(result.validated)
        self.assertEqual(len(result.initial_records), 1)
        self.assertEqual(result.work.initial.failures, 1)
        self.assertEqual(result.work.search.attempted, 0)
        self.assertIn("injected repair failure", result.error)

    def test_offspring_failure_retains_partial_trace_without_recommendation(self):
        calls = 0
        def failing(*args, **kwargs):
            nonlocal calls
            calls += 1
            r = repair(*args, **kwargs)
            return replace(r, status="COMPUTATION_FAILURE", error="injected offspring failure") if calls == 5 else r
        settings = SearchSettings(population_size=4, generations=2, elite_count=1)
        with patch("kuryentipid_v3.search.repair", side_effect=failing):
            result = run_search(scenario(), settings=settings)
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.final_best)
        self.assertIsNotNone(result.initial_best)
        self.assertEqual(len(result.proposals), 1)
        self.assertEqual(result.work.search.failures, 1)
        self.assertEqual(result.work.search.completed, 0)
        self.assertIsNone(result.proposals[0].final_fitness)

    def test_independent_final_verifier_rejects_inconsistent_expense(self):
        def corrupted(*args, **kwargs):
            metrics = verify_allocation(*args, **kwargs)
            return replace(metrics, projected_cost_php=metrics.projected_cost_php + 1)
        with patch("kuryentipid_v3.search.verify_allocation", side_effect=corrupted):
            result = run_search(scenario(), settings=SearchSettings(generations=0))
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.final_best)
        self.assertEqual(result.work.final_verifications, 1)
        self.assertFalse(result.validated)
        self.assertIn("independent final arithmetic", result.error)

    def test_precheck_exception_is_not_infeasibility(self):
        with patch("kuryentipid_v3.search.precheck", side_effect=RuntimeError("injected")):
            result = run_search(scenario())
        self.assertEqual(result.status, "COMPUTATION_FAILURE")
        self.assertIsNone(result.precheck)
        self.assertIsNone(result.final_best)
        self.assertEqual(result.work.initial.attempted, 0)
        self.assertIn("RuntimeError: injected", result.error)

    def test_global_random_state_is_not_consumed(self):
        before = random.getstate()
        run_search(scenario(), settings=SearchSettings(generations=1))
        self.assertEqual(random.getstate(), before)

    def test_cache_capacity_changes_work_without_changing_search_trajectory(self):
        settings = SearchSettings(population_size=4, generations=4, elite_count=1)
        normal = run_search(scenario(), seed=3, settings=settings)
        evicting = run_search(scenario(), seed=3, settings=replace(settings, cache_capacity=1))
        self.assertEqual(normal.final_best, evicting.final_best)
        self.assertEqual(normal.proposals, evicting.proposals)
        self.assertEqual(normal.initial_records, evicting.initial_records)
        self.assertGreater(evicting.work.cache.misses, normal.work.cache.misses)
        self.assertGreater(evicting.work.cache.evictions, 0)


if __name__ == "__main__":
    unittest.main()
