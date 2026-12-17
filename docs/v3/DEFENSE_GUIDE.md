# KuryenTipid V3 — research defense guide

Use this as a preparation aid, not additional evidence. The paper reports controlled synthetic simulations. Cite the revised manuscript, RRL, and archived experiment records for claims.

## 60-second overview

KuryenTipid investigates how a household can allocate the daily hours of electricity-dependent activities within a limited remaining bill budget. Instead of optimizing electricity use alone, it maximizes the Household Activity Fulfillment Index while protecting declared essential hours and enforcing the capacities of approved appliances. The GA searches activity-duration vectors. An exact flow decoder finds the cheapest physically valid appliance assignment for each vector, and the precheck distinguishes physical infeasibility from a financial shortfall. Controlled experiments show that approving alternative methods increased attainable HAFI in eight of fifteen matched cases. The GA reached the exact objective in 790 out of 810 runs, while a matched internal sampling control reached it in 810 but used more measured decoder work and runtime. Replanning twice completed 70 of 90 simulated billing cycles within budget; twenty stopped at an essential shortfall. The findings demonstrate the modeled approach and its limits, not measured household savings or universal GA superiority.

## Likely panel questions

**1. What is the gap, and what makes it different from related work?**  
Joo and Choi already account for incurred costs under a bill target. Baldovino and Carlos already apply GA to daily appliance-category operating hours in a Philippine context. Khan et al. examine consumer-budget priorities; other reviewed work studies flexible-load scheduling and recurring advice. Our bounded contribution is the controlled evaluation of household-approved alternative appliance methods sharing aggregate device capacity, essential physical/financial diagnosis, and remaining-budget replanning. We do not claim that nobody has combined such components before.

**2. Why separate RRL, Introduction, and Methodology?**  
The Introduction states the affordability problem, scope, research question and objectives. Section II establishes prior work, relates it to model assumptions, and identifies the specific evaluation gap. Section III explains exactly how our own formulation and experiments implement those ideas. The related literature is not the experimental evidence.

**3. What exactly is fitness?**  
For activity i, fulfillment is A_i/T_i. HAFI is the arithmetic mean of these ratios. Rank feasible candidates by (HAFI, -daily energy), lexicographically. A higher HAFI always wins; minimum energy breaks ties. The budget, approval, minimum duration and resource constraints are hard bounds, not soft score penalties.

**4. Why use GA if the matched internal control attained more exact solutions?**  
The GA is the implemented duration-search procedure being evaluated, not assumed to be superior. Evolution improved HAFI beyond shared initialization in 93 of 810 runs; the GA attained both exact objective components in 790/810 versus 810/810 for the matched control. On the archived setup, mean elapsed time was 0.232 versus 1.049 seconds and mean decoder calls were 297.0 versus 3,212.8. This demonstrates a case-specific quality/work trade-off. It does not establish necessity, equal computation budgets, or general superiority.

**5. Does the GA guarantee optimality?**  
No. For a fixed activity-total vector, the exact integral minimum-cost flow provides the least-energy admissible assignment. The minimum-essential assignment yields a correct feasibility and cost precheck under the specified aggregate model. However, the GA explores activity totals heuristically; independent exact enumeration provides correctness references on small synthetic instances.

**6. How does repair work?**  
Clip each gene to its essential/desired interval bounds. When assignment is physically infeasible, remove an optional activity interval on the failed cut with the smallest HAFI loss. When the decoded plan is unaffordable, remove an optional interval using the ratio of HAFI loss to direct energy saving, with an explicit rule when energy savings are zero. Re-decode after each deletion; essential minima are untouched. The certified essential vector guarantees termination for normal certified feasible cases. This guarantees feasibility restoration, not optimal repair. Both compared arms use repair, so the no-evolution control does not isolate repair's own effect.

