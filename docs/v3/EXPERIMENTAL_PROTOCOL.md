# Version 3 experimental protocol

**Phase 4.4 design, December 12, 2026. No Version 3 experiment has been executed.** This protocol specifies a bounded computational study. Inputs, exact references, and results will be generated in a later implementation phase; the [archived Version 2 experiments](../PHASE1_GAP_VALIDATION.md) remain separate evidence.

## 1. Questions and claim boundaries

The study asks whether approved alternative methods and shared appliance capacities change attainable activity fulfillment, whether the essential-feasibility diagnostic is correct, how much evolutionary search contributes beyond its decoder and repair, and what repeated recalculation achieves under financial changes. These questions operationalize the opportunity in the [literature and gap register](LITERATURE_AND_GAP.md). They do not assume the feature combination is unprecedented or GA is necessary.

| Question | Evidence required | Claim permitted after testing |
|---|---|---|
| Do alternatives help under shared capacity? | Matched restricted/extended models, exact references on small instances | Model benefit on the tested instances |
| Are essentials affordable and physically possible? | Independent constraint checks and tiny exhaustive references | Correct daily-aggregate verdict and monetary shortfall |
| Does evolution improve the result? | Initial best, repair-only, matched no-evolution search, final GA | Measured contribution of the implemented evolutionary operators |
| Does repeated updating help? | Matched financial events, continuation comparisons and cumulative ledgers | Simulated recovery and fulfillment/stability trade-offs |

No result establishes population representativeness, thermal comfort, actual bill savings, or general algorithm superiority. Seeds repeat a solver on synthetic instances; they are not additional households.

## 2. Inputs and frozen cases

Use the three archived household profiles as **parameter anchors**, preserving every activity target and minimum, fixed energy, initial PHP 12/kWh rate, and original method wattage/availability from [activity inputs](../../inputs/activity_methods.csv) and [household inputs](../../inputs/households.csv). Add **no physical devices**. Every adjustable device has quantity one. Committed-cycle energy is zero in this core experiment; H03's excluded laundry placeholder stays outside HAFI. New method approvals and shared capacities are synthetic assumptions, not observed household behavior.

Before stochastic runs, publish and hash a scenario manifest containing all numeric inputs, method approvals, physical-resource IDs, capacity-regime rules, baseline method choices and provenance. Distinguish sourced characteristics, adapted archived values, and invented experimental levels. A Philippine-context source cannot validate an exact wattage, minimum duration or approval choice that it did not measure. Select factors independently of which solver wins; retain unfavorable, tied and infeasible cases.

**Core matrix:** H01 remains unchanged as a no-sharing negative control at three budget levels. H02/H03 each use those three levels and two laptop-capacity regimes, giving **15 matched cases**. Add one approved laptop-to-entertainment method to H02 and H03 at 55 W, capped at the original entertainment target (3 and 4 hours/day respectively). Retain the usual television method and the laptop study method, including its original 10-hour method cap. Other original methods and caps remain unchanged.

| Profile | Tight budget (PHP) | Moderate (PHP) | Archived full-desired (PHP) | Laptop device capacity, loose / binding (hours/day) |
|---|---:|---:|---:|---|
| H01 | 253.45 | 310.46 | 395.21 | No laptop or shared-capacity factor |
| H02 | 643.41 | 732.38 | 864.65 | 11 / 6 |
| H03 | 906.77 | 1027.98 | 1208.16 | 11 / 5 |

Budget literals come from [archived scenarios](../../results/scenarios.csv), not from extended-model optima. The archived label `full_desired` need not imply attainability under a newly binding capacity. Loose laptop capacity equals combined study and entertainment targets: 8+3 hours for H02 and 7+4 for H03. Binding capacity equals essential study plus half its discretionary duration: 4+(8−4)/2=6 and 3+(7−3)/2=5. These are predeclared structural sensitivity levels. With no committed reservation, gross and residual laptop capacity coincide. Every other device receives its unchanged original method availability as aggregate capacity.

Each case has two models:

- **Restricted:** one predeclared approved method per activity, with all physical capacities enforced.
- **Extended:** the same inventory, targets, minimums, budget, rate and physical capacities, with additional predeclared approved methods enabled.

The restricted model disables only the new laptop-to-entertainment edge; both arms retain the same physical capacities and usual methods. H01's two labels have identical inputs. The extended feasible set contains the restricted set because only approval edges are added. Do not split activities or change HAFI's denominator. Infeasibility is reportable, not a reason to replace a case. Unchanged restricted loose-capacity cases may reproduce archived V2 optima; that agreement is a regression reference, not independent new household evidence.

This gives **30 model cells**, with an upper limit of **900 full GA runs** at seeds 0–29. Physically or financially infeasible cells receive exact diagnostics and no GA calls. Record planned cells, completed calls and skipped calls separately, including reused identical H01 controls.

## 3. Gate A: correctness before performance

