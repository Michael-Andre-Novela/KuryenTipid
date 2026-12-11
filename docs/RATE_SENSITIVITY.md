# Prospective electricity-rate sensitivity

## Research question

Can the existing adaptive GA respond to an exogenous change in the effective electricity rate for the remaining billing period, in addition to changes in incurred expenditure?

This is a synthetic sensitivity experiment, not a forecast of utility rates or a model of how any utility actually bills. The original GA and datasets are unchanged.

## Experimental design

Reuse all 90 archived moderate-constraint pilot plans (three profiles, 30 seeds each). Assume the first 15 days follow the original plan at R0 = PHP 12/kWh, with incurred cost Ca rounded to cents. Hold Ca and the original budget B fixed, and apply R = R0(1 + q) prospectively for the remaining D = 15 days, with q in {-0.20, -0.10, 0, 0.10, 0.20}. The zero-change case is a control, not an additional independent household observation.

Compare continuation of the original allocation with a rerun of the unchanged v2 GA (seed 10000 + pilot seed). Use the existing lexicographic fitness (maximize HAFI, then minimize energy), half-hour genes and essential constraints. Recalculate daily energy allowance as (B - Ca)/(D R); determine financial feasibility from Ca + D R E_min <= B before invoking GA. The updated rate applies only to future consumption. No extra incurred-cost overrun is introduced in this experiment, so rate changes are isolated.

## Results

450 trials; all 450 feasible, all 450 recalculations within budget and essential bounds. All 180 projected violations from positive rate changes were resolved. All 180 negative-rate-change trials improved HAFI relative to continuation, including 90 reaching full fulfillment at -20%. The 90 zero-change controls reproduce the previous zero-overrun allocations. Independent rational-arithmetic enumeration confirmed all 450 solutions attain the exact lexicographic optimum across 15 distinct household/allowance pairs.

| Rate change | Updated PHP/kWh | Basic HAFI | Student HAFI | Family HAFI |
|---:|---:|---:|---:|---:|
| -20% | 9.60 | 100.00% | 100.00% | 100.00% |
| -10% | 10.80 | 91.67% | 95.31% | 95.00% |
| 0% | 12.00 | 83.33% | 82.81% | 80.36% |
| +10% | 13.20 | 72.22% | 66.67% | 62.50% |
| +20% | 14.40 | 61.11% | 50.00% | 46.43% |

Student household at +20%: budget PHP 732.38, continue projected cost PHP 804.87, recalculated cost PHP 729.81 (PHP 75.06 less than continuing). HAFI falls from 82.8125% to 50%. Under rate decreases, HAFI increases at the expense of consuming some of the available financial slack; the system does not primarily minimize the bill.

### Analytical affordability threshold

For positive E_min, the maximum affordable prospective rate is R_crit = (B - Ca)/(D E_min). In the original moderate plans, all seeds within each profile have identical energy cost. The thresholds are PHP 16.646464646/kWh (H01), PHP 14.658268346/kWh (H02), and PHP 14.552866242/kWh (H03). A rate greater than the threshold makes the declared essential plan unaffordable. These are derived breakpoints, not additional simulated shocks. At exactly the threshold the essential allocation is feasible in the exact model. Rounding the threshold for display does not change the underlying test.

## Interpretation and limits

Adaptation is bidirectional: increased rate reduces available energy and attainable fulfillment; decreased rate permits restoration of curtailed activities. These results strengthen the tested financial adaptation dimension, not a claim of algorithmic novelty or superiority. Unlike the earlier expenditure-overrun experiment, this range produces no essential shortfalls; the prior experiment provides empirical simulation evidence for shortfall reporting. No joint shocks, uncertain wattage, tariff tiers, hourly rates, retroactive rate adjustments, real household usage, or welfare measurement are tested. Thirty seeds are solver replications of synthetic instances, not independent households. The literature gap remains a scoped integration claim, not proof that other work has never combined these elements.

## Reproduction

From the repository root: `python run_rate_sensitivity.py` (standard library; uses four worker processes) then `python verify_rate_sensitivity.py`. The verifier checks hashes, original-plan provenance, prospective rate transformation, exact costs, duration bounds, HAFI, shortfall status, affordability thresholds, exact optima, counts, and zero-change controls. The run uses archived pilot results, not a fresh initial search. Preserve archived files by rerunning in a separate copy.
