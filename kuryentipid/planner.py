"""Stateless request adapter for the unchanged Version 2 GA.

This module never writes experiment files and never runs the study's main().
The 20-activity, 366-day and 1e9 numeric caps are service input guards, not
empirically justified household limits or changes to the research objective.
Exact decimal-rational checks surround the engine's existing floating-point GA.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import time
from datetime import datetime, timezone
from fractions import Fraction as F
from pathlib import Path
from typing import Any

import run_ga_study_v2 as core


MAX_ACTIVITIES = 20
MAX_BILLING_DAYS = 366
MAX_MAGNITUDE = 1_000_000_000
MAX_SEED = 2**32 - 1
ENGINE_FILE = Path(core.__file__).resolve()
EXPECTED_ENGINE_SHA256 = "458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7"


class InputError(ValueError):
    """A request fails validation; errors identify the corresponding fields."""

    def __init__(self, errors: list[dict[str, str]]):
        self.errors = errors
        super().__init__("Please correct the highlighted input values.")


class SolverError(RuntimeError):
    """The engine failed or returned an invalid plan; this is not infeasibility."""


def _fraction(number: int | float) -> F:
    return F(str(number))


def _normalize(payload: Any, recalculate: bool) -> dict:
    if not isinstance(payload, dict):
        raise InputError([{"field": "request", "message": "Send a JSON object."}])
    errors: list[dict[str, str]] = []

    def error(field: str, message: str) -> None:
        errors.append({"field": field, "message": message})

    def numeric(value: Any, field: str, *, positive: bool = False,
                integer: bool = False, maximum: int = MAX_MAGNITUDE):
        if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
            error(field, "Enter a finite JSON number; strings, booleans and null are not accepted.")
            return None
        if integer and type(value) is not int:
            error(field, "Enter a whole number as a JSON integer.")
            return None
        if value < 0 or (positive and value == 0) or value > maximum:
            lower = "greater than zero" if positive else "at least zero"
            error(field, f"Must be {lower} and no greater than {maximum}.")
            return None
        return int(value) if integer else float(value)

    def label(value: Any, field: str, *, maximum: int = 80,
              allow_empty: bool = False):
        if not isinstance(value, str):
            error(field, "Enter text.")
            return ""
        value = value.strip()
        if (not value and not allow_empty) or len(value) > maximum:
            error(field, f"Enter {'0' if allow_empty else '1'}–{maximum} characters.")
        return value

    normalized = {
        "householdId": label(payload.get("householdId", "CUSTOM"), "householdId", maximum=64),
        "householdName": label(payload.get("householdName", "My household"), "householdName"),
        "budget": numeric(payload.get("budget"), "budget"),
        "incurred": numeric(payload.get("incurred", 0), "incurred"),
        "days": numeric(payload.get("days"), "days", integer=True, positive=True,
                        maximum=MAX_BILLING_DAYS),
        "billingDays": numeric(payload.get("billingDays", payload.get("days")),
                               "billingDays", integer=True, positive=True,
                               maximum=MAX_BILLING_DAYS),
        "rate": numeric(payload.get("rate"), "rate", positive=True),
        "fixedEnergy": numeric(payload.get("fixedEnergy"), "fixedEnergy"),
        "seed": numeric(payload.get("seed", 0), "seed", integer=True, maximum=MAX_SEED),
        "activities": [],
    }
    if normalized["days"] is not None and normalized["billingDays"] is not None:
        if normalized["days"] > normalized["billingDays"]:
            error("days", "Remaining days cannot exceed the original billing-cycle days.")

    activities = payload.get("activities")
    if not isinstance(activities, list) or not 1 <= len(activities) <= MAX_ACTIVITIES:
        error("activities", f"Provide between 1 and {MAX_ACTIVITIES} activities.")
        activities = []
    ids = set()
    for index, raw in enumerate(activities):
        field = f"activities[{index}]"
        if not isinstance(raw, dict):
            error(field, "Each activity must be an object.")
            continue
        activity = {
            "id": label(raw.get("id"), field + ".id", maximum=64),
            "name": label(raw.get("name"), field + ".name"),
            "device": label(raw.get("device", ""), field + ".device", allow_empty=True),
            "watts": numeric(raw.get("watts"), field + ".watts", positive=True),
            "minHours": numeric(raw.get("minHours"), field + ".minHours", maximum=24),
            "targetHours": numeric(raw.get("targetHours"), field + ".targetHours", positive=True, maximum=24),
            "maxHours": numeric(raw.get("maxHours"), field + ".maxHours", positive=True, maximum=24),
        }
        if activity["id"] in ids:
            error(field + ".id", "Activity IDs must be unique.")
        ids.add(activity["id"])
        minimum, target, available = (activity[key] for key in ("minHours", "targetHours", "maxHours"))
        if all(value is not None for value in (minimum, target, available)):
            if not minimum <= target <= available:
                error(field, "Use minimum ≤ desired ≤ available hours.")
            for key in ("minHours", "targetHours"):
                if (_fraction(activity[key]) * 2).denominator != 1:
                    error(field + "." + key, "Use half-hour (0.5 h) increments.")
        normalized["activities"].append(activity)

    if recalculate:
        old = payload.get("previousAllocationHours")
        if not isinstance(old, list) or len(old) != len(normalized["activities"]):
            error("previousAllocationHours", "Provide one previous allocation per activity, in the same order.")
        else:
            previous = []
            for index, (value, activity) in enumerate(zip(old, normalized["activities"])):
                field = f"previousAllocationHours[{index}]"
                value = numeric(value, field, maximum=24)
                previous.append(value)
                if value is None:
                    continue
                if (_fraction(value) * 2).denominator != 1:
                    error(field, "Previous allocations must use half-hour increments.")
                bounds = [activity[key] for key in ("minHours", "targetHours", "maxHours")]
                if all(bound is not None for bound in bounds) and not bounds[0] <= value <= bounds[1] <= bounds[2]:
                    error(field, "Previous hours must satisfy the same activity minimum, target and availability.")
            normalized["previousAllocationHours"] = previous
    if errors:
        raise InputError(errors)
    return normalized


def normalize_request(payload: Any, *, recalculate: bool = False) -> dict:
    """Validate and normalize inputs without running GA or writing any data."""
    return _normalize(payload, recalculate)


def validate_configuration(payload: Any) -> dict:
    """Validate a saved household's full-cycle starting configuration.

    Saving a configuration does not assert affordability and does not run GA.
    Remaining-cycle financial conditions belong to calculation records instead.
    """
    normalized = normalize_request(payload)
    errors = []
    if normalized["incurred"] != 0:
        errors.append({"field": "configuration.incurred", "message": "A saved starting configuration must use zero incurred expense."})
    if normalized["days"] != normalized["billingDays"]:
        errors.append({"field": "configuration.days", "message": "A saved starting configuration must cover the full billing cycle."})
    if errors:
        raise InputError(errors)
    return normalized


def _core_profile(request: dict) -> dict:
    return {
        "id": request["householdId"], "name": request["householdName"],
        "fixed": request["fixedEnergy"], "rate": request["rate"],
        "billing_days": request["billingDays"], "excluded": [],
        "activities": [
            {"id": activity["id"], "watts": activity["watts"],
             "minimum": int(_fraction(activity["minHours"]) * 2),
             "target": int(_fraction(activity["targetHours"]) * 2),
             "availability": int(_fraction(activity["maxHours"]) * 2)}
            for activity in request["activities"]
        ],
    }


def _metrics(request: dict, genes: list[int]) -> tuple[F, F]:
    """Independent dimensional and physical checks; do not trust engine flags."""
    if not isinstance(genes, (list, tuple)) or len(genes) != len(request["activities"]):
        raise SolverError("The solver returned an allocation with the wrong dimension.")
    energy, fulfillment = _fraction(request["fixedEnergy"]), F(0)
    for gene, activity in zip(genes, request["activities"]):
        if type(gene) is not int:
            raise SolverError("The solver returned a noninteger half-hour gene.")
        hours = F(gene, 2)
        minimum, target, available = (_fraction(activity[key]) for key in ("minHours", "targetHours", "maxHours"))
        if not minimum <= hours <= target <= available:
            raise SolverError("The solver returned hours outside the activity constraints.")
        energy += _fraction(activity["watts"]) * hours / 1000
        fulfillment += hours / target
    return energy, fulfillment / len(genes)


def calculate(payload: dict, *, recalculate: bool = False) -> dict:
    """Validate, precheck, run the preserved GA, and independently check its plan.

    A successful result is a feasible heuristic plan. It is not a certificate of
    global optimality. A mathematical essential shortfall is a normal result;
    an unexpected solver failure is raised separately as SolverError.
    """
    started = time.perf_counter()
    request = _normalize(payload, recalculate)
    engine_hash = hashlib.sha256(ENGINE_FILE.read_bytes()).hexdigest()
    if engine_hash != EXPECTED_ENGINE_SHA256:
        raise SolverError("The research engine differs from the approved version; review its provenance before running.")
    profile = _core_profile(request)
    minimum = core.minimum(profile)
    emin, floor = _metrics(request, minimum)
    budget, incurred, rate = (_fraction(request[key]) for key in ("budget", "incurred", "rate"))
    days = request["days"]
    minimum_cost = incurred + days * rate * emin
    shortfall = max(F(0), minimum_cost - budget)
    exact_allowance = (budget - incurred) / (days * rate)
    try:
        allowance_value = float(exact_allowance)
        algorithm_allowance = core.allowance(request["budget"], request["incurred"], days, request["rate"])
    except (OverflowError, ZeroDivisionError):
        allowance_value = algorithm_allowance = math.inf
    if not math.isfinite(allowance_value) or not math.isfinite(algorithm_allowance):
        raise InputError([{"field": "rate", "message": "The combined budget, days and rate exceed the supported numeric range."}])

    status = "ESSENTIAL_SHORTFALL" if shortfall else "FEASIBLE"
    plan = {
        "status": status, "type": "live", "budget": request["budget"],
        "incurred": request["incurred"], "days": days, "rate": request["rate"],
        "seed": request["seed"], "allocationHours": None, "hafi": None,
        "energy": None, "cost": None, "shortfall": float(shortfall),
        "minimumCost": float(minimum_cost), "allowance": allowance_value,
        "initialHafi": None, "repairOnlyHafi": None, "firstGeneration": None,
        "withinBudget": None, "essentialProtected": None,
    }
    if not shortfall:
        try:
            result = core.ga_run(profile, algorithm_allowance, request["seed"])
            if result is None:
                raise SolverError("The GA did not return a plan despite a feasible essential-budget precheck.")
            genes = result["best"]
            energy, hafi = _metrics(request, genes)
            cost = incurred + days * rate * energy
            if cost > budget:
                raise SolverError("The solver's floating-point tolerance produced a budget overshoot; no invalid plan was accepted.")
            repair_only = core.repair(profile, core.desired(profile), algorithm_allowance)
            if repair_only is None:
                raise SolverError("The repair-only diagnostic unexpectedly failed.")
            repair_energy, repair_hafi = _metrics(request, repair_only)
            if incurred + days * rate * repair_energy > budget:
                raise SolverError("The repair-only diagnostic exceeded the exact budget; no misleading result was accepted.")
            if not math.isfinite(result["init_hafi"]) or not 0 <= result["init_hafi"] <= 1:
                raise SolverError("The solver returned an invalid initial HAFI diagnostic.")
            if type(result["first_gen"]) is not int or not 0 <= result["first_gen"] <= core.GENERATIONS:
                raise SolverError("The solver returned an invalid generation diagnostic.")
        except SolverError:
            raise
        except Exception as exc:
            raise SolverError("The GA could not produce a verified allocation.") from exc
        plan.update(
            allocationHours=[gene / 2 for gene in genes], hafi=float(hafi),
            energy=float(energy), cost=float(cost), initialHafi=result["init_hafi"],
            repairOnlyHafi=float(repair_hafi), firstGeneration=result["first_gen"],
            withinBudget=cost <= budget,
            essentialProtected=all(F(gene, 2) >= _fraction(a["minHours"])
                                   for gene, a in zip(genes, request["activities"])),
        )

    comparison = None
    if recalculate:
        old_genes = [int(_fraction(hours) * 2) for hours in request["previousAllocationHours"]]
        old_energy, old_hafi = _metrics(request, old_genes)
        continued = incurred + days * rate * old_energy
        comparison = {
            "oldAllocationHours": request["previousAllocationHours"],
            "oldEnergy": float(old_energy), "oldHafi": float(old_hafi),
            "continueCost": float(continued), "continueWithinBudget": continued <= budget,
            "projectedCostDifference": None if shortfall else float(continued - cost),
            "equivalentAllocation": False if shortfall else (
                list(genes) != old_genes and energy == old_energy and hafi == old_hafi),
        }
    settings = {
        "population": core.POP_SIZE, "generations": core.GENERATIONS,
        "tournamentSize": core.TOURNAMENT, "elites": core.ELITES,
        "crossover": "uniform; probability 0.5 per parent per gene",
        "mutationProbability": core.MUT_P, "mutationSteps": list(core.MUT_STEPS),
        "fitnessDecimals": core.FITNESS_DECIMALS,
        "objective": "maximize (HAFI, -daily_kWh) lexicographically",
    }
    return {
        "status": status, "input": request,
        "profile": {
            "id": request["householdId"], "name": request["householdName"],
            "fixedEnergy": request["fixedEnergy"], "rate": request["rate"],
            "days": request["billingDays"], "activities": request["activities"],
            "energyMin": float(emin), "hafiFloor": float(floor),
        },
        "plan": plan, "comparison": comparison,
        "provenance": {
            "engineFile": "run_ga_study_v2.py", "engineSha256": engine_hash,
            "pythonVersion": platform.python_version(),
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "requestSha256": hashlib.sha256(json.dumps(request, sort_keys=True,
                separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest(),
            "gaSettings": settings,
            "elapsedMs": round((time.perf_counter() - started) * 1000, 3),
        },
    }
