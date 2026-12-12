"""Summary arithmetic, logical reuse and missing-outcome handling fixtures."""

import copy
import csv
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.v3.summarize_core import _quality_aggregates, summarize


def rational(value):
    value = Fraction(value)
    return {"numerator": value.numerator, "denominator": value.denominator}


def pair(hafi, energy):
    return [rational(hafi), rational(-Fraction(energy))]


def candidate(hafi, energy):
    return {"units": [1, 2], "decoded": {"hafi": rational(hafi),
            "total_energy_kwh": rational(energy), "projected_cost_php": rational(Fraction(energy) * 360)}}


def record(sid, arm, seed, hafi, energy, digest, *, failed=False):
    base = {"run_id": f"{sid}:{arm}:{seed}", "scenario_id": sid, "arm": arm, "seed": seed,
            "status": "COMPUTATION_FAILURE" if failed else "FEASIBLE", "validated": not failed,
            "source_commit": "a" * 40, "input_manifest_sha256": digest,
            "scenario_sha256": f"hash-{sid}", "initial_records_sha256": f"init-{sid}-{seed}",
            "proposal_trace_sha256": f"trace-{sid}-{seed}-{arm}", "proposal_count": 4800}
    if failed:
        return {**base, "error": "injected failed run"}
    hafi, energy = Fraction(hafi), Fraction(energy)
    initial = (Fraction(1, 2), -Fraction("0.06"))
    final = hafi, -energy
    return {**base,
            "repaired_target": candidate(Fraction(1, 2), Fraction("0.06")),
            "initial_best": candidate(Fraction(1, 2), Fraction("0.06")),
            "final_best": candidate(hafi, energy),
            "metrics": {"hafi": rational(hafi), "hafi_floor": rational(Fraction(1, 2)),
                        "normalized_gain_above_floor": rational(2 * hafi - 1),
                        "discretionary_min": rational(0),
                        "jain_index": rational(Fraction(1, 2)) if hafi > Fraction(1, 2) else None,
                        "total_energy_kwh": rational(energy), "projected_cost_php": rational(360 * energy),
                        "budget_headroom_php": rational(100 - 360 * energy), "within_budget": True},
            "attribution": {"repair_only_fitness": pair(Fraction(1, 2), Fraction("0.06")),
                            "initial_best_fitness": pair(Fraction(1, 2), Fraction("0.06")),
                            "final_fitness": pair(hafi, energy),
                            "hafi_gain_from_initial": rational(hafi - initial[0]),
                            "energy_saving_at_equal_initial_hafi": rational(final[1] - initial[1]) if hafi == initial[0] else None,
                            "search_improved_initial": final > initial,
                            "first_final_best_generation": 2 if final > initial else 0},
            "work": {"precheck_decoder_calls": 1, "precheck_augmentations": 2,
                     "cache": {"misses": 5, "requests": 5000, "hits": 4995, "augmentations": 7,
                               "evictions": 0, "unique_vectors": 5},
                     "initial": {"physical_deletions": 1, "budget_deletions": 2, "zero_saving_deletions": 0},
                     "search": {"physical_deletions": 3, "budget_deletions": 4, "zero_saving_deletions": 0,
                                "physical_proposals": 3, "budget_proposals": 4, "clipped_proposals": 5,
                                "distinct_raw_vectors": 20, "distinct_clipped_vectors": 15,
                                "distinct_final_vectors": 10}},
            "timing": {"validation_and_search_seconds": 2.0 if arm == "ga" else 6.0,
                       "process_peak_rss_kib": 20000}}


def catalog():
    cells = []
    for case_id, hid, sid, model, reuse in (
        ("h01-tight-none", "H01", "s1", "restricted", None),
        ("h01-tight-none", "H01", "s1", "extended", "h01-tight-none-restricted"),
        ("h02-tight-loose", "H02", "s2r", "restricted", None),
        ("h02-tight-loose", "H02", "s2e", "extended", None),
    ):
        cells.append({"cell_id": case_id + "-" + model, "case_id": case_id, "household_id": hid,
                      "budget_level": "tight", "capacity_regime": "none" if hid == "H01" else "loose",
                      "model": model, "scenario_id": sid, "reuse_of_cell_id": reuse})
    return {"seeds": [0, 1], "scenarios": {sid: {} for sid in ("s1", "s2r", "s2e")},
            "scenario_sha256": {sid: "hash-" + sid for sid in ("s1", "s2r", "s2e")}, "cells": cells}


def reference(sid, hafi, energy):
    return {"scenario_id": sid, "scenario_sha256": "hash-" + sid,
            "reference": {"status": "COMPLETE", "optimum_fitness": pair(hafi, energy),
                          "precheck": {"status": "FEASIBLE", "minimum_energy_kwh": rational("0.06"),
                                       "minimum_cost_php": rational("21.60"), "shortfall_php": rational(0)}}}


class CoreSummaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / "out"
        (self.output / "runs").mkdir(parents=True)
        self.input = self.root / "input.json"
        self.input.write_text('{"fixture":"summary only"}\n')
        self.digest = hashlib.sha256(self.input.read_bytes()).hexdigest()
        (self.output / "manifest.json").write_text(json.dumps({"input_manifest_sha256": self.digest,
            "source_commit": "a" * 40, "performance_target_seconds": 5}))
        self.catalog = catalog()
        self.references = [reference("s1", "3/4", "0.12"), reference("s2r", "3/4", "0.15"),
                           reference("s2e", "1", "0.18")]
        self.records = {}
        for sid in self.catalog["scenarios"]:
            self.records[sid] = []
            for seed in self.catalog["seeds"]:
                for arm in ("ga", "random"):
                    if sid == "s1":
                        hafi, energy = "3/4", "0.13" if seed == 1 and arm == "random" else "0.12"
                    elif sid == "s2r":
                        hafi, energy = ("1/2", "0.06") if arm == "ga" else ("3/4", "0.15")
                    else:
                        hafi, energy = "1", "0.18"
                    self.records[sid].append(record(sid, arm, seed, hafi, energy, self.digest,
                        failed=sid == "s2e" and arm == "random" and seed == 0))

    def tearDown(self):
        self.temp.cleanup()

    def write(self):
        (self.output / "references.jsonl").write_text("".join(json.dumps(r) + "\n" for r in self.references))
        for sid, records in self.records.items():
            with gzip.open(self.output / "runs" / (sid + ".jsonl.gz"), "wt", encoding="utf-8") as handle:
                for r in records:
                    handle.write(json.dumps(r) + "\n")

    def run_summary(self):
        self.write()
        with patch("experiments.v3.summarize_core.load_manifest", return_value=self.catalog):
            return summarize(self.output, self.input)

    def rows(self, filename):
        with (self.output / filename).open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def test_coverage_and_logical_reuse_never_duplicate_runtime_or_memory(self):
        overview = self.run_summary()
        coverage = overview["coverage"]
        self.assertEqual(coverage["actual_executions"], 12)
        self.assertEqual(coverage["logical_run_labels"], 16)
        self.assertEqual(coverage["reused_logical_runs"], 4)
        self.assertEqual(coverage["failed_actual_runs"], 1)
        self.assertEqual(len(self.rows("actual_runs.csv")), 12)
        reused = [r for r in self.rows("logical_runs.csv") if r["reused_from_run_id"]]
        self.assertEqual(len(reused), 4)
        for row in reused:
            self.assertEqual(row["is_new_execution"], "false")
            self.assertEqual(row["time_seconds"], "")
            self.assertEqual(row["peak_rss_kib"], "")
            self.assertEqual(row["decoder_calls"], "")
            self.assertTrue(row["hafi"])
        performance = overview["performance_actual_only"]
        self.assertEqual(performance["ga"]["timed_calls"], 6)
        self.assertEqual(performance["ga"]["target_misses"], 0)
        self.assertEqual(performance["random"]["timed_calls"], 5)
        self.assertEqual(performance["random"]["target_misses"], 5)

    def test_full_pair_comparison_distinguishes_energy_ties_from_hafi_ties(self):
        self.run_summary()
        pairs = self.rows("paired_runs.csv")
        row = next(r for r in pairs if r["cell_id"] == "h01-tight-none-restricted" and r["seed"] == "1")
        self.assertEqual(row["hafi_outcome"], "tie")
        self.assertEqual(row["full_fitness_outcome"], "ga_win")
        self.assertEqual(row["ga_minus_random_hafi"], "0")
        self.assertEqual(row["random_minus_ga_energy_at_equal_hafi"], "1/100")
        row = next(r for r in pairs if r["cell_id"] == "h02-tight-loose-restricted")
        self.assertEqual(row["hafi_outcome"], "random_win")
        self.assertEqual(row["random_minus_ga_energy_at_equal_hafi"], "")

    def test_failures_are_missing_values_not_zero_fulfillment(self):
        overview = self.run_summary()
        failed = next(r for r in self.rows("actual_runs.csv") if r["status"] == "COMPUTATION_FAILURE")
        self.assertEqual(failed["hafi"], "")
        self.assertEqual(failed["energy_kwh_day"], "")
        self.assertEqual(failed["exact_optimum"], "")
        cell = next(r for r in self.rows("cell_summary.csv")
                    if r["cell_id"] == "h02-tight-loose-extended" and r["arm"] == "random")
        self.assertEqual(cell["successful_seeds"], "1")
        self.assertEqual(cell["failed_seeds"], "1")
        self.assertEqual(cell["hafi_mean"], "1")
        self.assertEqual(overview["coverage"]["invalid_or_skipped_pairs"], 1)

    def test_model_gain_and_energy_comparisons_are_separate(self):
        overview = self.run_summary()
        rows = self.rows("model_comparison.csv")
        same = next(r for r in rows if r["household_id"] == "H01")
        changed = next(r for r in rows if r["household_id"] == "H02")
        self.assertEqual(same["extended_minus_restricted_hafi"], "0")
        self.assertEqual(same["energy_saving_at_equal_hafi"], "0")
        self.assertEqual(changed["extended_minus_restricted_hafi"], "1/4")
        self.assertEqual(changed["energy_saving_at_equal_hafi"], "")
        self.assertEqual(overview["model_effect"]["equal_case_mean_hafi_gain"], "1/8")

    def test_reference_gaps_and_initial_improvement_use_exact_values(self):
        self.run_summary()
        rows = self.rows("actual_runs.csv")
        inferior_energy = next(r for r in rows if r["run_id"] == "s1:random:1")
        self.assertEqual(inferior_energy["hafi_gap"], "0")
        self.assertEqual(inferior_energy["energy_gap_at_equal_hafi"], "1/100")
        self.assertEqual(inferior_energy["hafi_optimum"], "true")
        self.assertEqual(inferior_energy["exact_optimum"], "false")
        lower_hafi = next(r for r in rows if r["run_id"] == "s2r:ga:0")
        self.assertEqual(lower_hafi["hafi_gap"], "1/4")
        self.assertEqual(lower_hafi["energy_gap_at_equal_hafi"], "")
        self.assertEqual(lower_hafi["search_improved_initial"], "false")
        self.assertEqual(lower_hafi["decoder_calls"], "6")

    def test_no_discretionary_fairness_is_not_imputed_zero_in_means(self):
        self.records["s1"][0]["metrics"]["jain_index"] = None
        self.run_summary()
        cell = next(r for r in self.rows("cell_summary.csv")
                    if r["cell_id"] == "h01-tight-none-restricted" and r["arm"] == "ga")
        self.assertEqual(cell["jain_index_n"], "1")
        self.assertEqual(cell["jain_index_mean"], "1/2")

    def test_missing_or_duplicate_run_is_rejected_before_summary(self):
        original = copy.deepcopy(self.records)
        self.records["s1"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete run coverage"):
            self.run_summary()
        self.assertFalse((self.output / "overview.json").exists())
        self.records = original
        self.records["s1"].append(self.records["s1"][0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_summary()

    def test_mismatched_initialization_marks_pair_incomparable(self):
        self.records["s1"][1]["initial_records_sha256"] = "different"
        overview = self.run_summary()
        self.assertEqual(overview["coverage"]["invalid_or_skipped_pairs"], 3)
        row = next(r for r in self.rows("paired_runs.csv")
                   if r["cell_id"] == "h01-tight-none-restricted" and r["seed"] == "0")
        self.assertEqual(row["pair_valid"], "false")
        self.assertEqual(row["full_fitness_outcome"], "not_comparable")
        self.assertTrue(row["pairing_error"])

    def test_inconsistent_repair_baseline_or_attribution_is_rejected(self):
        original = copy.deepcopy(self.records)
        self.records["s1"][2]["repaired_target"]["units"] = [2, 1]
        with self.assertRaisesRegex(ValueError, "repaired target varies"):
            self.run_summary()
        self.records = original
        self.records["s1"][0]["attribution"]["search_improved_initial"] = False
        with self.assertRaisesRegex(ValueError, "metrics/contribution"):
            self.run_summary()

    def test_infeasible_cells_keep_diagnostics_without_zero_hafi_or_fake_runs(self):
        self.catalog["scenarios"] = {"s1": {}}
        self.catalog["scenario_sha256"] = {"s1": "hash-s1"}
        self.catalog["cells"] = self.catalog["cells"][:2]
        self.records = {"s1": []}
        self.references = [{"scenario_id": "s1", "scenario_sha256": "hash-s1",
                            "reference": {"status": "CERTIFIED_INFEASIBLE", "optimum_fitness": None,
                            "precheck": {"status": "ESSENTIAL_SHORTFALL", "shortfall_php": rational("0.01")}}}]
        overview = self.run_summary()
        self.assertEqual(overview["coverage"]["actual_executions"], 0)
        self.assertEqual(overview["coverage"]["skipped_logical_runs"], 8)
        self.assertEqual(len(self.rows("actual_runs.csv")), 0)
        for row in self.rows("cell_summary.csv"):
            self.assertEqual(row["hafi_mean"], "")
            self.assertEqual(row["successful_seeds"], "0")
        self.assertIsNone(overview["model_effect"]["equal_case_mean_hafi_gain"])

    def test_case_and_profile_aggregation_are_separate_from_seed_pooling(self):
        rows = []
        for household, value in (("H01", Fraction(0)), ("H02", Fraction(1)), ("H02", Fraction(1))):
            row = {"model": "restricted", "arm": "ga", "household_id": household, "successful_seeds": 30}
            for field in ("hafi", "energy_kwh_day", "projected_cost_php", "hafi_floor",
                          "normalized_gain_above_floor", "discretionary_min", "jain_index",
                          "hafi_gap", "energy_gap_at_equal_hafi"):
                row[field + "_mean"] = value
            rows.append(row)
        aggregate = next(r for r in _quality_aggregates(rows) if r["model"] == "restricted" and r["arm"] == "ga")
        self.assertEqual(aggregate["equal_case_means"]["hafi"], Fraction(2, 3))
        self.assertEqual(aggregate["equal_profile_means"]["hafi"], Fraction(1, 2))


if __name__ == "__main__":
    unittest.main()
