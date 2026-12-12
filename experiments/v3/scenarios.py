"""Build and validate the frozen V3 core matrix from archived parameter anchors.

This module performs no optimization and selects no factor from solver results.
The source CSV bytes, factor rules, raw scenarios and paired-cell mappings are
recorded before stochastic experiments. Sequential financial paths are separate.
"""

from __future__ import annotations

from copy import deepcopy
import csv
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from math import prod
from pathlib import Path
import re
from typing import Any

from kuryentipid_v3.model import MODEL_VERSION, SCHEMA_VERSION, ValidationError, parse_scenario


MANIFEST_SCHEMA_VERSION = "kuryentipid.v3.core-manifest/1"
STUDY_ID = "v3-core-model-and-search-2026-12-12"
ENGINE_COMMIT = "6c16c0b1ad3376c6d38b250a95a357f4a9c3d205"
PROTOCOL_PATH = "docs/v3/EXPERIMENTAL_PROTOCOL.md"
SOURCE_PATHS = {
    "inputs/activity_methods.csv": "Archived activity, method, power, minimum, target and method-cap anchors",
    "inputs/households.csv": "Archived profile, billing-day, rate and fixed-energy anchors",
    "results/scenarios.csv": "Archived budget literals; no recomputation from V3 optima",
}
BUDGET_TYPES = {"tight": "tight_constraint", "moderate": "moderate_constraint", "full_desired": "full_desired"}
HOUSEHOLDS = ("H01", "H02", "H03")
MODELS = ("restricted", "extended")
EXPECTED_VECTOR_COUNTS = {"H01": 315, "H02": 2835, "H03": 6237}
EXPECTED_BUDGETS = {
    "H01": {"tight": "253.45", "moderate": "310.46", "full_desired": "395.21"},
    "H02": {"tight": "643.41", "moderate": "732.38", "full_desired": "864.65"},
    "H03": {"tight": "906.77", "moderate": "1027.98", "full_desired": "1208.16"},
}
PRIMARY_SETTINGS = {
    "population_size": 50, "generations": 100, "elite_count": 2,
    "tournament_size": 3, "mutation_probability": {"numerator": 9, "denominator": 50},
    "cache_capacity": 10000,
}
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def content_digest(manifest: dict[str, Any]) -> str:
    """Hash canonical JSON excluding only its own content_sha256 field."""
    payload = {key: value for key, value in manifest.items() if key != "content_sha256"}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _read_csv(root: Path, name: str) -> list[dict[str, str]]:
    with (root / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _decimal(value: Fraction) -> str:
    number = Decimal(value.numerator) / Decimal(value.denominator)
    return format(number.normalize(), "f")


def _one(rows, predicate, description):
    matches = [row for row in rows if predicate(row)]
    if len(matches) != 1:
        raise ValidationError(f"expected one {description}; found {len(matches)}")
    return matches[0]


def _scenario(household, activities, budget, regime, scenario_id, extended):
    hid = household["household_id"]
    raw = {
        "schema_version": SCHEMA_VERSION, "model_version": MODEL_VERSION,
        "scenario_id": scenario_id,
        "provenance": (
            f"Synthetic {hid} core scenario from the frozen V3 protocol. Budget, power, "
            "duration and fixed-energy anchors are archived illustrative assumptions, "
            "not measurements. Laptop entertainment approval and aggregate capacity "
            f"regime '{regime}' are predeclared experimental assumptions. "
            "No physical devices are added; fixed consumption is outside HAFI."
        ),
        "budget_php": budget["budget_php"], "incurred_php": "0",
        "remaining_days": int(household["billing_days"]),
        "rate_php_per_kwh": household["assumed_effective_php_per_kwh"],
        "fixed_energy_kwh_day": household["fixed_energy_kwh_per_day"],
        "committed_energy_kwh_day": "0",
        "activities": [], "appliances": [], "methods": [],
    }
    resource_ids = set()
    for row in sorted(activities, key=lambda r: r["activity_id"]):
        aid, device = row["activity_id"], row["device_id"]
        if device in resource_ids:
            raise ValidationError("the archived one-method anchor unexpectedly shares a resource")
        resource_ids.add(device)
        raw["activities"].append({"activity_id": aid,
            "essential_hours": row["essential_min_hours_day"],
            "desired_hours": row["desired_hours_day"]})
        available = row["max_method_hours_day"]
        if device == "laptop":
            entertainment = _one(activities, lambda r: r["activity_id"] == "entertainment", "entertainment anchor")
            lower, target = Fraction(row["essential_min_hours_day"]), Fraction(row["desired_hours_day"])
            if regime == "loose":
                available = _decimal(target + Fraction(entertainment["desired_hours_day"]))
            elif regime == "binding":
                available = _decimal(lower + (target - lower) / 2)
            else:
                raise ValidationError("a laptop anchor requires loose or binding capacity")
        raw["appliances"].append({"appliance_id": device, "quantity": 1,
            "available_hours_per_unit": available, "reserved_device_hours": "0",
            "physical_unit_ids": [f"{hid.lower()}-{device}-1"]})
        raw["methods"].append({"method_id": row["method_id"], "activity_id": aid,
            "appliance_id": device, "approved": True,
            "max_hours_day": row["max_method_hours_day"], "average_watts": row["assumed_avg_watts"]})
    if hid in ("H02", "H03"):
        entertainment = _one(activities, lambda r: r["activity_id"] == "entertainment", "entertainment anchor")
        raw["methods"].append({"method_id": "entertainment_laptop", "activity_id": "entertainment",
            "appliance_id": "laptop", "approved": extended,
            "max_hours_day": entertainment["desired_hours_day"], "average_watts": "55"})
    raw["appliances"].sort(key=lambda r: r["appliance_id"])
    raw["methods"].sort(key=lambda r: r["method_id"])
    return raw


def build_manifest(root: Path) -> dict[str, Any]:
    """Build deterministic core inputs from current archived source bytes."""
    root = Path(root)
    activity_rows = _read_csv(root, "inputs/activity_methods.csv")
    household_rows = _read_csv(root, "inputs/households.csv")
    budget_rows = _read_csv(root, "results/scenarios.csv")
    if {row["household_id"] for row in household_rows} != set(HOUSEHOLDS):
        raise ValidationError("core study requires the three frozen household anchors")
    if {row["household_id"] for row in activity_rows} != set(HOUSEHOLDS):
        raise ValidationError("activity anchors do not match the frozen profiles")
    scenarios, cells, baseline, excluded = {}, [], {}, []
    capacities = {}
    vector_counts = {}
    for hid in HOUSEHOLDS:
        household = _one(household_rows, lambda r: r["household_id"] == hid, f"{hid} household")
        if household["billing_days"] != "30" or Fraction(household["assumed_effective_php_per_kwh"]) != 12:
            raise ValidationError("core baseline is exactly 30 days at PHP 12/kWh")
        activities = []
        for row in activity_rows:
            if row["household_id"] != hid:
                continue
            if Fraction(row["desired_hours_day"]) == 0:
                if not (hid == "H03" and row["activity_id"] == "laundry" and
                        row["method_id"] == "washing_cycle" and row["essential_min_hours_day"] == "0"):
                    raise ValidationError("unexpected excluded activity in frozen anchors")
                excluded.append({"household_id": hid, "activity_id": row["activity_id"],
                                 "method_id": row["method_id"], "device_id": row["device_id"],
                                 "reason": row["assumption_note"]})
                continue
            if not row["assumed_avg_watts"]:
                raise ValidationError("an included activity is missing its power assumption")
            activities.append(row)
        if len({r["activity_id"] for r in activities}) != len(activities):
            raise ValidationError("frozen anchors require one baseline row per activity")
        baseline[hid] = [{"activity_id": row["activity_id"], "method_id": row["method_id"],
                          "appliance_id": row["device_id"], "source_assumption_note": row["assumption_note"]}
                         for row in sorted(activities, key=lambda r: r["activity_id"])]
        vector_counts[hid] = prod(int(2 * (Fraction(r["desired_hours_day"]) -
                                          Fraction(r["essential_min_hours_day"]))) + 1 for r in activities)
        if vector_counts[hid] != EXPECTED_VECTOR_COUNTS[hid]:
            raise ValidationError("archived bounds differ from the frozen protocol vector count")
        regimes = ("none",) if hid == "H01" else ("loose", "binding")
        capacities[hid] = {}
        for level, archived_type in BUDGET_TYPES.items():
            budget = _one(budget_rows, lambda r: r["household"] == hid and r["type"] == archived_type,
                          f"{hid}/{archived_type} budget")
            if budget["budget_php"] != EXPECTED_BUDGETS[hid][level]:
                raise ValidationError("archived budget literal differs from the frozen protocol")
            if Fraction(budget["incurred_php"]) != 0 or int(budget["remaining_days"]) != 30 or Fraction(budget["rate_php_per_kwh"]) != 12:
                raise ValidationError("archived core scenario is not the specified full-cycle state")
            for regime in regimes:
                case_id = f"{hid.lower()}-{level}-{regime}"
                for model in MODELS:
                    cell_id = f"{case_id}-{model}"
                    scenario_id = case_id if hid == "H01" else cell_id
                    if scenario_id not in scenarios:
                        raw = _scenario(household, activities, budget, regime, scenario_id, model == "extended")
                        scenarios[scenario_id] = raw
                        if hid != "H01":
                            laptop = next(r for r in raw["appliances"] if r["appliance_id"] == "laptop")
                            capacities[hid][regime] = laptop["available_hours_per_unit"]
                    cells.append({"cell_id": cell_id, "case_id": case_id, "household_id": hid,
                        "budget_level": level, "capacity_regime": regime, "model": model,
                        "scenario_id": scenario_id,
                        "reuse_of_cell_id": f"{case_id}-restricted" if hid == "H01" and model == "extended" else None,
                        "archived_budget_scenario_id": budget["scenario_id"]})
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION, "study_id": STUDY_ID,
        "scope": "Core matched model and GA/no-evolution comparisons only; sequential financial trajectories remain a separate step.",
        "source_files": {name: {"sha256": hashlib.sha256((root/name).read_bytes()).hexdigest(), "role": role}
                         for name, role in SOURCE_PATHS.items()},
        "protocol_path": PROTOCOL_PATH,
        "protocol_sha256": hashlib.sha256((root/PROTOCOL_PATH).read_bytes()).hexdigest(),
        "source_engine_commit": ENGINE_COMMIT,
        "settings": deepcopy(PRIMARY_SETTINGS), "seeds": list(range(30)),
        "baseline_mappings": baseline, "excluded_rows": excluded,
        "factor_rules": {
            "budget_types": BUDGET_TYPES,
            "budget_source": "Use archived budget_php literals; never recalculate a budget from an extended-model optimum.",
            "laptop_loose_capacity_hours": "study target + entertainment target",
            "laptop_binding_capacity_hours": "study minimum + (study target - study minimum)/2",
            "laptop_capacity_hours": capacities,
            "new_method": {"method_id": "entertainment_laptop", "average_watts": "55",
                           "max_hours_day": "unchanged entertainment target", "appliance_id": "laptop"},
            "model_difference": "Only new entertainment_laptop approval is enabled in the extended model; H01 labels reuse identical inputs.",
            "other_capacity": "Unchanged archived method availability; all device quantities one, reservations zero.",
            "committed_energy_kwh_day": "0",
        },
        "parameter_origin": {
            "adapted_archived_assumptions": "Profile labels, essential/desired hours, average watts, original method caps, baseline energy, rate, days and budget literals come from the hashed archived CSVs. They are illustrative assumptions, not measured household observations.",
            "predeclared_experimental_assumptions": "Laptop entertainment approval, its 55 W average draw, and loose/binding aggregate capacity levels are specified by the hashed protocol before the core runs. Physical inventory is unchanged.",
            "sourced_general_basis": "Energy accounting and methodological foundations are documented in docs/v3/MODEL.md and LITERATURE_AND_GAP.md; they do not validate the exact illustrative household parameter values.",
        },
        "counts": {"matched_cases": 15, "model_cells": 30, "unique_scenarios": 27,
                   "seeds_per_cell": 30, "planned_logical_runs_per_arm": 900,
                   "maximum_new_runs_per_arm": 810, "planned_reused_runs_per_arm": 90,
                   "structural_total_vectors_per_household": vector_counts},
        "scenarios": scenarios, "scenario_sha256": {key: parse_scenario(raw).fingerprint for key, raw in scenarios.items()},
        "cells": cells,
    }
    manifest["content_sha256"] = content_digest(manifest)
    validate_manifest(manifest)
    return manifest


