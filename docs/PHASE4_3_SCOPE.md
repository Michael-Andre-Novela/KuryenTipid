# Phase 4.3 — Saved households and calculation history

This application subphase follows the live GA integration in Phase 4.2. It adds local persistence so a household configuration or computed result can be reopened after refreshing the browser or restarting the server.

## User workflow

- Save a named household from Household setup, reopen it, and update its settings explicitly.
- Keep each accepted live calculation and analytical essential shortfall as a separate history record.
- Browse Saved work, filter a household's calculations, reopen original results, and download their audit JSON without rerunning GA.
- Reuse a saved full-cycle plan as the starting allocation for an adaptive update.

Saved household settings may change. A stored calculation retains its own original normalized input, output, provenance, household name/version at creation, and optional preceding-record reference. Updating household settings must not rewrite that record.

## Storage and API boundary

Use Python's SQLite support with a local database, defaulting to `instance/kuryentipid.sqlite3`. Application data is excluded from Git. Existing research CSVs, JSONL files, input assumptions, results, and the preserved GA engine are not storage targets.

The API adds household create/read/update/list operations and calculation-history read/list operations. The server records only its own accepted planner responses; clients cannot upload arbitrary results as verified calculations. Configuration saves use the existing validation rules without running GA. Version checks prevent a stale household update from overwriting a newer one.

Historical results remain historical: opening one must not relabel it as a new run, substitute current inputs, or change its objective values. A payload checksum detects accidental snapshot changes; it is an integrity check, not an authentication signature.

## Verification boundary

Check save/reopen and persistence after creating a new application instance, household version conflicts, immutable historical inputs, feasible and shortfall history, invalid-input rejection, reference consistency, pagination, and error handling. Browser checks cover a refresh, saved household loading, historical result display, audit export, and adaptive updates from a saved starting plan.

The existing GA and its mathematical objective remain unchanged. These are application checks, not new research experiments. This subphase is a local, single-user demonstration; it does not introduce accounts, public hosting, a research analytics dashboard, or manuscript work.