**7. Why 0.18, 0.55, and 1.10 for the budget levels?**  
They are preselected fractions of the discretionary energy gap between restricted-profile essential and desired energy: tight makes 18% of the gap affordable, moderate 55%, and full desired adds a margin equal to 10% of the gap. For a 30-day cycle at PHP 12/kWh, round 360 times [essential energy + alpha times (desired minus essential energy)] to cents. H03 moderate is PHP 1,027.98. The supplementary sweep varies alpha across eleven sampled values and tests negative-margin shortfalls. The factors are scenario choices, not measured income groups.

**8. What does adaptive mean?**  
At a checkpoint, retain the actual simulated accrued expense, update remaining days and prospective rate, recheck the essential minimum, and rerun the same GA if a policy update is scheduled. There is no adaptive mutation tuning, learned behavior, or future-rate forecast.

**9. Why did repeated replanning not always recover?**  
If the cheapest physically feasible essential plan costs more than the remaining budget, no allowed optional-service reduction can solve the deficit. At the second expense shock, H02 and H03 have essential shortfalls of PHP 8.30 and PHP 15.62. Repeated updating completes 70 of 90 starts within budget, not 90/90. Stopped traces are not successful completions or savings.

**10. What if an appliance becomes unavailable?**  
Physical failure and affordability failure are separate. Removing the sole approved essential study laptop in H02 and H03 gives two distinct outage states with twenty indexed diagnostics; added money alone does not make the unavailable device assignable. A changed approved inventory would require a new feasible model input.

**11. Does a laptop really provide the same service as a TV? Does HAFI measure welfare?**  
Approval makes the alternative eligible for equal duration credit by model definition. It does not imply equal comfort, quality or satisfaction. HAFI evenly weights normalized fulfillment ratios, which yields larger marginal credit for shorter desired durations. Essential minima protect declared requirements but do not guarantee fairness among discretionary services.

**12. Why not actual household experiments?**  
The current study deliberately uses hypothetical frozen inputs for controlled comparisons and exact verification. PSA context supports the relevance of categories and manufacturer/retailer figures provide retrospective equipment-rating context, not measured household runtimes or bills. The assumed PHP 12/kWh and activity durations are not empirical estimates for a sampled population. Field validation requires consented inventories, actual usage, energy readings, tariff/bill records, preferences and independent evaluation across households.

**13. Why these grid intervals?**  
The main study uses 30-minute intervals and a supplementary pilot compares 15-minute intervals on eight matched cases. The finer grid includes every coarser feasible solution, so the exact optimum cannot worsen; three cases gain HAFI. However, changing the grid also changes the search-space size and mutation step in minutes. GA exact attainment was 73/80 versus 70/80; finer discretization does not inherently improve heuristic search.

**14. Can someone reproduce the results?**  
Yes, within the studied scope. The pinned public research files and dated replay are documented in REPRODUCIBILITY.md. The fresh sequential run has 279 exact decompressed ledger rows, and interval replay has 160 equal non-runtime results. The core and budget archives were reverified rather than fully rerun, with independent core exact enumeration. The original sequential environment is unknown and not overwritten. Reproducibility is not field validation.

## Numbers worth memorizing

| Quantity | Value |
|---|---|
| Core design | 15 matched case pairs; 27 distinct inputs; 810 actual seeds per arm |
| Full GA | 50 initial proposals; 100 generations × 48 new proposals = 4,800 new proposals |
| Main objective attainment | 790/810 GA vs 810/810 sampling control |
| Appliance-model exact HAFI effects | 8 higher HAFI; 2 equal HAFI with lower energy; 5 ties |
| Replanning within-budget completions | 30/90 static; 60/90 one update; 70/90 repeated |
| Sensitivity | 160 interval runs; 990 budget calls (900 feasible exact, 90 shortfalls) |
| Replay | 279 ledger rows (270 core + 9 catalog); 197 distinct optimizer calls; 20 outage diagnostics |

Avoid claims like "guaranteed savings", "all households", "100% recovery", "GA is the best algorithm", "first ever", or "field-validated". Say "under the stated synthetic constraints", give the correct denominator, and distinguish the exact reference from a GA result.
