# Version 3 algorithm and processing specification

**Phase 4.4 algorithm specification.** The V3 decoder and GA were implemented in [Step 1](STEP1_AUDIT.md) and [Step 2](STEP2_AUDIT.md). See [MODEL.md](MODEL.md) for the definitions and proofs and [EXPERIMENTAL_PROTOCOL.md](EXPERIMENTAL_PROTOCOL.md) for the study design.

## 1. Representation decision

The chromosome is `z=(z_1,...,z_n)`, with integer half-hour totals `l_i <= z_i <= t_i`. A minimum-energy flow decoder returns the corresponding method allocation `y_ij`, not just a scalar score. The fitness is the exact pair `(V(z), -f(z))` for affordable decoded candidates.

| Design | Consequence | Decision |
|---|---|---|
| One gene per method allocation | Evolution changes appliance assignments directly; crossover can break activity minimums and several resource limits. A coupled shifting/repair procedure is needed. | Retain as a documented alternative, not a second implementation requirement. |
| One gene per activity total plus exact flow decoding | Method assignment is optimized conditionally; the selected model's best HAFI/energy pair is preserved, and the same decoder certifies essentials. | Primary V3 design. |

This is GA with an exact problem-specific decoder. The GA chooses durations; the decoder supplies cheapest approved appliance assignments for those durations. Decoder quality is not evolutionary improvement. Do not infer that GA is necessary or that its final answer is globally optimal.

## 2. Data transformations

| Processing step | Input | Transformation | Output |
|---|---|---|---|
| Validate and normalize | Budget, incurred cost, days, rate; activities; inventory; approved methods; fixed/committed loads | Validate finite values, units, unique IDs and references; separate load categories; resolve resource reservations; reject unsupported fields | Versioned normalized scenario with provenance |
| Construct discrete model | Normalized scenario | Convert durations to exact half-hour integers, powers to rational kWh per half-hour, and net device availability to capacity counts | `l,t,u,c`, method-resource graph, baseline energy, total allowance |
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

- `FEASIBLE`: integral method matrix, exact energy, delivered flow, and an optional auditable residual-network summary.
- `AGGREGATE_PHYSICAL_INFEASIBLE`: requested/delivered flow, minimum-cut edges/capacities, and the affected source-side activities.
- `COMPUTATION_FAILURE`: an error or violated solver invariant. It must never be relabeled as infeasibility.

The implementation plan is a small deterministic minimum-cost maximum-flow routine with integer capacities and exactly scaled integer costs, residual reverse edges, and shortest augmenting paths. Bellman–Ford is a suitable initial shortest-path routine because residual reverse costs can be negative. It is an implementation choice to validate and time, not an asserted performance advantage. Sorted stable IDs and fixed edge traversal order make exact ties repeatable. Partial flow cannot be presented as a fulfilled requested vector. Validate the routine independently against direct method enumeration before trusting its diagnostics.

Cache only within the complete normalized scenario and total vector. A change in approvals, powers, capacities, fixed loads, budget state or model version creates a different scenario key. Separate experimental arms start with separate caches; report cache hits, misses and actual work. Declare a 10,000-entry cap with deterministic least-recently-used eviction per run. This is a fixed core implementation setting, not a measured memory guarantee.

## 4. Repair procedure and termination

Repair begins only after `l` is certified physically feasible and affordable. Let `g_i=1/(n t_i)` be the exact HAFI lost by deleting one half-hour.

```text
REPAIR(z):
    clip integer z to [l, t]
    repeat:
        result = decode(scenario, z)
        if decoder failed: return COMPUTATION_FAILURE
        if physically infeasible:
            S = activity nodes on the source side of the minimum cut
            candidates = {i in S: z_i > l_i}
            choose i with smallest g_i, then stable activity ID
        else if exact projected cost <= budget:
            return z, decoded method allocation
        else:
            for each optional activity i (z_i > l_i):
                q_i = largest P_ij/2000 among its positively allocated methods
            if any q_i > 0:
                among optional activities with q_i > 0,
                    choose i with smallest g_i/q_i, then stable activity ID
            else:
                choose optional i with smallest g_i, then stable activity ID
        if no required candidate exists: return COMPUTATION_FAILURE
        z_i = z_i - 1
```

