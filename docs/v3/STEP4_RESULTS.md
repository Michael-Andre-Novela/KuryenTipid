# V3 Step 4 · Sequential financial experiment

The main study uses the three extended moderate-budget profiles from Step 3, including the binding laptop limits for H02 and H03. Each of ten seeds per profile starts with one shared GA allocation. The static policy keeps that allocation, the once policy can replan after ten days, and the repeated policy can replan after ten and twenty days.

Each policy accrues charges for its own plan over three intervals of ten days. The control keeps the initial rate. The rate path raises it from PHP 12 to PHP 14.40 after ten days and restores PHP 12 after twenty days. The expense path adds 5% of the budget at each checkpoint, rounded to cents, without adding activity credit. The essential diagnostic runs before each interval. An essential shortfall halts the trace at that checkpoint. Expenses and fulfillment for incomplete traces cover only their observed duration.

The supplementary scenario uses a Midea MF-16FS10N fan, Carrier WCARK006EECG window AC, Philips 9 W E27 bulb, Samsung UA43N5003 TV, Hanabishi HJC10SS rice cooker and Condura CPR90TD refrigerator. It starts with a PHP 650 budget at PHP 12/kWh. The fan and AC can each deliver up to four cooling hours and are both assumed acceptable for the modeled activity. The refrigerator contributes 0.54 kWh/day of fixed consumption. Appliance inputs come from the provided catalog. Usage, tariff, budget and shocks are simulated, and the catalog ratings are used as estimates of draw during allocated time. In particular, the AC's input during real operation may vary. The catalog scenario runs once per path and policy, with seed 0.

## Verify and reproduce

From the repository root, verify the published gzip archive in place:

```bash
python -m tools.verify_v3_sequential
python -m tools.report_v3_sequential
```

The verifier independently checks simulated charges, activity totals, device capacity, essential minimums and shortfalls, fulfillment, checkpoint comparisons, and laptop outage diagnostics. The report command reproduces the tables below. The [archive manifest](../../v3_results/sequential/provenance.json) records publication commits, hashes, and the settings in the published runner. The exact execution revision and environment were not recorded with the original run.

To repeat the experiment, use a new output directory:

```bash
python -m tools.run_v3_sequential --output ../v3-sequential-rerun
python -m tools.verify_v3_sequential --archive ../v3-sequential-rerun
```

The runner writes a new ledger, summaries, and a provenance record that includes the source revision, working tree status, runtime environment, settings, and hashes.

## Main results

The 270 core trajectories represent 90 matched groups. Ten seeds on each profile repeat the simulation and do not add households. The nine supplementary trajectories bring the total to 279, with 197 distinct GA calls after reuse across identical input states and seeds. The ledger verifier passed on all 279.

| Policy | Core cycles completed | Core traces stopped at essential shortfall | Over budget among completed cycles |
|---|---:|---:|---:|
| Static | 40 | 50 | 10 |
| One update | 70 | 20 | 10 |
| Repeated updates | 70 | 20 | 0 |

In H02 and H03, the first expense update restored the projected budget, but the second unexpected charge left both adaptive policies short of essentials by PHP 8.30 and PHP 15.62, respectively. The simulator stopped those traces after day 20. In the separate laptop outage check, all 20 seed-indexed diagnostics reported physical infeasibility. There were two distinct states, one per household, with 18 reuses. The prior plans could not execute after the laptop became unavailable.

## Completion and simulated fulfillment by case

Each policy starts with ten trajectories per profile and event path. The cells give completions / terminal breaches among completions / median completed-cycle HAFI (%). Brackets show the minimum and maximum over solver seeds when the values differ. The remainder of each group stopped at an essential shortfall. A dash indicates no completed cycles.

| Profile | Path | Static | One update | Repeated updates |
|---|---|---|---|---|
| H01 | control | 10 / 0 / 83.33 | 10 / 0 / 83.33 | 10 / 0 / 83.33 |
| H01 | expense | 0 / 0 / — | 10 / 10 / 75.93 | 10 / 0 / 70.37 |
| H01 | rate | 10 / 10 / 83.33 | 10 / 0 / 68.52 | 10 / 0 / 75.93 |
| H02 | control | 10 / 0 / 84.38 | 10 / 0 / 84.38 | 10 / 0 / 84.38 |
| H02 | expense | 0 / 0 / — | 0 / 0 / — | 0 / 0 / — |
| H02 | rate | 0 / 0 / — | 10 / 0 / 61.46 | 10 / 0 / 72.92 |
| H03 | control | 10 / 0 / 80.54 [80.36, 80.71] | 10 / 0 / 80.54 [80.36, 80.71] | 10 / 0 / 80.54 [80.36, 80.71] |
| H03 | expense | 0 / 0 / — | 0 / 0 / — | 0 / 0 / — |
| H03 | rate | 0 / 0 / — | 10 / 0 / 56.61 [56.55, 56.67] | 10 / 0 / 68.57 [68.45, 68.69] |

### Fulfillment before a shortfall

These values cover observed days only. Each row groups truncated traces by case, policy, and completed days. They are reported separately from completed cycles.

