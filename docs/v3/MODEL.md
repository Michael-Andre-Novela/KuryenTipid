# Version 3 mathematical model and derivation

**Phase 4.4 model specification, 12 December 2026; interval-aware clarification, 17 December 2026.** The original core and sequential experiments use 30-minute units; the interval sensitivity experiment also uses 15-minute units. This document defines the V3 model implemented in Steps 1 and 2 and evaluated in [Step 3](STEP3_RESULTS.md) and [Step 4](STEP4_RESULTS.md). Its physical claims concern declared daily aggregate capacities. Its financial claims concern the stated constant effective-rate approximation.

## 1. Definitions and assumptions

An **activity-hour** is one hour of an activity receiving service from exactly one approved method. A **device-hour** is one appliance unit operating for one hour. Each method consumes one device-hour per activity-hour and uses one physical appliance or homogeneous appliance pool. One device can serve several activities, but those uses share its capacity. Several simultaneous methods do not earn duplicate duration credit. Complementary bundles and service to several people at once are outside this definition.

| Symbol | Definition | Unit / domain |
|---|---|---|
| `i`, `j`, `k` | Activity, method for activity, physical appliance/pool | Stable identifiers |
| `n` | Number of adjustable activities | Positive integer |
| `Delta` | Duration increment | 0.25 or 0.5 h (default 0.5 h) |
| `L_i`, `T_i` | Essential minimum and desired activity duration | h/day; `0 <= L_i <= T_i <= 24`, `T_i > 0` |
| `b_ij` | Household approval indicator | 0 or 1 |
| `U_ij`, `P_ij` | Declared method duration cap and average power | h/day in `[0,24]`, W nonnegative |
| `k(i,j)` | Physical resource used by a method | Exactly one resource |
| `Q_k`, `H_k` | Quantity and gross availability per identical unit | Nonnegative integer, h/day in `[0,24]` |
| `r_k` | Device-hours already reserved for disjoint fixed/committed uses | Device-hours/day, between 0 and `Q_k H_k` |
| `c_k` | Net shared resource capacity | `(Q_k H_k - r_k)/Delta` interval counts |
| `E_0`, `E_cyc` | Disjoint fixed and committed-cycle energy | kWh/day, nonnegative |
| `B`, `C_a` | Total cycle budget and already incurred expense | PHP, nonnegative |
| `D`, `R` | Remaining days and prospective effective rate | Nonnegative integer days; PHP/kWh with `R > 0` while planning |
| `y_ij` | Method allocation decision | Nonnegative integer interval counts |

An unapproved method has an effective capacity of zero even if its raw `U_ij` is nonzero. Off-grid duration bounds are rejected rather than silently rounded. Define integer counts `l_i=L_i/Delta`, `t_i=T_i/Delta`, and `u_ij=b_ij U_ij/Delta`; resource capacities `c_k` must also be integers. Fractional wattage, rates, energy and money use exact decimal-to-rational conversion. The 15- or 30-minute grid is a modeling choice, not a physical law. Each declared duration or reservation must lie on the chosen grid; no automatic rounding is performed.

Pooling is allowed only when units are interchangeable for the declared methods, power and availability assumptions. Otherwise use separate resource IDs. The same physical unit must not appear in two independently available pools. Approval means the household accepts duration credit from either method; it does not assert equal thermal comfort or task quality.

## 2. Activity service and shared resources

Convert each decoded method allocation to hours: `x_ij = Delta y_ij`. Then

$$
A_i=\Delta\sum_j y_{ij},\qquad
l_i\leq\sum_j y_{ij}\leq t_i,\qquad
0\leq y_{ij}\leq u_{ij}.
$$

One allocated interval consumes one interval from its physical resource. Summing those uses gives the resource-conservation constraint

$$
\sum_{i,j:k(i,j)=k}y_{ij}\leq c_k.
$$

Quantity increases available device-hours, not the fulfillment credited for a single activity-hour. These constraints establish feasibility in this aggregate model only. Two activities needing the same laptop during the same two-hour window could pass a four-device-hour daily check yet be impossible to schedule. Such windows are not inputs to this model; no clock-time schedule is returned.

If fixed or committed loads use a resource also offered to adjustable activities, reserve their hours in `r_k` as well as accounting for their energy. Otherwise exclude that resource from adjustable inventory. Gross and net availability must not both be deducted.

