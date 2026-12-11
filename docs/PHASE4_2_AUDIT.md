# Phase 4.2 — Implementation audit record

**Completed scope:** a local interface that submits new household configurations to the preserved Python GA, validates its output, and compares continued usage with a recalculated remaining-cycle plan. This is application integration and verification, not a new research experiment.

## Focused commits

Each change below was committed and pushed to `main` separately. The parent before Phase 4.2 was [3caa72c](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/3caa72cbd14a601335c5d8610ec76d39309e71a4).

| Order | Commit | Auditable change |
|---|---|---|
| 1 | [6139318](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/6139318825ddaef726a1305032bbe053e96b3c39) | Add tested browser API client and stale-response protection |
| 2 | [36b22e3](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/36b22e3891e7d24f4a1ea54358659c06ecc4d522) | Add validated adapter around the preserved GA engine |
| 3 | [543d2e9](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/543d2e927f3839128dc2e3c50f4beea09609b49f) | Expose local planning and recalculation APIs with Flask |
| 4 | [b521908](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/b52190873a110a58eb14132245a2a598f7e8fa61) | Connect household forms to live Python GA plans |
| 5 | [69b7a4f](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/69b7a4f6573a70146f4fa4da91d9826910ba7e5b) | Connect adaptive recovery to the current calculated allocation |
| 6 | [affaece](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/affaece106070e9bf4d2deea713631f4b02d5891) | Keep calculated plans and provenance correct across interface views |
| 7 | [9efffcc](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/9efffccd432ee4f668f5251da96321860a8bedfa) | Record screenshots of live GA planning and adaptive recovery |

This audit record, the updated README, and the live setup/API guide are supplied in the final documentation commit. See [repository commit history](https://github.com/Michael-Andre-Novela/KuryenTipid/commits/main/) for that commit.

## What the implementation does

The browser sends numeric household inputs to [app.py](../app.py). The [planner adapter](../kuryentipid/planner.py) validates those inputs, transforms hours into half-hour integer genes, checks essential affordability, calls the preserved GA when feasible, and independently verifies the returned allocation. The response contains the normalized inputs and actual computed quantities, including initial-population, repair-only, and final HAFI.

Adaptive recovery sends the actual starting allocation along with incurred expense, remaining days, and the prospective effective rate. It evaluates continuation at the new rate and reruns the same GA for the updated allowance. Previous hours are used for comparison; they are not a warm-start population. The same incurred expense appears in both cost projections.

Analytical essential shortfalls are successful model results with no generated allocation. Invalid inputs, transport failures, and rejected solver outputs are separate errors. The client does not substitute a saved scenario for a failed live request.

## Verification performed

Environment: Python **3.12.16**, Flask **3.1.3**, Node **24.24.0**. The application itself does not require Node.

| Check | Observed result |
|---|---|
| Planner and Flask regression tests | **28 test methods passed**, including all nine feasible archived pilot scenarios at seed 0 and shortfall/error paths. |
| JavaScript API client tests | **10 tests passed**, covering transport, invalid responses, errors, timeouts, and stale-request invalidation. |
| Saved-data fixture verification | All **39 saved cases** matched: 9 pilot plans, 3 pilot shortfalls, 20 adaptive plans, 7 adaptive shortfalls; all six pinned source files matched. |
| JavaScript syntax | `web/app.js` and `web/api.js` passed syntax checks. |
| Browser integration | Actual Python-backed fresh plans, custom inputs, adaptive updates, validation errors, view switching, and audit download were exercised. |

Reproduce the automated checks:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_api_client.cjs
node --check web/api.js
node --check web/app.js
python tools/build_preview_data.py --check
```

The client tests use controlled HTTP responses to exercise transport behavior. The Python tests and browser integration checks execute the actual planner where appropriate. These are distinct forms of verification.

### Browser results

| Submitted case | Observed application behavior |
|---|---|
| Basic moderate budget, ₱310.46 | New seed-0 allocation [4, 5, 3] hours; ₱307.80 projected cost; 83.33% HAFI with its 36.67% essentials-only floor visible. |
| Basic budget changed to ₱300 | New allocation [4, 5, 2.5] hours; ₱295.20 projected cost; 77.78% HAFI. |
| Basic budget ₱210.31 | ₱15.41 essential shortfall; minimum cycle cost ₱225.72; no GA allocation. |
| Student: ₱402.44 incurred, 15 days remaining, ₱12/kWh | Continue: ₱768.29; recalculate: ₱730.94 within the ₱732.38 budget; revised hours [4, 4, 5, 2], HAFI 66.67%, floor 40%. |
| Same Student inputs, future rate ₱14.40/kWh | ₱30.132 analytical shortfall, shown as ₱30.13; incurred expense stays ₱402.44; no below-minimum allocation. |
| Student: ₱365.85 incurred, 15 days, unchanged rate | Previous [4.5, 6, 5, 3] and recalculated [5, 5.5, 5, 3] have the same HAFI and energy; both cost ₱731.70. The display identifies equivalent objective values. |
| Zero rate or zero remaining days | Field-specific validation error; no new accepted plan. |

Editing adaptive inputs cleared the previous comparison before submission. A custom fourth activity was retained through a Saved examples → My calculated plan roundtrip, while Research notes continued to use the original three-activity Basic profile and archived evidence. An adaptive-rate error was absent from the valid household form after navigation.

The browser's actual JSON download was read back. It contained the submitted incurred expense, previous and recalculated hours, seed 10000, equivalent-allocation flag, calculated cost, and the preserved engine hash.

Desktop captures from the implemented application:

- [Live Basic overview](interface/live-overview.jpg)
- [Live Student recovery comparison](interface/live-adaptive.jpg)

## Preserved research boundary

The core file `run_ga_study_v2.py` remains byte-for-byte unchanged with SHA-256:

```text
458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7
```

The existing inputs, experiment runners, verification scripts, research methods/results documents, and archived results are preserved. Git tree comparison against the Phase 4.1 parent checks this boundary. Only the interface files and introductory interface documentation are updated; the API, tests, live documentation, and screenshots are additions.

A feasible custom result is independently checked but is not certified globally optimal. HAFI still measures equal-weight duration fulfillment, including its essentials-only floor. The application does not establish measured electricity savings, new algorithm superiority, or representative household outcomes.

Inputs and plans are temporary browser state. Explicit reset, profile replacement, input edits, or reload can invalidate them; switching result views alone preserves them. This step ends with a runnable local application. Household persistence, a full analytics dashboard, public deployment, and manuscript expansion remain outside Phase 4.2.