**Physical repair.** For a failing cut, let `S` be its source-side activities and `K` the capacity of its non-source crossing edges. Failure implies `sum_S z_i > K`; feasibility of `l` implies `sum_S l_i <= K`. Therefore at least one activity in `S` has optional duration. This argument uses actual cut edges, including method caps.

**Budget repair.** If a decoded activity uses a positive-flow method costing `q_i` per half-hour, removing that allocated half-hour gives a feasible witness for `z-e_i`. Reoptimizing cannot cost more than that witness, so `f(z-e_i) <= f(z)-q_i`. Thus `q_i` is a guaranteed direct saving, not necessarily the true marginal saving after reassignment. Removing a zero-energy optional method can still release capacity and enable savings elsewhere, hence the explicit zero-saving fallback.

**Termination.** Each deletion reduces the nonnegative integer `sum_i(z_i-l_i)` by one. The process must reach an affordable decoded vector no later than `l`, with at most that many deletions and one more decoder call. This proves feasibility restoration, not that repair finds the best HAFI or avoids biased search. A logged emergency return of the essential seed may be useful as a fallback in a later app, but must be marked a computation failure, not silently counted as a successful GA run. Normal repair legitimately reaching `l` is different.

## 5. Fixed primary GA settings

Settings retain the V2 operator choices where the new representation allows it. They are initial methodological choices, not experimentally tuned V3 optima.

| Item | Specification |
|---|---|
| Population | 50: certified essential vector, repaired target vector, 48 independently sampled bounded integer vectors followed by repair |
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

## 6. Attribution and output fields

Preserve the essential seed, repaired-target result, each initial candidate, initial best, final best, generation of first final-best attainment, and the exact objective whenever a reference is available. Log physically infeasible proposals, budget violations before repair, deletions by reason, fallback/errors, distinct vectors, decoder calls, cache hits and total wall time including preprocessing. The matched no-evolution control uses the same initial population, decoder, repair and number of proposals, replacing offspring generation with independent bounded samples.

Every final record needs scenario/model/schema version, original inputs, normalized input hash, source commit, seed roles, settings, allocation in half-hours and hours, exact HAFI/energy/cost, display values, essential floor, precheck evidence, validation outcome and elapsed computation. Exact values may be serialized as numerator/denominator pairs; do not reconstruct them from rounded displays.

A small-instance exact reference verifies the full lexicographic pair. If GA matches only HAFI but uses more energy than the global minimum among maximum-HAFI totals, report that distinction. A complete flow decoding is exact conditional on its totals, not proof that those totals are globally best.

## 7. Implementation boundary and acceptance

Future code should live in a separate V3 package and output directory. The frozen `run_ga_study_v2.py`, historical verifiers/results, existing V2 API and saved records remain separately identifiable. Integrate an appliance inventory interface only after the V3 validator, decoder, GA and record-version behavior pass their checks. A document describing this design does not add appliance controls to the running app.

First acceptance gate: every tiny independent reference agrees, every returned allocation passes the independent evaluator, and every precheck verdict is correctly classified. Next, run the declared core comparisons. For local usability, declare a **5-second total planning target per core call** on the recorded machine; include preprocessing, repair and decoding, exclude UI rendering. This is an engineering target, not a published empirical threshold or a hidden optimization timeout. Record all overruns and failures; do not discard them or change research effort limits to make the target pass.

If flow dominates runtime or GA adds little beyond initialization/repair, report that result and revise implementation decisions transparently. No extra complexity should be introduced merely to create a favorable GA result.