First verify the input validator, energy accounting and essential min-cost-flow calculation. Hand-checkable fixtures cover: independent devices; competing activities sharing capacity; no approved route; a cheaper unavailable method; zero-power ties; a budget exactly at essential cost and one cent below; no discretionary demand; fixed/committed energy without double counting; off-grid or non-finite inputs; and completed-cycle/invalid-rate handling.

On tiny cases, directly enumerate **method-allocation matrices** using exact rational arithmetic, with a limit of **1,000,000 candidate combinations per fixture**. This independently checks essential flow cost and the reduction from method allocations to activity totals. Enumerating totals while reusing the same flow decoder alone would not independently validate that decoder.

Then compute the full lexicographic optimum by exact enumeration over activity totals plus the verified flow solver, capped at **100,000 total vectors per cell**. With targets/minimums unchanged, the unpruned total-vector counts are 315, 2,835 and 6,237 for H01–H03, so the declared core fits this limit. Store the optimum, a witness allocation, verdict and stopping status. An unfinished search is not an exact reference: report its incumbent and valid bound if available, or mark the gap unknown. Never silently drop cells or label a best-known value optimal. Enumeration supplies correctness references; its runtime is not a strawman benchmark against GA.

Every reported allocation must pass a separate evaluator for approvals, grid, activity bounds, device capacity, energy, cost and essentials. A solver/decoder failure is an implementation failure, not proof of household infeasibility. Proceed only with zero rejected published allocations and agreement on all tiny reference fixtures.

## 4. Gate B: model benefit and GA attribution

The proposed primary GA searches **activity-total half-hours**. The exact flow decoder assigns methods at minimum energy for a requested total vector; repair reduces unaffordable or physically impossible optional totals. This hybrid structure must be explicit in the results.

For each feasible model cell, report four layers:

1. **Repair-only:** repair the all-desired activity vector once, using the same decoder and deterministic repair rule.
2. **Initialization:** retain every initial candidate and the best of the initial population, including the essential seed.
3. **Full GA:** selection, crossover, mutation and elitism with the prespecified settings.
4. **No-evolution control:** start with the identical initial population; use the same number of new proposals sampled independently within activity bounds, followed by the same decoder/repair and best-so-far retention. Disable selection, crossover and parent-based mutation.

Pair the last two arms by cell and seed. The no-evolution control adds at most **900 runs**; deterministic repair-only is one calculation per feasible cell, not thirty independent observations. Both arms benefit from the exact essential seed and flow-based method assignment. Their difference measures the implemented evolutionary package, not GA versus an unassisted random allocation. Initial-best-to-final gain alone does not establish advantage over equal-effort random search.

Use the same proposal budget and input ordering. Record attempted proposals, unique total vectors, decoder calls, cache hits, repair steps and wall time including initialization and decoding. Each arm starts with a cold, separate cache keyed by the entire scenario plus totals. Exact-reference calculations must not populate search caches or insert the known optimum into a population; the minimum-cost essential seed is the declared exception to uninformed initialization. Equal proposals need not mean equal computational work, so report both. Freeze GA parameters before comparison; do not tune on final-case outcomes.

For an exactly solved matched case, report model gain as `V*_extended − V*_restricted`, and the GA fulfillment gap within each model as `V* − V_GA`. Compare energy gaps only at equal exact HAFI. When a model is infeasible, report the change in verdict/essential expense instead of subtracting nonexistent HAFI values. Improvements from additional appliance choices belong to the model; savings from the flow decoder belong to the hybrid implementation.

## 5. Sequential financial experiment

Use a 30-day simulated cycle and the **extended** moderate-budget instance per profile (binding capacity for H02/H03). Compare: **static continuation** after day 0; **one update** at day 10; and **repeated updates** at days 10 and 20 after a shared day-0 plan. The two responsive policies receive the same first response, isolating the additional day-20 update instead of confounding frequency with delay. All policies see only information observed by their update time. The current effective rate is held constant as a planning assumption for remaining days; future events are hidden.

Day 10 and day 20 mean the start of the next planning interval after exactly 10 and 20 completed consumption days, with 20 and 10 days remaining. Apply a checkpoint's rate change or expense adjustment once, **before** diagnostic/replanning calls. Do not alter already-recorded daily charges. Activity targets, minimums and availability remain fixed throughout these financial paths.

Predeclare three deterministic event paths:

- Control: unchanged rate and no unexpected expense.
- Rate path: rate increases by 20% at day 10 and returns to its initial value at day 20, prospectively only.
- Expense path: 5% of the original budget, rounded once to cents with half-even rounding, is recorded at each of days 10 and 20: PHP 15.52, 36.62 and 51.40 for H01–H03. These explicit ledger adjustments represent unplanned consumption expense; they earn no activity credit and are not charged a second time in daily energy. Preserve exact model arithmetic for daily energy charges; display rounding must not change feasibility checks.

