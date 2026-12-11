# Phase 4.3 — Saved-work integration audit

Completed December 12, 2026 (Philippine time). This subphase adds local saved households and calculation history to the Phase 4.2 live application. The agreed boundary is recorded in [PHASE4_3_SCOPE.md](PHASE4_3_SCOPE.md); usage and the persistence API are documented in [SAVED_WORK.md](SAVED_WORK.md).

## Delivered behavior

- Save a named full-cycle household configuration without running GA.
- Reopen and explicitly update its settings, with version checks against stale overwrites; save a separate copy when wanted.
- Automatically retain each accepted calculation or analytical essential shortfall as an original snapshot.
- Browse, filter, and paginate calculation history. Reopening a result reads its original inputs and output without rerunning GA.
- Use an earlier feasible full-cycle plan as the starting allocation for an adaptive update, retaining the link to that earlier record.
- Export the original calculation with its metadata and a reconstructible result checksum.

Household settings can change; earlier calculation snapshots do not change with them. The displayed **Associated settings vN** identifies the household revision associated at calculation time. It does not assert that edited calculation inputs matched that revision. The record's original submitted inputs remain authoritative.

The SQLite database defaults to `instance/kuryentipid.sqlite3`. The database and its sidecar files are excluded from normal Git commits. The application remains a local, single-user prototype.

## Automated checks

The final checks completed successfully:

| Check | Result | Scope |
|---|---|---|
| Python unittest discovery | 59 test methods passed | Preserved planner behavior, HTTP API, SQLite storage, history integrity, version conflicts, references, invalid requests, shortfalls, and export checksums |
| Node API-client tests | 29 tests passed | Transport, response validation, cancellation, timeout, saved-work operations, and unchanged export text |
| JavaScript syntax | Both application and API-client files passed | Parse validity |
| Archived interface fixture verification | All 39 cases and six source-file hashes matched | Nine feasible pilot plans, three pilot shortfalls, 20 feasible adaptive examples, seven adaptive shortfalls |

Commands, run from the repository root:

```bash
python -m unittest discover -s tests -p "test_*.py" -q
node --test tests/test_api_client.cjs
node --check web/api.js
node --check web/app.js
python tools/build_preview_data.py --check
```

Tests use isolated databases. Persistence checks include reopening the database from a new application instance, unchanged earlier results after household updates, checksummed payload reads, rejected conflicting versions, analytical shortfalls without GA, and rejected inconsistent previous-record links. Export checks include both feasible and shortfall records, missing records, corrupted reads, and no GA execution during export.

## Browser verification

The running local app was exercised with synthetic Basic-household inputs in a separate QA database outside the repository. The following is a functional check, not an additional research experiment:

| Action | Observed result |
|---|---|
| Save “Demo home” with a PHP 310.46 budget | Household version 1 stored; saving settings did not calculate a plan |
| Generate a plan | Original record stored with hours `[4, 5, 3]`, 0.855 kWh/day, PHP 307.80 projected cost, and 83.33% HAFI |
| Refresh the browser | Saved household and calculation remained available |
| Open the household, change the budget to PHP 300, and update | Latest saved settings became version 2 |
| Reopen the earlier calculation | Original PHP 310.46 budget, PHP 307.80 cost, and allocation remained unchanged; UI identified it as a reopened result |
| Use that original plan for an adaptive update | Submitted PHP 169.29 incurred expense, 15 remaining days, and PHP 12/kWh |
| Compare continuation and recalculation | Continuing projected PHP 323.19; recalculation projected PHP 309.78 with hours `[4, 4.5, 2]` and 68.89% HAFI |
| Reopen the adaptive record after refresh | Original comparison and link to its starting record remained available |
| Follow “Open starting record” | Returned to the original plan without running GA |
| Restart the application and reopen history | Both records and the updated household remained available |
| Download the adaptive audit JSON | Independently reconstructed SHA-256 matched `record.resultSha256`; original inputs and starting-record reference were present |

The essentials-only HAFI floor for this profile is 36.67%. These percentages retain the study's duration-fulfillment interpretation. The cost difference is a modeled projection, not measured household savings. Browser console inspection found no application-origin warnings or errors in the reviewed log.

![Verified saved-work screen using synthetic demonstration inputs](interface/saved-work.jpg)

## Corrections made during integration

Saved-work lists refresh when a completed save invalidates their cached content. Reopened calculations have historical labels. Switching routes during a saved-item read invalidates its response so it cannot later replace the draft or navigate the user back. Opening another record clears the previous panel, and closing a record cancels a pending read.

The audit export was also corrected after a real browser download exposed a representation mismatch. JavaScript serialization converted values such as `12.0` to `12`, preserving their numeric meaning but changing the documented Python-canonical checksum. The server now supplies the export, and the client preserves its response text. A fresh browser download passed independent checksum reconstruction. The underlying calculations were unchanged.

## Focused commits

Each implementation step was pushed to `main` separately. These commits follow the completed Phase 4.2 head `6617792071366d2cd05b77d8047226bf6babcaed`:

| Commit | Change |
|---|---|
| [22ec56b](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/22ec56b9f7c31c43dd39e8c38c0a1e23bacd7a28) | Define the Phase 4.3 scope and exclude local database files |
| [9c1e93b](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/9c1e93bcf835dddf654c0a4caf0abc13c81b00f1) | Add household/history client operations and tests |
| [8d642c6](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/8d642c6ca3addc78b0272c3e00d885560ecfde9e) | Add SQLite storage, versioned settings, immutable records, and storage checks |
| [b5e2b2a](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/b5e2b2adb105ba267675d7d4e1043cf3fdb29995) | Connect validated persistence and calculation lineage through the API |
| [1608ce5](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/1608ce56b95ca78ce25bc22adc0ed119593e32c9) | Preserve original JSON representation in audit exports |
| [63f6720](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/63f67201ca657ecebc7ea96585d4c114614a7caa) | Connect household saving, history, restored results, and adaptive reuse in the interface |
| [52b692e](https://github.com/Michael-Andre-Novela/KuryenTipid/commit/52b692e251046fb7474fdc2cb13dd11e791effaa) | Add the verified saved-work screenshot |

This audit and the updated setup guides form the closing documentation commit, following those seven commits.

## Research preservation and stopping point

Repository-tree comparison with the Phase 4.2 head confirmed that changes were confined to application code, its tests, the ignore file, and application documentation/screenshots. No local database was published. The preserved GA file retains SHA-256:

```text
458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7
```

The frozen research engine, input datasets, CSV/JSONL results, research verifiers, and research-method documents were not changed. The planner adapter gained public normalization/configuration-validation wrappers; the GA operators, fitness objective, essential minimum handling, and research results were not revised.

This phase improves persistence and auditability. Its checks do not establish new algorithm performance, household representativeness, or real-world electricity savings. Work stops at Phase 4.3; broader analytics, accounts, deployment, and paper writing remain separate work.
