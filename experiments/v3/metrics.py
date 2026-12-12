"""Exact descriptive allocation metrics for V3 research records.

These metrics describe declared duration fulfillment. They are not welfare or
comfort measurements and do not add optimization objectives to the GA.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from kuryentipid_v3.model import Scenario, ValidationError
from kuryentipid_v3.verify import VerificationError, verify_allocation


@dataclass(frozen=True)
class AllocationMetricsReport:
    hafi: Fraction | None
    hafi_floor: Fraction | None
    normalized_gain_above_floor: Fraction | None
    discretionary_min: Fraction | None
    jain_index: Fraction | None
    discretionary_by_activity: tuple[tuple[str, Fraction], ...]
    total_energy_kwh: Fraction
    projected_cost_php: Fraction | None
    remaining_budget_php: Fraction
    budget_headroom_php: Fraction | None
    within_budget: bool | None
    activity_units: tuple[tuple[str, int], ...]
    appliance_units: tuple[tuple[str, int], ...]


def allocation_metrics(scenario: Scenario, units: Sequence[int], allocation_units) -> AllocationMetricsReport:
    """Validate an allocation and compute exact fulfillment/financial metrics.

    Totals follow the scenario's sorted activity order. ``remaining_budget_php``
    is budget minus already-incurred expense; ``budget_headroom_php`` is budget
    minus the projected whole-cycle expense. No affordability violation is
    silently converted to a zero-HAFI observation.
    """
    if not isinstance(scenario, Scenario):
        raise ValidationError("allocation_metrics requires a parsed V3 Scenario")
    if not isinstance(units, Sequence) or isinstance(units, (str, bytes, bytearray)):
        raise ValidationError("units must be an integer sequence in sorted activity order")
    if len(units) != len(scenario.activities):
        raise ValidationError("activity vector length does not match the scenario")
    totals = dict(zip((a.activity_id for a in scenario.activities), units))
    if isinstance(allocation_units, Mapping):
        allocation = dict(allocation_units)
    else:
        if not isinstance(allocation_units, Sequence) or isinstance(allocation_units, (str, bytes, bytearray)):
            raise ValidationError("allocation_units must be a method mapping or sequence of pairs")
        try:
            allocation = dict(allocation_units)
        except (TypeError, ValueError) as exc:
            raise VerificationError("method allocation has malformed pairs") from exc
        if len(allocation) != len(allocation_units):
            raise VerificationError("method allocation has duplicate IDs")
    checked = verify_allocation(scenario, totals, allocation)
    discretionary = tuple(
        (activity.activity_id, Fraction(totals[activity.activity_id] - activity.essential_units,
                                       activity.target_units - activity.essential_units))
        for activity in scenario.activities if activity.target_units > activity.essential_units
    )
    values = tuple(value for _, value in discretionary)
    squares = sum((value * value for value in values), Fraction(0))
    jain = (sum(values, Fraction(0)) ** 2 / (len(values) * squares)) if values and squares else None
    floor, hafi = checked.hafi_floor, checked.hafi
    gain = ((hafi - floor) / (1 - floor)) if floor is not None and floor < 1 and hafi is not None else None
    headroom = scenario.budget_php - checked.projected_cost_php if checked.projected_cost_php is not None else None
    return AllocationMetricsReport(
        hafi, floor, gain, min(values) if values else None, jain, discretionary,
        checked.total_energy_kwh, checked.projected_cost_php,
        scenario.budget_php - scenario.incurred_php, headroom, checked.within_budget,
        checked.activity_units, checked.appliance_units,
    )