These are sensitivity levels, not estimated event probabilities. Three profiles × three paths × ten solver seeds (0–9) × three policies gives **270 trajectories in 90 matched groups**. Sharing day-0 plans gives at most **360 optimizer invocations** (one initial, one single-update, two repeated-update per group). Reusing the identical day-10 response reduces this to at most **270**, with further identical-input reuse recorded separately. Daily accrued cost follows each policy's own implemented allocation and the same exogenous events; do not force divergent policies to share an artificial spending history. Assume planned duration is delivered in this controlled simulation and label fulfillment as simulated.

At days 0, 10 and 20, run the same report-only essential physical/financial diagnostic for every policy using its own ledger. This diagnostic does not generate a replacement allocation for static or single-update policies. If essentials remain feasible, an unaffordable optional continuation may proceed as the simulated nonadapting baseline and incur a reported budget breach. If essentials are physically impossible or unaffordable, truncate that policy trace, record the state, reason, shortfall and completed-day count, and do not invent extra funds or cut essentials. Report truncated outcomes separately; a shorter trace's smaller expense is not a saving. At day 30, evaluate the completed ledger without dividing by zero remaining days.

Also retain paired **common-history checkpoint** comparisons: given the same prior plan, incurred expense and updated state, compare projected continuation cost with recalculation. These diagnose immediate recovery, not independent full-cycle trajectories. Report all trajectory completion and truncation counts alongside any comparison restricted to completed cycles.

A separate diagnostic checkpoint starts from each H02/H03 extended binding-capacity moderate plan after ten unchanged days and sets the laptop's capacity to zero. Use the ten sequential seed-indexed prior plans; record deterministic repeated states as reuse, not extra households. Both study activities have positive essential demand and no alternative approved study method in these cases, so the expected verdict is aggregate physical infeasibility regardless of budget. This is a correctness fixture, not a recovery-success experiment. Label old continuation **unexecutable**, not merely expensive, and do not report its hypothetical fulfillment as delivered. No clock-time scheduling claim follows from aggregate feasibility.

## 6. Metrics and reporting

Report HAFI with its essential floor `V_floor = mean(L_i/T_i)`. Optional normalized gain `(V−V_floor)/(1−V_floor)` is undefined when the floor is one. For activities with `T_i>L_i`, discretionary fulfillment is `d_i=(A_i−L_i)/(T_i−L_i)`. Report its minimum and [Jain's index](https://research.engineering.wustl.edu/~jain/papers/fairness.htm), `(sum d_i)^2/(m sum d_i^2)`. Mark the index undefined when no activities qualify or all discretionary fulfillment is zero. Equal allocation of no discretionary service is not evidence of good welfare.

Track activity change `mean_i(|A_i,new−A_i,old|/T_i,0)` and method-allocation change `sum_ij |x_ij,new−x_ij,old| / sum_i T_i,0`, using fixed initial denominators and a fixed union of method IDs; absent edges have zero allocation. The latter can exceed one and captures method switches hidden by unchanged activity totals. These are descriptive proposed metrics, not stability objectives. Core trajectories keep targets fixed; requirement-change experiments need a separate interpretation.

For adaptation, report projected breaches, terminal expense where observed, feasible recovery counts, essential-shortfall counts, simulated fulfillment and both change metrics. A complete cycle's mean fulfillment is `sum_s V_s/30`; a truncated trace reports `sum_s V_s/completed_days` with its observation horizon and is not compared as a complete-cycle outcome. Zero completed days makes this average undefined. Never pool infeasible cases into zero-HAFI averages. Present case-level paired differences and seed distributions; summarize profiles/cases equally rather than letting repeated seeds inflate sample size. Any uncertainty interval over seeds describes solver randomness only.

## 7. Reproducibility and stopping boundary

Publish inputs, scenario manifest, raw method allocations, initial/final fitness, exact witnesses/statuses, event ledgers, per-policy states, validation results and summary tables in a new V3 output directory. Record source commit, Python/dependency versions, platform, seed roles, settings, timing method and SHA-256 hashes. Separate newly computed observations, reused controls and deterministic diagnostics.

One performance gate is sufficient initially: measure total per-plan time, decoder work and peak memory on the declared core cases, including worst observed cases, against a **5-second local response-time target**. This is an engineering target, not a literature-validated threshold or an achieved result. Time the full planner call, including validation, essential precheck, initialization, GA, decoding and final verification; exclude UI rendering and file export. Run the fixed algorithm budget to completion and report target misses: the target is not a hidden early-stop rule. Record the hardware/software environment. No scalability claim follows from this small matrix.

Stop the core study after correctness, attribution and sequential questions are answered. SA, a scaling sweep, weighted priorities, contingency reserves and consumption-error distributions are optional later studies. An adjustable-energy error affects `E_fixed + (1+delta)E_adjustable`; a rate change multiplies the charge for all modeled energy, so they are not generally interchangeable. Any later sensitivity gets its own frozen inputs and scope note before execution.
