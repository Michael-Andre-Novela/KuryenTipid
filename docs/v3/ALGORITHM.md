# Version 3 algorithm and processing specification

**Phase 4.4 algorithm specification; implementation-aligned clarification, 17 December 2026.** The V3 decoder and GA were implemented in [Step 1](STEP1_AUDIT.md) and [Step 2](STEP2_AUDIT.md). See [MODEL.md](MODEL.md) for the definitions and proofs and [EXPERIMENTAL_PROTOCOL.md](EXPERIMENTAL_PROTOCOL.md) for the study design.

## 1. Representation decision

The chosen interval `Delta` is 0.5 hours for the core and sequential experiments and either 0.5 or 0.25 hours for interval sensitivity. The chromosome is `z=(z_1,...,z_n)`, with integer interval totals `l_i <= z_i <= t_i`. A minimum-energy flow decoder returns the corresponding method allocation `y_ij`, not just a scalar score. The fitness is the exact pair `(V(z), -f(z))` for affordable decoded candidates.

| Design | Consequence | Decision |
|---|---|---|
| One gene per method allocation | Evolution changes appliance assignments directly; crossover can break activity minimums and several resource limits. A coupled shifting/repair procedure is needed. | Retain as a documented alternative, not a second implementation requirement. |
| One gene per activity total plus exact flow decoding | Method assignment is optimized conditionally; the selected model's best HAFI/energy pair is preserved, and the same decoder certifies essentials. | Primary V3 design. |

This is GA with an exact problem-specific decoder. The GA chooses durations; the decoder supplies cheapest approved appliance assignments for those durations. Decoder quality is not evolutionary improvement. Do not infer that GA is necessary or that its final answer is globally optimal.

## 2. Data transformations

| Processing step | Input | Transformation | Output |
|---|---|---|---|
| Validate and normalize | Budget, incurred cost, days, rate; activities; inventory; approved methods; fixed/committed loads | Validate finite values, units, unique IDs and references; separate load categories; resolve resource reservations; reject unsupported fields | Versioned normalized scenario with provenance |
| Construct discrete model | Normalized scenario | Convert durations to exact interval counts, powers to rational kWh per interval, and net device availability to capacity counts | `l,t,u,c`, method-resource graph, baseline energy, total allowance |
| Essential precheck | Graph and `z=l` | Exact maximum/minimum-cost flow; compute minimum energy and projected essential expense | Physical failure certificate, financial shortfall, or verified essential seed |
| Initialize | Seed, target vector, integer bounds, RNG seed | Repair desired vector and random total vectors; retain before/after values | 50 feasible initial candidates and initial-best record |
| Evolve | Feasible population | Tournament selection, uniform crossover, integer mutation, decoding/repair, elitism | Feasible generations and contribution/work logs |
| Verify independently | Selected totals and decoded method matrix | Recompute bounds, approvals, shared capacity, HAFI, energy and projected cost without using the optimizer's evaluation function | Verified result or computation failure |
| Explain and record | Verified result, precheck, trace | Convert counts to hours and format money for display; retain exact values in audit data | Activity/appliance plan, floor, costs, provenance, metrics and diagnostics |
| Update remaining cycle | Prior result and newly observed financial state | Record past expense once, update prospective rate/days/current inputs, repeat precheck and planning | Continuation comparison and new versioned plan |

An example input distinction matters: `laptop` is one inventory resource, while `laptop_for_study` and `laptop_for_entertainment` are two methods referencing it. They do not create two laptops. Fixed-load labels do not earn HAFI. Committed cycles need their own energy and reserved-capacity accounting; no automatic inference from a device's name is allowed.

For `D=0`, return a completed-cycle ledger comparison without requiring a planning rate or invoking GA. For an empty adjustable set with positive `D`, calculate baseline-only affordability and mark HAFI not applicable. Other invalid planning inputs fail validation before allowance calculation.

## 3. Exact decoder contract

`decode(scenario, z)` returns one of:

- `FEASIBLE`: integral method matrix, exact energy, delivered flow, and exact affordability flag; internal checks verify flow capacity, conservation, cost and residual optimality.
- `AGGREGATE_PHYSICAL_INFEASIBLE`: requested/delivered flow, minimum-cut edges/capacities, and the affected source-side activities.
- `COMPUTATION_FAILURE`: an error or violated solver invariant. It must never be relabeled as infeasibility.

The implemented decoder uses a deterministic minimum-cost maximum-flow routine with integer capacities, integer costs scaled by the least common multiple of their rational denominators, residual reverse edges, and successive shortest augmenting paths. Bellman–Ford permits negative-cost residual reverse edges. This is a problem-specific implementation choice, not an asserted performance advantage. Sorted stable IDs and fixed edge traversal order make exact ties repeatable. Partial flow cannot be presented as a fulfilled requested vector. The independent tiny reference checks and step-3 mathematical verification compare decoded results with directly enumerated allocations.

