"""Auditable V3 genetic search and its matched no-evolution control.

Activity totals are evolved; exact appliance assignment belongs to the decoder.
No exact optimum is read or injected. The default proposal budget is fixed,
including when initialization already contains the eventual best fitness.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import random
from time import perf_counter

from .decoder import DecodeResult, PrecheckResult, precheck
from .model import Scenario, ValidationError
from .search_support import CacheStats, DecoderCache, RepairResult, RepairStep, repair
from .verify import VerificationError, verify_allocation


SEARCH_VERSION = "kuryentipid.v3.search/1"
RNG_VERSION = "kuryentipid.v3.rng/1"


@dataclass(frozen=True)
class SearchSettings:
    population_size: int = 50
    generations: int = 100
    elite_count: int = 2
    tournament_size: int = 3
    mutation_probability: Fraction = Fraction(9, 50)
    cache_capacity: int = 10_000

    def __post_init__(self):
        for name in ("population_size", "generations", "elite_count",
                     "tournament_size", "cache_capacity"):
            if type(getattr(self, name)) is not int:
                raise ValidationError(f"settings.{name} must be an integer")
        if self.population_size < 2:
            raise ValidationError("population_size must hold the essential and target seeds")
        if self.generations < 0:
            raise ValidationError("generations must be nonnegative")
        if not 1 <= self.elite_count < self.population_size:
            raise ValidationError("elite_count must be positive and smaller than population_size")
        if self.tournament_size < 1:
            raise ValidationError("tournament_size must be positive")
        if not isinstance(self.mutation_probability, Fraction) or not 0 <= self.mutation_probability <= 1:
            raise ValidationError("mutation_probability must be an exact Fraction from zero to one")
        if not 1 <= self.cache_capacity <= 10_000:
            raise ValidationError("cache_capacity must be from 1 to 10000")

    @property
    def proposal_budget(self) -> int:
        return self.generations * (self.population_size - self.elite_count)


@dataclass(frozen=True)
class SeedRoles:
    version: str
    root_seed: int
    initialization_seed: int
    search_seed: int
    search_role: str


def _derived_seed(seed: int, role: str) -> int:
    payload = f"{RNG_VERSION}|{seed}|{role}".encode("ascii")
    return int.from_bytes(hashlib.sha256(payload).digest(), "big")


@dataclass(frozen=True)
class Candidate:
    units: tuple[int, ...]
    decoded: DecodeResult

    @property
    def fitness(self) -> tuple[Fraction, Fraction]:
        if self.decoded.hafi is None or self.decoded.total_energy_kwh is None:
            raise VerificationError("candidate is missing exact objective values")
        return self.decoded.hafi, -self.decoded.total_energy_kwh


@dataclass(frozen=True)
class InitialRecord:
    index: int
    origin: str
    repair: RepairResult
    candidate: Candidate | None


@dataclass(frozen=True)
class ProposalRecord:
    index: int
    generation: int
    origin: str
    raw_units: tuple[int, ...]
    clipped_units: tuple[int, ...]
    repaired_units: tuple[int, ...]
    initial_status: str | None
    initial_budget_violation: bool | None
    clipped_genes: int
    steps: tuple[RepairStep, ...]
    final_fitness: tuple[Fraction, Fraction] | None
    parents_units: tuple[tuple[int, ...], ...]
    error: str | None


@dataclass(frozen=True)
class GenerationRecord:
    generation: int
    best: Candidate
    proposals_completed: int
    cumulative_proposals: int
    distinct_population: int
    cache_stats: CacheStats


@dataclass(frozen=True)
class ProposalCounts:
    attempted: int
    completed: int
    physical_proposals: int
    budget_proposals: int
    clipped_proposals: int
    physical_deletions: int
    budget_deletions: int
    zero_saving_deletions: int
    distinct_raw_vectors: int
    distinct_clipped_vectors: int
    distinct_final_vectors: int
    duplicate_final_candidates: int
    failures: int


class _Counter:
    def __init__(self):
        self.attempted = self.completed = self.physical_proposals = 0
        self.budget_proposals = self.clipped_proposals = 0
        self.physical_deletions = self.budget_deletions = self.zero_saving_deletions = 0
        self.failures = 0
        self.raw = set()
        self.clipped = set()
        self.final = set()

    def add(self, result: RepairResult):
        self.attempted += 1
        self.raw.add(result.raw_units)
        self.clipped.add(result.clipped_units)
        self.physical_proposals += result.initial_status == "AGGREGATE_PHYSICAL_INFEASIBLE"
        self.budget_proposals += result.initial_budget_violation is True
        self.clipped_proposals += result.clipped_genes > 0
        self.physical_deletions += sum(s.reason == "physical" for s in result.steps)
        self.budget_deletions += sum(s.reason == "budget" for s in result.steps)
        self.zero_saving_deletions += sum(s.reason == "zero_saving" for s in result.steps)
        if result.status == "FEASIBLE":
            self.completed += 1
            self.final.add(result.final_units)
        else:
            self.failures += 1

    def snapshot(self) -> ProposalCounts:
        return ProposalCounts(
            self.attempted, self.completed, self.physical_proposals,
            self.budget_proposals, self.clipped_proposals, self.physical_deletions,
            self.budget_deletions, self.zero_saving_deletions, len(self.raw),
            len(self.clipped), len(self.final), self.completed - len(self.final), self.failures,
        )


@dataclass(frozen=True)
class SearchWork:
    initial: ProposalCounts
    search: ProposalCounts
    cache: CacheStats
    precheck_decoder_calls: int
    precheck_augmentations: int
    final_verifications: int
    configured_proposal_budget: int
    elapsed_seconds: float
    precheck_seconds: float


@dataclass(frozen=True)
class Attribution:
    repair_only_fitness: tuple[Fraction, Fraction] | None
    initial_best_fitness: tuple[Fraction, Fraction] | None
    final_fitness: tuple[Fraction, Fraction] | None
    hafi_gain_from_initial: Fraction | None
    energy_saving_at_equal_initial_hafi: Fraction | None
    search_improved_initial: bool | None
    first_final_best_generation: int | None


@dataclass(frozen=True)
class SearchResult:
    status: str
    arm: str
    seed: int
    activity_order: tuple[str, ...]
    settings: SearchSettings
    settings_profile: str
    seed_roles: SeedRoles
    precheck: PrecheckResult | None
    essential_seed: Candidate | None
    repaired_target: Candidate | None
    initial_population: tuple[Candidate, ...]
    initial_records: tuple[InitialRecord, ...]
    initial_best: Candidate | None
    final_best: Candidate | None
    generations: tuple[GenerationRecord, ...]
    proposals: tuple[ProposalRecord, ...]
    attribution: Attribution
    work: SearchWork
    validated: bool
    skipped_reason: str | None
    error: str | None


def _candidate(units: tuple[int, ...], decoded: DecodeResult | None) -> Candidate:
    if (decoded is None or decoded.status != "FEASIBLE" or decoded.within_budget is not True
            or decoded.hafi is None or decoded.total_energy_kwh is None
            or decoded.projected_cost_php is None):
        raise VerificationError("search candidate must have a complete affordable decode")
    return Candidate(units, decoded)


def _ranking(candidate: Candidate):
    # Ascending canonical order: best objective first, then lexical vector/matrix.
    # Equal-objective ordering is not an additional optimization objective.
    return (-candidate.fitness[0], -candidate.fitness[1], candidate.units,
            candidate.decoded.allocation_units)


def _tournament(population: list[Candidate], rng: random.Random, size: int) -> Candidate:
    winner = population[rng.randrange(len(population))]
    for _ in range(size - 1):
        candidate = population[rng.randrange(len(population))]
        if candidate.fitness > winner.fitness:
            winner = candidate
    return winner


def _offspring(population, rng, settings):
    first = _tournament(population, rng, settings.tournament_size)
    second = _tournament(population, rng, settings.tournament_size)
    values = [a if rng.randrange(2) == 0 else b for a, b in zip(first.units, second.units)]
    probability = settings.mutation_probability
    for index in range(len(values)):
        if rng.randrange(probability.denominator) < probability.numerator:
            values[index] += rng.choice((-2, -1, 1, 2))
    return tuple(values), (first.units, second.units)


def _sample(scenario: Scenario, rng: random.Random) -> tuple[int, ...]:
    return tuple(rng.randint(activity.essential_units, activity.target_units)
                 for activity in scenario.activities)


def _verify_final(scenario: Scenario, candidate: Candidate) -> None:
    totals = dict(zip((a.activity_id for a in scenario.activities), candidate.units))
    allocation = dict(candidate.decoded.allocation_units)
    if len(allocation) != len(candidate.decoded.allocation_units):
        raise VerificationError("selected allocation contains duplicate method IDs")
    metrics = verify_allocation(scenario, totals, allocation)
    decoded = candidate.decoded
    if (not metrics.within_budget or decoded.within_budget is not True or
            decoded.requested_units != sum(candidate.units) or
            decoded.delivered_units != sum(candidate.units) or
            decoded.total_energy_kwh != metrics.total_energy_kwh or
            decoded.adjustable_energy_kwh != metrics.adjustable_energy_kwh or
            decoded.hafi != metrics.hafi or decoded.hafi_floor != metrics.hafi_floor or
            decoded.projected_cost_php != metrics.projected_cost_php or
            decoded.appliance_units != metrics.appliance_units):
        raise VerificationError("selected allocation failed independent final arithmetic")


def run_search(scenario: Scenario, seed: int = 0, arm: str = "ga",
               settings: SearchSettings | None = None) -> SearchResult:
    """Run fixed-budget GA or matched independent proposals on one parsed scenario.

    Custom settings are labeled and intended for correctness tests/development;
    primary research settings are the defaults. Elapsed time includes precheck,
    initialization, repair, search and final verification, but raw-input parsing
    is outside this already-parsed API. The CLI records that broader duration.
    """
    started = perf_counter()
    if not isinstance(scenario, Scenario):
        raise ValidationError("run_search requires a parsed V3 Scenario")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValidationError("seed must be an unsigned 64-bit integer")
    if arm not in ("ga", "random"):
        raise ValidationError("arm must be 'ga' or 'random'")
    settings = SearchSettings() if settings is None else settings
    if not isinstance(settings, SearchSettings):
        raise ValidationError("settings must be SearchSettings")
    settings.__post_init__()
    order = tuple(activity.activity_id for activity in scenario.activities)
    role = "ga" if arm == "ga" else "random"
    seeds = SeedRoles(RNG_VERSION, seed, _derived_seed(seed, "initialization"),
                      _derived_seed(seed, role), role)
    initializer = random.Random(seeds.initialization_seed)
    search_rng = random.Random(seeds.search_seed)
    initial_counter, search_counter = _Counter(), _Counter()
    initial_records: list[InitialRecord] = []
    initial_population: tuple[Candidate, ...] = ()
    generations: list[GenerationRecord] = []
    proposals: list[ProposalRecord] = []
    checked = None
    essential = repaired_target = initial_best = None
    cache = None
    precheck_time = 0.0
    verifications = 0

    def finish(status, best=None, *, validated=False, skipped_reason=None, error=None):
        final_fitness = best.fitness if best is not None else None
        initial_fitness = initial_best.fitness if initial_best is not None else None
        if best is not None and initial_best is not None:
            gain = best.fitness[0] - initial_best.fitness[0]
            energy_saving = (best.fitness[1] - initial_best.fitness[1]
                             if best.fitness[0] == initial_best.fitness[0] else None)
            improved = best.fitness > initial_best.fitness
        else:
            gain = energy_saving = improved = None
        attained = next((row.generation for row in generations
                         if row.best.fitness == final_fitness), None)
        if best is not None and skipped_reason == "NO_DISCRETIONARY_DEMAND":
            attained = 0
        predecode = checked.decode_result if checked is not None else None
        work = SearchWork(
            initial_counter.snapshot(), search_counter.snapshot(),
            cache.stats() if cache is not None else CacheStats(0, 0, 0, 0, 0, 0, 0, 0),
            int(predecode is not None),
            (predecode.augmentations or 0) if predecode is not None else 0,
            verifications, settings.proposal_budget, perf_counter() - started, precheck_time,
        )
        return SearchResult(
            status, arm, seed, order, settings,
            "primary" if settings == SearchSettings() else "custom",
            seeds, checked, essential, repaired_target, initial_population,
            tuple(initial_records), initial_best, best, tuple(generations), tuple(proposals),
            Attribution(repaired_target.fitness if repaired_target else None, initial_fitness,
                        final_fitness, gain, energy_saving, improved, attained),
            work, validated, skipped_reason, error,
        )

    try:
        precheck_started = perf_counter()
        try:
            checked = precheck(scenario)
        finally:
            precheck_time = perf_counter() - precheck_started
        if checked.status != "FEASIBLE":
            return finish(checked.status, skipped_reason=checked.status, error=checked.error)
        minimum = tuple(activity.essential_units for activity in scenario.activities)
        target = tuple(activity.target_units for activity in scenario.activities)
        essential = _candidate(minimum, checked.decode_result)
        if minimum == target:
            verifications += 1
            _verify_final(scenario, essential)
            return finish("FEASIBLE", essential, validated=True,
                          skipped_reason="NO_DISCRETIONARY_DEMAND")

        # Each arm owns a cold cache. Precheck work is recorded separately; its
        # witness is not imported into the cache as uncounted search work.
        cache = DecoderCache(scenario, settings.cache_capacity)
        population: list[Candidate] = []
        for index in range(settings.population_size):
            if index == 0:
                raw, origin = minimum, "essential_seed"
            elif index == 1:
                raw, origin = target, "repaired_target"
            else:
                raw, origin = _sample(scenario, initializer), "random_initial"
            repaired = repair(scenario, raw, cache, essential.decoded)
            initial_counter.add(repaired)
            candidate = (_candidate(repaired.final_units, repaired.decoded)
                         if repaired.status == "FEASIBLE" else None)
            initial_records.append(InitialRecord(index, origin, repaired, candidate))
            if candidate is None:
                raise VerificationError(repaired.error or "initialization repair failed")
            population.append(candidate)
            if index == 1:
                repaired_target = candidate
        initial_population = tuple(population)
        initial_best = min(population, key=_ranking)
        generations.append(GenerationRecord(0, initial_best, 0, 0,
                           len({c.units for c in population}), cache.stats()))

        for generation in range(1, settings.generations + 1):
            next_population = sorted(population, key=_ranking)[:settings.elite_count]
            for _ in range(settings.population_size - settings.elite_count):
                if arm == "ga":
                    raw, parents = _offspring(population, search_rng, settings)
                    origin = "ga_offspring"
                else:
                    raw, parents = _sample(scenario, search_rng), ()
                    origin = "random_proposal"
                repaired = repair(scenario, raw, cache, essential.decoded)
                search_counter.add(repaired)
                candidate = (_candidate(repaired.final_units, repaired.decoded)
                             if repaired.status == "FEASIBLE" else None)
                proposals.append(ProposalRecord(
                    len(proposals), generation, origin, repaired.raw_units,
                    repaired.clipped_units, repaired.final_units, repaired.initial_status,
                    repaired.initial_budget_violation, repaired.clipped_genes, repaired.steps,
                    candidate.fitness if candidate else None, parents, repaired.error,
                ))
                if candidate is None:
                    raise VerificationError(repaired.error or "offspring repair failed")
                next_population.append(candidate)
            population = next_population
            best = min(population, key=_ranking)
            if best.fitness < generations[-1].best.fitness:
                raise VerificationError("elitism failed to preserve best fitness")
            generations.append(GenerationRecord(
                generation, best, settings.population_size - settings.elite_count,
                search_counter.completed, len({c.units for c in population}), cache.stats(),
            ))
        if search_counter.completed != settings.proposal_budget:
            raise VerificationError("completed proposal count does not match the declared budget")
        best = min(population, key=_ranking)
        verifications += 1
        _verify_final(scenario, best)
        return finish("FEASIBLE", best, validated=True)
    except Exception as exc:
        # Partial traces remain diagnostic. No unverified incumbent is returned
        # as final_best, and there is no silent essential-seed fallback.
        return finish("COMPUTATION_FAILURE", error=f"{type(exc).__name__}: {exc}")
