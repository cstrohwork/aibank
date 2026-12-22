# D1 bounded ownership pilot — Dec 19, 2026

PR #79 merged code-only at 7aca9c1971ebe25dd3d7e6548b41074f8141e9d2. Pilot data is a selection from pinned normalized archives (source commit in `pilot-audit.json`) and not a complete register. All 12 selected archival documents reconciled in DuckDB to their exact normalized row counts and USD totals; 22 long equity position lines were checked against the corresponding archive row and selected for the September 30 reporting period. Raw SEC originals have not been independently compared; do not claim that verification. Two of the 12 filings have different report dates and contribute no rows to this pilot. Firm and fund lanes remain separate. Multiple firm source lines may refer to one reporter; do not count lines as distinct institutions.

Load `stage-release.sql` then `stage-positions.sql` into the existing D1 database `capitalsignal-ownership-pilot`. Verify every row against `pilot-audit.json`; the four group counts must be 5/1/8/8 (NVDA firm/KDP firm/NVDA fund/KDP fund). Run the two statements in `activate.sql` only after verification. Rollback: mark this release retired, leaving the existing website and prior reader untouched. The staged status is never served by the Worker.

Deploy `worker.mjs` as a separate Worker with `OWNERSHIP_DB` bound to that D1 database, retaining all existing dashboard routes and Access policies. Only GET `/ownership/v1/positions?ticker=NVDA&lane=firm` (or KDP; fund) is accepted. Do not change DNS or enable a paid plan. Verify the actual endpoint and origin restrictions before wiring the website. The code-only pilot files are outside the public mirror allowlist.

Run `node --test ownership-pilot/worker.test.mjs`.

### Index issuer and reporter pages

The paginated Worker orders by accession and source row within the release, lane, period and selected issuer or reporter. The additive `scripts/ownership_d1_page_indexes.sql` migration indexes that order for both selectors. Record the existing database's free capacity and review the migration before applying it. Run it twice in a disposable database to verify idempotence, then confirm position and release counts, exact first and continuation pages, and both query plans. Keep the legacy indexes during this release. The migration does not activate a generation or change the current reader contract.

## Canonical snapshot staging

Before importing successive intake checkpoints, select the normalized files from explicit Git commits.
Use a checkout that contains both commits and keep the resulting manifest with the private release inputs.

```bash
python scripts/select_ownership_archive_batch.py "$PREVIOUS_INTAKE_COMMIT" "$SOURCE_COMMIT" \
  --period 2026-09-30 --filed-through 2026-12-22 --max-filings "$FILING_BUDGET" > "$PRIVATE_BATCH_MANIFEST"
```

The selector reads committed files and records the exact decompressed archive digest per accession. It excludes other reporting periods, defers filings after the stated cutoff, and rejects rewritten or removed same-period archives. A bound failure leaves the inputs untouched. A non-null `next_baseline_commit` is eligible to checkpoint only after the selected archives have been durably loaded and reconciled. Keep the prior baseline when there are deferred files, so a later run can pick them up. The manifest prepares the archive inputs for the existing snapshot and staging gates.

Generate a staged release from the reviewed, local Parquet snapshot produced by the canonical SEC ownership store. The store publishes the directory after it writes and verifies all tables and the manifest. If an export fails before publication, rerun into the same unused destination. Keep existing snapshots as immutable inputs.

```bash
python scripts/materialize_ownership_d1.py /private/ownership-snapshot <manifest-sha256> /private/new-stage \
  --period 2026-09-30 --release-date 2026-12-19 --ticker NVDA --ticker KDP --ticker AAPL \
  --max-rows <row-budget> --max-chunk-bytes <chunk-byte-budget>
```