Cache only within the complete normalized scenario and total vector. A change in approvals, powers, capacities, fixed loads, budget state or model version creates a different scenario key. Separate experimental arms start with separate caches; report cache hits, misses and actual work. The implemented cache has a 10,000-entry cap with deterministic least-recently-used eviction per run. This is a fixed core implementation setting, not a measured memory guarantee.

## 4. Repair procedure and termination

Repair begins only after `l` is certified physically feasible and affordable. Let `g_i=1/(n t_i)` be the exact HAFI lost by deleting one interval.

```text
REPAIR(z):
    clip integer z to [l, t]
    repeat:
        result = cached_decode(scenario, z)
        if decoder failed: return COMPUTATION_FAILURE
        if physically infeasible:
            S = activity nodes on the source side of the minimum cut
            candidates = {i in S: z_i > l_i}
            if candidates is empty: return COMPUTATION_FAILURE
            choose i with smallest g_i, then stable activity ID
        else if exact projected cost <= budget:
            return z, decoded method allocation
        else:
            for each optional activity i (z_i > l_i):
                q_i = largest P_ij Delta/1000 among its positively allocated methods (0 if none)
            if any q_i > 0:
                among optional activities with q_i > 0,
                    choose i with smallest g_i/q_i, then stable activity ID
            else:
                choose optional i with smallest g_i, then stable activity ID
        if no required candidate exists: return COMPUTATION_FAILURE
        z_i = z_i - 1
```

**Physical repair.** For a failing cut, let `S` be its source-side activities and `K` the capacity of its non-source crossing edges. Failure implies `sum_S z_i > K`; feasibility of `l` implies `sum_S l_i <= K`. Therefore at least one activity in `S` has optional duration. This argument uses actual cut edges, including method caps.

**Budget repair.** If a decoded activity uses a positive-flow method costing `q_i` per interval, removing that allocated interval gives a feasible witness for `z-e_i`. Reoptimizing cannot cost more than that witness, so `f(z-e_i) <= f(z)-q_i`. Thus `q_i` is a guaranteed direct saving, not necessarily the true marginal saving after reassignment. Removing a zero-energy optional method can still release capacity and enable savings elsewhere, hence the explicit zero-saving fallback.

**Termination.** Each deletion reduces the nonnegative integer `sum_i(z_i-l_i)` by one. The process must reach an affordable decoded vector no later than `l`, with at most that many deletions and one additional decoder request. This proves feasibility restoration, not that repair finds the best HAFI or avoids biased search. A logged emergency return of the essential seed may be useful as a fallback in a later app, but must be marked a computation failure, not silently counted as a successful GA run. Normal repair legitimately reaching `l` is different.

## 5. Fixed primary GA settings

Settings retain the V2 operator choices where the new representation allows it. They are initial methodological choices, not experimentally tuned V3 optima.

| Item | Specification |
|---|---|
| Population | 50: evaluated essential vector, repaired target vector, 48 independently sampled bounded integer vectors followed by repair |
| Selection | Tournament of 3, sampled with replacement; maximize exact `(V,-E)` |
| Crossover | Uniform per activity gene, each of two parents chosen with probability 0.5; one child per proposal |
| Mutation | Independently for each gene with probability 0.18, add one uniformly selected step from `{-2,-1,+1,+2}`, then repair |
| Elitism | Best 2 verified candidates copied to the next generation |
| Termination | 100 generations, 48 offspring each: 4,800 post-initialization proposals; no unreported early stopping |
| Core seeds | 0–29; separate deterministic RNG streams for initialization and each experimental arm |
| Duplicate candidates | Allowed; count them and cache hits, rather than silently changing the proposal budget |
| Ties | Exact equality of fitness; deterministic ID/lexicographic ordering for retained equal candidates, first drawn winner for an equal tournament |
| Output | Best verified individual, decoded allocation, diagnostics and trace |

The tie ordering is a reproducibility convention, not an added welfare or stability objective. Each generation retains feasible elites, so best fitness cannot worsen. Selection and crossover favor promising totals; mutation supplies new totals. None of these operations supplies a global optimality certificate.

### Complete planner pseudocode

