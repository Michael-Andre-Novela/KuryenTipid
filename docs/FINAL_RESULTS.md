# Final experimental evidence

This document supersedes preliminary handoff results. It is a manuscript-ready evidence summary, not a completed formatted submission. The project retains the approved title, research question and GA-only scope.

## Methodology

A chromosome stores integer half-hour increments for each adjustable activity. The experimental implementation has three or four independent genes, one acceptable electrical method per activity; multiple-method substitution is outside the tested implementation. Daily energy is fixed load plus the sum of appliance power times allocated duration. The monthly projection is `Ca + D*R*E(x)`. HAFI is the equally weighted mean of allocated/desired duration. The GA maximizes `(HAFI, -daily energy)` lexicographically over feasible candidates. For the current model, essential-minimum energy is obtained exactly by setting each duration to its minimum. If essential costs exceed the budget, report the shortfall and do not run the normal allocation search.

Population 50, 100 generations, size-3 tournament selection, uniform crossover, independent per-gene mutation probability 0.18 with increments -2/-1/+1/+2, and two elites. Seeds 0–29 per scenario. Bound clipping corrects duration limits; greedy budget repair removes half-hours with the lowest marginal HAFI contribution per kWh, never below the essential minimum. Both fitness components use 12-decimal precision. The algorithm returns the best feasible solution found, not a certified global optimum.

## Experiment 1: budget-constrained pilot

15 scenarios (three profiles × five conditions). Budget factors are calibrated around essential and desired energy: 1.10 sufficient, 0.55 moderate, 0.18 tight, and -0.10 intentionally unaffordable. The original midcycle case uses a target remaining allowance factor 0.35; it demonstrates recalculation only. All 12 feasible scenarios receive 30 seeds; the three shortfall scenarios are flagged before GA.

Mean HAFI (%), with minimum feasible HAFI included for context:

| Profile | Essential floor | Sufficient | Moderate | Tight | Legacy midcycle | Essential shortfall (PHP) |
|---|---:|---:|---:|---:|---:|---:|
| Basic | 36.67 | 100.00 | 83.33 | 55.56 | 68.75 | 15.41 |
| Student | 40.00 | 100.00 | 82.81 | 60.00 | 75.00 | 24.05 |
| Family | 37.50 | 100.00 | 80.36 | 56.70 | 67.41 | 32.76 |

All 360 allocations met the modeled bounds and budget. All 30 seeds in each feasible scenario achieved the same final HAFI. Evolution improved initial best HAFI in 175/360 runs; 185/360 already achieved the final HAFI at generation 0. Final HAFI exceeded the deterministic repair of the all-desired vector in four scenarios (largest difference about 2.23 percentage points). The remaining eight scenarios tied repair-only HAFI. This demonstrates an incremental evolutionary contribution but not GA necessity or general superiority. The secondary energy tie-break is implemented but its distinct benefit was not demonstrated in these cases.

## Experiment 2: adaptive budget recovery

The initial plan is each seed's moderate-budget GA output. After 15 days, simulated incurred cost is the planned 15-day cost multiplied by `(1 + overrun_fraction)` and rounded to cents. Use 0%, 5%, 10%, 15%, 20% overruns. For the remaining 15 days compare continuation of the original plan to rerunning the same GA under the updated budget; adaptive seeds use 10000 + original seed. There are 450 comparisons (3 × 5 × 30), including 90 no-overrun controls. The incurred-cost increase is exogenous, not an observed behavior or a simulated appliance-by-appliance spending history.

All controls stayed within budget without adaptation. At positive overruns, continuing exceeded the budget in all 360 cases. Of those, 300 retained sufficient resources for essentials; all 300 were returned within budget by recalculation while satisfying essential minima. The remaining 60 had essential-cost shortfalls (student and family at 20% overrun); they were flagged rather than given infeasible allocations. Across controls and recoverable overruns, all 390 recalculated allocations were feasible. These comparisons use the same assumed tariff and synthetic activity inputs, not measured savings.

Example: 10% excess spending in the first half of the billing period (mean across 30 seeds):

| Profile | Budget (PHP) | Continue (PHP) | Recalculate (PHP) | Recalculated remaining-day HAFI |
|---|---:|---:|---:|---:|
| Basic | 310.46 | 323.19 | 309.78 | 68.89% |
| Student | 732.38 | 768.29 | 730.94 | 66.67% |
| Family | 1027.98 | 1079.19 | 1026.99 | 60.71% |