Set the row budget from the existing account’s available capacity. The generator requires a pinned manifest and resolved issuer mappings. It uses the canonical effective 13F and N-PORT holdings views, preserving accession, source row, reported shares, exact USD and source linkage. The audit reports position rows, distinct reporter IDs and distinct filing accessions by lane and ticker, and includes normalized filing digests. These counts describe the audited release scope and may overlap across tickers. The period describes holdings, while amendment effectiveness defaults to the state of the reviewed snapshot. The release date must cover the reporting period and every filing for that period in the snapshot. Use an explicit filing cutoff to stage an earlier view with amendments recomputed through that date. For a historical rehearsal within that report period, set `--filed-through YYYY-MM-DD` to recompute effective firm and fund filings through that date before counting or exporting positions. The audit records the cutoff, and export and readback verification reject positions filed later. The result reconstructs the reviewed archive as filed and does not establish that every filing was captured by that date. When a 13F addition repeats effective scoped lines with the same reporter, security, share class, shares and value across accessions, the audit counts those lines under `ambiguous_additive_overlap` and withholds them from D1. The original and amended positions remain in the canonical archive. This distinguishes an additive filing from proof that its repeated lines are new positions.

`scope_reconciliation` counts every normalized row mapped to each requested issuer and lane for that reporting period. It reconciles the published count against superseded filings, missing amendment baselines, ambiguous amendments, excluded instruments, unavailable or ineligible quantities or values, and unverified source URLs or reporter names. Each row is counted once. Amendment outcomes take precedence over eligibility filters. These denominators describe the pinned snapshot rows with the requested security IDs. SEC filing-universe coverage and rows with unresolved security IDs require a separate intake audit.

A chunked export includes ordered SQL files and `stage.sha256` with checksums for the audit and every SQL file. The materializer writes all files to a private sibling directory before renaming it to the requested output path. Rerun with the same inputs to verify and reuse a byte-identical export. If the existing directory differs, preserve it for diagnosis and generate into a new path. Set a byte budget within the supported Cloudflare limits and allow for the account’s actual free write and storage capacity. Run the local verifier with the independently reviewed audit digest and the original chunk budget. It regenerates the expected bytes, checks the complete file set and checksum list, and reports the row and byte counts. The verifier recomputes issuer and lane counts, distinct reporters and distinct filings from the source rows, then checks that any scoped exclusion counts balance. Remote readback repeats these checks before issuing an activation receipt. Use the verified file list for authorized staging.

```bash
(
  set -euo pipefail
  files=$(python scripts/verify_ownership_d1_export.py "$STAGE_DIR" "$AUDIT_SHA" \
    --max-chunk-bytes "$CHUNK_BYTES" | jq -er '.files[]')
  while IFS= read -r name; do
    npx wrangler d1 execute capitalsignal-ownership-pilot --remote --file "$STAGE_DIR/$name"
  done <<< "$files"
)
```

For a small export, omit the chunk option in both commands to produce and verify a single `stage.sql` file. Both export formats enforce D1's 100,000-byte UTF-8 limit per SQL statement before writing the export. The chunk byte budget applies to the file and can span multiple statements. Chunk size does not affect the release ID or audit. After an interrupted upload, replay the same reviewed file set in order. A retry fills missing rows only for a staged release with the same stored manifest and audit digests. Before separate activation, verify all stored signatures against `audit.json`, confirm the currently active release, and retain it for rollback. A retry cannot correct a mismatched stored row. Keep the Parquet files, audit and generated SQL on approved private storage. [Cloudflare D1 limits](https://developers.cloudflare.com/d1/platform/limits/)

### Verify a 13F or N-PORT filing window

Reconcile the reviewed catalogue with a saved official SEC company submissions response before deciding which filings belong to a reporting-period candidate. A 13F amendment filed during the same window can refer to an older reporting period. Keep the normalized archive checks and amendment resolution in the canonical store.

```bash
python scripts/verify_13f_filing_periods.py "$CATALOGUE" "$CATALOGUE_SHA" "$SEC_SUBMISSIONS" "$SEC_SUBMISSIONS_SHA" \
  --cik 315066 --period 2026-09-30 --filed-from 2026-10-01 --filed-through 2026-12-20
```

The receipt separates the target reporting period from older filings and retains each accession, form and filing date. Any official accession missing from the selected intake inventories or metadata conflict invalidates the result. Use a company submissions snapshot that covers the reviewed window. This check verifies SEC metadata and catalogue agreement. Verify the normalized position rows separately. For an N-PORT registrant use `--family fund`. Add `--archive-state PATH SHA256` to include SEC-confirmed accessions already archived through another intake path. The receipt lists accessions absent from the discovery catalogue and splits the target-period denominator into normalized file recorded, archived without a normalized file, and unarchived. For a historical release, use the same `--filed-through` date for both checks. This counts filings for the named registrant. It does not verify the normalized file content or give an issuer-wide or distinct-fund denominator.

