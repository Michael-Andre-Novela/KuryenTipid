# KuryenTipid V3 · Step 3 core results

**12 December 2026 · CSC171 · Three synthetic household profiles**

Approving laptop entertainment increased maximum attainable activity fulfillment in eight of 15 matched cases. The biggest gain was **8.39 percentage points**. With the same decoder and repair, the GA reached the exact objective in **790 of 810 runs (97.53%)**. The no-evolution control reached it in all 810. The GA used fewer decoder calls and less time on average, while the control found better final plans in 20 pairs. All 1,620 plans met the essential activity minimums and budget.

The Household Activity Fulfillment Index (HAFI) averages each activity's delivered fraction of desired hours with equal weight. The planner maximizes HAFI first, then minimizes daily energy at that same HAFI. Exact matches require both values to agree. The [model](MODEL.md) and [protocol](EXPERIMENTAL_PROTOCOL.md) define the daily, half-hour allocation problem.

## What changed for a household?

In H03 with a PHP 1,027.98 monthly budget and 11 available laptop hours a day, both models project **PHP 1,027.80**. Approving the laptop for entertainment changes what the household can do at that expense.

| Daily activity | Original approvals | With laptop entertainment | Desired |
|---|---:|---:|---:|
| Cooling | 5 h | 5.5 h | 10 h |
| Entertainment | 4 h on TV | 4 h on laptop | 4 h |
| Lighting | 7 h | 7 h | 7 h |
| Study/work | 5 h | 7 h | 7 h |
| HAFI | 80.36% | 88.75% | 100% |

Moving four entertainment hours from the 90 W TV to the 55 W laptop frees 140 Wh a day. Two extra study hours consume 110 Wh and half an hour of cooling consumes 30 Wh. This uses all 11 laptop hours. With only five laptop hours available, the gain shrinks to **0.36 percentage points**. In that case study falls from five hours to its three-hour essential minimum while cooling rises from five to eight hours. Both plans meet essential requirements. Higher mean fulfillment can still leave an individual activity worse off.

## What the model makes attainable

Each pair holds inventory, budget, targets, minimums, wattages and capacities fixed. H02 and H03 gain one approved way to use an existing laptop. H01 has no change and reuses its three inputs. The table gives exact optima rounded for display. Differences use unrounded values. Daily energy savings appear only at equal HAFI. The HAFI floor is the mean fraction of desired hours guaranteed by the essential minimums.

| Profile | Budget (PHP) | Laptop h/day | Floor (%) | Original (%) | Extended (%) | Gain (pp) | Saved kWh/day at equal HAFI |
|---|---:|---:|---:|---:|---:|---:|---:|
| H01 | 253.45 | — | 36.67 | 55.56 | 55.56 | 0.00 | 0.000 |
| H01 | 310.46 | — | 36.67 | 83.33 | 83.33 | 0.00 | 0.000 |
| H01 | 395.21 | — | 36.67 | 100.00 | 100.00 | 0.00 | 0.000 |
| H02 | 643.41 | 11 | 40.00 | 60.00 | 62.50 | 2.50 | — |
| H02 | 643.41 | 6 | 40.00 | 60.00 | 62.50 | 2.50 | — |
| H02 | 732.38 | 11 | 40.00 | 82.81 | 84.38 | 1.56 | — |
| H02 | 732.38 | 6 | 40.00 | 82.81 | 84.38 | 1.56 | — |
| H02 | 864.65 | 11 | 40.00 | 100.00 | 100.00 | 0.00 | 0.045 |
| H02 | 864.65 | 6 | 40.00 | 93.75 | 93.75 | 0.00 | 0.000 |
| H03 | 906.77 | 11 | 37.50 | 56.70 | 62.05 | 5.36 | — |
| H03 | 906.77 | 5 | 37.50 | 56.70 | 60.71 | 4.02 | — |
| H03 | 1027.98 | 11 | 37.50 | 80.36 | 88.75 | 8.39 | — |
| H03 | 1027.98 | 5 | 37.50 | 80.36 | 80.71 | 0.36 | — |
| H03 | 1208.16 | 11 | 37.50 | 100.00 | 100.00 | 0.00 | 0.140 |
| H03 | 1208.16 | 5 | 37.50 | 92.86 | 92.86 | 0.00 | 0.000 |

The added approval raises attainable HAFI in **8 of 15** cases. In the two full-budget cases with loose capacity, HAFI stays at 100% and projected 30-day cost falls by PHP 16.20 for H02 and PHP 50.40 for H03. The other five cases tie on both objectives. In the two full-budget cases with binding capacity, the budget can cover more electricity but laptop availability limits study. A larger budget alone cannot close that gap.

