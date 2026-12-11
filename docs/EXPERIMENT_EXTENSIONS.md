# Supplementary experiment findings

The frozen Version 2 and ablation files remain unchanged. This note records the subsequent experiments; the full supplementary scripts and raw trial CSVs are now synchronized to this repository. See BENCHMARK.md and RATE_SENSITIVITY.md. Phase 1 additional evidence is documented in PHASE1_GAP_VALIDATION.md.

## Comparative benchmark

GA and simulated annealing each attained the exact lexicographic optimum in 360/360 runs across 12 feasible synthetic scenarios (30 seeds each). Both used shared repaired initialization, identical constraints and 4,800 post-initialization proposal attempts. Mean final HAFI was 77.4929728836% for both. Mean proposals to optimum: GA 69.5194, SA 79.8167. Median full-search runtime: GA 30.1300 ms, SA 14.4525 ms. GA reached the optimum earlier in 96 pairs, SA in 78, with 186 ties. Greedy repair alone attained the optimum in 8/12 scenarios. These results do not establish general GA superiority.

## Prospective rate sensitivity

450 trials reuse 90 moderate-budget plans and change the prospective effective rate after day 15 by -20%, -10%, 0%, +10%, or +20%, holding incurred cost and budget fixed. All 450 recalculations were feasible and attained the exact lexicographic optimum; all 180 projected budget violations at increased rates were resolved. All 180 decreased-rate trials improved HAFI. Rates are synthetic, not actual utility tariffs.

| Rate change | PHP/kWh | H01 HAFI | H02 HAFI | H03 HAFI |
|---|---:|---:|---:|---:|
| -20% | 9.60 | 100% | 100% | 100% |
| -10% | 10.80 | 91.67% | 95.31% | 95.00% |
| 0% | 12.00 | 83.33% | 82.81% | 80.36% |
| +10% | 13.20 | 72.22% | 66.67% | 62.50% |
| +20% | 14.40 | 61.11% | 50.00% | 46.43% |

Critical prospective rate = (B - Ca)/(D E_min). Derived thresholds: H01 PHP 16.646464646/kWh, H02 PHP 14.658268346/kWh, H03 PHP 14.552866242/kWh. No joint shocks or real household validation were performed in this extension.
