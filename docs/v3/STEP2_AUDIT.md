# V3 step 2 — GA, repair and contribution audit

**Completed: 12 December 2026.** Starting revision: `11254cddb1c9264bd39567792a1c0ad09cbc17a3`.

Scope at this checkpoint: implement the V3 GA, monotone repair, scenario-specific decoder cache, matched no-evolution control, contribution/work logs, and a reproducible command-line entry point. The full research matrix, repeated financial-update experiment, and web integration were outside this step. They were completed later. See [Step 3 results](STEP3_RESULTS.md), [Step 4 results](STEP4_RESULTS.md), and the current [repository README](../../README.md).

## 1. Delivered components

| Component | Responsibility |
|---|---|
| `kuryentipid_v3/search_support.py` | Deterministic terminating repair and exact run-local LRU/cache accounting |
| `kuryentipid_v3/search.py` | Primary GA settings, paired random control, separate RNG streams, full proposal records, generation traces and final verification |
| `kuryentipid_v3/search_cli.py` | Raw/normalized input provenance, implementation hashes, exact results, readable summaries and validation-plus-planning timing |
| Four `tests/test_v3_search*.py` files | Operators, boundaries, repair, independent outcomes, contribution records and actual CLI execution |
| [GA and repair guide](GA_AND_REPAIR.md) | Commands, transformations, settings, output interpretation and limitations |
| [Machine-readable paired check](STEP2_SMOKE.json) | One shared-laptop example, seed 0, both arms, exact values and observed work |

No external runtime dependency was added. Existing V3 input/decoder source and its diagnostic CLI are unchanged.

## 2. Verification

Executed under **Python 3.12.16**:

```bash
python -m unittest discover -s tests -p "test_v3_*.py" -v
```

**152 tests passed** in the recorded full run. This includes all 91 earlier input/flow/decoder checks and 61 new checks:

| New suite | Tests | Meaningful coverage |
|---|---:|---|
| Repair/cache | 21 | Capacity cuts, exact budget deletion ratios, zero-saving shared-resource release, clipping, protected essentials, finite termination, LRU, failures and scenario isolation |
| GA operators/API | 14 | Exact mutation probability, uniform crossover, tournament ties, deterministic retention, custom settings, failed initialization/offspring/final verification, RNG isolation and eviction-invariant decisions |
| Independent integration | 10 | Raw-method references, every retained candidate, repair-chain reconstruction, exact work/contribution counters, both full 4,800-proposal budgets, paired initialization and input-order replay |
| Search CLI | 16 | Actual GA/control subprocesses, preserved decimal input text, exact/rounded outputs, source provenance, deterministic replay and boundary/error statuses |

The independent integration evaluator imports no production flow solver, schema or energy evaluator. Tests of ordinary tiny fixtures correctly report zero post-initialization gain when the initial population already contains the eventual final fitness. A separately labeled scripted proposal exercises a positive gain path; it is not empirical evidence for the stochastic operators.

The secondary energy objective is checked with a fixture having equal HAFI and different energy. False final arithmetic, solver failures and failed repair remain computation failures; there is no successful essential fallback after an error. Completed cycles, empty adjustable sets, impossible/unaffordable essentials and no-discretionary demand have explicit no-search behavior.

Independent read-through of the final search and repair against the frozen specification found no material algorithmic discrepancy. Existing V2 experiment/application suites were not rerun; their source and artifacts retain their original repository identities.

## 3. One paired shared-laptop implementation check

Input: `examples/v3/shared_laptop.json`, master seed 0, default primary settings, code revision `db7eaf70f14450ed6bdee5d823582f932e522306`. Both arms ran through the actual CLI and their final method allocations were independently re-evaluated from raw inputs. The normalized scenario hash is recorded in [STEP2_SMOKE.json](STEP2_SMOKE.json), along with source-module hashes and commands.