```text
PLAN(raw_scenario, master_seed):
    validate and normalize the scenario
    precheck = exact essential check (handles completed / baseline-only cases)
    if precheck is not an active feasible result: return its diagnostic
    l, t = essential and target counts
    certified = (l, precheck allocation)
    if l == t: independently verify and return certified
    create a cold run-local decoder cache
    init_rng, ga_rng = separate deterministic streams(master_seed)
    P = [REPAIR(l), REPAIR(t)]
    append REPAIR(independently sampled integer vector) 48 times using init_rng
    record repaired target, initial population and initial best
    for generation = 1..100:
        Q = 2 best candidates from P
        repeat 48 times:
            select two independent size-3 tournaments from P with replacement
            keep first drawn winner on exact fitness ties
            copy each gene independently from either parent with probability 1/2
            mutate each gene independently with probability 9/50
            each mutation adds a uniform step from {-2,-1,1,2}
            Q.append(REPAIR(child))
        P = Q
        record best fitness, proposals, repair, cache and work statistics
    verify best(P) independently; return only a verified feasible result
    on repair, decoder or verification error: return COMPUTATION_FAILURE
```

The first initial evaluation uses the cold cache; the precheck witness is retained for certification but is not silently inserted into that cache. Exact fitness is the pair `(V, -f)`; retained ties are ordered by ascending duration tuple then method-allocation tuple in stable identifier order. The two random streams derive integer seeds from SHA-256 of `kuryentipid.v3.rng/1|<master seed>|<role>` using roles `initialization` and `ga`. The matched control uses `random` as its search role, samples bounded vectors instead of selecting/crossing/mutating parents, and starts with identical initialization. It is an internal operator-contribution control, not a separate proposed energy optimizer. No exact-reference optimum enters initialization or search. Full primary runs process 50 initial proposals and 4,800 post-initial proposals.

## 6. Attribution and output fields

Preserve the essential seed, repaired-target result, each initial candidate, initial best, final best, generation of first final-best attainment, and the exact objective whenever a reference is available. Log physically infeasible proposals, budget violations before repair, deletions by reason, fallback/errors, distinct vectors, decoder calls, cache hits and total wall time including preprocessing. The matched no-evolution control uses the same initial population, decoder, repair and number of proposals, replacing offspring generation with independent bounded samples.

Every final record needs scenario/model/schema version, original inputs, normalized input hash, source commit, seed roles, settings, allocation in integer interval counts and hours, exact HAFI/energy/cost, display values, essential floor, precheck evidence, validation outcome and elapsed computation. Exact values may be serialized as numerator/denominator pairs; do not reconstruct them from rounded displays.

A small-instance exact reference verifies the full lexicographic pair. If GA matches only HAFI but uses more energy than the global minimum among maximum-HAFI totals, report that distinction. A complete flow decoding is exact conditional on its totals, not proof that those totals are globally best.

## 7. Adaptive checkpoint policy

The core sequential simulation performs its essential precheck at days 0, 10 and 20 for all policies after applying the observed rate and any new disjoint expense to that policy's incurred ledger. When essentials are infeasible, stop the trace with the appropriate diagnostic; computation failure is an error. The static policy plans only at day 0, the one-update policy at days 0 and 10, and the repeated policy at all three checkpoints. At a planning checkpoint, run the same verified GA planner on the updated scenario and seed (identical scenario/seed results may be reused as recorded by the sequential runner). Otherwise retain the preceding executable allocation and record its projected breach if any. Charge the next ten simulated days to that policy's own ledger. There is no lookahead and no parameter adaptation; an experimental static continuation may exceed budget and is not an affordable recommendation. The separate laptop-outage diagnostic halts on physical infeasibility. See [MODEL.md](MODEL.md) for the daily ledger equation and [STEP4_RESULTS.md](STEP4_RESULTS.md) for the frozen experiment.

## 8. Implementation boundary and acceptance

V3 code lives in a separate package and output directory. The frozen `run_ga_study_v2.py`, historical verifiers/results, existing V2 API and saved records remain separately identifiable. Integrate an appliance inventory interface only after the V3 validator, decoder, GA and record-version behavior pass their checks. A document describing this design does not add appliance controls to the running app.

First acceptance gate: every tiny independent reference agrees, every returned allocation passes the independent evaluator, and every precheck verdict is correctly classified. Next, run the declared core comparisons. For local usability, declare a **5-second total planning target per core call** on the recorded machine; include preprocessing, repair and decoding, exclude UI rendering. This is an engineering target, not a published empirical threshold or a hidden optimization timeout. Record all overruns and failures; do not discard them or change research effort limits to make the target pass.

If flow dominates runtime or GA adds little beyond initialization/repair, report that result and revise implementation decisions transparently. No extra complexity should be introduced merely to create a favorable GA result.

The read-only [methodology verification](GA_METHODOLOGY_VERIFICATION.json) independently enumerates small fixture method matrices and replays the primary operator, repair, retention and cache-accounting traces. It does not rerun or modify the archived research experiments.