### Verify a complete registrant cohort against N-PORT source receipts

Supply the pinned filing-window receipt and archived snapshot, plus one checksum-pinned XML verification receipt per target accession. Include superseded accessions and effective filings with no qualifying equity share positions in the selected securities.

```bash
python scripts/verify_nport_cohort.py "$SNAPSHOT" "$MANIFEST_SHA" "$DENOMINATOR" "$DENOMINATOR_SHA" \
  --cusip 037833100 --cusip 49271V100 --cusip 67066G104 --cusip 78409V104 \
  --receipt "$FIRST_XML_RECEIPT" "$FIRST_XML_RECEIPT_SHA" --receipt "$NEXT_XML_RECEIPT" "$NEXT_XML_RECEIPT_SHA"
```

Use the same CUSIP scope for every XML receipt. The check recomputes revisions at the denominator cutoff and compares exact scoped shares, dollars and source ordinals. Its output distinguishes effective filings with verified zero scoped positions from effective filings with positions and superseded or unresolved revisions. This verifies the stated registrant and filing window. Add `--release-audit PATH SHA256` to compare every eligible cohort row with the reviewed D1 candidate from the same snapshot, period, cutoff and security scope. The check rejects both missing and unexpected rows. For current releases without an explicit cutoff, use the release date as the cohort cutoff. Use the separate D1 readback gate for deployed row signatures.

### Reconcile 13F positions to SEC cover and information-table XML

Pin the two SEC XML documents from the reviewed accession and the decompressed normalized JSON separately. Use the SEC information-table ordinals as source keys. The utility checks form, manager, period, amendment type, full filing line count and exact information-table USD total. It compares ordinals, shares and USD for the scoped share lines and excludes options.

```bash
python scripts/verify_13f_source.py "$SEC_COVER" "$COVER_SHA" "$SEC_INFO_TABLE" "$TABLE_SHA" \
  "$NORMALIZED_ARCHIVE" "$NORMALIZED_SHA" --cusip 037833100 --cusip 49271V100 --cusip 67066G104 --cusip 78409V104
```

A disagreement between the filed summary and the sum of filed position values stops the audit by default. After reviewing both pinned SEC documents, pass the exact signed difference with `--expected-cover-delta-usd` to retain the discrepancy in the receipt. The normalized archive must still match the information-table total and scoped rows exactly.

### Reconcile N-PORT positions to SEC primary XML

Pin the original primary XML and the decompressed normalized JSON separately. Run this check for public N-PORT series filings and use the scoped result alongside the canonical archive audit.

```bash
python scripts/verify_nport_source.py "$SEC_XML" "$XML_SHA" "$NORMALIZED_ARCHIVE" "$NORMALIZED_SHA" \
  --cusip 037833100 --cusip 49271V100 --cusip 67066G104 --cusip 78409V104
```

The check matches the SEC series, registrant, form, report date and filing row count. If the filing has no SEC series ID, it verifies the reported series LEI or the standalone registrant evidence against the primary XML and emits the canonical fund reporter ID. It also compares the source ordinal, reported shares and exact USD values for equity share lines in the requested CUSIPs. The receipt reports zero when both sources agree that a requested CUSIP has no matching lines. Its numeric verification applies to the scoped CUSIPs.

### Verify original SEC evidence for a complete D1 candidate

Keep the XML verification receipts alongside the reviewed audit. Supply the exact digest of each receipt. Include one receipt for every filing that contributes a candidate position.

```bash
python scripts/verify_ownership_d1_originals.py "$AUDIT_FILE" "$AUDIT_SHA" \
  --receipt "$FIRM_RECEIPT" "$FIRM_RECEIPT_SHA" --receipt "$FUND_RECEIPT" "$FUND_RECEIPT_SHA"
```

The gate compares report period, lane, reporter, normalized archive digest, security, source ordinal, shares and USD. Each public SEC source link must identify the verified accession in its submission filename or accession directory. A receipt can verify additional lines that were excluded from the candidate. Any candidate line without an exact receipt fails the check. Run this check before staging. The transition planner repeats the SEC check against the same candidate audit used for exact D1 readback.

