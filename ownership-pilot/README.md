# D1 bounded ownership pilot — Dec 19, 2026

PR #79 merged code-only at 7aca9c1971ebe25dd3d7e6548b41074f8141e9d2. Pilot data is a selection from pinned normalized archives (source commit in `pilot-audit.json`) and not a complete register. All 12 selected archival documents reconciled in DuckDB to their exact normalized row counts and USD totals; 22 long equity position lines were checked against the corresponding archive row and selected for the September 30 reporting period. Raw SEC originals have not been independently compared; do not claim that verification. Two of the 12 filings have different report dates and contribute no rows to this pilot. Firm and fund lanes remain separate. Multiple firm source lines may refer to one reporter; do not count lines as distinct institutions.

Load `stage-release.sql` then `stage-positions.sql` into the existing D1 database `capitalsignal-ownership-pilot`. Verify every row against `pilot-audit.json`; the four group counts must be 5/1/8/8 (NVDA firm/KDP firm/NVDA fund/KDP fund). Run the two statements in `activate.sql` only after verification. Rollback: mark this release retired, leaving the existing website and prior reader untouched. The staged status is never served by the Worker.

Deploy `worker.mjs` as a separate Worker with `OWNERSHIP_DB` bound to that D1 database, retaining all existing dashboard routes and Access policies. Only GET `/ownership/v1/positions?ticker=NVDA&lane=firm` (or KDP; fund) is accepted. Do not change DNS or enable a paid plan. Verify the actual endpoint and origin restrictions before wiring the website. The code-only pilot files are outside the public mirror allowlist.

Run `node --test ownership-pilot/worker.test.mjs`.

## Canonical snapshot staging

Generate a staged release from the reviewed, local Parquet snapshot produced by the canonical SEC ownership store.

```bash
python scripts/materialize_ownership_d1.py /private/ownership-snapshot <manifest-sha256> /private/new-stage \
  --period 2026-09-30 --release-date 2026-12-19 --ticker NVDA --ticker KDP --ticker AAPL --max-rows <row-budget>
```

Set the row budget from the existing account’s available capacity. The generator requires a pinned manifest and resolved issuer mappings. It uses the canonical effective 13F and N-PORT holdings views, preserving accession, source row, reported shares, exact USD and source linkage. The audit reports each lane and ticker separately and includes normalized filing digests. The period describes holdings, while amendment effectiveness is the state of the reviewed snapshot.

Apply only reviewed `stage.sql` to the existing database. An interrupted staged import can resume by replaying the script. Existing rows are left intact, and an active or retired release cannot receive new rows from a stage retry. Before any separate activation, compare all stored rows and coverage to `audit.json`, confirm the currently active release, and retain it for rollback. A retry cannot correct a mismatched stored row. Keep the Parquet files, audit and generated SQL on approved private storage.
