"""Bounded exact references for the declared V3 core experiment.

Enumeration visits activity-total vectors and uses the already verified exact
appliance decoder. It owns no search cache, reads no stochastic result, and is
not a runtime benchmark against GA. Tiny tests compare this reduction against
independent direct method-allocation enumeration.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import prod
from time import perf_counter

from kuryentipid_v3.decoder import DecodeResult, PrecheckResult, decode, precheck
from kuryentipid_v3.model import Scenario, ValidationError
from kuryentipid_v3.verify import VerificationError, verify_allocation


REFERENCE_VECTOR_LIMIT = 100_000


@dataclass(frozen=True)
class ReferenceResult:
    status: str
    precheck: PrecheckResult | None
    total_vectors: int
    visited_vectors: int
    physical_feasible_vectors: int
    affordable_vectors: int
    optimum_fitness: tuple[Fraction, Fraction] | None
    best_units: tuple[int, ...] | None
    allocation_units: tuple[tuple[str, int], ...]
    equivalent_optimal_vectors: int
    error: str | None
    elapsed_seconds: float


def _verify_decoded(scenario: Scenario, units: tuple[int, ...], decoded: DecodeResult):
    """Recompute each successful matrix independently of decoder evaluation."""
    totals = dict(zip((a.activity_id for a in scenario.activities), units))
    allocation = dict(decoded.allocation_units)
    if len(allocation) != len(decoded.allocation_units):
        raise VerificationError("reference decode contains duplicate method IDs")
    metrics = verify_allocation(scenario, totals, allocation)
    if (decoded.requested_units != sum(units) or decoded.delivered_units != sum(units)
            or decoded.total_energy_kwh != metrics.total_energy_kwh
            or decoded.adjustable_energy_kwh != metrics.adjustable_energy_kwh
            or decoded.hafi != metrics.hafi or decoded.hafi_floor != metrics.hafi_floor
            or decoded.projected_cost_php != metrics.projected_cost_php
            or decoded.within_budget != metrics.within_budget
            or decoded.appliance_units != metrics.appliance_units):
        raise VerificationError("reference allocation disagrees with independent arithmetic")
    if metrics.hafi is None or metrics.projected_cost_php is None:
        raise VerificationError("active reference is missing an objective or projected expense")
    return metrics


def enumerate_reference(scenario: Scenario, max_vectors: int = REFERENCE_VECTOR_LIMIT) -> ReferenceResult:
    """Return a complete exact lexicographic reference or an explicit stop status.

    COMPLETE means all bounded total vectors were visited. CERTIFIED_INFEASIBLE
    uses the exact essential diagnosis and downward-closed constraints, without
    visiting the rest. NOT_APPLICABLE covers completed and baseline-only cases.
    LIMIT_EXCEEDED and COMPUTATION_FAILURE expose no claimed optimum or witness.
    ``equivalent_optimal_vectors`` counts duration vectors, not method matrices.
    """
    started = perf_counter()
    if not isinstance(scenario, Scenario):
        raise ValidationError("enumerate_reference requires a parsed V3 Scenario")
    if type(max_vectors) is not int or not 1 <= max_vectors <= REFERENCE_VECTOR_LIMIT:
        raise ValidationError(f"max_vectors must be an integer from 1 to {REFERENCE_VECTOR_LIMIT}")
    total = prod(a.target_units - a.essential_units + 1 for a in scenario.activities)
    checked = None
    visited = physically_feasible = affordable = equivalent = 0
    best_fitness = best_units = None
    best_allocation = ()

    def finish(status, error=None):
        complete = status == "COMPLETE"
        return ReferenceResult(
            status, checked, total, visited, physically_feasible, affordable,
            best_fitness if complete else None, best_units if complete else None,
            best_allocation if complete else (), equivalent if complete else 0,
            error, perf_counter() - started,
        )

    try:
        checked = precheck(scenario)
        if checked.status == "COMPUTATION_FAILURE":
            return finish("COMPUTATION_FAILURE", checked.error or "essential precheck failed")
        if checked.status in {"COMPLETED_CYCLE", "BASELINE_ONLY_FEASIBLE", "BASELINE_ONLY_SHORTFALL"}:
            return finish("NOT_APPLICABLE")
        if checked.status in {"AGGREGATE_PHYSICAL_INFEASIBLE", "ESSENTIAL_SHORTFALL"}:
            return finish("CERTIFIED_INFEASIBLE")
        if checked.status != "FEASIBLE":
            raise VerificationError(f"unknown precheck status {checked.status!r}")
        if total > max_vectors:
            return finish("LIMIT_EXCEEDED", f"requires {total} total vectors; declared limit is {max_vectors}")
        choices = tuple(range(a.essential_units, a.target_units + 1) for a in scenario.activities)
        order = tuple(a.activity_id for a in scenario.activities)
        for units in product(*choices):
            visited += 1
            decoded = decode(scenario, dict(zip(order, units)))
            if not isinstance(decoded, DecodeResult):
                raise VerificationError("reference decoder returned an invalid result type")
            if decoded.status == "COMPUTATION_FAILURE":
                raise VerificationError(decoded.error or "reference decoder failed")
            if decoded.status == "AGGREGATE_PHYSICAL_INFEASIBLE":
                certificate = decoded.certificate
                if (certificate is None or decoded.requested_units != sum(units)
                        or decoded.delivered_units is None or not 0 <= decoded.delivered_units < sum(units)
                        or certificate.requested_units != sum(units)
                        or certificate.delivered_units != decoded.delivered_units
                        or certificate.cut_capacity_units != decoded.delivered_units):
                    raise VerificationError("physical reference verdict lacks a coherent capacity certificate")
                continue
            if decoded.status != "FEASIBLE":
                raise VerificationError(f"unknown decoder status {decoded.status!r}")
            metrics = _verify_decoded(scenario, units, decoded)
            physically_feasible += 1
            if metrics.within_budget is not True:
                continue
            affordable += 1
            fitness = (metrics.hafi, -metrics.total_energy_kwh)
            allocation = tuple(sorted(decoded.allocation_units))
            if best_fitness is None or fitness > best_fitness:
                best_fitness, best_units, best_allocation = fitness, units, allocation
                equivalent = 1
            elif fitness == best_fitness:
                equivalent += 1
                if (units, allocation) < (best_units, best_allocation):
                    best_units, best_allocation = units, allocation
        if visited != total or best_fitness is None:
            raise VerificationError("enumeration did not confirm its feasible essential seed and complete count")
        return finish("COMPLETE")
    except Exception as exc:
        return finish("COMPUTATION_FAILURE", f"{type(exc).__name__}: {exc}")
