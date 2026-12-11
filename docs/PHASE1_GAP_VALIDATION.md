# Phase 1 — Supplementary gap-validation experiments

## Scope and provenance

The original Version 2 GA, objective, half-hour genes, three synthetic household profiles, budgets, and archived experiments are unchanged. The new script calls the original GA without changing its parameters. These are computational sensitivity experiments, not measured household outcomes. The 30 seeds characterize solver behavior, not independent households. All original package, benchmark, and rate verification scripts passed before the extension.

## 1. Proportional rationing comparison (activity-centered objective)

Use all 15 archived pilot scenarios (12 feasible and 3 unaffordable). The 360 feasible GA allocations are reused, not rerun. The deterministic comparison policy preserves every essential minimum, allocates a common fraction q = min(1, (E_allow - E_min)/(E_desired - E_min)) of all discretionary durations, floors these durations to the half-hour grid, and assigns any remaining affordable half-hour increments to the activity with the smallest fraction of discretionary duration already fulfilled. Ties favor the lower energy increment, then stable CSV order. It stops only when no affordable discretionary increment remains. The baseline therefore uses the same budget, fixed energy, essential bounds and duration granularity; it is not an intentionally unspent-budget or infeasible comparison.

| Profile | Moderate GA HAFI | Moderate proportional HAFI | Tight GA HAFI | Tight proportional HAFI |
|---|---:|---:|---:|---:|
| Basic | 83.33% | 75.00% | 55.56% | 54.31% |
| Student | 82.81% | 74.06% | 60.00% | 57.29% |
| Family | 80.36% | 75.89% | 56.70% | 55.63% |

Across the 12 feasible scenarios (360 paired records): mean HAFI 77.493% versus 73.596%, a 3.897 percentage-point gain. GA has higher HAFI in 9/12 scenarios (270 records), ties in the three full-desired scenarios (90 records), and no losses. Both methods satisfy the constraints in all feasible cases and identify the three impossible cases.

Trade-off: The proportional policy has a higher minimum discretionary fulfillment ratio in all nine constrained scenarios (270 records). Its mean minimum discretionary fulfillment is 47.292%, versus 26.528% for GA. Mean minimum total target fulfillment is 50.000% for proportional and 56.840% for GA. The discretionary ratio is (allocated - minimum)/(desired - minimum), evaluated only for activities with positive discretionary demand. Thus higher average HAFI does not imply a more even distribution of discretionary service or greater real-world welfare. This is a comparison of two allocation policies under the HAFI objective, not proof that GA is uniquely necessary or superior to other optimization methods.

## 2. Combined financial disturbances (adaptation)

Use the archived moderate-budget plans (3 profiles x 30 seeds) at day 15. Apply past expenditure overruns of 0%, 10%, or 20% and prospective rate changes of -20%, 0%, or +20% in a 3 x 3 factorial. Incurred cost is round(15 R0 E(old)(1+overrun), 2), using exact arithmetic with nearest-cent half-even rounding. The updated rate is R0(1+rate_change) for the remaining 15 days only. Original B is held fixed, and the initial plan is retained for the continuation comparison. Recalculate E_allow = (B-Ca)/(D R), check essential feasibility, then use the original GA with seed 10000 + pilot seed. The 450 axis/control records (at least one disturbance zero) reuse the previously verified expenditure and rate experiment results. The 360 records with both disturbances nonzero are new: 210 fresh GA executions, 150 analytical shortfalls (GA not invoked).

| Overrun | Rate change | Basic HAFI or shortfall | Student HAFI or shortfall | Family HAFI or shortfall |
|---:|---:|---:|---:|---:|
| 10% | -20% | 93.75% | 96.88% | 97.50% |
| 10% | +20% | 50.00% | PHP 30.132 short | PHP 45.99 short |
| 20% | -20% | 83.33% | 82.81% | 80.36% |
| 20% | +20% | PHP 9.652 short | PHP 66.712 short | PHP 97.38 short |