| Profile | Path | Policy | Completed days | Truncated traces | Observed HAFI (%) |
|---|---|---|---:|---:|---:|
| H01 | expense | static | 20 | 10 | 83.33 |
| H02 | expense | once | 20 | 10 | 79.69 |
| H02 | expense | repeated | 20 | 10 | 79.69 |
| H02 | expense | static | 20 | 10 | 84.38 |
| H02 | rate | static | 20 | 10 | 84.38 |
| H03 | expense | once | 20 | 10 | 75.31 [75.22, 75.40] |
| H03 | expense | repeated | 20 | 10 | 75.31 [75.22, 75.40] |
| H03 | expense | static | 20 | 10 | 80.54 [80.36, 80.71] |
| H03 | rate | static | 20 | 10 | 80.54 [80.36, 80.71] |

## Paired checkpoint comparisons

Each comparison uses the same prior plan, incurred expense, and checkpoint rate. Deltas are recalculated minus continuation. The cost delta covers the projected cycle. The HAFI delta covers the plans for the remaining days. Activity and appliance changes are percentages of the protocol's normalized change measures. Values are medians and observed ranges over solver seeds. The day 10 comparison is shared by both adaptive policies and appears once here.

| Profile | Path | Day | Replans / shortfalls | Immediate recoveries | Δ projected cost (PHP) | Δ plan HAFI (pp) | Activity change (%) | Appliance assignment change (%) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H01 | control | 10 | 10 / 0 | 0 | +0.00 | +0.00 | 0.00 | 0.00 |
| H01 | control | 20 | 10 / 0 | 0 | +0.00 | +0.00 | 0.00 | 0.00 |
| H01 | expense | 10 | 10 / 0 | 10 | -16.80 | -11.11 | 11.11 | 6.25 |
| H01 | expense | 20 | 10 / 0 | 10 | -12.60 | -16.67 | 16.67 | 9.38 |
| H01 | rate | 10 | 10 / 0 | 10 | -40.32 | -22.22 | 22.22 | 12.50 |
| H01 | rate | 20 | 10 / 0 | 0 | +16.80 | +22.22 | 22.22 | 12.50 |
| H02 | control | 10 | 10 / 0 | 0 | +0.00 | +0.00 | 0.00 | 0.00 |
| H02 | control | 20 | 10 / 0 | 0 | +0.00 | +0.00 | 0.00 | 0.00 |
| H02 | expense | 10 | 10 / 0 | 10 | -39.60 | -9.38 | 9.38 | 12.50 |
| H02 | expense | 20 | 0 / 10 | 0 | — | — | — | — |
| H02 | rate | 10 | 10 / 0 | 10 | -99.36 | -34.38 | 34.38 | 25.00 |
| H02 | rate | 20 | 10 / 0 | 0 | +41.40 | +34.38 | 34.38 | 25.00 |
| H03 | control | 10 | 10 / 0 | 0 | +0.00 | +0.00 | 0.00 | 0.00 |
| H03 | control | 20 | 10 / 0 | 0 | +0.00 | +0.00 | 0.00 | 0.00 |
| H03 | expense | 10 | 10 / 0 | 10 | -54.00 | -10.45 [-10.62, -10.27] | 10.45 [10.27, 10.62] | 17.86 [12.50, 23.21] |
| H03 | expense | 20 | 0 / 10 | 0 | — | — | — | — |
| H03 | rate | 10 | 10 / 0 | 10 | -138.24 | -35.89 [-36.07, -35.71] | 35.89 [35.71, 36.07] | 26.79 [25.00, 28.57] |
| H03 | rate | 20 | 10 / 0 | 0 | +57.60 | +35.89 [+35.71, +36.07] | 35.89 [35.71, 36.07] | 26.79 [25.00, 28.57] |

The shared day 10 response restored projected affordability in all 30 rate cases and all 30 expense cases. At day 20, ten H01 expense cases recovered, while H02 and H03 expense cases stopped at an essential shortfall. When the rate returned to its original level, all three profiles could restore plan HAFI at a higher projected cost than continuing the day 10 plan.

## Six-appliance example

| Path | Static | One update | Repeated updates |
|---|---:|---:|---:|
| No change | PHP 593.10 | PHP 648.90 | PHP 648.90 |
| Temporary rate increase | PHP 632.64 | PHP 571.26 | PHP 627.06 |
| Two unexpected expenses | PHP 658.10 | PHP 658.10 | PHP 630.20 |

At the first rate update, continuing the original plan would project PHP 672.18 if the higher rate persisted. Replanning cuts daily AC use from half an hour to zero and preserves four fan hours. When the rate returns to PHP 12, the repeated policy can afford one daily AC hour for the final interval. Its final expense is higher than for one update because it restores more cooling. The static path ends below budget because the rate returns to its original level.

In the expense path, each checkpoint adds PHP 32.50. The second charge takes the continuing plan above budget. Replanning removes the optional half-hour of AC for the final ten days and preserves all essential minimums, including four cooling hours. With no financial shock, a later replanning call can use budget left over by the earlier GA plan to add cooling. This catalog example uses one seed and simulated usage. Its monetary figures are scenario projections.

See the [group summary](../../v3_results/sequential/summary.json) for completed-cycle cost and fulfillment, shortfall counts, and projected breaches. The [outage diagnostics](../../v3_results/sequential/outages.json) record physical infeasibility. The full ledger also preserves seed-level checkpoint and observed-day results.
