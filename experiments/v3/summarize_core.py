"""Exact, reuse-aware summaries of the frozen V3 core experiment.

Run records are streamed into compact rows; full initial/generation traces are
not loaded together. Rational comparisons precede display conversion. Failed
or skipped plans never become zero-fulfillment observations.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal, localcontext
from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics

from .scenarios import load_manifest


ROOT = Path(__file__).resolve().parents[2]
ARMS = ("ga", "random")
QUALITY = ("hafi", "energy_kwh_day", "projected_cost_php", "hafi_floor",
           "normalized_gain_above_floor", "discretionary_min", "jain_index",
           "hafi_gap", "energy_gap_at_equal_hafi")
WORK_FIELDS = (
    "proposal_count", "decoder_calls", "cache_requests", "cache_hits", "cache_misses",
    "decoder_augmentations", "cache_evictions", "distinct_decoder_vectors",
    "initial_physical_deletions", "initial_budget_deletions", "initial_zero_saving_deletions",
    "search_physical_deletions", "search_budget_deletions", "search_zero_saving_deletions",
    "search_physical_proposals", "search_budget_proposals", "search_clipped_proposals",
    "distinct_raw_vectors", "distinct_clipped_vectors", "distinct_final_vectors",
    "time_seconds", "peak_rss_kib", "target_miss",
)


def _fraction(value):
    if value is None:
        return None
    if isinstance(value, Fraction):
        return value
    if isinstance(value, dict) and set(value) == {"numerator", "denominator"}:
        if type(value["numerator"]) is not int or type(value["denominator"]) is not int:
            raise ValueError("rational pairs require integer numerator and denominator")
        return Fraction(value["numerator"], value["denominator"])
    if type(value) is int or isinstance(value, str):
        return Fraction(value)
    raise ValueError("exact quantities require rational pairs, integers or strings")


def _pair(value):
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("fitness must contain two exact values")
    pair = tuple(_fraction(x) for x in value)
    if None in pair:
        raise ValueError("fitness values cannot be null")
    return pair


def _candidate_fitness(candidate):
    if candidate is None:
        return None
    decoded = candidate["decoded"]
    hafi, energy = _fraction(decoded["hafi"]), _fraction(decoded["total_energy_kwh"])
    if hafi is None or energy is None:
        raise ValueError("candidate has no exact objective")
    return hafi, -energy


def _finite(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("measured time/memory must be finite and nonnegative")
    return value


def _jsonl(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def _json_value(value):
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _csv_value(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _write_csv(path, rows, fallback_fields):
    fields = list(dict.fromkeys(key for row in rows for key in row)) or list(fallback_fields)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _csv_value(value) for key, value in row.items()})
    temporary.replace(path)


def _mean(values):
    values = [value for value in values if value is not None]
    return sum(values, Fraction(0)) / len(values) if values else None


def _percent(value):
    if value is None:
        return None
    with localcontext() as context:
        context.prec = 32
        return str(Decimal(value.numerator) * 100 / Decimal(value.denominator))


def _reference_fitness(reference):
    return _pair(reference["optimum_fitness"]) if reference["status"] == "COMPLETE" else None


def _run_row(record, reference, target):
    status = record["status"]
    successful = status == "FEASIBLE" and record.get("validated") is True
    if status == "FEASIBLE" and not successful:
        raise ValueError("FEASIBLE run lacks final validation")
    final = _candidate_fitness(record.get("final_best")) if successful else None
    initial = _candidate_fitness(record.get("initial_best"))
    repaired = _candidate_fitness(record.get("repaired_target"))
    optimum = _reference_fitness(reference)
    metrics = record.get("metrics") or {}
    attribution = record.get("attribution") or {}
    row = {
        "run_id": record["run_id"], "scenario_id": record["scenario_id"],
        "arm": record["arm"], "seed": record["seed"], "status": status,
        "validated": record.get("validated") is True,
        "source_commit": record.get("source_commit"),
        "input_manifest_sha256": record.get("input_manifest_sha256"),
        "initial_records_sha256": record.get("initial_records_sha256"),
        "proposal_trace_sha256": record.get("proposal_trace_sha256"),
        "reference_status": reference["status"],
        "reference_hafi": optimum[0] if optimum else None,
        "reference_energy_kwh_day": -optimum[1] if optimum else None,
        "hafi": final[0] if final else None,
        "hafi_percent_display": _percent(final[0]) if final else None,
        "energy_kwh_day": -final[1] if final else None,
        "projected_cost_php": _fraction(metrics.get("projected_cost_php")) if successful else None,
        "hafi_floor": _fraction(metrics.get("hafi_floor")) if successful else None,
        "normalized_gain_above_floor": _fraction(metrics.get("normalized_gain_above_floor")) if successful else None,
        "discretionary_min": _fraction(metrics.get("discretionary_min")) if successful else None,
        "jain_index": _fraction(metrics.get("jain_index")) if successful else None,
        "budget_headroom_php": _fraction(metrics.get("budget_headroom_php")) if successful else None,
        "hafi_gap": optimum[0] - final[0] if optimum and final else None,
        "energy_gap_at_equal_hafi": (-final[1] + optimum[1]) if optimum and final and optimum[0] == final[0] else None,
        "exact_optimum": final == optimum if final and optimum else None,
        "hafi_optimum": final[0] == optimum[0] if final and optimum else None,
        "repair_only_hafi": repaired[0] if repaired else None,
        "repair_only_energy_kwh_day": -repaired[1] if repaired else None,
        "initial_hafi": initial[0] if initial else None,
        "initial_energy_kwh_day": -initial[1] if initial else None,
        "initial_to_final_hafi_gain": final[0] - initial[0] if final and initial else None,
        "initial_to_final_energy_saving_at_equal_hafi": final[1] - initial[1] if final and initial and final[0] == initial[0] else None,
        "search_improved_initial": final > initial if final and initial else None,
        "initial_improved_repair": initial > repaired if initial and repaired else None,
        "final_improved_repair": final > repaired if final and repaired else None,
        "first_final_best_generation": attribution.get("first_final_best_generation") if successful else None,
        "error": record.get("error"), "pairing_error": record.get("pairing_error"),
    }
    if successful:
        if optimum is None or final > optimum:
            raise ValueError("successful run exceeds or lacks its exact reference")
        if initial is None or repaired is None or initial < repaired or final < initial:
            raise ValueError("successful attribution violates initialization/elitism ordering")
        if (metrics.get("within_budget") is not True or _fraction(metrics.get("hafi")) != final[0]
                or _fraction(metrics.get("total_energy_kwh")) != -final[1]
                or row["projected_cost_php"] is None
                or row["projected_cost_php"] != _fraction(record["final_best"]["decoded"].get("projected_cost_php"))
                or _pair(attribution.get("initial_best_fitness")) != initial
                or _pair(attribution.get("repair_only_fitness")) != repaired
                or _pair(attribution.get("final_fitness")) != final
                or _fraction(attribution.get("hafi_gain_from_initial")) != row["initial_to_final_hafi_gain"]
                or _fraction(attribution.get("energy_saving_at_equal_initial_hafi")) != row["initial_to_final_energy_saving_at_equal_hafi"]
                or attribution.get("search_improved_initial") != row["search_improved_initial"]):
            raise ValueError("recorded exact metrics/contribution disagree with candidate objectives")
    work = record.get("work") or {}
    cache, start, search = (work.get(name) or {} for name in ("cache", "initial", "search"))
    row.update(
        proposal_count=record.get("proposal_count"),
        decoder_calls=(work.get("precheck_decoder_calls", 0) + cache["misses"]) if "misses" in cache else None,
        cache_requests=cache.get("requests"), cache_hits=cache.get("hits"), cache_misses=cache.get("misses"),
        decoder_augmentations=(work.get("precheck_augmentations", 0) + cache["augmentations"]) if "augmentations" in cache else None,
        cache_evictions=cache.get("evictions"), distinct_decoder_vectors=cache.get("unique_vectors"),
    )
    for label, counts in (("initial", start), ("search", search)):
        for field in ("physical_deletions", "budget_deletions", "zero_saving_deletions"):
            row[f"{label}_{field}"] = counts.get(field)
    for field in ("physical_proposals", "budget_proposals", "clipped_proposals"):
        row[f"search_{field}"] = search.get(field)
    for field in ("distinct_raw_vectors", "distinct_clipped_vectors", "distinct_final_vectors"):
        row[field] = search.get(field)
    timing = record.get("timing") or {}
    row["time_seconds"] = _finite(timing.get("validation_and_search_seconds"))
    row["peak_rss_kib"] = _finite(timing.get("process_peak_rss_kib"))
    row["target_miss"] = row["time_seconds"] > target if row["time_seconds"] is not None else None
    return row


def _cell_summary(cell, arm, rows):
    successful = [r for r in rows if r["status"] == "FEASIBLE" and r["validated"]]
    actual = [r for r in rows if r["is_new_execution"]]
    result = {**{k: cell[k] for k in ("cell_id", "case_id", "household_id", "budget_level", "capacity_regime", "model", "scenario_id")},
              "arm": arm, "planned_seeds": len(rows), "successful_seeds": len(successful),
              "failed_seeds": sum(r["source_run_id"] is not None and not (r["status"] == "FEASIBLE" and r["validated"]) for r in rows),
              "skipped_seeds": sum(r["source_run_id"] is None for r in rows),
              "actual_executions": len(actual),
              "reused_runs": sum(r["reused_from_run_id"] is not None for r in rows),
              "exact_optimum_hits": sum(r["exact_optimum"] is True for r in successful),
              "hafi_optimum_hits": sum(r["hafi_optimum"] is True for r in successful),
              "search_improved_initial_count": sum(r["search_improved_initial"] is True for r in successful),
              "initial_improved_repair_count": sum(r["initial_improved_repair"] is True for r in successful),
              "final_improved_repair_count": sum(r["final_improved_repair"] is True for r in successful)}
    for field in QUALITY + ("initial_hafi", "initial_to_final_hafi_gain", "first_final_best_generation"):
        values = [r[field] for r in successful if r[field] is not None]
        result.update({f"{field}_n": len(values), f"{field}_mean": _mean(values),
                       f"{field}_min": min(values) if values else None,
                       f"{field}_max": max(values) if values else None})
    for field in ("repair_only_hafi", "repair_only_energy_kwh_day"):
        values = {r[field] for r in rows if r[field] is not None}
        if len(values) > 1:
            raise ValueError("repair-only baseline is not deterministic")
        result[field] = next(iter(values), None)
    for field in WORK_FIELDS:
        if field == "target_miss":
            continue
        values = [r[field] for r in actual if r[field] is not None]
        result.update({f"{field}_observations": len(values), f"{field}_mean": _mean(values),
                       f"{field}_min": min(values) if values else None,
                       f"{field}_max": max(values) if values else None})
    result["actual_target_misses"] = sum(r["target_miss"] is True for r in actual)
    hafi = [float(r["hafi"]) for r in successful]
    result["hafi_seed_sample_stddev"] = statistics.stdev(hafi) if len(hafi) > 1 else None
    return result


def _paired_row(cell, seed, ga, control):
    valid = (ga["status"] == control["status"] == "FEASIBLE" and ga["validated"] and control["validated"])
    pairing_error = ga.get("pairing_error") or control.get("pairing_error")
    if valid and (not ga["initial_records_sha256"] or ga["initial_records_sha256"] != control["initial_records_sha256"]):
        pairing_error = "paired initial-record fingerprints differ or are missing"
    valid = valid and not pairing_error
    g = (ga["hafi"], -ga["energy_kwh_day"]) if valid else None
    r = (control["hafi"], -control["energy_kwh_day"]) if valid else None
    outcome = ("ga_win" if g > r else "random_win" if g < r else "tie") if valid else "not_comparable"
    hafi_outcome = ("ga_win" if g[0] > r[0] else "random_win" if g[0] < r[0] else "tie") if valid else "not_comparable"
    return {**{k: cell[k] for k in ("cell_id", "case_id", "household_id", "budget_level", "capacity_regime", "model")},
            "seed": seed, "ga_source_run_id": ga["source_run_id"], "random_source_run_id": control["source_run_id"],
            "is_new_pair": ga["is_new_execution"] and control["is_new_execution"],
            "pair_valid": bool(valid), "pairing_error": pairing_error,
            "ga_status": ga["status"], "random_status": control["status"],
            "ga_hafi": ga["hafi"], "random_hafi": control["hafi"],
            "ga_energy_kwh_day": ga["energy_kwh_day"], "random_energy_kwh_day": control["energy_kwh_day"],
            "full_fitness_outcome": outcome, "hafi_outcome": hafi_outcome,
            "ga_minus_random_hafi": g[0] - r[0] if valid else None,
            "random_minus_ga_energy_at_equal_hafi": g[1] - r[1] if valid and g[0] == r[0] else None,
            "ga_first_final_generation": ga["first_final_best_generation"],
            "random_first_final_generation": control["first_final_best_generation"]}


def _model_rows(catalog, references):
    cases = defaultdict(dict)
    for cell in catalog["cells"]:
        cases[cell["case_id"]][cell["model"]] = cell
    rows = []
    for case_id, models in sorted(cases.items()):
        if set(models) != {"restricted", "extended"}:
            raise ValueError("each case needs restricted and extended reference cells")
        restricted, extended = (references[models[name]["scenario_id"]]["reference"] for name in ("restricted", "extended"))
        r, e = _reference_fitness(restricted), _reference_fitness(extended)
        cell = models["restricted"]
        row = {"case_id": case_id, **{k: cell[k] for k in ("household_id", "budget_level", "capacity_regime")},
               "restricted_reference_status": restricted["status"], "extended_reference_status": extended["status"],
               "restricted_hafi": r[0] if r else None, "extended_hafi": e[0] if e else None,
               "restricted_energy_kwh_day": -r[1] if r else None, "extended_energy_kwh_day": -e[1] if e else None,
               "extended_minus_restricted_hafi": e[0] - r[0] if r and e else None,
               "energy_saving_at_equal_hafi": e[1] - r[1] if r and e and r[0] == e[0] else None}
        for label, reference in (("restricted", restricted), ("extended", extended)):
            checked = reference.get("precheck") or {}
            row[f"{label}_essential_status"] = checked.get("status")
            for field in ("minimum_energy_kwh", "minimum_cost_php", "shortfall_php"):
                row[f"{label}_{field}"] = _fraction(checked.get(field))
        rows.append(row)
    return rows


def _quality_aggregates(cell_rows):
    output = []
    for model in ("restricted", "extended"):
        for arm in ARMS:
            cells = [row for row in cell_rows if row["model"] == model and row["arm"] == arm]
            by_profile = defaultdict(list)
            for cell in cells:
                by_profile[cell["household_id"]].append(cell)
            profiles = {}
            for name, members in sorted(by_profile.items()):
                profiles[name] = {field: _mean([r[f"{field}_mean"] for r in members]) for field in QUALITY}
            output.append({"model": model, "arm": arm, "planned_cases": len(cells),
                           "cases_with_successful_runs": sum(c["successful_seeds"] > 0 for c in cells),
                           "equal_case_means": {field: _mean([r[f"{field}_mean"] for r in cells]) for field in QUALITY},
                           "equal_profile_means": {field: _mean([p[field] for p in profiles.values()]) for field in QUALITY},
                           "profile_case_means": profiles})
    return output


def summarize(output_dir: Path, input_manifest_path: Path) -> dict:
    """Validate coverage and write six CSV/JSON summaries from preserved records."""
    output_dir, input_manifest_path = Path(output_dir), Path(input_manifest_path)
    catalog = load_manifest(input_manifest_path)
    digest = hashlib.sha256(input_manifest_path.read_bytes()).hexdigest()
    provenance = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    if provenance["input_manifest_sha256"] != digest:
        raise ValueError("output provenance does not match the input manifest")
    target = _finite(provenance.get("performance_target_seconds", 5))
    references = {}
    for record in _jsonl(output_dir / "references.jsonl"):
        sid = record["scenario_id"]
        if sid in references or sid not in catalog["scenarios"]:
            raise ValueError("duplicate or unknown exact-reference scenario")
        if record["scenario_sha256"] != catalog["scenario_sha256"][sid]:
            raise ValueError("reference scenario hash differs from frozen input")
        references[sid] = record
    if set(references) != set(catalog["scenarios"]):
        raise ValueError("incomplete exact-reference coverage")
    feasible = {sid for sid, row in references.items() if row["reference"]["status"] == "COMPLETE"}
    allowed_reference = {"COMPLETE", "CERTIFIED_INFEASIBLE"}
    if any(row["reference"]["status"] not in allowed_reference for row in references.values()):
        raise ValueError("unknown or failed exact references cannot support study summaries")
    expected = {(sid, arm, seed) for sid in feasible for arm in ARMS for seed in catalog["seeds"]}
    runs = {}
    repair_signatures = {}
    for path in sorted((output_dir / "runs").glob("*.jsonl.gz")):
        for record in _jsonl(path):
            sid, arm, seed = record["scenario_id"], record["arm"], record["seed"]
            key = sid, arm, seed
            if key in runs or key not in expected or record["run_id"] != f"{sid}:{arm}:{seed}":
                raise ValueError("duplicate, unexpected or inconsistent run identity")
            if record.get("status") == "FEASIBLE":
                if (record.get("source_commit") != provenance["source_commit"]
                        or record.get("input_manifest_sha256") != digest
                        or record.get("scenario_sha256") != catalog["scenario_sha256"][sid]):
                    raise ValueError("successful run provenance differs from frozen input/source")
            repaired = record.get("repaired_target")
            if repaired is not None:
                signature = hashlib.sha256(json.dumps(repaired, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                previous = repair_signatures.setdefault(sid, signature)
                if previous != signature:
                    raise ValueError("repaired target varies across seeds or paired arms")
            runs[key] = _run_row(record, references[sid]["reference"], target)
    if set(runs) != expected:
        raise ValueError(f"incomplete run coverage: expected {len(expected)}, found {len(runs)}")
    actual_rows = [runs[key] for key in sorted(runs)]
    logical_rows, pairs, cell_rows = [], [], []
    for cell in catalog["cells"]:
        rows_by_arm = {arm: [] for arm in ARMS}
        for seed in catalog["seeds"]:
            paired = {}
            for arm in ARMS:
                key = cell["scenario_id"], arm, seed
                source = runs.get(key)
                if source is not None:
                    row = dict(source)
                    row["source_run_id"] = source["run_id"]
                    row["reused_from_run_id"] = source["run_id"] if cell.get("reuse_of_cell_id") else None
                    row["is_new_execution"] = not bool(cell.get("reuse_of_cell_id"))
                    if not row["is_new_execution"]:
                        for field in WORK_FIELDS:
                            row[field] = None
                else:
                    reference = references[cell["scenario_id"]]["reference"]
                    # This is a planned but skipped label, not a solver call.
                    diagnostic = (reference.get("precheck") or {}).get("status", reference["status"])
                    row = _run_row({"run_id": "", "scenario_id": cell["scenario_id"], "arm": arm,
                                    "seed": seed, "status": diagnostic, "validated": False}, reference, target)
                    row.update(source_run_id=None, reused_from_run_id=None, is_new_execution=False)
                row.update({key: cell[key] for key in ("cell_id", "case_id", "household_id", "budget_level", "capacity_regime", "model")})
                row["run_id"] = f"{cell['cell_id']}:{arm}:{seed}"
                logical_rows.append(row)
                rows_by_arm[arm].append(row)
                paired[arm] = row
            pairs.append(_paired_row(cell, seed, paired["ga"], paired["random"]))
        for arm in ARMS:
            cell_rows.append(_cell_summary(cell, arm, rows_by_arm[arm]))
    model_rows = _model_rows(catalog, references)
    performance = {}
    for arm in ARMS:
        rows = [row for row in actual_rows if row["arm"] == arm]
        times = [row["time_seconds"] for row in rows if row["time_seconds"] is not None]
        memory = [row["peak_rss_kib"] for row in rows if row["peak_rss_kib"] is not None]
        performance[arm] = {"actual_calls": len(rows), "timed_calls": len(times),
                            "target_misses": sum(row["target_miss"] is True for row in rows),
                            "time_seconds_mean": statistics.fmean(times) if times else None,
                            "time_seconds_median": statistics.median(times) if times else None,
                            "time_seconds_max": max(times) if times else None,
                            "peak_rss_kib_observations": len(memory),
                            "peak_rss_kib_max": max(memory) if memory else None}
    paired_by_model = {}
    for model in ("restricted", "extended"):
        rows = [row for row in pairs if row["model"] == model]
        by_case = defaultdict(list)
        for row in rows:
            if row["pair_valid"]:
                by_case[row["case_id"]].append(row["ga_minus_random_hafi"])
        paired_by_model[model] = {
            "logical_pair_counts": dict(Counter(row["full_fitness_outcome"] for row in rows)),
            "hafi_pair_counts": dict(Counter(row["hafi_outcome"] for row in rows)),
            "cases_with_valid_pairs": len(by_case),
            "equal_case_mean_ga_minus_random_hafi": _mean([_mean(values) for values in by_case.values()]),
        }
    overview = {
        "schema_version": "kuryentipid.v3.core-summary/1", "input_manifest_sha256": digest,
        "source_commit": provenance["source_commit"],
        "scope": "Core model and evolutionary attribution only; sequential financial study deferred.",
        "quantity_format": "Exact rational fields are numerator/denominator strings; decimal display/timing fields do not control decisions.",
        "coverage": {"unique_scenarios": len(catalog["scenarios"]), "matched_cases": len(model_rows),
                     "model_cells": len(catalog["cells"]), "seeds": catalog["seeds"],
                     "reference_status_counts": dict(Counter(r["reference"]["status"] for r in references.values())),
                     "actual_executions": len(actual_rows), "expected_actual_executions": len(expected),
                     "successful_actual_runs": sum(r["status"] == "FEASIBLE" and r["validated"] for r in actual_rows),
                     "failed_actual_runs": sum(r["status"] != "FEASIBLE" for r in actual_rows),
                     "logical_run_labels": len(logical_rows),
                     "reused_logical_runs": sum(r["reused_from_run_id"] is not None for r in logical_rows),
                     "skipped_logical_runs": sum(r["source_run_id"] is None for r in logical_rows),
                     "logical_pairs": len(pairs), "invalid_or_skipped_pairs": sum(not r["pair_valid"] for r in pairs)},
        "aggregation_note": "Seed distributions describe solver randomness. Quality first averages seeds within each model cell, then weights cases equally; equal-profile results additionally average case means within each profile before giving profiles equal weight. Missing/infeasible/failure metrics are excluded with coverage counts, never assigned zero.",
        "quality_aggregates": _quality_aggregates(cell_rows),
        "paired_by_model": paired_by_model,
        "model_effect": {"comparable_cases": sum(r["extended_minus_restricted_hafi"] is not None for r in model_rows),
                         "positive_hafi_gain_cases": sum(r["extended_minus_restricted_hafi"] is not None and r["extended_minus_restricted_hafi"] > 0 for r in model_rows),
                         "zero_hafi_gain_cases": sum(r["extended_minus_restricted_hafi"] == 0 for r in model_rows),
                         "negative_hafi_gain_cases": sum(r["extended_minus_restricted_hafi"] is not None and r["extended_minus_restricted_hafi"] < 0 for r in model_rows),
                         "equal_case_mean_hafi_gain": _mean([r["extended_minus_restricted_hafi"] for r in model_rows])},
        "performance_target_seconds": target, "performance_actual_only": performance,
        "performance_note": "Uses each newly executed process once. H01 logical reuses have blank work/time/memory fields and add no performance observations. Whole-process peak RSS includes imports and is measured before export.",
        "interpretation": "Exact reference establishes the tested cell optimum; it is not a timing competitor. These synthetic cases and repeated seeds establish no population representativeness, actual savings, or general optimizer superiority.",
    }
    _write_csv(output_dir / "actual_runs.csv", actual_rows, ("run_id", "scenario_id", "arm", "seed", "status"))
    _write_csv(output_dir / "logical_runs.csv", logical_rows, ("run_id", "source_run_id", "is_new_execution"))
    _write_csv(output_dir / "paired_runs.csv", pairs, ("cell_id", "seed", "full_fitness_outcome"))
    _write_csv(output_dir / "cell_summary.csv", cell_rows, ("cell_id", "arm", "successful_seeds"))
    _write_csv(output_dir / "model_comparison.csv", model_rows, ("case_id", "extended_minus_restricted_hafi"))
    converted = _json_value(overview)
    path = output_dir / "overview.json"
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(converted, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)
    return converted


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "v3_results/core")
    parser.add_argument("--input", type=Path, default=ROOT / "inputs/v3/core_manifest.json")
    args = parser.parse_args(argv)
    result = summarize(args.output, args.input)
    print(json.dumps(result["coverage"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
