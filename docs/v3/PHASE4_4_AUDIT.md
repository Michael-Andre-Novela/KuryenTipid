# Phase 4.4 completion and audit record

**Historical checkpoint completed: 12 December 2026.** This audit records the V3 research/design specification at Phase 4.4. Later steps implemented the V3 engine, completed the core and sequential experiments, and integrated the V3 app. See [Step 3 results](STEP3_RESULTS.md), [Step 4 results](STEP4_RESULTS.md), and the current [repository README](../../README.md). This historical checkpoint itself added no performance results or household observations.

## 1. Delivered work

- [Scope](SCOPE.md): four research objectives and explicit F01–F16 decisions.
- [Literature and gap](LITERATURE_AND_GAP.md): ten selected studies with inspected-evidence limits; the final paper's minimum of 15 references remains a separate manuscript requirement.
- [Mathematical model](MODEL.md): half-hour resource allocation, disjoint energy/cost accounting, exact essential precheck, and proof that activity-total encoding preserves the model's lexicographic optimum.
- [Algorithm design](ALGORITHM.md): conditional flow decoding, bounded repair, fixed GA settings, processing transformations and attribution logs.
- [Experimental protocol](EXPERIMENTAL_PROTOCOL.md): fully declared small cases, controls, numerical budgets/capacities, sequential events and reporting rules.

The primary design chooses activity-total genes with an exact method-assignment decoder. This replaces the audit's proposed method-per-gene design for the bounded objective; it is not a change to the existing V2 engine. User-approved methods provide duration credit only, and shared capacity is daily aggregate rather than an executable clock-time schedule.

## 2. Review and corrections

The current repository, supplied technical audit, supplied literature packet/Gemini synthesis, Joo's full paper and selected primary publications were reviewed. The supplied AI reviews were treated as review inputs, not as independent V3 experiments. A separate mathematical review checked the actual model and algorithm documents; a separate literature review checked claims across the document set.

The resulting specification carries these corrections:

1. Joo and Choi's Equation (18) already subtracts incurred expense; Figure 3 already checks feasibility and acceptance. Neither mechanism alone is claimed as new.
2. Appliance capacities are shared across methods. Fixed/committed uses reserve capacity as well as energy when using the same resource.
3. Essential affordability comes from the minimum feasible essential flow, not an independent cheapest-appliance sum or a failed GA search.
4. Unconditional method minimums differ from conditional minimum runs; the core includes neither.
5. Jain's index is undefined for an all-zero discretionary vector, and normalized HAFI gain is undefined when the floor is one.
6. Adjustable-energy error is not generally equivalent to a change in electricity rate.
7. Repair restricts a gain/saving ratio to positive saving denominators and has an explicit finite-deletion argument.
8. Sequential checkpoints count completed days from zero; changes apply once before the relevant planning call.

## 3. Verification performed

**Mathematics:** checked the flow-to-allocation mapping, integrality conditions, essential-vector argument, representation equivalence, minimum-cut deletion argument and repair termination. Williamson (2019), Section 5.1, Property 5.5 was inspected for the flow-integrality foundation. The project-specific deductions are identified as such.

**Arithmetic:** direct exact-rational enumeration of 81 candidate method matrices confirmed the four-row fixture in MODEL.md, including 0.06/0.12/0.12/0.18 kWh minima, equivalent 0.75-HAFI optima at a 0.15 kWh allowance, and the PHP 0.36 shortfall example. The audit's shared-fan arithmetic was also independently checked: 3.28 kWh/day and PHP 1,180.80 over 30 days at PHP 12/kWh. These are design checks, not V3 search experiments.

**Protocol:** checked the 15 paired cases/30 model cells; maximum 900 GA and 900 no-evolution runs; 270 sequential trajectories in 90 matched groups; and invocation accounting with shared day-0/day-10 calculations. Actual future calls may be fewer because of reuse or infeasibility. The 5-second response criterion is explicitly an engineering target, not an achieved result.

**Repository:** compared Git tree/blob identities against the starting revision and checked published document contents against local bytes. The phase adds six Markdown files under `docs/v3/` and changes the root README for navigation. All other 78 pre-existing tracked files retain their original blob identities. Runtime code, inputs, historical experiment outputs, verifiers and tests are preserved. Documentation checks cover internal file targets, code/math delimiters and the intended change list. Existing application tests and research runs were not rerun for this documentation-only change.

Starting commit: `fe6375437cbe002bd92efb3806d2a573f078ca22`.

Preserved local V2 engine SHA-256 (`run_ga_study_v2.py`):

```text
458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7
```

## 4. Focused commits

Each design step was pushed to `main` with an expected-head check; no branch history was rewritten.

| Commit | Purpose |
|---|---|
| [8e48fe9](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/8e48fe91148295451738b1d9387b4844895ef101) | Define Phase 4.4 scope and research boundaries |
| [8bc63f0](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/8bc63f0aa73401147761881146565ada2d70e503) | Ground the research gap in inspected literature |
| [8ec5140](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/8ec5140af1234ec63e60bfa39d02d4236d1d0f2f) | Derive the model and exact essential feasibility |
| [f6b620b](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/f6b620b556f72c4756c366bf60609eb78b459e58) | Specify GA decoding, repair and processing steps |
| [df02fd0](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/df02fd0e34d4ce752a881acef6b441e6c403ea9c) | Freeze matched experiments and attribution controls |
| [91130e3](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/91130e34af5f7d073c949f5df2103d7d27a8f1e0) | Clarify completed-day indexing for adaptive updates |

The following documentation commit adds this audit and the README entry point; its identity is available in this file's Git history.

## 5. Remaining boundary

Baldovino and Carlos (2022) remains abstract-only in this review; unavailable full-text features are unknown. The focused literature register is not an exhaustive novelty review or the completed paper bibliography. Synthetic approval choices, appliance powers and availability levels remain assumptions.

At the Phase 4.4 checkpoint, versioned input validation and the exact decoder were the next implementation steps. Those milestones and later experiments and interface integration are now complete. See the [step audits](STEP1_AUDIT.md), [Step 3 results](STEP3_RESULTS.md), [Step 4 results](STEP4_RESULTS.md), and the current [repository README](../../README.md).
