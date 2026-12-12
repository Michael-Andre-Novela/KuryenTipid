# V3 step 1 — input and exact-decoder implementation audit

**Historical checkpoint completed: 12 December 2026.** This audit covers the initial V3 input and exact-decoder implementation. The GA and repair were added in Step 2, core experiments in Step 3, sequential financial experiments in Step 4, and the V3 interface in the later application integration. See the linked step audits and current [repository README](../../README.md).

Starting repository revision: `6c9a1ab1f6abe8692c5878b2faad18a956fd2896`.

## 1. Delivered components

| Component | Responsibility |
|---|---|
| `kuryentipid_v3/model.py` | Strict versioned inputs, exact decimals, half-hour normalization, unique physical identities, immutable records and scenario fingerprints |
| `kuryentipid_v3/flow.py` | Deterministic integral minimum-cost flow, residual rerouting and cut witnesses |
| `kuryentipid_v3/decoder.py` | Activity/method/resource graph, exact energy scaling, conditional decoding and essential physical/financial diagnosis |
| `kuryentipid_v3/verify.py` | Separate allocation arithmetic and constraint checks |
| `kuryentipid_v3/cli.py`, `__main__.py` | Read-only runnable diagnostics with exact JSON values, display summaries and implementation hashes |
| `examples/v3/` | Two synthetic inputs: the small design fixture and the shared-laptop H02-derived case |
| `tests/test_v3_*.py`, `tests/v3_reference.py` | Boundary tests, faulty-witness tests and independent raw-method enumeration |

The [usage guide](INPUT_AND_DECODER.md) specifies the API, input/output schemas, example commands and status interpretation. No new external runtime dependency was added.

## 2. Verification results

Executed under **Python 3.12.16**:

```bash
python -m unittest discover -s tests -p "test_v3_*.py" -v
```

**91 tests passed.** This count includes the following suites; parameterized comparisons within a test are reported separately, not added to the unit-test count.

| Suite | Tests | Main evidence |
|---|---:|---|
| Input model | 39 | Exact decimals/grid, references, quantities/reservations, versioning, invalid inputs, canonical hashes and bounded numeric representation |
| Flow core | 14 | Residual reassignment, parallel arcs, large exact costs, partial-flow cuts and 120 flow-value comparisons across 24 independently enumerated tiny graphs |
| Decoder boundaries | 12 | Physical versus financial outcomes, baseline/completed states, no double charging, invalid totals and deliberate solver/witness corruption |
| Independent reference | 10 | 1,280 requested-vector comparisons across 320 bounded scenarios, plus 320 essential prechecks; raw-graph cut checks and a chained reassignment fixture |
| CLI | 16 | Actual command execution, examples, exact/display distinction, source hashes, input errors and exit statuses |

The direct-method reference imports no production schema, decoder, flow solver or evaluator. It reconstructs bounds, approval, capacity and energy from the raw fixture. Its explicit enumeration limit raises an error rather than labeling an unfinished search optimal.

Every successful decoder result is re-evaluated from its method matrix. Flow witnesses are checked for capacities, conservation and exact cost; residual negative cycles would reveal a cheaper conditional assignment and cause computation failure. Incomplete flow requires a checked minimum-cut certificate. Tests deliberately inject incorrect costs, a feasible but nonminimal assignment and a false cut to confirm these are not accepted as household diagnoses.

There were no discrepancies in the declared correctness comparisons. These checks do not establish GA quality, scalability or representative household outcomes. The five-second full-GA planning criterion from the protocol has not been evaluated by this step. Existing V2 application/experiment suites were not rerun because their code and artifacts were unchanged; preservation was checked by repository identities.

## 3. Reproduced examples

| Check | Exact daily energy | Projected remaining-cycle total | HAFI |
|---|---:|---:|---:|
| Shared-device fixture, totals `(a=1,b=2)` half-hours | 0.12 kWh | PHP 43.20 | 0.75 |
| Shared-laptop essential precheck | 1.667 kWh | PHP 600.12 | 0.40 |
| Shared-laptop supplied totals `cooling=8, lighting=10, study=8, entertainment=4` | 1.795 kWh | PHP 646.20 | 2/3 |

In the last case, the same laptop supplies four hours of study and two hours of entertainment within its six-hour capacity. The durations were supplied to the decoder; they were not found by GA. Output includes full normalized assumptions and method assignments, so these figures can be reproduced using the commands in the guide.

The documented four-vector toy fixture also retains the exact 0.06/0.12/0.12/0.18 kWh conditional minima. A 0.059 kWh/day allowance has a PHP 0.36 essential shortfall at 30 days and PHP 12/kWh. These examples are synthetic arithmetic checks.

## 4. Review and implementation decisions

The schema, flow core and independent reference were developed as separate components. A read-only review checked the final decoder/verifier against the Phase 4.4 mathematics. The following implementation choices are explicit:

- Raw inputs and normalized audit inputs have different units and shapes; normalized output cannot be silently re-imported as hours.
- Numeric representation limits protect exact conversion and canonical serialization. They are not household parameter assumptions.
- A fixed-total `FEASIBLE` result certifies physical assignment; `within_budget` states affordability. Essential precheck has separate financial-shortfall statuses.
- A physical failure takes precedence over a monetary diagnosis. A computation failure is neither physical nor financial infeasibility.
- Completed cycles bypass planning, and baseline-only cases have no HAFI.
- At the Step 1 checkpoint, conditional decoding was stateless and the GA cache and repair loop had not yet been implemented. Step 2 added and audited both.
- The CLI prints JSON to stdout and neither modifies the input nor writes V2 history/results.

## 5. Preservation and focused commits

The step adds 17 files: seven V3 package modules, six test/reference files, two example inputs and two implementation documents. The only edited pre-existing file is the README. All other **84 pre-existing tracked files** retain their original Git blob identities, including the Phase 4.4 design documents, V2 engine, application, original inputs, stored research outputs, tests and verifiers.

Preserved V2 engine SHA-256:

```text
458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7
```

| Commit | Purpose |
|---|---|
| [2e2b49c](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/2e2b49c1c0e3ecb69cb344d4175b65e4ff185d49) | Add the exact minimum-cost flow core and its independent checks |
| [924f748](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/924f7485098168b607276d3bc5f1c7a909e47a12) | Add versioned input validation and fingerprints |
| [afaaeeb](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/afaaeebfd47bd862cd9debf7474f93fa845f3189) | Add the conditional decoder, allocation verifier and essential diagnosis |
| [b09078e](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/b09078e522c8d53a891ef4fbf614e2506d65b7a2) | Add independent method-enumeration comparisons |
| [8393906](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/83939067e3372c2193436736e9242378ef4e4b5d) | Add runnable exact diagnostics, examples and CLI checks |

The following documentation commit adds the guide, this audit and the README update. Each step was pushed with an expected-head check; branch history was not rewritten. Published source/document identities and internal file links were checked against the final tree.

## 6. Next boundary

The input/decoder correctness gate is complete. Next is the separately implemented V3 GA, including the specified monotone repair, initialization diagnostics, decoder-work accounting and contribution logs. Research experiments and application integration follow their own validation. No additional optimizer or interface change is implied by completing this step.