| Measure | GA | Matched random control |
|---|---:|---:|
| Initial population | 50 | 50 |
| Post-initialization proposals | 4,800 | 4,800 |
| Repaired-target HAFI | 53/64 = 82.8125% | 53/64 = 82.8125% |
| Initial-best HAFI | 53/64 = 82.8125% | 53/64 = 82.8125% |
| Final HAFI | 27/32 = 84.375% | 27/32 = 84.375% |
| HAFI increase from initialization | 1/64 = 1.5625 percentage points | 1/64 = 1.5625 percentage points |
| First generation attaining final fitness | 13 | 71 |
| Final energy | 2.030 kWh/day | 2.030 kWh/day |
| Projected remaining-cycle total | PHP 730.80 | PHP 730.80 |
| Cache-miss decoder calls | 341 | 2,559 |
| Separate precheck decoder calls | 1 | 1 |
| Observed validation + planning time | 0.2521 seconds | 0.8607 seconds |

Initial candidate records are identical between arms. Each has its own cache. The supplied budget is PHP 732.38, leaving PHP 1.58 under the modeled 30-day expense. The essential-only HAFI floor is 40%. The runtime figures are single observations in this execution environment, not a repeated performance benchmark or proof that all core calls meet the engineering target.

Both arms returned the following activity plan:

| Activity | Total hours/day | Appliance assignment |
|---|---:|---|
| Cooling | 7 | Fan: 7 |
| Entertainment | 3 | Laptop: 2; television: 1 |
| Lighting | 5 | LED: 5 |
| Study | 4 | Laptop: 4 |

The laptop is used for a combined six hours, matching its declared daily capacity. This is an aggregate allocation, not a clock-time schedule. The exact accounting is:

```text
HAFI = (7/8 + 3/3 + 5/5 + 4/8) / 4 = 27/32
Energy = 1.2 + (55*7 + 55*2 + 70*1 + 9*5 + 55*4)/1000 = 2.03 kWh/day
Projected expense = 0 + 30*12*2.03 = PHP 730.80
```

This check establishes that search, repair, appliance assignment and attribution work together on the declared example. GA improved its initial best and reached the shared final fitness earlier in this one seed. The control's equal final result prevents attributing final-quality advantage to evolution here. No global maximum-HAFI reference was computed for this household check, and no general superiority, population impact or measured savings claim follows.

## 4. Reproducibility and limits

Each full audit includes raw input text, normalized state/hash, exact values, all 50 initial records, all 4,800 proposals, 101 generation records, source hashes, seed roles and final verification. Timing fields are measured and will vary on replay. The small committed check file preserves selected exact outcomes/counts rather than two multi-megabyte trace exports; commands regenerate complete traces.

The CLI's declared commit is correctly labeled unverified when supplied by the caller. Publication checks match the local source contents to the repository Git blobs separately. The audit does not pretend a local source snapshot is a Git checkout.

The helper cache is bounded to 10,000 result entries; diagnostic distinct-vector sets and complete proposal traces have additional memory use. No peak-memory guarantee or scalability claim is made. Search has a fixed proposal count, not a five-second timeout. Equal proposals can require different repair/decoder work, which is why both are reported.

## 5. Preservation and focused commits

The step adds ten files: three implementation modules, four test files, two documents and one small verification record. The README is the only edited pre-existing file. All other **101 pre-existing tracked files** retain their original Git blob identities, including the V2 engine/app/data/results, prior V3 source, input examples and historical design/audit documents.

| Commit | Purpose |
|---|---|
| [b709e53](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/b709e53b45c66c63c7394702638d178f9a51b3f5) | Repair and run-local decoder accounting |
| [38edb1b](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/38edb1bed9a6b2e98f0238208a8295b6f15af42e) | Fixed-budget GA and matched random control |
| [8d96c13](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/8d96c1305aba77a85d3db3c9c0d8ba20f450747a) | Independent outcome and contribution verification |
| [db7eaf7](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/db7eaf70f14450ed6bdee5d823582f932e522306) | Reproducible search CLI and full audit output |
| [43b87ae](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/43b87aec24990286afd270c5776d1812435d888a) | Paired shared-laptop implementation check |

The final documentation commit adds this audit and guide and updates the README. Each push uses an expected-head check; history is not rewritten. Final repository verification checks published file identities and internal documentation links.

## 6. Stopping point

At the end of this implementation checkpoint, the scenario manifest, full experiment matrix, sequential financial experiment, and interface integration were still future work. They were completed and are documented in [Step 3](STEP3_RESULTS.md), [Step 4](STEP4_RESULTS.md), and the current [repository README](../../README.md). This audit remains an implementation check, not a substitute for those experiment records.
