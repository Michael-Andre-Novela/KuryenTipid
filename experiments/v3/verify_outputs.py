"""Independent verification of published V3 core records from raw inputs.

Only Python's standard library is imported. This verifier does not call the
production schema, decoder, objective evaluator, GA, or reference enumerator.
It checks stored exact-reference witnesses and completion counts, not a second
independent exhaustive proof of every global optimum.
"""

from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import re
from typing import Any


class AuditError(ValueError):
    """A stored record is inconsistent with its inputs or declared protocol."""


PRIMARY_SETTINGS = {
    "population_size": 50, "generations": 100, "elite_count": 2,
    "tournament_size": 3,
    "mutation_probability": {"numerator": 9, "denominator": 50},
    "cache_capacity": 10000,
}
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def rational(value: Any) -> Fraction:
    if isinstance(value, dict):
        require(set(value) == {"numerator", "denominator"}, "malformed exact rational")
        numerator, denominator = value["numerator"], value["denominator"]
        require(type(numerator) is int and type(denominator) is int and denominator > 0,
                "rational numerator/denominator are not exact integers")
        return Fraction(numerator, denominator)
    require(type(value) in (str, int), "number must be decimal text, an integer, or an exact rational pair")
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise AuditError("invalid exact numeric value") from exc


def pair(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


def units(hours: Any) -> int:
    value = 2 * rational(hours)
    require(value.denominator == 1 and value >= 0, "duration is not on the nonnegative half-hour grid")
    return value.numerator


def rows_by_id(rows: list[dict], field: str) -> dict[str, dict]:
    result = {row[field]: row for row in rows}
    require(len(result) == len(rows), f"duplicate {field}")
    return result


def normalized_input_hash(raw: dict) -> str:
    """Rebuild the published normalized hash directly from raw schema fields."""
    normalized = {
        "schema_version": raw["schema_version"],
        "model_version": raw.get("model_version", "kuryentipid.v3.aggregate/1"),
        "scenario_id": raw["scenario_id"], "provenance": raw["provenance"],
        "budget_php": pair(rational(raw["budget_php"])),
        "incurred_php": pair(rational(raw["incurred_php"])),
        "remaining_days": raw["remaining_days"],
        "rate_php_per_kwh": None if raw.get("rate_php_per_kwh") is None else pair(rational(raw["rate_php_per_kwh"])),
        "fixed_energy_kwh_day": pair(rational(raw.get("fixed_energy_kwh_day", 0))),
        "committed_energy_kwh_day": pair(rational(raw.get("committed_energy_kwh_day", 0))),
        "activities": [{"activity_id": a["activity_id"],
                        "essential_units": units(a["essential_hours"]),
                        "target_units": units(a["desired_hours"])}
                       for a in sorted(raw.get("activities", []), key=lambda a: a["activity_id"])],
        "appliances": [{"appliance_id": d["appliance_id"], "quantity": d["quantity"],
                        "available_units_per_unit": units(d["available_hours_per_unit"]),
                        "reserved_units": units(d.get("reserved_device_hours", 0)),
                        "physical_unit_ids": sorted(d["physical_unit_ids"])}
                       for d in sorted(raw.get("appliances", []), key=lambda d: d["appliance_id"])],
        "methods": [{"method_id": m["method_id"], "activity_id": m["activity_id"],
                     "appliance_id": m["appliance_id"], "approved": m["approved"],
                     "max_units": units(m["max_hours_day"]),
                     "average_watts": pair(rational(m["average_watts"]))}
                    for m in sorted(raw.get("methods", []), key=lambda m: m["method_id"])],
    }
    return canonical_hash(normalized)


def inspect_allocation(raw: dict, requested_units, allocation_units) -> dict[str, Any]:
    """Recompute physical bounds, exact accounting, HAFI and descriptive metrics."""
    activities = rows_by_id(raw.get("activities", []), "activity_id")
    devices = rows_by_id(raw.get("appliances", []), "appliance_id")
    methods = rows_by_id(raw.get("methods", []), "method_id")
    order = sorted(activities)
    require(isinstance(requested_units, (list, tuple)) and len(requested_units) == len(order),
            "activity vector shape mismatch")
    require(all(type(x) is int for x in requested_units), "activity vector is not integral")
    requested = dict(zip(order, requested_units))
    try:
        allocation = dict(allocation_units)
    except (TypeError, ValueError) as exc:
        raise AuditError("malformed method allocation") from exc
    require(len(allocation) == len(allocation_units), "duplicate method allocation ID")
    require(set(allocation) == set(methods), "allocation has missing or unknown methods")
    activity_use = dict.fromkeys(activities, 0)
    device_use = dict.fromkeys(devices, 0)
    adjustable = Fraction(0)
    for mid, method in methods.items():
        count = allocation[mid]
        require(type(count) is int and count >= 0, "method duration is not a nonnegative integer")
        require(method["activity_id"] in activities and method["appliance_id"] in devices,
                "method references an unknown activity or device")
        require(type(method["approved"]) is bool, "approval is not a boolean")
        require(count <= units(method["max_hours_day"]) and (method["approved"] or count == 0),
                f"method {mid} violates capacity/approval")
        activity_use[method["activity_id"]] += count
        device_use[method["appliance_id"]] += count
        adjustable += rational(method["average_watts"]) * Fraction(count, 2) / 1000
    require(activity_use == requested, "method matrix does not supply the claimed totals")
    discretionary = []
    hafi_terms, floor_terms = [], []
    for aid in order:
        row = activities[aid]
        lower, target = units(row["essential_hours"]), units(row["desired_hours"])
        require(target > 0 and lower <= requested[aid] <= target, f"activity {aid} violates bounds")
        hafi_terms.append(Fraction(requested[aid], target))
        floor_terms.append(Fraction(lower, target))
        if target > lower:
            discretionary.append((aid, Fraction(requested[aid] - lower, target - lower)))
    for did, device in devices.items():
        require(type(device["quantity"]) is int and device["quantity"] >= 0,
                "device quantity is not a nonnegative integer")
        capacity = device["quantity"] * units(device["available_hours_per_unit"])
        capacity -= units(device.get("reserved_device_hours", 0))
        require(device_use[did] <= capacity, f"shared device {did} exceeds its net capacity")
    baseline = rational(raw.get("fixed_energy_kwh_day", 0)) + rational(raw.get("committed_energy_kwh_day", 0))
    energy = baseline + adjustable
    hafi = sum(hafi_terms, Fraction(0)) / len(order) if order else None
    floor = sum(floor_terms, Fraction(0)) / len(order) if order else None
    gain = (hafi - floor) / (1 - floor) if floor is not None and floor < 1 else None
    values = [v for _, v in discretionary]
    squares = sum((v * v for v in values), Fraction(0))
    jain = sum(values, Fraction(0))**2 / (len(values) * squares) if squares else None
    budget, incurred = rational(raw["budget_php"]), rational(raw["incurred_php"])
    cost = incurred + raw["remaining_days"] * rational(raw["rate_php_per_kwh"]) * energy if raw["remaining_days"] > 0 else None
    return {"hafi": hafi, "hafi_floor": floor, "normalized_gain_above_floor": gain,
            "discretionary_min": min(values) if values else None, "jain_index": jain,
            "discretionary_by_activity": discretionary, "total_energy_kwh": energy,
            "adjustable_energy_kwh": adjustable, "projected_cost_php": cost,
            "remaining_budget_php": budget - incurred,
            "budget_headroom_php": budget - cost if cost is not None else None,
            "within_budget": cost <= budget if cost is not None else None,
            "activity_units": sorted(activity_use.items()), "appliance_units": sorted(device_use.items())}


def _compare_numeric(record, name, expected):
    actual = record.get(name)
    if expected is None:
        require(actual is None, f"{name} should be undefined")
    else:
        require(isinstance(actual, dict), f"{name} must retain an exact rational pair")
        require(rational(actual) == expected, f"incorrect {name}")


def candidate_fitness(candidate: dict) -> tuple[Fraction, Fraction]:
    return rational(candidate["decoded"]["hafi"]), -rational(candidate["decoded"]["total_energy_kwh"])


def verify_candidate(raw: dict, candidate: dict) -> dict[str, Any]:
    require(isinstance(candidate, dict), "missing candidate")
    decoded = candidate["decoded"]
    metrics = inspect_allocation(raw, candidate["units"], decoded["allocation_units"])
    require(decoded["status"] == "FEASIBLE" and decoded["within_budget"] is True,
            "reported candidate is not feasible and affordable")
    require(metrics["within_budget"] is True, "reported candidate exceeds budget")
    require(decoded["requested_units"] == sum(candidate["units"]) == decoded["delivered_units"],
            "flow totals do not match candidate units")
    for name in ("hafi", "hafi_floor", "total_energy_kwh", "adjustable_energy_kwh", "projected_cost_php"):
        _compare_numeric(decoded, name, metrics[name])
    require([list(x) for x in metrics["appliance_units"]] == decoded["appliance_units"],
            "incorrect appliance-use report")
    return metrics


def verify_metrics(saved: dict, expected: dict) -> None:
    for name in ("hafi", "hafi_floor", "normalized_gain_above_floor", "discretionary_min",
                 "jain_index", "total_energy_kwh", "projected_cost_php", "remaining_budget_php", "budget_headroom_php"):
        _compare_numeric(saved, name, expected[name])
    require(saved["within_budget"] == expected["within_budget"], "metrics affordability mismatch")
    for name in ("activity_units", "appliance_units"):
        require(saved[name] == [list(x) for x in expected[name]], f"metrics {name} mismatch")
    discretionary = [(aid, rational(value)) for aid, value in saved["discretionary_by_activity"]]
    require(discretionary == expected["discretionary_by_activity"], "incorrect discretionary activity metrics")


def verify_precheck(raw: dict, precheck: dict) -> int:
    """Check the essential witness or an independently reconstructed failed cut."""
    status = precheck["status"]
    require(status in {"FEASIBLE", "ESSENTIAL_SHORTFALL", "AGGREGATE_PHYSICAL_INFEASIBLE"},
            f"unexpected core essential status: {status}")
    remaining = rational(raw["budget_php"]) - rational(raw["incurred_php"])
    _compare_numeric(precheck, "remaining_budget_php", remaining)
    allowance = remaining / (raw["remaining_days"] * rational(raw["rate_php_per_kwh"]))
    _compare_numeric(precheck, "daily_allowance_kwh", allowance)
    order = sorted(raw["activities"], key=lambda a:a["activity_id"])
    minimum = [units(a["essential_hours"]) for a in order]
    decoded = precheck["decode_result"]
    if status == "AGGREGATE_PHYSICAL_INFEASIBLE":
        require(decoded["status"] == status, "physical precheck and decode disagree")
        certificate = decoded["certificate"]
        arcs = {}
        def add(identifier, kind, tail, head, capacity):
            arcs[identifier] = {"arc_id": identifier, "kind": kind, "tail": tail,
                                "head": head, "capacity_units": capacity}
        for a, lower in zip(order, minimum):
            aid = a["activity_id"]
            add(f"demand:{aid}", "activity_demand", "source", f"a:{aid}", lower)
        for method in raw["methods"]:
            mid = method["method_id"]
            capacity = units(method["max_hours_day"]) if method["approved"] else 0
            add(f"method:{mid}", "method_limit", f"a:{method['activity_id']}", f"m:{mid}", capacity)
            add(f"route:{mid}", "method_resource", f"m:{mid}", f"d:{method['appliance_id']}", capacity)
        for device in raw["appliances"]:
            did = device["appliance_id"]
            capacity = device["quantity"] * units(device["available_hours_per_unit"])-units(device.get("reserved_device_hours",0))
            add(f"capacity:{did}", "appliance_capacity", f"d:{did}", "sink", capacity)
        side = set(certificate["source_side_nodes"])
        all_nodes = {"source", "sink"} | {a["tail"] for a in arcs.values()} | {a["head"] for a in arcs.values()}
        require("source" in side and "sink" not in side and side <= all_nodes, "invalid physical cut partition")
        crossing = [arcs[key] for key in sorted(arcs) if arcs[key]["tail"] in side and arcs[key]["head"] not in side]
        capacity = sum(a["capacity_units"] for a in crossing)
        demand = sum(minimum)
        require(crossing == certificate["cut_edges"], "physical cut edges differ from raw capacities")
        require(capacity < demand and decoded["requested_units"] == certificate["requested_units"] == demand,
                "physical cut does not prove unmet essential demand")
        require(decoded["delivered_units"] == certificate["delivered_units"] == certificate["cut_capacity_units"] == capacity,
                "physical cut capacity/delivered accounting mismatch")
        require(certificate["unserved_units"] == demand-capacity, "physical unserved amount mismatch")
        affected = sorted(a["activity_id"] for a in order if f"a:{a['activity_id']}" in side)
        require(certificate["affected_activity_ids"] == affected, "physical affected activities mismatch")
        require(all(precheck[name] is None for name in ("minimum_energy_kwh", "minimum_cost_php", "shortfall_php", "hafi_floor")),
                "physical failure carries a fabricated financial minimum")
        return 0
    metrics = inspect_allocation(raw, minimum, decoded["allocation_units"])
    require(decoded["status"] == "FEASIBLE", "financial essential diagnosis lacks a physical witness")
    for name in ("hafi", "hafi_floor", "total_energy_kwh", "adjustable_energy_kwh", "projected_cost_php"):
        _compare_numeric(decoded, name, metrics[name])
    require(decoded["within_budget"] == metrics["within_budget"], "essential affordability flag mismatch")
    _compare_numeric(precheck, "minimum_energy_kwh", metrics["total_energy_kwh"])
    _compare_numeric(precheck, "minimum_cost_php", metrics["projected_cost_php"])
    shortfall = max(Fraction(0), metrics["projected_cost_php"]-rational(raw["budget_php"]))
    _compare_numeric(precheck, "shortfall_php", shortfall)
    _compare_numeric(precheck, "hafi_floor", metrics["hafi_floor"])
    require(status == ("ESSENTIAL_SHORTFALL" if shortfall else "FEASIBLE"), "essential financial verdict mismatch")
    return 1


def _fitness_pair(value) -> tuple[Fraction, Fraction]:
    require(isinstance(value, list) and len(value) == 2, "fitness must be a two-element exact pair")
    return rational(value[0]), rational(value[1])


def _derived_seed(seed: int, role: str) -> int:
    return int.from_bytes(hashlib.sha256(f"kuryentipid.v3.rng/1|{seed}|{role}".encode()).digest(), "big")


def verify_initial_records(raw: dict, record: dict, initial_records: list) -> int:
    require(len(initial_records) == 50, "initial population does not contain 50 candidates")
    order = sorted(raw["activities"], key=lambda a: a["activity_id"])
    lower = tuple(units(a["essential_hours"]) for a in order)
    upper = tuple(units(a["desired_hours"]) for a in order)
    generator = random.Random(_derived_seed(record["seed"], "initialization"))
    candidates = []
    raw_vectors, final_vectors = set(), set()
    physical = budget = clipped = physical_steps = budget_steps = zero_steps = 0
    for index, row in enumerate(initial_records):
        require(row["index"] == index, "initial index sequence mismatch")
        origin = "essential_seed" if index == 0 else "repaired_target" if index == 1 else "random_initial"
        require(row["origin"] == origin, "initial origin mismatch")
        wanted = lower if index == 0 else upper if index == 1 else tuple(generator.randint(lo, hi) for lo, hi in zip(lower, upper))
        repair = row["repair"]
        require(tuple(repair["raw_units"]) == wanted, "initial proposal does not match its declared RNG")
        require(repair["raw_units"] == repair["clipped_units"], "bounded initialization was unexpectedly clipped")
        require(repair["status"] == "FEASIBLE" and repair["error"] is None, "failed initial repair")
        state = list(repair["clipped_units"])
        for step in repair["steps"]:
            i = next((i for i, a in enumerate(order) if a["activity_id"] == step["activity_id"]), None)
            require(i is not None, "repair step has an unknown activity")
            require(step["before_units"] == state[i] and step["after_units"] == state[i] - 1,
                    "repair step does not remove exactly one half-hour")
            require(step["after_units"] >= lower[i], "repair removes essential service")
            require(rational(step["hafi_loss"]) == Fraction(1, len(order) * upper[i]), "incorrect repair HAFI loss")
            state[i] -= 1
            require(step["reason"] in {"physical", "budget", "zero_saving"}, "unknown repair reason")
            physical_steps += step["reason"] == "physical"
            budget_steps += step["reason"] == "budget"
            zero_steps += step["reason"] == "zero_saving"
        require(state == repair["final_units"] == row["candidate"]["units"], "repaired totals do not match candidate")
        require(row["candidate"]["decoded"] == repair["decoded"], "initial decode differs from repair witness")
        verify_candidate(raw, row["candidate"])
        candidates.append(row["candidate"])
        raw_vectors.add(wanted); final_vectors.add(tuple(state))
        physical += repair["initial_status"] == "AGGREGATE_PHYSICAL_INFEASIBLE"
        budget += repair["initial_budget_violation"] is True
        clipped += repair["clipped_genes"] > 0
        if repair["initial_status"] == "AGGREGATE_PHYSICAL_INFEASIBLE":
            require(repair["initial_budget_violation"] is None, "physical failure has a fabricated budget verdict")
    initial = record["work"]["initial"]
    expected = {"attempted": 50, "completed": 50, "physical_proposals": physical,
                "budget_proposals": budget, "clipped_proposals": clipped,
                "physical_deletions": physical_steps, "budget_deletions": budget_steps,
                "zero_saving_deletions": zero_steps, "distinct_raw_vectors": len(raw_vectors),
                "distinct_clipped_vectors": len(raw_vectors), "distinct_final_vectors": len(final_vectors),
                "duplicate_final_candidates": 50-len(final_vectors), "failures": 0}
    require(initial == expected, "initial work counters do not reconstruct from records")
    require(record["essential_seed"] == candidates[0], "essential seed differs from first initial candidate")
    require(record["repaired_target"] == candidates[1], "repair-only result differs from target initialization")
    best = max(map(candidate_fitness, candidates))
    require(candidate_fitness(record["initial_best"]) == best, "initial best objective mismatch")
    return len(candidates)


def verify_run_record(raw: dict, record: dict, initial_records: list, reference: dict) -> dict:
    """Validate one successful primary run against its raw scenario and reference."""
    require(record["schema_version"] == "kuryentipid.v3.core-run/1", "unknown core-run schema")
    require(record["status"] == "FEASIBLE" and record["validated"] is True,
            "core run is not a verified feasible plan")
    require(record["skipped_reason"] is None and record["error"] is None, "successful run carries a skip/error")
    require(record["settings_profile"] == "primary" and record["settings"] == PRIMARY_SETTINGS,
            "run settings differ from primary protocol")
    sid, seed, arm = record["scenario_id"], record["seed"], record["arm"]
    require(arm in {"ga", "random"} and type(seed) is int and 0 <= seed < 30, "invalid arm/seed")
    require(record["run_id"] == f"{sid}:{arm}:{seed}", "run identity mismatch")
    require(record["scenario_sha256"] == normalized_input_hash(raw), "run scenario fingerprint mismatch")
    require(record["seed_roles"] == {"version": "kuryentipid.v3.rng/1", "root_seed": seed,
            "initialization_seed": _derived_seed(seed, "initialization"),
            "search_seed": _derived_seed(seed, arm), "search_role": arm}, "RNG role mismatch")
    require(record["initial_records_sha256"] == canonical_hash(initial_records), "initial record digest mismatch")
    allocations = verify_precheck(raw, record["precheck"])
    require(record["precheck"]["decode_result"] == record["essential_seed"]["decoded"],
            "essential seed does not match its precheck")
    allocations += verify_initial_records(raw, record, initial_records)
    metrics = verify_candidate(raw, record["final_best"])
    allocations += 1
    verify_metrics(record["metrics"], metrics)
    initial_key, final_key = candidate_fitness(record["initial_best"]), candidate_fitness(record["final_best"])
    require(final_key >= initial_key, "final fitness worsens the initial best")
    require(reference["status"] == "COMPLETE", "run lacks a complete exact reference")
    optimum = _fitness_pair(reference["optimum_fitness"])
    require(final_key <= optimum, "run exceeds the claimed exact reference optimum")
    generations = record["generations"]
    require(len(generations) == 101, "run lacks 101 initialization/generation records")
    previous = initial_key
    for index, generation in enumerate(generations):
        require(generation["generation"] == index, "generation sequence mismatch")
        require(generation["proposals_completed"] == (48 if index else 0), "generation proposal count mismatch")
        require(generation["cumulative_proposals"] == 48*index, "cumulative proposal count mismatch")
        verify_candidate(raw, generation["best"]); allocations += 1
        key = candidate_fitness(generation["best"])
        require(previous <= key <= final_key, "best fitness is not monotone")
        require(type(generation["distinct_population"]) is int and 1 <= generation["distinct_population"] <= 50,
                "invalid distinct population count")
        previous = key
    require(candidate_fitness(generations[0]["best"]) == initial_key, "generation zero differs from initial best")
    require(candidate_fitness(generations[-1]["best"]) == final_key, "last generation differs from final best")
    attribution = record["attribution"]
    require(_fitness_pair(attribution["repair_only_fitness"]) == candidate_fitness(record["repaired_target"]), "repair-only fitness mismatch")
    require(_fitness_pair(attribution["initial_best_fitness"]) == initial_key, "initial attribution mismatch")
    require(_fitness_pair(attribution["final_fitness"]) == final_key, "final attribution mismatch")
    _compare_numeric(attribution, "hafi_gain_from_initial", final_key[0]-initial_key[0])
    _compare_numeric(attribution, "energy_saving_at_equal_initial_hafi",
                     final_key[1]-initial_key[1] if final_key[0] == initial_key[0] else None)
    require(attribution["search_improved_initial"] == (final_key > initial_key), "improvement flag mismatch")
    first = next(g["generation"] for g in generations if candidate_fitness(g["best"]) == final_key)
    require(attribution["first_final_best_generation"] == first, "first final-fitness attainment mismatch")
    work = record["work"]
    require(work["configured_proposal_budget"] == record["proposal_count"] == 4800,
            "configured/completed proposal budget mismatch")
    require(work["search"]["attempted"] == work["search"]["completed"] == 4800 and work["search"]["failures"] == 0,
            "search did not complete the fixed proposal budget")
    require(work["search"]["duplicate_final_candidates"] == 4800-work["search"]["distinct_final_vectors"],
            "duplicate proposal count mismatch")
    cache = work["cache"]
    for section in (work["initial"], work["search"], cache):
        require(all(type(value) is int and value >= 0 for value in section.values()), "work count is not a nonnegative integer")
    require(cache["requests"] == cache["hits"]+cache["misses"], "cache request accounting mismatch")
    repair_requests = sum(work[stage]["attempted"] + work[stage]["physical_deletions"] +
                          work[stage]["budget_deletions"] + work[stage]["zero_saving_deletions"]
                          for stage in ("initial", "search"))
    require(cache["requests"] == repair_requests, "decoder requests do not match repairs and proposals")
    require(0 <= cache["entries"] <= 10000 and cache["failures"] == 0, "invalid cache state")
    require(cache["misses"] >= cache["unique_vectors"] >= cache["entries"], "cache distinct/miss counts inconsistent")
    require(generations[-1]["cache_stats"] == cache, "last generation cache counters differ from final work")
    require(work["precheck_decoder_calls"] == 1 and work["final_verifications"] == 1, "precheck/final verification count mismatch")
    require(_SHA.fullmatch(record["proposal_trace_sha256"]) is not None, "invalid proposal trace digest")
    require(record["proposal_trace_schema_version"] == "kuryentipid.v3.proposal-trace/1", "unknown trace schema")
    timing = record["timing"]
    elapsed = timing["validation_and_search_seconds"]
    require(type(elapsed) in (float, int) and math.isfinite(elapsed) and elapsed >= work["elapsed_seconds"] >= 0,
            "invalid validation/planning timing")
    require(type(timing["process_peak_rss_kib"]) in (int, float) and
            timing["process_peak_rss_kib"] >= timing["prevalidation_peak_rss_kib"] >= 0,
            "invalid process peak-RSS accounting")
    return {"allocations_checked": allocations, "optimum_matched": final_key == optimum,
            "hafi_optimum_matched": final_key[0] == optimum[0], "target_missed": elapsed > 5}


def verify_reference(raw: dict, wrapper: dict) -> int:
    require(wrapper["scenario_id"] == raw["scenario_id"], "reference scenario identity mismatch")
    require(wrapper["scenario_sha256"] == normalized_input_hash(raw), "reference scenario hash mismatch")
    reference = wrapper["reference"]
    expected_count = math.prod(units(a["desired_hours"])-units(a["essential_hours"])+1 for a in raw["activities"])
    require(reference["total_vectors"] == expected_count, "reference total-vector count mismatch")
    checked = verify_precheck(raw, reference["precheck"])
    if reference["status"] == "CERTIFIED_INFEASIBLE":
        require(reference["precheck"]["status"] in {"ESSENTIAL_SHORTFALL", "AGGREGATE_PHYSICAL_INFEASIBLE"},
                "infeasible reference lacks a genuine essential diagnosis")
        require(all(reference[name] == 0 for name in ("visited_vectors", "physical_feasible_vectors", "affordable_vectors", "equivalent_optimal_vectors")),
                "skipped infeasible reference has enumeration observations")
        require(reference["optimum_fitness"] is None and reference["best_units"] is None and reference["allocation_units"] == [],
                "infeasible reference carries a fabricated optimum")
        return checked
    require(reference["status"] == "COMPLETE", f"reference is incomplete: {reference['status']}")
    require(reference["visited_vectors"] == expected_count, "reference enumeration did not visit all vectors")
    require(1 <= reference["affordable_vectors"] <= reference["physical_feasible_vectors"] <= expected_count,
            "reference feasibility counts are inconsistent")
    require(1 <= reference["equivalent_optimal_vectors"] <= reference["affordable_vectors"], "invalid equivalent optimum count")
    metrics = inspect_allocation(raw, reference["best_units"], reference["allocation_units"])
    require(metrics["within_budget"] is True, "reference optimum witness exceeds budget")
    require(_fitness_pair(reference["optimum_fitness"]) == (metrics["hafi"], -metrics["total_energy_kwh"]),
            "reference optimum does not match its matrix")
    require(reference["precheck"]["status"] == "FEASIBLE", "complete core reference has failed essentials")
    return checked + 1


def verify_outputs(output_dir: Path, manifest_path: Path) -> dict[str, Any]:
    """Stream complete core artifacts and return an explicit PASS/FAIL report."""
    output_dir, manifest_path = Path(output_dir), Path(manifest_path)
    errors, checks = [], Counter()
    result = {"schema_version": "kuryentipid.v3.core-verification/1",
              "status": "FAIL", "checks": checks, "errors": errors,
              "scope": "Independent raw-input allocation/arithmetic and stored-record audit; exact references are checked for witnesses/completeness, not independently re-enumerated."}
    try:
        input_bytes = manifest_path.read_bytes()
        inputs = json.loads(input_bytes)
        input_digest = hashlib.sha256(input_bytes).hexdigest()
        digest_payload = {k:v for k,v in inputs.items() if k != "content_sha256"}
        require(inputs["content_sha256"] == canonical_hash(digest_payload), "input manifest canonical hash mismatch")
        scenarios = inputs["scenarios"]
        require(len(scenarios) == 27 and len(inputs["cells"]) == 30 and inputs["seeds"] == list(range(30)),
                "frozen core scenario/cell/seed coverage differs")
        require(inputs["settings"] == PRIMARY_SETTINGS, "frozen settings mismatch")
        for sid, raw in scenarios.items():
            require(raw["scenario_id"] == sid and inputs["scenario_sha256"][sid] == normalized_input_hash(raw),
                    "frozen scenario hash mismatch")
        checks["input_scenarios"] = len(scenarios)
        checks["logical_cells"] = len(inputs["cells"])
        checks["matched_cases"] = len({c["case_id"] for c in inputs["cells"]})
        reuse = [c for c in inputs["cells"] if c["reuse_of_cell_id"] is not None]
        require(len(reuse) == 3 and all(c["household_id"] == "H01" and c["model"] == "extended" for c in reuse),
                "unexpected logical reuse")
        cells = {c["cell_id"]:c for c in inputs["cells"]}
        for row in reuse:
            require(row["scenario_id"] == cells[row["reuse_of_cell_id"]]["scenario_id"], "reused cells have different inputs")
        meta = json.loads((output_dir/"manifest.json").read_text())
        require(meta["input_manifest_sha256"] == input_digest, "output manifest points to different frozen input bytes")
        require(meta["settings"] == PRIMARY_SETTINGS and meta["seeds"] == list(range(30)), "output settings/seeds mismatch")
        source_commit = meta["source_commit"]
        require(re.fullmatch(r"[0-9a-f]{40}", source_commit) is not None, "invalid source commit")
        require(isinstance(meta["source_module_sha256"], dict) and meta["source_module_sha256"] and
                all(isinstance(value, str) and _SHA.fullmatch(value) for value in meta["source_module_sha256"].values()),
                "source module fingerprints are missing or malformed")
        references = {}
        for line in (output_dir/"references.jsonl").read_text().splitlines():
            row = json.loads(line)
            sid = row["scenario_id"]
            require(sid in scenarios and sid not in references, "duplicate or unknown reference")
            checks["allocations_checked"] += verify_reference(scenarios[sid], row)
            references[sid] = row["reference"]
        require(set(references) == set(scenarios), "reference coverage incomplete")
        complete = {sid for sid, ref in references.items() if ref["status"] == "COMPLETE"}
        infeasible = set(scenarios)-complete
        checks["complete_references"] = len(complete)
        checks["certified_infeasible_scenarios"] = len(infeasible)
        expected_ids = {f"{sid}:{arm}:{seed}" for sid in complete for arm in ("ga", "random") for seed in range(30)}
        seen = set()
        initial_by_id = {}
        for sid in sorted(complete):
            path = output_dir/"runs"/f"{sid}.jsonl.gz"
            local_seen = set()
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    rid = row["run_id"]
                    require(rid in expected_ids and rid not in seen and row["scenario_id"] == sid,
                            "duplicate, unexpected or misplaced run")
                    require(row["source_commit"] == source_commit and row["input_manifest_sha256"] == input_digest,
                            "run provenance mismatch")
                    if row["arm"] == "ga":
                        require(row["initial_records"] is not None and row["initial_records_reuse_of"] is None,
                                "GA initialization records are missing or reused")
                        initial_records = row["initial_records"]
                        initial_by_id[rid] = initial_records
                    else:
                        base = f"{sid}:ga:{row['seed']}"
                        require(row["initial_records"] is None and row["initial_records_reuse_of"] == base,
                                "control initialization reuse has wrong identity")
                        require(base in initial_by_id, "control lacks preceding paired initialization")
                        initial_records = initial_by_id[base]
                    outcome = verify_run_record(scenarios[sid], row, initial_records, references[sid])
                    for key, value in outcome.items():
                        checks[key] += value
                    seen.add(rid); local_seen.add(rid)
                    checks[f"{row['arm']}_actual_runs"] += 1
            require(len(local_seen) == 60, f"scenario {sid} does not have 60 actual runs")
            # Release per-scenario initialization records; only its control
            # rows reuse them and each new process owns its independent cache.
            initial_by_id.clear()
        require(seen == expected_ids, "actual run coverage incomplete")
        for sid in infeasible:
            require(not (output_dir/"runs"/f"{sid}.jsonl.gz").exists(),
                    "infeasible scenario has a search-run artifact")
        checks["actual_runs"] = len(seen)
        checks["logical_runs"] = len(inputs["cells"]) * 30 * 2
        checks["reused_logical_runs"] = sum(c["scenario_id"] in complete for c in reuse) * 30 * 2
        checks["skipped_logical_runs"] = sum(c["scenario_id"] in infeasible for c in inputs["cells"]) * 30 * 2
        checks["skipped_unique_run_slots"] = len(infeasible) * 30 * 2
        require(checks["actual_runs"]+checks["reused_logical_runs"]+checks["skipped_logical_runs"] == checks["logical_runs"],
                "executed/reused/skipped coverage does not sum to the declared logical design")
        artifacts = json.loads((output_dir/"artifact_manifest.json").read_text())
        require(artifacts["input_manifest_sha256"] == input_digest and artifacts["source_commit"] == source_commit,
                "artifact manifest provenance mismatch")
        for name, expected in artifacts["files"].items():
            relative = Path(name)
            require(not relative.is_absolute() and ".." not in relative.parts, "unsafe artifact path")
            data = (output_dir/relative).read_bytes()
            require(len(data) == expected["bytes"] and hashlib.sha256(data).hexdigest() == expected["sha256"],
                    f"artifact hash/size mismatch: {name}")
            checks["artifact_files"] += 1
        required_paths = {"manifest.json", "references.jsonl"} | {f"runs/{sid}.jsonl.gz" for sid in complete}
        require(required_paths <= set(artifacts["files"]), "artifact manifest omits required core files")
        result["status"] = "PASS"
    except (AuditError, OSError, KeyError, TypeError, ValueError, IndexError) as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    result["checks"] = dict(checks)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest", "--input", dest="manifest", required=True, type=Path)
    args = parser.parse_args(argv)
    report = verify_outputs(args.output, args.manifest)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
