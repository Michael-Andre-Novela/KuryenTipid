# V3 Step 4 · Sequential financial experiment

The main study uses the three extended moderate-budget profiles from Step 3, including the binding laptop limits for H02 and H03. Each of ten seeds per profile starts with one shared GA allocation. The static policy keeps that allocation, the once policy can replan after ten days, and the repeated policy can replan after ten and twenty days.

Each policy accrues charges for its own plan over three intervals of ten days. The control keeps the initial rate. The rate path raises it from PHP 12 to PHP 14.40 after ten days and restores PHP 12 after twenty days. The expense path adds 5% of the budget at each checkpoint, rounded to cents, without adding activity credit. The essential diagnostic runs before each interval. An essential shortfall halts the trace at that checkpoint. Expenses and fulfillment for incomplete traces cover only their observed duration.

The supplementary scenario uses a Midea MF-16FS10N fan, Carrier WCARK006EECG window AC, Philips 9 W E27 bulb, Samsung UA43N5003 TV, Hanabishi HJC10SS rice cooker and Condura CPR90TD refrigerator. It starts with a PHP 650 budget at PHP 12/kWh. The fan and AC can each deliver up to four cooling hours and are both assumed acceptable for the modeled activity. The refrigerator contributes 0.54 kWh/day of fixed consumption. Appliance inputs come from the provided catalog. Usage, tariff, budget and shocks are simulated, and the catalog ratings are used as estimates of draw during allocated time. In particular, the AC's input during real operation may vary. The catalog scenario runs once per path and policy, with seed 0.

## Reproduce

From the repository root, run:

```bash
python -m tools.run_v3_sequential
python -m tools.verify_v3_sequential
```

The runner exports the frozen inputs, each checkpoint's full ledger and plans, exact expenses and fulfillment, outage diagnostics and group summaries under `v3_results/sequential`. The verifier independently recomputes the simulated charges, activity totals, capacity use, essential minimums, fulfillment, and budget outcomes from the input fields and allocated hours.

## Main results

The 270 core trajectories represent 90 matched groups. Ten seeds on each profile repeat the simulation and do not add households. The nine supplementary trajectories bring the total to 279, with 197 distinct GA calls after reuse across identical input states and seeds. The ledger verifier passed on all 279.

| Policy | Core cycles completed | Core traces stopped at essential shortfall | Over budget among completed cycles |
|---|---:|---:|---:|
| Static | 40 | 50 | 10 |
| One update | 70 | 20 | 10 |
| Repeated updates | 70 | 20 | 0 |

In H02 and H03, the first expense update restored the projected budget, but the second unexpected charge left both adaptive policies short of essentials by PHP 8.30 and PHP 15.62, respectively. The simulator stopped those traces after day 20. In the separate laptop outage check, all 20 seed-indexed diagnostics reported physical infeasibility. There were two distinct states, one per household, with 18 reuses. The prior plans could not execute after the laptop became unavailable.

## Six-appliance example

| Path | Static | One update | Repeated updates |
|---|---:|---:|---:|
| No change | PHP 593.10 | PHP 648.90 | PHP 648.90 |
| Temporary rate increase | PHP 632.64 | PHP 571.26 | PHP 627.06 |
| Two unexpected expenses | PHP 658.10 | PHP 658.10 | PHP 630.20 |

At the first rate update, continuing the original plan would project PHP 672.18 if the higher rate persisted. Replanning cuts daily AC use from half an hour to zero and preserves four fan hours. When the rate returns to PHP 12, the repeated policy can afford one daily AC hour for the final interval. Its final expense is higher than for one update because it restores more cooling. The static path ends below budget because the rate returns to its original level.

In the expense path, each checkpoint adds PHP 32.50. The second charge takes the continuing plan above budget. Replanning removes the optional half-hour of AC for the final ten days and preserves all essential minimums, including four cooling hours. With no financial shock, a later replanning call can use budget left over by the earlier GA plan to add cooling. This catalog example uses one seed and simulated usage. Its monetary figures are scenario projections.

See the [group summary](../../v3_results/sequential/summary.json) for completed-cycle cost and fulfillment, shortfall counts, and projected breaches. The [outage diagnostics](../../v3_results/sequential/outages.json) record physical infeasibility. The two reproduce commands regenerate and verify the full local ledger.