## 3. Energy, cost and remaining allowance

Power multiplied by operating time gives watt-hours; division by 1,000 gives kWh. Therefore one interval of method `(i,j)` consumes `P_ij Delta/1000` kWh [M1] (i.e., `P_ij/2000` at 30 minutes or `P_ij/4000` at 15 minutes), and

$$
E(y)=E_0+E_{\mathrm{cyc}}+
\sum_{i,j}\frac{P_{ij}\Delta}{1000}y_{ij}.
$$

Average watts are an explicit approximation for variable-power devices. Nameplate ratings or foreign household profiles do not validate a chosen average. Fixed energy, committed cycles, and adjustable methods must account for disjoint consumption. For example, if remaining committed cycles consume a total of `K` kWh, their horizon-average contribution is `E_cyc=K/D`; multiplying by `D` charges `K` once. The implementation accepts the daily equivalent directly; it does not infer it from a cycle total. It does not predict which day each cycle runs. Sequential accounting needs the separately declared cycle ledger, not repeated recharging of completed cycles.

Under a repeated daily plan and one assumed prospective rate, remaining expense is `D R E(y)`. Add sunk expense to obtain

$$
C(y)=C_a+DR E(y)\leq B.
$$

For `D>0` and `R>0`, subtract `C_a` and divide by the positive `DR`:

$$
E(y)\leq a,\qquad a=\frac{B-C_a}{DR}.
$$

`a` is the **total** daily energy allowance. Fixed and cycle energy are already included in `E(y)`; do not subtract their expense again from the budget while retaining them in `E(y)`. The alternative adjustable-only allowance is `a-E_0-E_cyc`, used only when comparing against adjustable energy alone.

This accounting is not a novelty claim: Joo and Choi already use a bill target net of incurred expense, Eq. (18) [R1 in the literature register]. An entered effective rate is a scenario approximation, not an exact utility tariff including every fixed charge, block rate or retrospective adjustment.

## 4. Objective and its interpretation

The primary HAFI remains equal-weight normalized activity duration:

$$
F_i=\frac{A_i}{T_i},\qquad
V=\frac1n\sum_i F_i,\qquad
\text{maximize lexicographically }(V,-E).
$$

This is a project-defined objective inherited from V2, not a validated comfort or welfare scale. Essential minimums are hard constraints; above them, equal weights do not give essential activities extra priority. An interval of activity `i` changes HAFI by

$$
g_i=\frac{\Delta}{nT_i}=\frac1{nt_i}.
$$

Consequently, short targets receive more marginal HAFI per additional interval. Low-energy optional entertainment may be funded before extra cooling. Report the essential floor `V_floor=(1/n) sum_i L_i/T_i` beside HAFI. Optional gain above the floor is `(V-V_floor)/(1-V_floor)`, defined only when `V_floor<1`.

V3 compares exact rational HAFI and energy values; display rounding will not decide feasibility or fitness ties. This differs intentionally from V2's preserved 12-decimal numerical key. Stable identifier ordering makes equivalent results reproducible without claiming a unique optimum.

## 5. Exact flow for a fixed activity vector

Let `z_i=sum_j y_ij` be a candidate activity-total vector. Build this network:

| Arc | Capacity in interval counts | Energy cost per unit of flow |
|---|---:|---:|
| Source to activity `i` | `z_i` | 0 |
| Activity `i` to its method `(i,j)` | `u_ij` | `P_ij Delta/1000` kWh |
| Method `(i,j)` to resource `k(i,j)` | `u_ij` | 0 |
| Resource `k` to sink | `c_k` | 0 |

Request exactly `M=sum_i z_i` units. Sending all `M` saturates every source-to-activity arc, so each activity receives exactly its requested total. Each allocation maps to a flow and each integral flow maps back to an allocation. Method nodes retain distinct operating methods even when they use the same physical resource.

Integer capacities and demands admit an integral minimum-cost solution [M2, Section 5.1, Property 5.5]. Scale the finitely represented rational energy costs by a common denominator if the implementation uses integer costs. Scaling must be exact; a second rounding grid for energy is unnecessary. This gives

$$
f(z)=\min_{y:\,\sum_jy_{ij}=z_i}E(y),
$$

The minimization retains every method and resource constraint above, with `f(z)=+infinity` when the requested flow is impossible. Zero requested flow is valid and still incurs baseline energy. Equal-cost assignments may be multiple; the decoder uses fixed ID order, without a stability objective.