def validate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate the core structure, exact raw schemas, pairing and frozen rules."""
    if not isinstance(manifest, dict) or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        raise ValidationError("unsupported core manifest schema")
    if manifest.get("study_id") != STUDY_ID or manifest.get("source_engine_commit") != ENGINE_COMMIT:
        raise ValidationError("manifest study/engine identity differs from this frozen design")
    if manifest.get("content_sha256") != content_digest(manifest):
        raise ValidationError("manifest content digest mismatch")
    if manifest.get("seeds") != list(range(30)) or manifest.get("settings") != PRIMARY_SETTINGS:
        raise ValidationError("core seeds/settings differ from the frozen primary design")
    source_files = manifest.get("source_files", {})
    if set(source_files) != set(SOURCE_PATHS):
        raise ValidationError("manifest source anchors are missing or unexpected")
    for item in source_files.values():
        if not isinstance(item, dict) or _HEX64.fullmatch(item.get("sha256", "")) is None:
            raise ValidationError("invalid source SHA-256")
    if manifest.get("protocol_path") != PROTOCOL_PATH or _HEX64.fullmatch(manifest.get("protocol_sha256", "")) is None:
        raise ValidationError("invalid protocol identity")
    scenarios, cells = manifest.get("scenarios"), manifest.get("cells")
    if not isinstance(scenarios, dict) or len(scenarios) != 27 or not isinstance(cells, list) or len(cells) != 30:
        raise ValidationError("the core requires 27 unique inputs and 30 model cells")
    parsed = {}
    for sid, raw in scenarios.items():
        scenario = parse_scenario(raw)
        if scenario.scenario_id != sid:
            raise ValidationError("scenario key and embedded ID differ")
        if scenario.remaining_days != 30 or scenario.incurred_php != 0 or scenario.rate_php_per_kwh != 12 or scenario.committed_energy_kwh_day != 0:
            raise ValidationError("core financial/baseline state differs from the frozen rules")
        if any(a.quantity != 1 or a.reserved_units != 0 for a in scenario.appliances):
            raise ValidationError("core inventory requires one unit per appliance and no reservations")
        parsed[sid] = scenario
    hashes = {sid: scenario.fingerprint for sid, scenario in parsed.items()}
    if manifest.get("scenario_sha256") != hashes:
        raise ValidationError("normalized scenario digest mismatch")
    cell_map = {}
    case_map = {}
    for cell in cells:
        if not isinstance(cell, dict):
            raise ValidationError("cell must be an object")
        hid, level, regime, model = (cell.get(k) for k in ("household_id", "budget_level", "capacity_regime", "model"))
        if hid not in HOUSEHOLDS or level not in BUDGET_TYPES or model not in MODELS:
            raise ValidationError("invalid household, budget or model factor")
        if regime not in (("none",) if hid == "H01" else ("loose", "binding")):
            raise ValidationError("invalid capacity regime")
        case_id = f"{hid.lower()}-{level}-{regime}"
        cell_id = f"{case_id}-{model}"
        if cell.get("case_id") != case_id or cell.get("cell_id") != cell_id or cell_id in cell_map:
            raise ValidationError("duplicate or incorrectly named model cell")
        sid = case_id if hid == "H01" else cell_id
        if cell.get("scenario_id") != sid or sid not in parsed:
            raise ValidationError("cell references the wrong scenario")
        expected_reuse = f"{case_id}-restricted" if hid == "H01" and model == "extended" else None
        if cell.get("reuse_of_cell_id") != expected_reuse:
            raise ValidationError("H01 reuse mapping is missing or a nonidentical case is reused")
        scenario = parsed[sid]
        if scenario.budget_php != Fraction(EXPECTED_BUDGETS[hid][level]):
            raise ValidationError("core budget differs from the frozen literal")
        if cell.get("archived_budget_scenario_id") != f"{hid}_{BUDGET_TYPES[level]}":
            raise ValidationError("budget-source scenario identity mismatch")
        count = prod(a.target_units-a.essential_units+1 for a in scenario.activities)
        if count != EXPECTED_VECTOR_COUNTS[hid]:
            raise ValidationError("core duration grid differs from the frozen vector count")
        cell_map[cell_id] = cell
        case_map.setdefault(case_id, {})[model] = cell
    if len(case_map) != 15 or {c["scenario_id"] for c in cells} != set(scenarios):
        raise ValidationError("core cases are missing or contain unused scenarios")
    for case in case_map.values():
        if set(case) != set(MODELS):
            raise ValidationError("each case needs restricted and extended models")
        first, second = (case[model] for model in MODELS)
        a, b = deepcopy(scenarios[first["scenario_id"]]), deepcopy(scenarios[second["scenario_id"]])
        a.pop("scenario_id"); b.pop("scenario_id")
        hid = first["household_id"]
        if hid != "H01":
            for raw, approval in ((a, False), (b, True)):
                added = [m for m in raw["methods"] if m["method_id"] == "entertainment_laptop"]
                if len(added) != 1 or added[0]["approved"] is not approval:
                    raise ValidationError("the paired approval edge differs from the protocol")
                if added[0]["activity_id"] != "entertainment" or added[0]["appliance_id"] != "laptop" or Fraction(added[0]["average_watts"]) != 55:
                    raise ValidationError("invalid alternative entertainment method")
                entertainment = next(r for r in raw["activities"] if r["activity_id"] == "entertainment")
                if Fraction(added[0]["max_hours_day"]) != Fraction(entertainment["desired_hours"]):
                    raise ValidationError("alternative method cap must equal the entertainment target")
                added[0]["approved"] = False
                study = next(m for m in raw["methods"] if m["appliance_id"] == "laptop" and m["activity_id"] != "entertainment")
                activity = next(r for r in raw["activities"] if r["activity_id"] == study["activity_id"])
                if Fraction(study["max_hours_day"]) != 10:
                    raise ValidationError("the study method must retain its original 10-hour cap")
                lower, target = Fraction(activity["essential_hours"]), Fraction(activity["desired_hours"])
                expected = target + Fraction(entertainment["desired_hours"]) if first["capacity_regime"] == "loose" else lower + (target-lower)/2
                laptop = next(r for r in raw["appliances"] if r["appliance_id"] == "laptop")
                if Fraction(laptop["available_hours_per_unit"]) != expected:
                    raise ValidationError("laptop capacity does not follow the declared factor rule")
        if a != b:
            raise ValidationError("paired models differ beyond the permitted approval edge")
    counts = manifest.get("counts", {})
    expected_counts = {"matched_cases": 15, "model_cells": 30, "unique_scenarios": 27,
        "seeds_per_cell": 30, "planned_logical_runs_per_arm": 900,
        "maximum_new_runs_per_arm": 810, "planned_reused_runs_per_arm": 90,
        "structural_total_vectors_per_household": EXPECTED_VECTOR_COUNTS}
    if counts != expected_counts:
        raise ValidationError("manifest counts disagree with the frozen matrix")
    return manifest


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    validate_manifest(manifest)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                               indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def load_manifest(path: Path) -> dict[str, Any]:
    """Read a published manifest and verify its digest and experiment invariants."""
    def invalid_constant(value):
        raise ValidationError(f"nonfinite JSON value {value!r}")
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"),
                              object_pairs_hook=_object_pairs, parse_constant=invalid_constant)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"invalid manifest JSON: {exc.msg}") from exc
    return validate_manifest(manifest)
