# Phase 4.4 — Version 3 design and research scope

**Historical status at the Phase 4.4 design review, 12 December 2026.** This document records the design at that checkpoint. Subsequent work implemented the V3 engine, completed the core and sequential experiments, and integrated the V3 interface. See [Step 3 results](STEP3_RESULTS.md), [Step 4 results](STEP4_RESULTS.md), and the current [repository README](../../README.md). The starting repository commit is `fe6375437cbe002bd92efb3806d2a573f078ca22`.

## Research question and objectives

KuryenTipid continues to study allocation of electricity-dependent activity durations under a household budget, with hard essential requirements and recalculation as conditions change. V3 asks:

> Within a declared daily aggregate model, how do user-approved appliance alternatives and shared appliance limits affect attainable activity fulfillment and essential affordability, and how reliably does the GA obtain feasible, high-quality plans as the remaining budget and prospective electricity rate change?

Four objectives define the extension:

1. Formulate activity-duration allocation among approved appliance methods, with shared device-hour capacity and essential minimums.
2. Diagnose aggregate physical infeasibility separately from financial shortfall using an exact minimum-essential-energy calculation.
3. Evaluate the GA against small exact references and matched internal baselines, separating model benefit from initialization, repair, decoding, and evolution.
4. Evaluate repeated recalculation under controlled expenditure and rate changes, reporting fulfillment, affordability, and plan changes.

These are computational objectives. Synthetic inputs cannot establish actual household savings, welfare, adoption, or representativeness of Filipino households. No title change is required by this scope.

## Feature decisions

The identifiers preserve the earlier feature discussion. A retained feature is not automatically a novel contribution.

| Feature | Phase 4.4 decision | Boundary |
|---|---|---|
| F01 Multiple appliance methods | Core | Different approved methods can cover different portions of one activity's duration. |
| F02 Approved substitution | Core | Explicit approval and method-hour upper limits; approval grants duration credit, not equivalent comfort. |
| F03 Essential requirements | Core, extending V2 | Hard activity minimums; never silently reduced to satisfy a budget. |
| F04 Shared capacity and quantity | Core | Aggregate device-hours for a physical appliance or homogeneous pool; no clock-time schedule. |
| F05 Essential feasibility and shortfall | Core | Exact flow precheck; physical failure and monetary shortfall are different outcomes. |
| F06 Repeated recalculation | Core extension | Update incurred cost, days remaining, current inputs and prospective rate. Future shocks are not visible to the planner. |
| F07 Preference weights | Optional later sensitivity | Equal activity weights remain the primary objective. Any alternative weights require a separate labeled protocol. |
| F08 Fairness | Evaluation metric | Report discretionary fulfillment and its distribution; it is not an extra objective. |
| F09 Contingency reserve | Deferred experiment | A possible fraction of discretionary margin, not a robustness guarantee; not part of the core. |
| F10 Plan stability | Evaluation metric | Measure both activity-duration and appliance-allocation changes. No stability objective in the core. |
| F11 Consumption uncertainty | Optional later sensitivity | Distinguish adjustable-power error from a rate change; do not invent probability distributions. |
| F12 Appliance inventory | Required input schema | Appliance identity, quantity and availability support the model. Interface implementation follows validation. |
| F13 Energy accounting | Required preprocessing | Separate fixed energy, committed cycle energy, and adjustable method energy without double counting. |
| F14 Saved profiles and records | Existing app capability | Future V3 records need explicit schema/model versions; historical V2 records remain interpretable. |
| F15 Expense entry/tracking | Retain manual input | Existing incurred-cost input supports recalculation; automated tracking is deferred. |
| F16 Research dashboard | Deferred | Tables and exported experiment records are sufficient for the research stage. |

Complementary appliance bundles, simultaneous service credit, individual household-member schedules, thermal-comfort equivalence, optimized appliance cycles, time-of-use/block tariff calculation, PV/storage control, IoT, forecasting, and additional multiobjective algorithms are outside this extension.

## Model and algorithm decisions

An activity-hour earns credit once and uses one appliance unit through one approved method. Appliances shared by several activities must share one capacity record. A desired duration is capped at 24 hours per modeled daily activity; parallel service to several people requires a different model.

The primary chromosome contains **one integer half-hour total per activity**. An exact minimum-cost flow decoder assigns those totals to methods and appliances. This is an explicit revision of the audit's proposed method-per-gene encoding: for the selected objective, method allocation can be optimized conditionally without removing any achievable optimum. GA still searches the activity totals. The mathematical document proves the reduction and states when it would fail.

The decoder also provides the essential seed and exact aggregate feasibility diagnosis. These contributions must be reported separately from evolutionary improvement. An exact decoder does not make the outer GA exact or demonstrate that GA is necessary.

## Evidence and version boundaries

[Joo and Choi (2017)](LITERATURE_AND_GAP.md#1-what-the-closest-studies-already-establish), Eq. (18), already subtract incurred expense from a consumer's bill target, and their Fig. 3 includes a feasibility/acceptance loop. Consequently, a remaining-budget equation or a feasibility check alone is not our claimed gap. The focused literature register distinguishes inspected full text, inspected abstracts, and unresolved access; an unavailable paper is not evidence that a feature is absent.

The existing [V2 formulation](../RESEARCH_MODEL.md), data, experiment outputs, app, and verifier scripts remain the historical computational evidence. The old formulation's scope restrictions describe that archived version; this document explicitly defines the separately versioned V3 extension. Existing V2 results cannot be relabeled as evidence for shared-device allocation or repeated V3 updates. A repository date is not evidence of a submission deadline.

The professor's minimum of 15 references applies to the eventual paper. This phase's focused evidence register is not the finished manuscript bibliography.

## Deliverables and next implementation gates

Phase 4.4 produces this scope, a literature/gap register, a derived mathematical model, an algorithm/data-flow specification, an experimental protocol, and an audit record. The README links the completed set.

The next phase should implement the versioned inputs and exact feasibility/decoding component first, check them against independently enumerated tiny cases, then add GA and its attribution logs. Only verified algorithms proceed to the specified experiments; only verified V3 outputs proceed to interface integration. No V3 run count, benefit, scalability result, or acceptance claim is asserted in this design phase.
