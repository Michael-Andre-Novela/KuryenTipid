"""Independent arithmetic and feasibility checks for decoded allocations.

This module does not call the flow solver or its energy evaluator.  Verification
certifies the declared aggregate constraints, not a real clock-time schedule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from .model import Scenario, ValidationError


class VerificationError(RuntimeError):
    """An allocation or solver witness is inconsistent with its input."""


@dataclass(frozen=True)
class AllocationMetrics:
    total_energy_kwh: Fraction
    adjustable_energy_kwh: Fraction
    hafi: Fraction | None
    hafi_floor: Fraction | None
    projected_cost_php: Fraction | None
    within_budget: bool | None
    activity_units: tuple[tuple[str, int], ...]
    appliance_units: tuple[tuple[str, int], ...]


def validate_totals(scenario: Scenario, totals: Mapping[str, int]) -> dict[str, int]:
    """Validate requested interval units, without repairing or coercing them."""
    if not isinstance(totals, Mapping):
        raise ValidationError("totals must map every activity ID to integer interval units")
    expected = {a.activity_id for a in scenario.activities}
    if set(totals) != expected:
        raise ValidationError("totals must contain exactly the scenario's activity IDs")
    normalized = {}
    for activity in scenario.activities:
        value = totals[activity.activity_id]
        if type(value) is not int:
            raise ValidationError(f"totals.{activity.activity_id} must be an integer")
        if not activity.essential_units <= value <= activity.target_units:
            raise ValidationError(f"totals.{activity.activity_id} is outside minimum/target bounds")
        normalized[activity.activity_id] = value
    return normalized


def verify_allocation(
    scenario: Scenario,
    totals: Mapping[str, int],
    allocation: Mapping[str, int],
) -> AllocationMetrics:
    """Recompute approvals, capacities, energy, HAFI and money from the matrix.

    A valid physical allocation may exceed budget: that is reported in
    ``within_budget``.  Decoding fixed totals does not assert affordability.
    """
    requested = validate_totals(scenario, totals)
    if not isinstance(allocation, Mapping):
        raise VerificationError("method allocation must be a mapping")
    if set(allocation) != {m.method_id for m in scenario.methods}:
        raise VerificationError("method allocation IDs do not match the scenario")
    activity_use = {a.activity_id: 0 for a in scenario.activities}
    device_use = {d.appliance_id: 0 for d in scenario.appliances}
    adjustable = Fraction(0)
    for method in scenario.methods:
        count = allocation[method.method_id]
        if type(count) is not int or count < 0:
            raise VerificationError("allocated interval units must be nonnegative integers")
        if count > method.max_units or (count and not method.approved):
            raise VerificationError(f"method {method.method_id} violates its cap or approval")
        activity_use[method.activity_id] += count
        device_use[method.appliance_id] += count
        # Rebuild watts * hours / 1000 independently of decoder arc costs.
        adjustable += method.average_watts * count * scenario.unit_hours / 1000
    if activity_use != requested:
        raise VerificationError("decoded activity totals do not match the request")
    for device in scenario.appliances:
        available = device.quantity * device.available_units_per_unit - device.reserved_units
        if device_use[device.appliance_id] > available:
            raise VerificationError(f"appliance {device.appliance_id} exceeds net capacity")
    energy = scenario.fixed_energy_kwh_day + scenario.committed_energy_kwh_day + adjustable
    n = len(scenario.activities)
    if n:
        hafi = sum((Fraction(activity_use[a.activity_id], a.target_units)
                    for a in scenario.activities), Fraction(0)) / n
        floor = sum((Fraction(a.essential_units, a.target_units)
                     for a in scenario.activities), Fraction(0)) / n
    else:
        hafi = floor = None
    if scenario.remaining_days > 0:
        rate = scenario.rate_php_per_kwh
        if rate is None or rate <= 0:
            raise VerificationError("active planning requires a positive rate")
        cost = scenario.incurred_php + scenario.remaining_days * rate * energy
        affordable = cost <= scenario.budget_php
    else:
        cost = affordable = None
    return AllocationMetrics(
        energy, adjustable, hafi, floor, cost, affordable,
        tuple(sorted(activity_use.items())), tuple(sorted(device_use.items())),
    )