### Measure the local staging footprint

For local storage measurements, run the same export verifier with
`--measure-sqlite --retained-audit "$ACTIVE_AUDIT" "$ACTIVE_AUDIT_SHA"`.
Repeat the retained-audit argument for any other generation included in the rehearsal.
The verifier loads the pinned retained positions into a fresh SQLite database with the pilot
schema. It measures the additional bytes for the issuer and reporter pagination indexes, then
measures candidate staging and replay with those indexes in place. SQLite page bytes help compare
releases locally. Confirm actual account usage and headroom separately before staging in Cloudflare.

### Reconcile successive audits for the same period

```bash
python scripts/compare_ownership_d1_audits.py "$ACTIVE_AUDIT" "$ACTIVE_AUDIT_SHA" "$AUDIT_FILE" "$AUDIT_SHA"
```

The report also compares exact disclosed shares and USD per reporter, security and lane for the same reporting period. An amendment that changes source rows while preserving amounts is reported separately from a change in totals. Figures apply only to the two scoped releases. A reporter or security missing from either release has an unavailable delta, since coverage changes alone do not establish a trade. For a historical comparison of two different filing periods, pass `--across-periods` with the earlier audit first. Both releases must declare the same issuer and lane scopes. The result gives each period and source accession, plus changes in disclosed shares and value for reporters present in both. It does not adjust for corporate actions or establish trades.

The report compares source keys (lane, SEC accession and normalized source row) and checks exact decimal values and provenance. It lists added, removed, changed and unchanged source lines and before/after coverage by lane and security. A source line that moves to another security is one change in its lane and a removal and addition in the respective security groups. These are release changes within one reporting period. They do not show trades or establish portfolio changes between quarters.

### Verify the staged release before activation

Use independently reviewed audit digests for the candidate and the active release identified as the rollback target. Use one D1 call per generated SELECT and retain the ordered JSON results in a new private directory under the existing approved workspace. Choose a page size within the documented verifier range of 1–250 and use the same size for both commands.

```bash
(
  set -eu
  umask 077
  READBACK_DIR=$(mktemp -d "$PRIVATE_WORKDIR/readback.XXXXXX")
  python scripts/verify_ownership_d1_readback.py "$AUDIT_FILE" "$AUDIT_SHA" "$ACTIVE_RELEASE" \
    --retained-audit "$ACTIVE_AUDIT" --retained-audit-sha256 "$ACTIVE_AUDIT_SHA" \
    --page-size "$PAGE_SIZE" > "$READBACK_DIR/queries.sql"
  n=0
  while IFS= read -r sql; do
    n=$((n + 1))
    result=$(printf '%08d.json' "$n")
    npx wrangler d1 execute capitalsignal-ownership-pilot --remote --command "$sql" --json > "$READBACK_DIR/$result"
  done < "$READBACK_DIR/queries.sql"
  jq -s add "$READBACK_DIR"/*.json > "$READBACK_DIR/results"
  python scripts/verify_ownership_d1_readback.py "$AUDIT_FILE" "$AUDIT_SHA" "$ACTIVE_RELEASE" \
    --retained-audit "$ACTIVE_AUDIT" --retained-audit-sha256 "$ACTIVE_AUDIT_SHA" \
    --page-size "$PAGE_SIZE" --readback "$READBACK_DIR/results" > "$READBACK_RECEIPT"
)
```

The verifier checks the active rollback release and the staged candidate’s stored snapshot and audit digests. It matches every position field for both releases to the respective reviewed audits, including decimal values, accession, source row and SEC URL. It emits both verified row counts and metadata pins. A legacy release’s stored digest can differ from the digest of its published audit, so the receipt identifies the separately reviewed retained audit digest. The pages cover the complete ordered key space, including before and after the audited positions. Each query returns up to one extra line to detect unexpected data. Reuse a receipt only for the candidate and retained release it identifies. Activation must be separately reviewed and use a D1 atomic batch.

The query list reads release metadata before and after the position pages. If the returned release states or digests differ, discard the results and collect a new readback for the current phase. Activation still requires the atomic batch below, which rechecks the exact rows before changing the active release.