At 20% overrun the student and family shortfalls were PHP 6.70 and PHP 12.60. Adaptive HAFI refers to the remaining-day allocation, not measured whole-month fulfillment. Recalculation trades away some optional fulfillment to meet the budget; it cannot eliminate a genuine essential shortfall.

## Experiment 3: GA budget-repair ablation

This focused experiment compares constraint handling within GA, not different optimization algorithms. Use the same 12 feasible pilot scenarios and the same 30 paired seeds. Each pair shares a feasible starting population generated by Version 2's repaired initialization, including the essential seed. Both arms use the same clipping, crossover, mutation, elitism, seeds and 4,800 offspring proposal slots (48 offspring × 100 generations). After clipping, one arm repairs over-budget offspring; the other rejects them and retains the first selected feasible parent without retrying. This isolates the budget-repair operator during evolution, not repair during initialization. Compare final lexicographic fitness, HAFI, and generation first reaching the Version 2 reference HAFI. The reference is the recorded pilot result, not an asserted global optimum.

720 executions, 360 paired comparisons. All final allocations were feasible. The repair arm reproduced Version 2's fitness tuple in every seed.

| Measure | Repair | Rejection |
|---|---:|---:|
| Mean initial HAFI (%) | 75.20556 | 75.20556 |
| Mean final HAFI (%) | 77.49297 | 77.48305 |
| Reached Version 2 reference HAFI | 360/360 | 356/360 |
| Final fitness wins | 4 | 0 |
| Final fitness ties | 356 | 356 |
| Essential or budget violations | 0 | 0 |

The mean paired difference is 0.00992 percentage points. The four wins were in the family profile (one moderate, three tight) and each improved HAFI by 0.89286 percentage points. All other final fitness tuples tied. Among 356 pairs where both reached the reference, repair reached it earlier in 47, rejection earlier in one, and 308 reached it at the same generation. In four additional pairs only repair reached the reference. This compares generations and equal proposal counts, not wall-clock efficiency; repair has computational cost. The aggregate means are equally weighted over the tested scenarios/seeds, not population-weighted household averages.

| Generation | Repair mean HAFI (%) | Rejection mean HAFI (%) |
|---:|---:|---:|
| 0 | 75.20556 | 75.20556 |
| 1 | 76.37807 | 76.21418 |
| 5 | 77.46247 | 77.43891 |
| 10 | 77.47437 | 77.46073 |
| 25 | 77.48677 | 77.47685 |
| 50 | 77.49297 | 77.48057 |
| 100 | 77.49297 | 77.48305 |

Interpretation: retain repair, because it converts invalid offspring into feasible candidates and provides a modest observed search benefit. The strong common initialization, small search spaces, simple separable objective and high number of generations help explain the large number of ties. The data do not establish that repair is superior on other problem sizes, that repair is necessary, or that evolutionary search alone accounts for feasibility. No statistical generalization to unseen households is warranted.

## Conclusion and limitations

The computational study supports the applicability of a repair-based GA for maximizing modeled household activity-duration fulfillment subject to hard financial and essential-duration constraints. Repeated simulations yield feasible allocations under affordable conditions and distinguish cases where no essential-feasible allocation exists. Adaptive recalculation restores budget feasibility in all recoverable tested overruns, compared with continuation of the prior GA plan. The ablation provides additional, limited evidence for retaining greedy budget repair. The study is explicitly simulation-based: no household surveys or consumption measurements, no empirical validation of parameter point values, no real-world savings claims, no demonstrated method substitution, no validated subjective satisfaction, and no general proof of optimality or algorithm superiority. The small single-method model limits scalability and external-validity conclusions. The scope should remain fixed for the final manuscript.

## Evidence and reproducibility

Use the archived `results/ga_summary.csv`, `results/midcycle_summary.csv` and `ablation_results/ablation_summary.csv` for numerical reporting. The full per-run outputs and manifests are included. The original pilot and Version 2 outputs are preserved byte-for-byte. The ablation was newly executed; an independent exact-arithmetic verification checked all 360 pilot allocations, 390 recalculated allocations, all 450 midcycle comparison records, 720 ablation allocations and 360 paired outcomes, with archive hash checks. The complete Version 2 adaptive search was not rerun in this final packaging step; archived calculations were independently checked and the repair ablation repeated the pilot search.