In the full 810 records: 600 feasible, 210 shortfalls, 450 continuation violations, 240 recoveries, 360 continuation plans already within budget. In the 360 genuinely combined cases: 180 continuation violations (30 recoverable, all 30 resolved; 150 unaffordable) and 180 nonviolating continuations. All 210 newly feasible solutions and all 390 reused feasible joint-axis allocations attain exact lexicographic optima. The +10% expenditure / +20% rate case illustrates compounding risk: each shock alone is feasible for all three profiles, but together makes essentials unaffordable in H02 and H03. Rate decreases can offset overruns and restore optional activity duration. This supports the adaptation mechanism, not unique GA advantage. Amounts are simulated and are not actual bills; shortfalls are exact model amounts before currency display rounding.

## 3. Essential minimum-duration sensitivity (essential protection)

Vary only the cooling essential minimum before a fresh 30-day allocation: -1, 0, +1, +2, +3 hours/day from each profile's original cooling minimum. Hold targets, availability, wattage, fixed energy, tariff and the original moderate or tight budgets constant. The shifts are synthetic tests of the sensitivity of declared service requirements, not medical or thermal recommendations. The 30 case combinations (3 households x 2 budget levels x 5 shifts) have 900 seed-indexed records. Reuse 180 zero-shift controls from the original pilot. The 720 shifted records contain 600 fresh GA runs and 120 analytical essential shortfalls (four infeasible case combinations). All 780 feasible allocations attain exact lexicographic optima and maintain the updated essential minimum.

| Cooling minimum shift | Tight Basic | Tight Student | Tight Family |
|---:|---:|---:|---:|
| -1 h | 62.50% | 63.54% | 58.66% |
| 0 h | 55.56% | 60.00% | 56.70% |
| +1 h | 54.17% | 57.29% | 55.63% |
| +2 h | PHP 8.27 short | 51.25% | 53.21% |
| +3 h | PHP 26.27 short | PHP 16.11 short | PHP 5.83 short |

All moderate-budget shifts remain feasible. Under tight budgets, the basic profile first becomes unaffordable at +2 hours/day among the tested shifts; the student and family profiles do so at +3 hours/day. Because the desired durations and objective remain unchanged, raising minimums shrinks the feasible set; optimum HAFI cannot increase. The result shows a financial trade-off between stronger service guarantees and overall attainable fulfillment.

## Reproducibility

- Run from a separate working copy: python run_phase1.py
- Verify without stochastic search: python run_phase1.py --verify
- phase1_results/allocations.jsonl: each row is [experiment, scenario_id, overrun_percent, rate_change_percent, cooling_shift_hours, [[seed_mask, allocation], ...]]. A gene is a half-hour. Bit s of the mask identifies original seed s (0–29); 1073741823 = all 30 seeds. The single-mask original infeasible rationing rows represent one deterministic precheck rather than seed 0. Null allocations denote verified essential shortfalls. Individual trial settings and allocations can be recovered exactly from this file and the archived inputs. The baseline is deterministic and recomputed from those inputs.
- phase1_results/summary.csv: 72 case-level rows with counts, mean feasible HAFI and cost, mean shortfall over all records, initial HAFI for joint cases, exact HAFI gap, and rationing metrics. Blank fields are inapplicable or no feasible observations. HAFI and ratios are fractions in [0,1]. The count of exact optimal solutions tests the full lexicographic pair, not only HAFI.
- phase1_results/manifest.json: environment, case levels, counts and byte-level input/output SHA-256 hashes.
- The verifier reconstructs energy, HAFI, projected expense, essential minimums and exact lexicographic optima using rational arithmetic and enumeration separate from the GA evaluator; it verifies seed coverage, reuse provenance, shortfalls, and aggregate rows. It checks archived allocation values, not a second independent stochastic rerun.

Total new GA runs = 210 (joint) + 600 (minimum) = 810, all verified optimal for these small synthetic instances. No invalid essential allocation or budget violation occurred among feasible plans. These experiments support the three dimensions as defined by this model; they do not establish empirical welfare benefits, actual bill savings, population representativeness, or literature novelty. Remaining research work is literature verification, manuscript preparation, and the application demonstration.