See [D1 SQL statements](https://developers.cloudflare.com/d1/sql-api/sql-statements/) and [Wrangler D1 execute](https://developers.cloudflare.com/workers/wrangler/commands/d1/#d1-execute).

### Prepare the reviewed activation and rollback batches

Use the exact readback receipt with verified counts from both releases, both reviewed audit digests, and every contributing filing’s pinned SEC verification receipt. The planner emits both guarded batches and records the receipt digests, counts by lane and coverage for the candidate. A mismatched audit, digest, issuer count or original position prevents either batch from being generated.

Activation can retain or advance the reporting period. An older period can pass historical staging and readback without replacing the current release. Audits produced with `--filed-through` also remain eligible for historical staging and readback, including when their reporting period matches the active release. To prepare a current activation, materialize from the reviewed snapshot with the default amendment selection. The separately generated rollback batch can still restore the previously active period after a quarter rollover.

The planner requires the candidate to declare every issuer and lane that has positions in the active release. Review the two position counts per scope in `issuer_lane_coverage` before activation. If a previously populated scope has zero positions, reconcile the intake, amendments and exclusions for that scope before the supervisor approves it. Pass `--reviewed-empty-scope LANE:TICKER` once per confirmed scope. The planner records the exact scopes in `issuer_lane_coverage.reviewed_empty_scopes` and rejects acknowledgments for any other scope. This flag records the review decision. The zero count alone provides no evidence of complete intake.

```bash
python scripts/plan_ownership_d1_transition.py "$READBACK_RECEIPT" "$AUDIT_FILE" "$AUDIT_SHA" \
  "$ACTIVE_AUDIT" "$ACTIVE_AUDIT_SHA" --receipt "$FIRM_RECEIPT" "$FIRM_RECEIPT_SHA" \
  --receipt "$FUND_RECEIPT" "$FUND_RECEIPT_SHA" > "$PLAN_FILE"
```

Through the existing authorized operator context, execute the reviewed `activate` or `rollback` array as one D1 batch. The public read Worker has no transition route.

```js
await db.batch(statements.map(({ sql, params }) => db.prepare(sql).bind(...params)))
```

The batch checks both releases’ statuses and stored digests before changing the active release. It also matches the reviewed reporting period and any publication date supplied by the audit for each generation it needs to serve. A legacy audit without a publication date still pins the reporting period. Activation checks both row counts and matches every audited row, including the stored decimal text and source metadata. Rollback checks the retained row count and matches every retained row. Missing or changed rows in the current candidate do not prevent restoring a verified retained release, provided the current candidate still matches the reviewed release identity and digests. It checks the resulting statuses and digests before committing. A failed guard aborts the entire batch. If a stored digest changes after readback, obtain and review a new receipt before retrying. Complete the exact audited readback before activation, then smoke-test the live issuer, firm and fund reads against the newly active release. If the batch response is lost, reread the active release and row counts before retrying. Preserve the retired release for rollback and verify its live reads after any rollback.

See [D1 transactional batches](https://developers.cloudflare.com/d1/worker-api/d1-database/#batch).

### Verify the database after activation or rollback

Repeat the exact readback query generation and receipt verification above with `--phase activated` after activation or `--phase rolled-back` after rollback. Keep both audit inputs and use the retained release ID as the positional release argument in all phases. An activation receipt checks both generations and identifies the candidate as active. A rollback receipt checks the retained release’s exact rows and identifies it as active. The retired candidate’s status and identity are checked, but a rollback receipt makes no claim about its damaged rows. When verifying the query results, pass `--staging-receipt PATH SHA256` with the exact pre-transition receipt. Both release identities, stored digests and retained row count must still match that receipt. An activation receipt also reconciles the candidate count and coverage. Save the phase receipt with the separate live issuer and reporter query evidence.

### Rehearse the complete release locally

With the repository’s ownership test dependencies installed, run
`python -m unittest discover -s tests -p test_ownership_d1_release_rehearsal.py -v`.
The regression loads both published fixture generations into a temporary SQLite database.
It exercises interrupted staging and replay, exact readback, activation and rollback.
It reopens the database to verify the restored active release and preserved rows.
Remote D1 staging and production smoke tests remain separate release checks.