All 27 inputs can meet essentials. The minimum projected 30-day expenses are PHP 225.72 for H01, PHP 600.12 for H02 and PHP 847.80 for H03. Entertainment has a zero essential minimum. Its new appliance option leaves those costs unchanged. None of these scenarios tests recovery from an essential shortfall.

## How much did search add?

The GA proposes activity durations. A minimum-cost flow decoder assigns approved appliances, and repair removes discretionary half-hours when a proposal cannot fit. Both arms share the same starting population and these same operations. The GA uses tournament selection, uniform crossover, mutation and elitism. The control samples new durations independently and retains the best result. Both use 50 initial candidates followed by 100 generations of 48 proposals. The reference optima never enter search.

| Stage | Exact matches | Interpretation |
|---|---:|---|
| Repair of all desired durations | 20 / 27 scenarios | One deterministic result per distinct input |
| Best initial candidate | 706 / 810 pairs | Same starting population for each seed pair |
| Final GA | 790 / 810 runs | 93 improved on initialization, 84 of those reached the optimum |
| Final control | 810 / 810 runs | All 104 initially suboptimal pairs improved to the optimum |

Initialization improved on repair in 165 seed pairs. GA search raised HAFI in 93 runs. Of the 104 initially suboptimal GA runs, nine improved but remained below the optimum and 11 stayed at their starting fitness. There were no energy-only search improvements. Comparing final fitness directly gives **790 ties, 20 control wins and zero GA wins**. At equal HAFI both arms always matched optimum energy. All comparisons used exact rational values.

These five scenarios account for every pair that started below the optimum. The other 22 had 30 exact initial matches each.

| Profile and budget | Laptop cap | Approvals | Exact at start | GA improved | GA exact | Control exact |
|---|---:|---|---:|---:|---:|---:|
| H02 moderate | 6 h | Extended | 1 | 29 | 30 | 30 |
| H03 moderate | 5 h | Extended | 2 | 17 | 10 | 30 |
| H03 tight | 5 h | Original | 8 | 22 | 30 | 30 |
| H03 tight | 11 h | Original | 8 | 22 | 30 | 30 |
| H03 tight | 11 h | Extended | 27 | 3 | 30 | 30 |

### Where the GA fell short

All 20 misses occurred in H03 at PHP 1,027.98 with a five-hour laptop cap and extended approvals. All three outcomes used 2.855 kWh/day, cost PHP 1,027.80 over 30 days, and provided four entertainment and seven lighting hours per day.

| Daily cooling | Daily study/work | HAFI | Gap (pp) | GA seeds | Control seeds |
|---:|---:|---:|---:|---:|---:|
| 8 h | 3 h | 80.7143% | 0 | 10 | 30 |
| 6.5 h | 4 h | 80.5357% | 0.1786 | 12 | 0 |
| 5 h | 5 h | 80.3571% | 0.3571 | 8 | 0 |

Moving one study hour to laptop entertainment saves 55 Wh from study and 35 Wh by replacing an hour of TV. That 90 Wh buys 1.5 cooling hours. The HAFI change is (1.5/10 − 1/7)/4, or about 0.179 percentage points. This explains the small gap between adjacent outcomes. These records cannot establish which genetic operator caused a miss.

## Distribution across activities

The table averages seeds within each model cell and then weights the 15 cases equally. Each row uses the same 38.33% average essential floor. The minimum discretionary fraction measures the least fulfilled share of requested hours above essentials in each plan. Jain's index measures how evenly those fractions are distributed, with 1 indicating equality when service is positive. Neither quantity affects selection.

| GA model | Mean HAFI | Mean normalized gain above floor | Mean minimum discretionary fraction | Mean Jain index |
|---|---:|---:|---:|---:|
| Original approvals | 79.02% | 65.97% | 27.50% | 0.720 |
| Extended approvals | 80.75% | 68.79% | 28.00% | 0.722 |

The exact mean model gain is 1.75 percentage points. The GA achieved a mean gain of 1.74 points before display rounding. Giving each of the three profiles equal weight instead yields 79.12% and 80.57% GA fulfillment, respectively. An average can conceal an activity receiving only essential service. Several H02 moderate cases also admit multiple optimal duration vectors, so a fitness tie need not imply identical hours. Repeated seeds characterize search randomness on these fixed inputs.

## Work and response time

There are 30 model cells but only 27 distinct inputs. H01 reuses 90 pairs across labels. The 900 logical pairs therefore represent 810 executed pairs with seeds 0–29 for each unique scenario. All pairs passed verification. No scenario was skipped, no planner failed and no call exceeded the five-second target.

