"""Exact appliance assignment for fixed activity totals and essential checks.

The outer activity-duration optimization and GA are intentionally absent here.
All costs use exact rational arithmetic; integral flow costs are scaled without
rounding.  FEASIBLE from decode means physically feasible for the given totals;
use within_budget, or precheck, to assess the financial requirement.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import lcm

from .flow import Arc, FlowResult, solve_min_cost_flow
from .model import Scenario, ValidationError
from .verify import VerificationError, validate_totals, verify_allocation


@dataclass(frozen=True)
class CutEdge:
    arc_id: str
    kind: str
    tail: str
    head: str
    capacity_units: int


@dataclass(frozen=True)
class CapacityCertificate:
    requested_units: int
    delivered_units: int
    cut_capacity_units: int
    unserved_units: int
    source_side_nodes: tuple[str, ...]
    affected_activity_ids: tuple[str, ...]
    cut_edges: tuple[CutEdge, ...]


@dataclass(frozen=True)
class DecodeResult:
    status: str
    requested_units: int
    delivered_units: int | None
    allocation_units: tuple[tuple[str, int], ...] = ()
    total_energy_kwh: Fraction | None = None
    adjustable_energy_kwh: Fraction | None = None
    hafi: Fraction | None = None
    hafi_floor: Fraction | None = None
    projected_cost_php: Fraction | None = None
    within_budget: bool | None = None
    appliance_units: tuple[tuple[str, int], ...] = ()
    certificate: CapacityCertificate | None = None
    augmentations: int | None = None
    error: str | None = None


@dataclass(frozen=True)
class PrecheckResult:
    status: str
    minimum_energy_kwh: Fraction | None = None
    minimum_cost_php: Fraction | None = None
    shortfall_php: Fraction | None = None
    daily_allowance_kwh: Fraction | None = None
    hafi_floor: Fraction | None = None
    remaining_budget_php: Fraction | None = None
    completed_cost_php: Fraction | None = None
    completed_overrun_php: Fraction | None = None
    decode_result: DecodeResult | None = None
    error: str | None = None


def _build_network(scenario: Scenario, totals: Mapping[str, int]):
    scale = 1
    for method in scenario.methods:
        scale = lcm(scale, (method.average_watts / 2000).denominator)
    arcs = []
    kinds = {}

    def add(arc_id, tail, head, capacity, cost, kind):
        arcs.append(Arc(arc_id, tail, head, capacity, cost))
        kinds[arc_id] = kind

    for activity in scenario.activities:
        aid = activity.activity_id
        add(f"demand:{aid}", "source", f"a:{aid}", totals[aid], 0, "activity_demand")
    for method in scenario.methods:
        mid = method.method_id
        cap = method.max_units if method.approved else 0
        unit_cost = method.average_watts * scale / 2000
        if unit_cost.denominator != 1:
            raise VerificationError("energy scaling was not integral")
        add(f"method:{mid}", f"a:{method.activity_id}", f"m:{mid}", cap,
            unit_cost.numerator, "method_limit")
        add(f"route:{mid}", f"m:{mid}", f"d:{method.appliance_id}", cap, 0,
            "method_resource")
    for device in scenario.appliances:
        add(f"capacity:{device.appliance_id}", f"d:{device.appliance_id}", "sink",
            device.quantity * device.available_units_per_unit - device.reserved_units,
            0, "appliance_capacity")
    return tuple(sorted(arcs, key=lambda arc: arc.arc_id)), scale, kinds


def _check_flow_witness(arcs: tuple[Arc, ...], result: FlowResult, requested: int):
    """Independently verify capacity/conservation/cost and residual optimality."""
    flows = dict(result.arc_flows)
    if len(flows) != len(result.arc_flows) or set(flows) != {a.arc_id for a in arcs}:
        raise VerificationError("flow witness has missing or duplicate arc IDs")
    if type(result.flow_value) is not int or not 0 <= result.flow_value <= requested:
        raise VerificationError("flow value is outside the requested range")
    balance = {"source": 0, "sink": 0}
    cost = 0
    residual = []
    for arc in arcs:
        value = flows[arc.arc_id]
        if type(value) is not int or not 0 <= value <= arc.capacity:
            raise VerificationError("flow violates an integer arc capacity")
        balance[arc.tail] = balance.get(arc.tail, 0) + value
        balance[arc.head] = balance.get(arc.head, 0) - value
        cost += value * arc.cost
        if value < arc.capacity:
            residual.append((arc.tail, arc.head, arc.cost))
        if value:
            residual.append((arc.head, arc.tail, -arc.cost))
    for node, value in balance.items():
        expected = result.flow_value if node == "source" else (
            -result.flow_value if node == "sink" else 0)
        if value != expected:
            raise VerificationError("flow conservation failed")
    if type(result.total_cost) is not int or cost != result.total_cost:
        raise VerificationError("flow witness cost is inconsistent")
    # A fixed-value flow is minimum cost iff its residual graph has no negative
    # cost cycle.  An implicit zero-cost supersource reaches every vertex.
    distances = {node: 0 for node in balance}
    for iteration in range(len(distances)):
        changed = False
        for tail, head, edge_cost in residual:
            candidate = distances[tail] + edge_cost
            if candidate < distances[head]:
                distances[head] = candidate
                changed = True
        if not changed:
            break
        if iteration == len(distances) - 1:
            raise VerificationError("flow residual contains an improving negative-cost cycle")
    return flows


def _certificate(arcs, kinds, result, totals):
    side = set(result.source_side)
    nodes = {"source", "sink"} | {a.tail for a in arcs} | {a.head for a in arcs}
    if "source" not in side or "sink" in side or not side <= nodes:
        raise VerificationError("invalid source-side minimum cut")
    crossing = tuple(a for a in arcs if a.tail in side and a.head not in side)
    cut_capacity = sum(a.capacity for a in crossing)
    if cut_capacity != result.flow_value or result.cut_capacity != cut_capacity:
        raise VerificationError("cut capacity does not certify the delivered maximum flow")
    if set(result.cut_arc_ids) != {a.arc_id for a in crossing}:
        raise VerificationError("cut edges do not match the cut's partition")
    affected = tuple(sorted(aid for aid in totals if f"a:{aid}" in side))
    if not affected:
        raise VerificationError("a failed activity request needs an affected activity")
    requested = sum(totals.values())
    return CapacityCertificate(
        requested, result.flow_value, cut_capacity, requested - result.flow_value,
        tuple(sorted(side)), affected,
        tuple(CutEdge(a.arc_id, kinds[a.arc_id], a.tail, a.head, a.capacity)
              for a in crossing),
    )


def decode(scenario: Scenario, totals: Mapping[str, int]) -> DecodeResult:
    """Minimize energy for exact valid activity totals; never repair the request."""
    if not isinstance(scenario, Scenario):
        raise ValidationError("decode requires a parsed V3 Scenario")
    if scenario.remaining_days == 0:
        raise ValidationError("completed cycles have no new allocation; use precheck")
    wanted = validate_totals(scenario, totals)
    requested = sum(wanted.values())
    try:
        arcs, scale, kinds = _build_network(scenario, wanted)
        flow = solve_min_cost_flow(arcs, "source", "sink", requested)
        flows = _check_flow_witness(arcs, flow, requested)
        if flow.flow_value < requested:
            return DecodeResult(
                "AGGREGATE_PHYSICAL_INFEASIBLE", requested, flow.flow_value,
                certificate=_certificate(arcs, kinds, flow, wanted),
                augmentations=flow.augmentations,
            )
        allocation = {method.method_id: flows[f"method:{method.method_id}"]
                      for method in scenario.methods}
        metrics = verify_allocation(scenario, wanted, allocation)
        if metrics.adjustable_energy_kwh != Fraction(flow.total_cost, scale):
            raise VerificationError("allocation energy disagrees with the flow cost")
        return DecodeResult(
            "FEASIBLE", requested, flow.flow_value, tuple(sorted(allocation.items())),
            metrics.total_energy_kwh, metrics.adjustable_energy_kwh, metrics.hafi,
            metrics.hafi_floor, metrics.projected_cost_php, metrics.within_budget,
            metrics.appliance_units, augmentations=flow.augmentations,
        )
    except Exception as exc:
        # Invalid public input is checked before this block.  Solver and witness
        # failures are observable computation errors, never infeasibility.
        return DecodeResult("COMPUTATION_FAILURE", requested, None,
                            error=f"{type(exc).__name__}: {exc}")


def precheck(scenario: Scenario) -> PrecheckResult:
    """Certify essential aggregate feasibility and exact financial shortfall."""
    if not isinstance(scenario, Scenario):
        raise ValidationError("precheck requires a parsed V3 Scenario")
    remaining = scenario.budget_php - scenario.incurred_php
    if scenario.remaining_days == 0:
        return PrecheckResult(
            "COMPLETED_CYCLE", remaining_budget_php=remaining,
            completed_cost_php=scenario.incurred_php,
            completed_overrun_php=max(Fraction(0), -remaining),
        )
    rate = scenario.rate_php_per_kwh
    if rate is None or rate <= 0:
        raise ValidationError("active planning requires a positive rate")
    allowance = remaining / (scenario.remaining_days * rate)
    totals = {activity.activity_id: activity.essential_units
              for activity in scenario.activities}
    result = decode(scenario, totals)
    if result.status != "FEASIBLE":
        return PrecheckResult(result.status, daily_allowance_kwh=allowance,
                              remaining_budget_php=remaining, decode_result=result,
                              error=result.error)
    cost = result.projected_cost_php
    if cost is None:
        return PrecheckResult("COMPUTATION_FAILURE", error="missing essential cost",
                              decode_result=result)
    shortfall = max(Fraction(0), cost - scenario.budget_php)
    if scenario.activities:
        status = "ESSENTIAL_SHORTFALL" if shortfall else "FEASIBLE"
    else:
        status = "BASELINE_ONLY_SHORTFALL" if shortfall else "BASELINE_ONLY_FEASIBLE"
    return PrecheckResult(
        status, result.total_energy_kwh, cost, shortfall, allowance, result.hafi_floor,
        remaining, decode_result=result,
    )
