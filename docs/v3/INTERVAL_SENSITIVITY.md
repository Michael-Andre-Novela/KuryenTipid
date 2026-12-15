# Time interval sensitivity experiment

The experiment asks whether 15-minute increments can increase activity fulfillment within the original electricity budget. It uses eight archived synthetic cases. H01, H02, and H03 each contribute a tight and a moderate case. H02 and H03 use extended appliance approvals and binding laptop capacity in those cases. The remaining two cases use H03 with loose laptop capacity at the moderate and full-desired budgets.

For each case, the budget, rate, activity targets, essential minimums, appliance approvals, and capacities were identical across intervals. The model stored durations in integer units of the chosen interval and computed energy using the corresponding fraction of an hour. Exact enumeration evaluated all activity-total vectors. The GA used ten seeds (0–9) and 4,800 new proposals per run at each interval. Mutation step sizes stayed fixed in units, so the same step spans half as many minutes on the finer grid. The exact comparison isolates the duration interval. The GA comparison includes the resulting change in the size of mutation moves.

| Case | HAFI at 30 min | HAFI at 15 min | Projected 30-day cost at 30 min | Projected 30-day cost at 15 min |
|---|---:|---:|---:|---:|
| H01 tight | 55.56% | 58.33% | ₱244.80 | ₱251.10 |
| H01 moderate | 83.33% | 83.33% | ₱307.80 | ₱307.80 |
| H02 tight, binding | 62.50% | 64.58% | ₱636.30 | ₱641.25 |
| H02 moderate, binding | 84.38% | 84.38% | ₱730.80 | ₱730.80 |
| H03 tight, binding | 60.71% | 62.28% | ₱898.20 | ₱906.30 |
| H03 moderate, binding | 80.71% | 80.71% | ₱1,027.80 | ₱1,027.80 |
| H03 moderate, loose | 88.75% | 88.75% | ₱1,027.80 | ₱1,027.80 |
| H03 full-desired, loose | 100.00% | 100.00% | ₱1,125.00 | ₱1,125.00 |

The table reports exact optimal HAFI and projected spending at that HAFI. Each tight case gained 15 minutes of entertainment per day with other activity durations unchanged and total spending within budget. HAFI and spending tied in the other five cases. The GA matched the exact HAFI and energy in 73/80 runs at 30 minutes and 70/80 runs at 15 minutes. In the H03 moderate case with binding capacity, matches fell from 3/10 to 0/10. All 160 returned GA plans passed the planner's independent allocation checks. Median GA runtime in this replay was 0.24 seconds at 30 minutes and 0.29 seconds at 15 minutes. In H03 the number of vectors before budget and capacity checks increased from 6,237 to 78,897.

The experiment supplements the frozen core study. Its results apply to the eight tested scenarios, and the solver seeds repeat the same synthetic cases.

## Reproduction

Run from the repository root. Each row includes a scenario fingerprint, exact fitness, allocation hours, and the ten GA run results. Elapsed seconds exclude exact enumeration and may vary by machine and by overlap between the runner's two workers.

```bash
python -m experiments.v3.run_interval_pilot > interval-results.jsonl
```

The [run archive](../../v3_results/interval_sensitivity/results.jsonl) records the results from the interval aware planner.