| Observation per executed call | GA | No-evolution control |
|---|---:|---:|
| New proposals | 4,800 | 4,800 |
| Mean distinct raw proposals | 263.3 | 2,547.6 |
| Mean distinct repaired proposals | 86.4 | 1,244.7 |
| Mean decoder calls including precheck | 297.0 | 3,212.8 |
| Mean decoder cache hits | 5,905.7 | 18,145.0 |
| Mean half-hour deletions including initialization | 1,351.6 | 16,506.9 |
| Mean / median time (s) | 0.232 / 0.224 | 1.049 / 0.946 |
| Slowest call (s) | 0.665 | 2.443 |
| Maximum whole-process peak RSS (KiB) | 94,408 | 94,408 |

The slowest GA call used H03 tight, binding, original approvals, seed 8. The slowest control used H03 tight, loose, original approvals, seed 8. The GA revisited more proposals and required fewer repairs. Equal proposal counts therefore produced different computational work. These measurements cover validation through final plan verification, excluding file I/O, export and UI. In 1,442 of 1,620 calls, the recorded peak memory already equaled its final value before validation began. The peak includes process startup and imports and cannot isolate planner memory or support a memory advantage.

## Evidence and reproducibility

The [frozen plan](CORE_RUN_PLAN.md) and [input manifest](../../inputs/v3/core_manifest.json) preceded execution. The [source snapshot](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/1bbf03d05443dde73bba120ad8dc9a2c9693edcc) identifies the planner and experiment modules. The [execution manifest](../../v3_results/core/manifest.json) records their hashes, the environment and seed policy. The first 420 runs came from the earlier checkpoint. The next 1,200 used the same input bytes, module hashes, settings and recorded environment profile.

| Question | Evidence |
|---|---|
| What was attainable? | [Exact witnesses](../../v3_results/core/references.jsonl) and [matched models](../../v3_results/core/model_comparison.csv) |
| How much did each stage contribute? | [Actual runs](../../v3_results/core/actual_runs.csv), [paired outcomes](../../v3_results/core/paired_runs.csv) and [compressed records](../../v3_results/core/runs) |
| Which observations were reused? | [Logical labels](../../v3_results/core/logical_runs.csv) and [execution counts](../../v3_results/core/execution_counts.json) |
| Which results vary by seed or profile? | [Cell summaries](../../v3_results/core/cell_summary.csv) and [aggregate results](../../v3_results/core/overview.json) |
| How were the results checked? | [Allocation audit](../../v3_results/core/verification.json), [method enumeration](../../v3_results/core/method_check.json) and the complete supplement's file hashes |

The reference calculation visited 109,809 activity-total vectors and assigned appliances using the flow decoder. A separate [method check](../../tools/check_v3_core.py) directly enumerated 310,527 method allocations after activity bounds and before shared capacity limits. It imports no planner code. All 27 scenarios agreed on minimum essential energy and cost, physical and affordable vector counts, optimal objective, the reported best duration vector's optimality and the number of optimal duration vectors. This supplemental check took place after the experiment design was frozen and supplied no search inputs.

The audit recomputes allocation feasibility and arithmetic, checks generation records, pair identities, work counts and coverage, and verifies file hashes. The saved audit predates its own addition to the file manifest, so rerunning it checks one additional file. The compressed records retain every initial candidate once per pair and the best candidate at every generation. The full sequence of later proposals is represented by a digest. The allocation audit checks the digest format and does not replay every proposal.

### Verify the published records

The public archive includes the H01 and H02 run files. The separate `KuryenTipid_V3_H03_Records.zip` supplement contains the 12 H03 run files and complete `v3_results/core/artifact_manifest.json`. Extract the supplement at the repository root in a fresh checkout, replacing the checkpoint manifest. Preserve original file line endings for hash checks. The first command also works without the supplement. The second requires all 27 run files. Without the supplement, use the fresh execution instructions below to generate a complete new set of results.

Run from the repository root with Python 3.12.16. The research scripts use the standard library.

```bash
python tools/check_v3_core.py
python -m experiments.v3.verify_outputs --output v3_results/core --manifest inputs/v3/core_manifest.json
```

### Repeat the study in a new directory

Use a fresh output path on Linux and keep the frozen modules intact. The runner starts each planner in a separate process and executes them sequentially. It can resume an interrupted search from complete seed pairs. Wall time, memory and file hashes that include measurements may differ across executions.

```bash
python -m experiments.v3.run_core --source-commit 1bbf03d05443dde73bba120ad8dc9a2c9693edcc --output ../v3-repeat --stage all
python -m experiments.v3.summarize_core --output ../v3-repeat
python -m experiments.v3.verify_outputs --output ../v3-repeat --manifest inputs/v3/core_manifest.json
```

The cases use synthetic durations, appliance power and fixed energy, a uniform PHP 12/kWh rate and one repeated daily plan. They describe aggregate device hours. They cannot establish clock-time schedulability, household welfare, actual bill savings or population-wide effects. Sequential financial changes belong to the next research step. The live application still uses V2.