If flow is insufficient, retain a maximum-flow value and a minimum cut. A cut's bottleneck may be a method cap, an approval restriction, or a physical capacity. Summing only the capacities of reachable appliance types is not a sufficient certificate. The exact statement is about the declared aggregate inputs.

## 6. Why checking the essential vector is sufficient

Let `l=(l_1,...,l_n)`. From any allocation with activity totals at least `l`, remove optional intervals until the totals equal `l`. This preserves approval and upper-capacity constraints and cannot increase energy because powers are nonnegative. Thus:

1. If `l` cannot be supplied, no allocation meeting all essentials exists in this model.
2. If it can be supplied, its cheapest decoded allocation is the minimum-energy plan satisfying essentials, not merely a convenient seed.

Therefore

$$
E_{\min}=f(l),\qquad
C_{\min}=C_a+DR E_{\min},\qquad
\text{shortfall}=\max(0,C_{\min}-B).
$$

Check physical feasibility first. Once it is established, affordability is equivalent to `C_min<=B`. A minimum-cut capacity failure has no monetary shortfall solution without changing physical inputs. A solver error or failed stochastic search establishes neither kind of infeasibility.

The proof relies on downward-closed upper-capacity constraints. Unconditional method lower bounds are a possible flow-compatible extension using residual capacities and adjusted demands; they would require a revised essential-vector argument. Conditional minimum runs (`x=0` or `x>=m`) are different disjunctions. Neither is part of this core.

## 7. Why activity-total genes preserve the optimum

Take any feasible method allocation `y` and its totals `z`. Replacing it by a minimum-energy decoding of `z` leaves `V` unchanged and weakly decreases energy. Since `D,R>0`, the replacement stays within budget and cannot worsen the lexicographic objective. Conversely, any affordable decoded vector is a feasible allocation in the original model. Hence the method-allocation formulation and the activity-total formulation have the same best `(V,-E)`.

This is our deduction from the stated model, not a result claimed by an energy-management paper. It justifies the smaller GA chromosome. It does **not** prove GA reaches that optimum: the exact decoder solves appliance assignment conditional on totals, while GA searches those totals. Method-dependent quality, bundles, switching costs, or extra objectives would require a new proof and possibly a different decoder.

Formally, let the feasible set Y contain method allocations satisfying all integer, activity, approval, shared-resource and budget constraints. The optimization is lexicographic maximization of `(V(z(y)), -E(y))` over Y. The equivalent duration problem maximizes `(V(z), -f(z))` over integer vectors `l <= z <= t` with `f(z) <= a`. Neither form asserts that the stochastic GA always finds the global optimum.

For otherwise identical physical and financial inputs on the 30-minute grid, doubling every method count embeds that allocation in the 15-minute grid. Hours, energy, cost and HAFI remain equal. Consequently the exact 15-minute optimum cannot be lexicographically worse than the exact 30-minute optimum when the latter is feasible. The same implication is not guaranteed for independently run finite GA searches. The fine grid can have strictly better attainable HAFI.

## 8. Sequential state and rate changes

Let `s` be the number of completed days, starting at zero, in an `N`-day cycle. At the next planning checkpoint, `D_s=N-s`; planning applies for `s=0,...,N-1`, and `s=N` is the completed-cycle state. Recalculation uses only observed incurred cost `C_a,s`, current prospective rate `R_s`, current capacities and current requirements. Apply the selected plan to the next simulated day; record actual or explicitly simulated energy `E_s,actual` and any disjoint expense adjustment `b_s`. Update

$$
C_{a,s+1}=C_{a,s}+R_{s,\mathrm{actual}}E_{s,\mathrm{actual}}+b_s.
$$

When an expense event is observed before planning, add it to incurred cost before that decision and do not add it again at day end. The core experiment fixes this ordering. Rate changes affect future expense; they do not reprice `C_a,s`. Replanning assumes the current rate remains in force over the remaining horizon, without foresight of later shocks. This is repeated certainty-equivalent planning, not globally optimal stochastic control.

The model also distinguishes a consumption error from a rate change. If only adjustable consumption is multiplied by `1+delta`, then `E_actual=E_plan+delta E_adjustable`. For positive adjustable energy, remaining-horizon affordability under that uniform error requires `delta <= (a-E_plan)/E_adjustable`. A rate change affects the price of baseline energy too. If adjustable energy is zero, do not divide by it. This is an analytic sensitivity identity; the core does not fit an uncertainty distribution or reserve policy.

