"""Run-local decoder accounting and deterministic, terminating V3 repair.

Repair may delete optional interval units, but never weakens essential minima.
The certified essential vector is a precondition, not an emergency fallback.
No repaired vector is claimed to maximize fulfillment.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from .decoder import DecodeResult, decode
from .model import Scenario, ValidationError
from .verify import VerificationError, verify_allocation


CACHE_ENTRY_LIMIT = 10_000


@dataclass(frozen=True)
class CacheStats:
    requests: int
    hits: int
    misses: int
    evictions: int
    entries: int
    unique_vectors: int
    augmentations: int
    failures: int


def _vector(scenario: Scenario, values: Sequence[int], *, bounded: bool) -> tuple[int, ...]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes, bytearray)):
        raise ValidationError("activity totals must be an integer sequence in sorted activity order")
    if len(values) != len(scenario.activities):
        raise ValidationError("activity total vector length does not match the scenario")
    result = tuple(values)
    if any(type(value) is not int for value in result):
        raise ValidationError("activity total vector entries must be integers, not booleans")
    if bounded and any(not activity.essential_units <= value <= activity.target_units
                       for activity, value in zip(scenario.activities, result)):
        raise ValidationError("activity total vector is outside essential/target bounds")
    return result


class DecoderCache:
    """A cold, scenario-specific exact LRU cache with explicit work accounting.

    ``misses`` counts actual decoder invocations, including failed ones.
    ``augmentations`` counts solver augmentations reported by those calls only;
    cache hits never add solver work. Failures are never stored. The distinct
    vector set is an accounting set, not an alternative result cache.
    """

    def __init__(self, scenario: Scenario, max_entries: int = CACHE_ENTRY_LIMIT):
        if not isinstance(scenario, Scenario):
            raise ValidationError("DecoderCache requires a parsed V3 Scenario")
        if type(max_entries) is not int or not 1 <= max_entries <= CACHE_ENTRY_LIMIT:
            raise ValidationError(f"cache max_entries must be an integer from 1 to {CACHE_ENTRY_LIMIT}")
        self._scenario = scenario
        self._scenario_fingerprint = scenario.fingerprint
        self._max_entries = max_entries
        self._entries: OrderedDict[tuple[str, tuple[int, ...]], DecodeResult] = OrderedDict()
        self._seen: set[tuple[int, ...]] = set()
        self._requests = self._hits = self._misses = self._evictions = 0
        self._augmentations = self._failures = 0
        self._verified_essential: DecodeResult | None = None

    @property
    def scenario(self) -> Scenario:
        return self._scenario

    @property
    def scenario_fingerprint(self) -> str:
        return self._scenario_fingerprint

    @property
    def max_entries(self) -> int:
        return self._max_entries

    def evaluate(self, units: Sequence[int]) -> DecodeResult:
        vector = _vector(self.scenario, units, bounded=True)
        if self.scenario.remaining_days == 0:
            raise ValidationError("completed cycles have no new allocation")
        key = (self.scenario_fingerprint, vector)
        self._requests += 1
        self._seen.add(vector)
        if key in self._entries:
            self._hits += 1
            self._entries.move_to_end(key)
            return self._entries[key]
        self._misses += 1
        try:
            result = decode(self.scenario, dict(zip(
                (activity.activity_id for activity in self.scenario.activities), vector)))
            if not isinstance(result, DecodeResult):
                raise VerificationError("decoder did not return a DecodeResult")
            if result.status not in {"FEASIBLE", "AGGREGATE_PHYSICAL_INFEASIBLE", "COMPUTATION_FAILURE"}:
                raise VerificationError("decoder returned an unknown status")
            if result.augmentations is not None:
                if type(result.augmentations) is not int or result.augmentations < 0:
                    raise VerificationError("decoder returned invalid augmentation accounting")
                self._augmentations += result.augmentations
        except Exception as exc:
            result = DecodeResult("COMPUTATION_FAILURE", sum(vector), None,
                                  error=f"{type(exc).__name__}: {exc}")
        if result.status == "COMPUTATION_FAILURE":
            self._failures += 1
            return result
        self._entries[key] = result
        if len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
            self._evictions += 1
        return result

    def stats(self) -> CacheStats:
        return CacheStats(self._requests, self._hits, self._misses, self._evictions,
                          len(self._entries), len(self._seen), self._augmentations,
                          self._failures)


@dataclass(frozen=True)
class RepairStep:
    reason: str
    activity_id: str
    before_units: int
    after_units: int
    hafi_loss: Fraction
    guaranteed_saving_kwh: Fraction | None


@dataclass(frozen=True)
class RepairResult:
    status: str
    raw_units: tuple[int, ...]
    clipped_units: tuple[int, ...]
    final_units: tuple[int, ...]
    decoded: DecodeResult | None
    initial_status: str | None
    initial_budget_violation: bool | None
    clipped_genes: int
    steps: tuple[RepairStep, ...]
    error: str | None = None


def _certify_essential(scenario: Scenario, cache: DecoderCache, essential: DecodeResult) -> None:
    if cache._verified_essential is essential:
        return
    if essential.status != "FEASIBLE" or essential.within_budget is not True:
        raise VerificationError("repair requires a physically feasible, affordable essential witness")
    totals = {activity.activity_id: activity.essential_units for activity in scenario.activities}
    allocation = dict(essential.allocation_units)
    if len(allocation) != len(essential.allocation_units):
        raise VerificationError("essential witness has duplicate method IDs")
    metrics = verify_allocation(scenario, totals, allocation)
    if (essential.requested_units != sum(totals.values()) or
            essential.delivered_units != sum(totals.values()) or
            essential.total_energy_kwh != metrics.total_energy_kwh or
            essential.adjustable_energy_kwh != metrics.adjustable_energy_kwh or
            essential.hafi != metrics.hafi or essential.hafi_floor != metrics.hafi_floor or
            essential.projected_cost_php != metrics.projected_cost_php or
            essential.within_budget != metrics.within_budget or
            essential.appliance_units != metrics.appliance_units):
        raise VerificationError("essential witness does not match the scenario's minimum allocation")
    cache._verified_essential = essential


def repair(scenario: Scenario, proposed_units: Sequence[int], cache: DecoderCache,
           essential_result: DecodeResult) -> RepairResult:
    """Clip then delete optional interval units until physical and financial feasibility.

    Physical deletions use the failed cut. Budget deletions minimize exact
    HAFI-loss / guaranteed-direct-saving; the saving is not a marginal-cost
    estimate. A zero-saving deletion can release a shared resource for another
    activity. Every iteration deletes one optional unit, proving termination.
    """
    if not isinstance(scenario, Scenario):
        raise ValidationError("repair requires a parsed V3 Scenario")
    if not isinstance(cache, DecoderCache):
        raise ValidationError("repair requires a DecoderCache")
    if cache.scenario is not scenario and cache.scenario_fingerprint != scenario.fingerprint:
        raise ValidationError("repair cannot use a cache for a different normalized scenario")
    if scenario.remaining_days == 0 or not scenario.activities:
        raise ValidationError("repair requires an active scenario with adjustable activities")
    if not isinstance(essential_result, DecodeResult):
        raise ValidationError("repair requires an essential DecodeResult")
    raw = _vector(scenario, proposed_units, bounded=False)
    clipped = tuple(min(activity.target_units, max(activity.essential_units, value))
                    for activity, value in zip(scenario.activities, raw))
    current = list(clipped)
    clipped_genes = sum(value != bounded for value, bounded in zip(raw, clipped))
    initial_status = None
    initial_budget_violation = None
    steps: list[RepairStep] = []
    result = None
    n = len(scenario.activities)
    losses = tuple(Fraction(1, n * activity.target_units) for activity in scenario.activities)
    limit = sum(value - activity.essential_units
                for value, activity in zip(clipped, scenario.activities))
    try:
        _certify_essential(scenario, cache, essential_result)
        for iteration in range(limit + 1):
            result = cache.evaluate(tuple(current))
            if iteration == 0:
                initial_status = result.status
                initial_budget_violation = (not result.within_budget
                                            if result.status == "FEASIBLE" else None)
            if result.status == "COMPUTATION_FAILURE":
                raise VerificationError(result.error or "decoder computation failure")
            optional = [index for index, activity in enumerate(scenario.activities)
                        if current[index] > activity.essential_units]
            saving = None
            if result.status == "AGGREGATE_PHYSICAL_INFEASIBLE":
                if result.certificate is None:
                    raise VerificationError("physical failure is missing its capacity certificate")
                affected = set(result.certificate.affected_activity_ids)
                candidates = [index for index in optional
                              if scenario.activities[index].activity_id in affected]
                if not candidates:
                    raise VerificationError("failed physical cut has no optional activity to repair")
                chosen = min(candidates, key=lambda i: (losses[i], scenario.activities[i].activity_id))
                reason = "physical"
            elif result.status == "FEASIBLE":
                if result.projected_cost_php is None or result.within_budget is None:
                    raise VerificationError("feasible decoder result is missing financial fields")
                affordable = result.projected_cost_php <= scenario.budget_php
                if result.within_budget != affordable:
                    raise VerificationError("decoder affordability flag disagrees with exact cost")
                if affordable:
                    return RepairResult("FEASIBLE", raw, clipped, tuple(current), result,
                                        initial_status, initial_budget_violation, clipped_genes,
                                        tuple(steps))
                if not optional:
                    raise VerificationError("over-budget essential vector contradicts the certified witness")
                allocated = dict(result.allocation_units)
                positive_savings = {}
                for index in optional:
                    activity_id = scenario.activities[index].activity_id
                    q = max((method.unit_energy_kwh for method in scenario.methods
                             if method.activity_id == activity_id and
                             allocated.get(method.method_id, 0) > 0), default=Fraction(0))
                    if q > 0:
                        positive_savings[index] = q
                if positive_savings:
                    chosen = min(positive_savings, key=lambda i: (
                        losses[i] / positive_savings[i], scenario.activities[i].activity_id))
                    saving = positive_savings[chosen]
                    reason = "budget"
                else:
                    chosen = min(optional, key=lambda i: (losses[i], scenario.activities[i].activity_id))
                    saving = Fraction(0)
                    reason = "zero_saving"
            else:
                raise VerificationError("repair received an unsupported decoder status")
            before = current[chosen]
            current[chosen] -= 1
            if current[chosen] < scenario.activities[chosen].essential_units:
                raise VerificationError("repair attempted to delete an essential interval unit")
            steps.append(RepairStep(reason, scenario.activities[chosen].activity_id,
                                    before, current[chosen], losses[chosen], saving))
        raise VerificationError("repair exceeded its optional-duration termination bound")
    except Exception as exc:
        return RepairResult("COMPUTATION_FAILURE", raw, clipped, tuple(current), result,
                            initial_status, initial_budget_violation, clipped_genes,
                            tuple(steps), f"{type(exc).__name__}: {exc}")
