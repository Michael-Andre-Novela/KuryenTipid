# KuryenTipid — Research context and locked mathematical model

**Project:** KuryenTipid: An Adaptive Genetic Algorithm-Based Approach to Household Energy Optimization Under Financial Constraints
**Course:** CSC171 (Algorithms).
**Study status:** Final computational experiments archived; empirical parameter validation and manuscript submission are separate tasks.

## 1. Research scope (keep fixed)

Problem: Filipino households with limited electricity budgets must balance necessary and desired electricity-dependent activities. Reducing kWh alone may sacrifice activities that households need. KuryenTipid allocates daily activity durations within a financial limit, protects user-defined essential minimums, and recalculates a plan after changes in the remaining budget.

Research question: How can a Genetic Algorithm (GA) maximize measurable household activity-duration fulfillment within a limited electricity budget while preserving essential activity requirements and adapting to incurred spending?

Objectives:
- Generate feasible activity-centered electricity allocations that maximize normalized duration fulfillment, then minimize energy among equal-fulfillment solutions.
- Preserve essential activity minimums and identify when those requirements cannot be afforded.
- Recalculate allocations using incurred costs and remaining billing days when spending changes.

This is a simulation-based computational study. No household bills, interviews, meter readings or primary data are available. Use secondary sources to inform synthetic inputs; do not claim representative households or empirically validated savings. The central method is GA only. Do not introduce solver comparisons, algorithm-superiority benchmarking, smart-home hardware, appliance scheduling by clock time, or unrelated research directions. Do not change the locked objective or add arbitrary preference weights. No claim of first-of-its-kind novelty.

## 2. Locked formulation

Indices and units:
- i = adjustable activity, j = household-accepted electrical method for activity i; n = number of adjustable activities.
- x_ij = daily operating hours allocated to method j of activity i; P_ij = average power in watts; H_ij = maximum available method hours/day.
- L_i = essential minimum duration, T_i = desired duration (0 <= L_i <= T_i, T_i > 0).
- E0 = fixed/nonadjustable energy, kWh/day; B = billing-period budget (PHP); Ca = cost already incurred (PHP); D = remaining days; R = assumed effective electricity rate (PHP/kWh).

Equations:

```
E(x) = E0 + sum_i sum_j (P_ij * x_ij / 1000)   [kWh/day]
A_i(x) = sum_j x_ij                            [hours/day]
F_i(x) = A_i(x) / T_i                          [0,1]
V(x) = (1/n) * sum_i F_i(x)                    [HAFI, 0,1]
C(x) = Ca + D * R * E(x)                       [PHP]
```

HAFI = Household Activity Fulfillment Index. It measures normalized duration fulfillment, NOT subjective satisfaction, utility, comfort, or welfare. Equal activity weights are an explicit modeling assumption. Fixed loads are not included in HAFI. Alternative methods must be accepted by the household and used for nonoverlapping coverage of the same activity; they are not necessarily equivalent in comfort. Avoid double-counting consumption or activity time.

Hard constraints:

```
Ca + D * R * E(x) <= B
L_i <= A_i(x) <= T_i
0 <= x_ij <= H_ij
x_ij = 0.5 * k_ij; k_ij is a nonnegative integer
```

Daily energy assumes the same allocation repeats over D days and a constant effective tariff. Device capacity, nonoverlap and shared-device availability must be respected if included. The latest pilot has separate devices and one method per activity, not clock-time scheduling.

### Fitness: lexicographic, not a weighted sum

For feasible chromosomes only, maximize the tuple `(V(x), -E(x))`: maximize HAFI first; when equal, prefer lower energy. The conceptual secondary objective is to minimize energy without lowering achieved fulfillment. GA is a heuristic and does not certify a global optimum. Use tournament/rank comparisons on the tuple rather than a scalar weighted sum. Infeasible chromosomes cannot outrank feasible ones.

### Essential feasibility and budget recovery

First check whether essential activity requirements can physically be met without a budget constraint. If not, report physical/service infeasibility. Otherwise obtain a reliable minimum essential energy `Emin` under physical constraints. In the current independent one-method-per-activity model this is exactly `E0 + sum_i(P_i * L_i / 1000)` when minimums are grid-aligned and available. With independent alternatives, fill minimum durations using the lowest-power available half-hour increments subject to method capacity. This is a feasibility precheck, not a competing research algorithm. For coupled constraints, a more rigorous feasibility check would be needed.

```
Cmin = Ca + D * R * Emin
Shortfall = max(0, Cmin - B)
Remaining budget = B - Ca
Daily budget = (B - Ca) / D
Daily energy allowance = (B - Ca) / (D * R), for D > 0 and R > 0
```

If Cmin > B, report the shortfall and do not silently cut essential requirements. GA failure alone does not prove infeasibility. If D or R is invalid, handle separately; do not divide by zero. For midcycle updates, replace Ca and D with updated values and rerun the same GA and constraints. Past spending is sunk.

## 3. GA methodology

Chromosome: integer half-hour counts for each adjustable activity-method pair. Decode to daily hours. Perform essential feasibility precheck, initialize feasible population including an essential seed, calculate lexicographic fitness, select parents, cross over, mutate, repair, preserve elites, and return best feasible candidate at termination.

Latest pilot implementation uses one gene per activity (one method per activity), population 50, 100 generations, tournament size 3, uniform crossover, mutation probability 0.18 per gene with step chosen from {-2,-1,+1,+2}, two elites, 30 seeds (0–29). Repair clips genes to minimum/target bounds then removes optional half-hours with lowest marginal HAFI per kWh until affordable. It never removes required minimums. Both fitness tuple components are rounded to 12 decimals in Version 2 for numerical comparisons. Report HAFI, energy, projected cost, activity allocations, and shortfall/feasibility status. Repair itself influences search outcomes; do not attribute all feasibility to evolutionary search.

The multi-method formulation is the intended model; the latest experimental implementation is a restricted instance. Do not claim that method substitution has already been experimentally tested. See FINAL_RESULTS.md and SOURCES_AND_ASSUMPTIONS.md for the completed experiments and evidence boundaries.