## 9. Status and boundary handling

| Condition | Required interpretation |
|---|---|
| Nonfinite values, negative physical inputs, bad references, off-grid durations | Invalid input; do not optimize. |
| `D=0` | Completed cycle: report incurred expense/budget comparison, no daily allowance or new GA plan. A rate is not required; if supplied, it must remain valid. |
| `D<0`, noninteger days, `R<=0` | Invalid for this planning mode; no division or silent replacement. |
| `C_a>B` | Valid exhausted-budget state; report essential financial shortfall when physical essentials are possible. |
| No adjustable activities | Explicit baseline-only cost/affordability response; HAFI is not defined, GA not invoked. |
| Positive essential demand with no approved route or insufficient capacity | Aggregate physical infeasibility, with a capacity certificate. |
| No optional duration (`L_i=T_i` for all activities) | Return the certified essential plan if affordable; normalized gain above the floor is not defined. |
| Decoder/verification failure | Computation failure, distinct from infeasibility; no unverified recommendation. |

## 10. Hand-checkable design fixture

Two activities each have `L=0.5 h`, `T=1 h`. Each accepts either a shared 60 W resource or a shared alternative consuming 120 W for activity 1 and 180 W for activity 2. Each resource has 1 device-hour available; each method cap is 1 h. Baseline energy is zero. These are arbitrary numerical fixtures, not Philippine appliance measurements. The following table uses the 30-minute grid explicitly.

| Totals `z`, in interval counts | Minimum energy, kWh/day | HAFI | Cheapest method counts `(1 cheap, 1 alternative, 2 cheap, 2 alternative)` |
|---|---:|---:|---|
| `(1,1)` | 0.06 | 0.50 | `(1,0,1,0)` |
| `(1,2)` | 0.12 | 0.75 | `(0,1,2,0)` |
| `(2,1)` | 0.12 | 0.75 | `(1,1,1,0)` |
| `(2,2)` | 0.18 | 1.00 | `(0,2,2,0)` |

At allowance 0.15 kWh/day, both middle rows are equivalent optima. At 0.059 kWh/day, essentials are unaffordable; at `D=30`, `R=12`, the required extra amount is `(0.060-0.059)*30*12 = PHP 0.36`. Reducing combined resource availability below the required one device-hour makes essentials physically impossible instead. At the same 0.15 kWh/day allowance, the finer 15-minute grid attains HAFI 0.875 at 0.15 kWh/day. Direct rational enumeration checks these fixtures, not a new V3 performance experiment.

At exactly the minimum essential cost, HAFI is not necessarily limited to the essential floor if an additional zero-power method interval can be supplied. The precheck certifies affordability, not optimal discretionary fulfillment.

See [mathematical formulation verification](MATH_FORMULATION_VERIFICATION.json) and the read-only verifier `tools/verify_v3_math_formulation.py` for independent tiny-instance enumeration, boundary tests, archive arithmetic and interval embedding checks. The verification does not rerun the archived GA experiments.

## Sources for mathematical foundations

**M1.** R. Grisso, M. A. Walker and J. Ignosh, *Estimating Appliance and Home Electronic Energy Use*, Virginia Cooperative Extension, publication 2901-9014 (BSE-301NP). [Institutional source](https://www.pubs.ext.vt.edu/content/pubs_ext_vt_edu/en/2901/2901-9014/2901-9014.html), section “Estimating Energy Consumption.” Supports watts-times-hours conversion and energy-times-rate accounting, not our chosen household parameters.

**M2.** D. P. Williamson, *Network Flow Algorithms*, Cambridge University Press, 2019. [DOI](https://doi.org/10.1017/9781316888568); [author-authorized electronic edition](https://www.networkflowalgs.com/). Chapter 2 supports maximum flow/cuts; Chapter 5, Section 5.1, Property 5.5 supports integrality. Section numbers avoid differing print/electronic pagination. The network mapping, essential-precheck argument and representation proof above are project deductions under explicit assumptions.

**R1 and application precedents:** see [the inspected literature register](LITERATURE_AND_GAP.md). The HAFI definition comes from the [preserved V2 model](../RESEARCH_MODEL.md); no external source is claimed to validate it as a welfare measure.
