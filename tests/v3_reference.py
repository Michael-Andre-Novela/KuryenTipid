"""Tiny exact references from raw V3 inputs, independent of production solvers.

This module deliberately imports no kuryentipid_v3 code. It enumerates method
allocations directly, rather than enumerating totals through the flow decoder.
The explicit work limit makes an incomplete reference fail instead of calling
an incumbent optimal. This is test support, not a competing research solver.
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import prod
from typing import Mapping


@dataclass(frozen=True)
class ReferenceOptimum:
    total_energy_kwh: Fraction
    allocation_units: tuple[tuple[str, int], ...]
    equivalent_allocations: int


@dataclass(frozen=True)
class EnumerationReference:
    activity_order: tuple[str, ...]
    candidate_combinations: int
    feasible_combinations: int
    optima: Mapping[tuple[int, ...], ReferenceOptimum]


@dataclass(frozen=True)
class AllocationEvaluation:
    total_energy_kwh: Fraction
    hafi: Fraction | None
    activity_units: tuple[tuple[str, int], ...]
    resource_units: tuple[tuple[str, int], ...]


def _fraction(value) -> Fraction:
    """Interpret fixture decimal text independently of the schema parser."""
    if isinstance(value, bool):
        raise ValueError("A fixture number must not be a boolean")
    return Fraction(str(value))


def _units(hours) -> int:
    value = 2 * _fraction(hours)
    if value.denominator != 1 or value < 0:
        raise ValueError("Reference fixtures must use nonnegative half-hours")
    return value.numerator


def _prepare(payload):
    activities = {}
    for row in payload.get("activities", []):
        identifier = row["activity_id"]
        minimum, target = _units(row["essential_hours"]), _units(row["desired_hours"])
        if identifier in activities or not 0 <= minimum <= target or target == 0:
            raise ValueError("Invalid reference activity")
        activities[identifier] = (minimum, target)

    resources = {}
    for row in payload.get("appliances", []):
        identifier = row["appliance_id"]
        quantity = row["quantity"]
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
            raise ValueError("Invalid reference resource quantity")
        capacity = quantity * _units(row["available_hours_per_unit"])
        capacity -= _units(row.get("reserved_device_hours", 0))
        if identifier in resources or capacity < 0:
            raise ValueError("Invalid reference resource capacity")
        resources[identifier] = capacity

    methods = {}
    for row in payload.get("methods", []):
        identifier = row["method_id"]
        activity = row["activity_id"]
        resource = row["appliance_id"]
        if identifier in methods or activity not in activities or resource not in resources:
            raise ValueError("Invalid reference method identity")
        if not isinstance(row["approved"], bool):
            raise ValueError("Invalid reference approval")
        capacity = _units(row["max_hours_day"]) if row["approved"] else 0
        power = _fraction(row["average_watts"])
        if power < 0:
            raise ValueError("Invalid reference power")
        methods[identifier] = (activity, resource, capacity, power)

    baseline = _fraction(payload.get("fixed_energy_kwh_day", 0))
    baseline += _fraction(payload.get("committed_energy_kwh_day", 0))
    if baseline < 0:
        raise ValueError("Invalid reference baseline energy")
    return activities, resources, methods, baseline


def enumerate_method_reference(payload, *, max_combinations=1_000_000) -> EnumerationReference:
    """Return exact minimum energy for every attainable bounded total vector.

    Budget is deliberately not used: decoding is a physical minimum-energy
    problem conditional on the requested totals. Financial checks follow it.
    """
    if isinstance(max_combinations, bool) or not isinstance(max_combinations, int) or max_combinations < 1:
        raise ValueError("max_combinations must be a positive integer")
    activities, resources, methods, baseline = _prepare(payload)
    activity_order = tuple(sorted(activities))
    method_order = tuple(sorted(methods))
    choices = tuple(range(methods[identifier][2] + 1) for identifier in method_order)
    combinations = prod(len(choice) for choice in choices)
    if combinations > max_combinations:
        raise ValueError(f"Reference requires {combinations} combinations; limit is {max_combinations}")

    optima = {}
    feasible_combinations = 0
    for counts in product(*choices):
        totals = dict.fromkeys(activities, 0)
        used = dict.fromkeys(resources, 0)
        energy = baseline
        for identifier, count in zip(method_order, counts):
            activity, resource, _, power = methods[identifier]
            totals[activity] += count
            used[resource] += count
            # Derive kWh directly from raw watts and half-hour duration.
            energy += power * Fraction(count, 2) / 1000
        if any(used[identifier] > capacity for identifier, capacity in resources.items()):
            continue
        if any(not minimum <= totals[identifier] <= target
               for identifier, (minimum, target) in activities.items()):
            continue
        feasible_combinations += 1
        key = tuple(totals[identifier] for identifier in activity_order)
        previous = optima.get(key)
        if previous is None or energy < previous.total_energy_kwh:
            optima[key] = ReferenceOptimum(energy, tuple(zip(method_order, counts)), 1)
        elif energy == previous.total_energy_kwh:
            optima[key] = ReferenceOptimum(
                previous.total_energy_kwh, previous.allocation_units,
                previous.equivalent_allocations + 1,
            )
    return EnumerationReference(activity_order, combinations, feasible_combinations, optima)


def inspect_method_allocation(payload, totals, allocation_units) -> AllocationEvaluation:
    """Check a decoded allocation against raw input, without production helpers."""
    activities, resources, methods, baseline = _prepare(payload)
    if set(totals) != set(activities):
        raise ValueError("Requested activity identities do not match the fixture")
    allocation = dict(allocation_units)
    if len(allocation) != len(allocation_units) or not set(allocation) <= set(methods):
        raise ValueError("Duplicate or unknown method allocation")
    delivered = dict.fromkeys(activities, 0)
    used = dict.fromkeys(resources, 0)
    energy = baseline
    for identifier, (activity, resource, capacity, power) in methods.items():
        count = allocation.get(identifier, 0)
        if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= capacity:
            raise ValueError("Method count violates its exact approval/capacity bound")
        delivered[activity] += count
        used[resource] += count
        energy += power * Fraction(count, 2) / 1000
    for identifier, (minimum, target) in activities.items():
        requested = totals[identifier]
        if isinstance(requested, bool) or not isinstance(requested, int):
            raise ValueError("Invalid requested count")
        if delivered[identifier] != requested or not minimum <= requested <= target:
            raise ValueError("Requested activity service is not delivered")
    if any(used[identifier] > capacity for identifier, capacity in resources.items()):
        raise ValueError("Shared resource capacity exceeded")
    hafi = (sum(Fraction(delivered[identifier], target)
                for identifier, (_, target) in activities.items()) / len(activities)) if activities else None
    return AllocationEvaluation(
        energy, hafi, tuple(sorted(delivered.items())), tuple(sorted(used.items())),
    )
