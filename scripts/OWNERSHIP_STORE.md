# Ownership shadow database

[P0 issue #75](https://github.com/cstrohwork/aibank/issues/75) owns the database and migration. [Issue #21](https://github.com/cstrohwork/aibank/issues/21) owns worker schedules, queue isolation and live health monitoring. This loader consumes existing normalized archives and the identity master. It does not schedule jobs, download SEC filings or modify the production read path.

Run on a local volume with Python and DuckDB 1.4.3 installed. Use a database and a new snapshot directory outside the repository and public publication root. The example filters by **filing date** for the current-quarter shadow; use the holdings reporting date when querying investor positions.

```bash
python scripts/ownership_store.py /scratch/ownership.duckdb \
  --filed-since 2026-10-01 --filed-before 2027-01-01 \
  --issuer-observations CapitalSignal/data/intelligence/identity_master_shards/security_issuer_observations-00001.json \
  --snapshot /scratch/ownership-shadow-001 \
  CapitalSignal/data/history/normalized/{13f,funds}/*.json.gz
```

Batch the input paths on runners with command-line size limits. Use the same database on replay and a new directory for each Parquet export. The accession and SHA-256 of the decompressed normalized archive enforce exact replay. An unexpected change under an existing accession halts that batch and preserves previously committed accessions. Investigate upstream normalization changes and rebuild into a separate candidate if required. The filing URL and source row ordinal trace holdings to the archived filing and its normalized input. The Parquet manifest lists every file's row count, byte count and checksum. A snapshot without the manifest is incomplete.

Manager reports and registered fund portfolios occupy separate tables. Issuer observations are dated evidence from the existing identity master. Unmapped positions remain in the reported counts and USD totals with no canonical security assignment. No issuer or parent organization is inferred from a name. Keep options and securities in different instrument groups and avoid summing incompatible quantity units. Never add the firm and fund lanes to estimate aggregate ownership.

A 13F restatement replaces the baseline, additive disclosures apply after the most recent replacement, and an N-PORT amendment supersedes the earlier portfolio. The original holdings tables retain all versions. Unknown 13F amendment types, missing baselines and ambiguous same-day ordering are withheld from the effective views. Those views describe only inputs loaded into the candidate. A current-quarter filing-date window can omit the original report for an older-period amendment. Include missing baselines for affected reporter-periods or disclose that coverage gap before downstream use.

## Initial reconciliation

The December 10 local shadow used three actual normalized SEC accessions filed during the October–December quarter. Replaying all three inserted zero rows. Reopened DuckDB and Parquet counts agreed. Values below reconcile to the archived positions retained by the existing parser, whose source coverage can be partial.

| Lane | SEC accession | Rows | Reported USD in stored rows |
|---|---|---:|---:|
| Firm | 0001104659-26-117771 | 100 | 3,300,552,206 |
| Firm | 0000009631-26-000040 | 1,364 | 60,962,872,072 |
| Fund | 0000005094-26-000036 | 1,744 | 181,441,176.71 |

- NVDA reconciled at 1,241,900 shares and $283,625,122 in accession 0001104659-26-117771.
- KDP reconciled at 1,027,978 shares and $31,188,615 in accession 0000009631-26-000040.
- The fund sample retained 17 positions without a validated CUSIP as unresolved. The identity master supplied observed CIK mappings for NVDA and KDP.
- Local prototype storage used about 7.4 MB of DuckDB and 119 KB of compressed Parquet for this sample. The source status reports about 24.1 GB of raw data in existing checksum-addressed GitHub release assets. Its 750 MB threshold applies to Git-backed raw files and does not establish free durable capacity for this database. Local scratch was sufficient for tests. Durable capacity and private read access need verification before a full shadow migration.

A wider spot check scanned 60 archive files. It loaded 15 eligible accessions with 6,564 manager rows and 1,776 fund rows. The other 45 files were outside the filing-date window. All 15 reconciled by accession against normalized row counts and USD totals. A second pass inserted zero filings. The local import plus identity observations and Parquet export took 2.27 seconds; replay took 0.60 seconds. The resulting database was 16.3 MB and Parquet was 373 KB. The sample is too small and skewed for a historical ETA or a durable capacity estimate.

## Migration and rollback

1. Dec 12 prototype: review source shape, known coverage gaps, replay and amendment tests.
2. Dec 16 current-quarter migration: size a wider representative sample, then stage the complete current-quarter candidate with a manifest and missing-baseline reconciliation. Verify restart and amendment handling and compare counts, USD totals and affected issuer positions with the existing source outputs.
3. Dec 20 ownership integration: compare the old and candidate reads for issuer and investor drilldowns, separate firm and fund views, explicit missing-data states, pagination and CSV. Keep the existing reader selectable and preserve its current version. Use the reviewed release process to enable the candidate only after reconciliation and browser acceptance.
4. Dec 24 core infrastructure: validate scheduled checkpoint handoff with #21, refresh monitoring and fundamentals dependencies, and verify rollback from production. On a material regression, restore the previously reviewed reader configuration and re-run issuer and investor smoke tests. Leave the archive and both snapshots intact.
5. Set a historical ETA after measuring sustained ingestion and reconciliation throughput in an isolated lane.

Use `python scripts/measure_ownership_throughput.py load.json verify.json` to pair the local load and read-only audit of a pinned historical selection. The check rejects replay runs, differently scoped audits and mismatched position counts. Combine measured rates with coverage by filing quarter to estimate work on available normalized documents. Measure archive acquisition and durable serving separately before setting an end-to-end ETA.

## Audit a pinned checkpoint

Run the branch's audit script from the repository root. The source ref selects the SEC catalogue, archive state and normalized objects as one snapshot. The output database and report must be local or on approved private storage.

```bash
python scripts/audit_ownership_shadow.py /scratch/ownership-audited.duckdb /scratch/ownership-audit.json \
  --quarter 2026Q4 --ref 0a2536f624baedf4f7543d16f24fe364d49aa99e \
  --sample-per-form 150
python scripts/audit_ownership_shadow.py /scratch/ownership-audited.duckdb /scratch/ownership-verify.json \
  --quarter 2026Q4 --ref 0a2536f624baedf4f7543d16f24fe364d49aa99e \
  --sample-per-form 150 --verify-only
```

Omit the sample limit for the full checkpoint. The report separates catalogue coverage, archive-state-only accessions, missing normalized documents, metadata conflicts and loaded rows. It checks source metadata, normalized payload hash, row count and reported USD at accession level. The verifier reopens the persisted database read-only. It never publishes a candidate. A zero exit code confirms the selected documents reconciled. Review the report's coverage and revision statuses before using the candidate for product parity.

For issuer acceptance, append `--verify-cusip 037833100 --verify-cusip 49271V100 --verify-cusip 67066G104` to the read-only audit. It independently compares each matching stored row to the normalized filing, including its source ordinal, position size, units, class and value. The report counts source rows for each CUSIP in each lane across the audited filing scope, including superseded rows.

The pinned checkpoint contained 19,143 discovered ownership accessions across the two records. It listed normalized documents for 18,722 after excluding 18 filing-date conflicts. Another 394 archived accessions lacked a normalized document and nine were not archived. The stratified checkpoint sample reconciled 600 accessions with 196,104 manager positions and 205,218 fund positions in 49.6 seconds locally and used 94.6 MB of DuckDB storage with issuer observations. The effective views withheld 53 amendment records whose baselines were absent from the sample. These are sample results; durable storage, sustained throughput and full quarter coverage remain release gates.

For bounded ingestion, use `--max-new N` with the same database and pinned source revision. Each filing commits independently. Subsequent bounded batches skip committed accessions and count them as previously loaded without rechecking them. Before accepting the candidate, run `--verify-only` with neither a sample nor a batch limit to check every eligible accession against the pinned checkpoint.

For a new #21 archive checkpoint, add `--since-ref <previous-source-commit>` to load only newly eligible accessions onto a separate copy. The command refuses an incremental update if a previously eligible filing disappears, changes metadata, or has a changed normalized file. Re-run with `--verify-only --since-ref <previous-source-commit>` to reconcile the new filings without writing. Delta reports carry both source revisions and cannot stand in for the full audit required to serve the candidate. Run the full audit against the new checkpoint, with current filing-date and quarantine evidence when required.

If the exceptions still refer to the same source records, run the complete read-only audit with the new `--ref`, the original `--evidence-ref` and both sets of pinned evidence inputs used by the checkpoint. The verifier requires the evidence revision to be an ancestor and compares the source identity, filing metadata, raw and release checksums and normalized object paths across both revisions. It rechecks the normalized evidence and retains the original provenance on the correction rows. If an evidence source changed, obtain fresh evidence before retrying. The audit and transfer bundle identify the audited source separately from the evidence revision.

Audited loads compare the normalized hash, position count and reported USD total inside each filing transaction. A mismatch rolls back the filing, positions and linked identity observations together. The next bounded run can retry the accession. The full read-only check also validates fund identity from the pinned normalized document. A standalone fund record whose identity cites a matching LEI must agree with both identifiers when provided. Two zero placeholders cannot substantiate the match.

## Candidate product reads

The reader queries an immutable candidate read-only by report date, filing lane and CUSIP or reporting entity. It returns source-linked position lines, including precise decimal values and explicit missing quantities. Separating the two lanes and retaining the instrument, quantity unit and option side prevents aggregation across incompatible positions. The JSON next cursor and CSV page output use the same ordering.

When reading through a switchable local path, pass `--database-sha256` from the reviewed candidate audit or restore receipt on the first read and every continuation. The reader checks the opened file against the pin. JSON echoes the pin and CSV continuation instructions carry it forward. If the pointer has changed to a different file, the pinned read emits no results. Restart at the first page with the reviewed generation's digest.

For a reporter's historical position in a security, add `--from-period YYYY-MM-DD`, `--cusip` and `--reporter`. The positional date becomes the inclusive upper reporting-period bound. History sorts by reporting period, then accession and source row. Its continuation uses all three values in `--after PERIOD ACCESSION ROW`. The output retains the effective source lines for each observed period and does not fill gaps or merge multiple lines.

For a 13F reconstruction, add `--filed-through YYYY-MM-DD` to the single-period or history read. This recomputes the amendment chain using SEC filing dates through the end of the selected day, before selecting positions. Later restatements cannot hide the original at an earlier cutoff. Keep the cutoff and reviewed database digest on each page. The cutoff is unavailable for N-PORT, where a filing date alone does not establish public availability.

```bash
python scripts/read_ownership_shadow.py /scratch/ownership-audited.duckdb firm 2026-09-30 \
  --cusip 49271V100 --limit 25
python scripts/read_ownership_shadow.py /scratch/ownership-audited.duckdb fund 2026-09-30 \
  --cusip 49271V100 --limit 25 --format csv
```

The existing browser surface reads reviewed static JSON. Keep it on that reader until the authorized serving environment can read a private candidate snapshot and the candidate passes the product parity and browser checks. Compare named issuer periods, both reporting lanes, positional values and source links before routing public traffic to any new reader. Rehearse restoring the previous reader and version using the same browser checks before enabling the new path.

## Recover prior amendment lineage

After completing the quarter's load, copy the local database to a separate candidate. Run a dry scan for missing baselines and add `--apply` only on the candidate to restore matching earlier reports. The tool pins the same source revision and admits earlier accessions only when the normalized document matches the affected filing lane, reporter and reporting period. It reports unresolved chains separately from chains that become effective, including groups that remain withheld because the sequence is ambiguous.

```bash
python scripts/restore_ownership_baselines.py /scratch/ownership-candidate.duckdb /scratch/baselines.json \
  --ref 0a2536f624baedf4f7543d16f24fe364d49aa99e --start 2026-10-01 --end 2027-01-01
```

On a copy of the 9,996-accession intermediate checkpoint, this procedure examined 38 earlier documents, loaded and reconciled 30 and restored 17 of 93 missing chains to the effective view. One group changed to another withheld status and 75 still lacked a baseline. This result tests the procedure. Re-run it on a copy after the complete quarter is reconciled and verify the remaining coverage gaps before product parity.

The lineage report separates firm and fund outcomes and lists each missing chain by reporter and report date with any matching prior accessions. A dry-run match shows that a normalized source exists. Only an apply result marked `recovered_effective` confirms the restored chronology admits the chain. `no_matching_prior_normalized_filing` describes the pinned source inventory and leaves the chain open for upstream archive work.

Verify an exported snapshot by reopening both the Parquet files and the candidate. The verifier checks each file's manifest size and SHA-256, typed schema, row count and exact row parity. A locally verified intermediate snapshot containing 10,026 accessions, including earlier lineage additions, used 107.3 MB compressed versus 659.6 MB for the corresponding DuckDB database. Those observations inform capacity planning and do not establish durable storage availability.

```bash
python scripts/verify_ownership_snapshot.py /scratch/ownership-candidate.duckdb /scratch/ownership-shadow-001
```

## Rehearse the existing ownership reader

The current public browser reader consumes JSON. To rehearse its input switch, pin the reviewed mirror's ownership page and keep a separate rollback copy of that exact subtree. Build disposable JSON projections from the central candidate only after the full read-only checkpoint audit. No database or Parquet file belongs in a public web root. The stage command does not touch the repository's public inputs, the mirror or the running site.

```bash
python scripts/stage_ownership_product.py /scratch/ownership-candidate.duckdb \
  /scratch/ownership-audit.json /scratch/pinned-public/CapitalSignal/ownership/index.html \
  /scratch/ownership-product-stage --period 2026-09-30 --as-of 2026-12-09 \
  --page-sha256 <reviewed-index-html-sha256>
```

Use a complete read-only audit produced against the exact database file. The stager requires audit schema version 2, which checks fund identities as well as position totals. It compares the database SHA-256 and the reviewed HTML checksum before rendering any output. A rebuilt or updated database requires a fresh audit even if all recorded row counts match. Assemble the stage in a temporary sibling path before making it available for tests. Keep the reviewed rollback files separate from the staging output.

This compatibility stage contains only 100 displayed managers per issuer by default, restricted to one verified 13F common-share source line per manager. Coverage and concentration describe that bounded list. Fund data remains in its separate candidate read model. Managers requiring aggregation across source lines, conflicting mappings and unresolved amendment chains are held out. Integrating the full firm/fund workspace remains part of product acceptance.

The Dec 10 rehearsal used public mirror commit `c5d738c7781c73a7e48995404124e090b6e9c6c3`. The exact HTML and three reviewed-path JSON projections total 131,206 bytes. All 300 displayed lines mapped back to 160 normalized SEC accessions. Chromium verified the three ticker routes, period and eligibility labels, source URLs, sorting, CSV downloads and a local switch back to the exact mirror HTML and prior unavailable-data behavior. The headless environment did not render text dimensions reliably, so desktop and mobile visual acceptance remains open. Keep the product integration and reviewed release coordinated with the existing ownership lane before changing any public read.

## Investigate source checkpoint gaps

Audit exceptions against a pinned SEC archive checkpoint before changing the candidate. The SEC submission header supplies the official filing date. The acceptance day and XML reporting period are recorded separately. Use disjoint shard offsets to cover the archived exceptions without fetching the same release assets twice.

```bash
python scripts/audit_ownership_source_gaps.py /scratch/ownership-source-gaps.json \
  --ref 0a2536f624baedf4f7543d16f24fe364d49aa99e --quarter 2026Q4 \
  --raw-root /scratch/existing-archive --holdings-cutoff 2025-09-30 \
  --max-shards 10
```

The audit verifies archived bytes and, for applicable date conflicts, records the original normalized payload hash and row count. A bounded run covers only its selected shards. Inspect the total shard count, unresolved selections and per-accession errors before interpreting coverage. Accessions without archived submissions are reported separately.

All 18 filing-date conflicts at the pinned Dec 10 checkpoint matched the catalogue's date in the primary SEC header. The archive dates instead matched the SEC acceptance day. Their original normalized payloads contained 1,928 positions, including 1,522 for the September 2026 reporting period. The audit does not alter or load those positions. Keep the source bytes and both date fields when applying a correction and coordinate upstream normalization with #21.

### Replay verified filing dates on a shadow copy

Use the focused source audit that includes normalized hashes for all 18 conflicts at the pinned checkpoint. Pin its SHA-256 independently and run against a copy of the candidate with those accessions withheld.

```bash
cp /scratch/ownership-candidate.duckdb /scratch/ownership-date-replay.duckdb
python scripts/audit_ownership_shadow.py /scratch/ownership-date-replay.duckdb \
  /scratch/ownership-date-load.json --ref 0a2536f624baedf4f7543d16f24fe364d49aa99e \
  --quarter 2026Q4 --max-new 18 --filing-date-audit /scratch/source-dates-enriched.json \
  --filing-date-audit-sha256 431b45e77424dc11000d2adfeaa31be2a5aa3dd3c9676c4a8d9a6b46b581ce95
```

Repeat the bounded load, then replace `--max-new 18` with `--verify-only` and use a separate report path. The verifier checks every eligible accession, normalized payload hash, position count and reported USD, including the corrected dates and persisted provenance. The canonical filing date controls amendment order and the readers' displayed filing date. The normalized payload and its hash are preserved. Filing-date evidence records the original normalized date, official date, acceptance date, raw/release hashes and checkpoint/audit references. An already-loaded accession with conflicting proof requires a clean candidate replay. Keep the prior database and snapshot for rollback. Parquet schema version 2 includes the evidence table. The verifier still supports version 1 against candidates with no date corrections.

## Restore a candidate from Parquet

Keep both the current and previous reviewed snapshots. Record each manifest's SHA-256 in the release evidence before transport. Rebuild to a new database on a private volume. The destination directory must support hard links so creation cannot replace an existing path.

```bash
python scripts/restore_ownership_snapshot.py /scratch/ownership-shadow-002 \
  /scratch/ownership-restored.duckdb --manifest-sha256 <reviewed-manifest-sha256>
```

The restore checks the pinned manifest and all Parquet file checksums, rebuilds the schema from the repository and validates the result by reopening it read-only. It recomputes amendment status from the restored filings and checks it against the snapshot. It also checks that restored canonical filing dates agree with their date evidence. A verification failure leaves the destination path uncreated. The restored file has owner-only permissions. This operation builds a separate database and does not change the active reader.

Repeat the archive and product-read checks on the rebuilt database before promoting it. Retain the old database or rebuild it from its pinned prior snapshot for rollback. Scratch rehearsals establish the temporary disk needed for a restore. Confirm available private durable space and a read-capable serving process separately.

Compare the prior and replacement databases before changing the read pointer:

```bash
python scripts/compare_ownership_checkpoints.py /scratch/prior.duckdb /scratch/candidate.duckdb \
  > /scratch/ownership-checkpoint-delta.json
```

The report binds both database digests, separates added and removed accessions, and identifies retained accessions whose filing metadata, revision status, normalized checksum, position count or USD total changed. Dollar totals cover all stored rows within each filing lane, including superseded rows. Use those totals to reconcile the migration and use the filing audit and effective ownership reads to verify the product. Reverse the database arguments to reconcile a rollback.

On a private shadow host, rehearse the switch through an existing local symlink. Supply the two digests from the reviewed reconciliation:

```bash
python scripts/switch_ownership_checkpoint.py /scratch/active.duckdb /scratch/candidate.duckdb \
  --expected-sha256 <prior-sha256> --destination-sha256 <candidate-sha256>
```

Use the same command for rollback with the prior file as the destination and the digests reversed. It checks both databases read-only, serializes competing switches, rejects a stale expected digest and atomically replaces the symlink. Leave both immutable files available for readers with in-flight work. If a switch is interrupted after replacement, verify the pointer with a pinned read before retrying. This command drives the private reader rehearsal. Public deployment still uses the reviewed projection and release workflow.

For an HTTP product-read rehearsal, run `python scripts/serve_ownership_shadow.py /scratch/active.duckdb --approved-sha256 <prior> --approved-sha256 <candidate>`. It listens only on loopback. Request `/ownership/v1/positions?lane=firm&period=2026-09-30&cusip=49271V100` with the local origin, and pass both `next` as `cursor` and `database_sha256` for the next page. The reader checks the active database against the approved digests and rejects a cross-checkpoint continuation. This adapter is for local smoke tests. The production service requires a reviewed deployment and its own authentication and runtime controls. An authorized local gateway can call `GET /ownership/v1/ready` on the same origin. It returns the approved `database_sha256` after checking the filing table and both effective holdings views, or HTTP 503 if the generation cannot serve. Compare the reported digest with the reviewed deployment pin before forwarding reads. The readiness response is not cached and contains no positions. Run `python scripts/probe_ownership_reader.py <reviewed-database-sha256> --period 2026-09-30` on the reader host for the four pilot issuers in both lanes. The probe checks readiness, exact generation, two pages per selection and SEC provenance. It emits counts without position data. The local reader applies a five-second socket inactivity timeout. A co-located gateway should still enforce its own request deadline for upstream queries.


## Ownership consumer contract

The security ownership and investor profile consumers use the same generation. The transport used for testing is the loopback adapter. The production hostname, authentication and rollout are release configuration.

| Input or result | Contract |
| --- | --- |
| Request | `GET /ownership/v1/positions`. Supply `lane=firm` or `lane=fund`, and the holdings reporting period as `period=YYYY-MM-DD`. Supply a verified nine-character `cusip`, a canonical `reporter`, or both. The default page size is 50 and the accepted range is 1–250. |
| Reporter identifier | The firm lane uses `cik:` followed by a zero-padded 10-digit CIK. The fund lane uses a verified `series:S#########`, `fund:lei:<LEI>`, or `fund:registrant:<CIK>`. Names and tickers are display or search fields. Resolve a ticker to its security and issuer before reading positions. |
| Success envelope | HTTP 200 with `lane`, `report_date`, `database_sha256`, `positions` and `next`. An empty `positions` array means this checkpoint has no matching effective reported rows. Coverage accompanies the consumer display. |
| Row identity and provenance | Key a position by `accession` and `source_row` within its lane. Each position retains `reporter_id`, `reporter_name`, `security_id`, `reported_issuer`, `reported_instrument`, `option_side`, `quantity`, `quantity_unit`, `value_usd`, `report_date`, `filing_date` and `source_url`. Allow null for unavailable fields. Quantities and USD values use decimal strings. Display quantities with their original unit. |
| Pagination | Treat `next` as opaque. Pass it as `cursor` with the returned `database_sha256` and the same filters. A null cursor ends the result. Discard a partially fetched list and restart at page one on HTTP 409, including after rollback. |
| Other responses | HTTP 400 identifies invalid inputs, including a cursor without its database pin. HTTP 503 indicates that the active checkpoint could not be opened or approved. Keep the last verified view visible and identify it as stale until a fresh read succeeds. Responses use `Cache-Control: no-store`. |

The reader exposes effective filing rows in accession and source-row order. A ranked delivery view must do its own eligible-row filtering and ranking. A provenance or coverage gap is unavailable. Keep 13F manager positions and N-PORT fund positions separate in tables, totals and exports. Ownership percentages require a verified shares-outstanding denominator for the observation date. Period comparisons and derived investment profile measures use the documented comparison reader and explicit coverage.

Use AAPL `037833100`, KDP `49271V100`, NVDA `67066G104` and SPGI `78409V104` for two-lane September 30, 2026 smoke checks. Validate the first two pages against the shadow and compare counts, quantities, exact USD, cursor continuity and SEC provenance. The consumer release also verifies the live route and repeats the checks after a rehearsed rollback.

## Measure historical loads before sizing a backfill

Measure a filing-quarter checkpoint on a separate database using disjoint strata per SEC form. The SHA-256 order yields the same sample for a pinned checkpoint. The offset skips the earlier rows within each form, and small amendment cohorts can be exhausted before later windows. Re-run the same window with `--verify-only` to measure independent reconciliation, keeping the input revision and window fixed.

```bash
python scripts/audit_ownership_shadow.py /scratch/ownership-history-test.duckdb \
  /scratch/ownership-history-sample.json --ref 0a2536f624baedf4f7543d16f24fe364d49aa99e \
  --quarter 2026Q3 --sample-per-form 100 --sample-offset-per-form 100
```

Compare the available and selected counts by form, newly inserted filings, source-row counts and elapsed time across successive batches. Label a local benchmark with prefetched Git objects as loader time. Missing originals or normalized documents depend on the upstream archive lane and have no loader ETA. Keep filing-quarter coverage and holdings reporting-period coverage distinct.

Historical N-PORT archives can predate the structured fund identity fields. An explicit, non-placeholder SEC series ID in a legacy normalized filing resolves to the same canonical fund as the modern identity. The checkpoint audit still verifies the filing's accession, registrant, form and source URL. Where modern identity fields are present, the existing consistency rules apply. The two legacy accessions that exposed this difference were also checked against their checksum-verified SEC submission XML.

## Compare reported positions across periods

The candidate reader's period comparison shows changes by reporter and CUSIP within one reporting lane. The firm lane uses 13F share lines without options, and the fund lane uses N-PORT equity share balances. Both use effective filing versions. A change requires exactly one qualifying reported line per reporter in each reporting period. The output labels an unobserved period or multiple qualifying lines and leaves the change unavailable. Unavailable balances also stay unavailable while reported USD may still be compared.

```bash
python scripts/read_ownership_shadow.py /scratch/ownership-restored.duckdb firm 2026-09-30 \
  --cusip 67066G104 --prior-period 2026-06-30 --limit 100 --format csv
```

Use the returned reporter cursor as `--after-reporter` on the same candidate. The output includes both reporting periods, filing dates, accession and source row where a single line is available. Coverage depends on the selected candidate and a missing line does not establish that the investor opened or closed a position. Changes are in reported quantities and USD, without corporate-action adjustments or estimated ownership percentages. These reads are suitable for staging the comparison column in coordination with the product lane.

## Rebuild a shadow with a verified fund identity exception

Use the prior failed complete audit and its pinned SHA-256. The quarantine path supports only a matching-LEI claim contradicted by the normalized document. It rereads the SEC checkpoint to confirm the same failure and reconciles the affected positions against the pinned source database before creating a new copy.

```bash
python scripts/quarantine_ownership_identity.py /scratch/ownership-candidate.duckdb \
  /scratch/ownership-quarantined.duckdb /scratch/failed-complete-audit.json \
  --source-sha256 <candidate-sha256> --identity-audit-sha256 <failed-audit-sha256> \
  --ref <source-commit> --quarter 2026Q4
```

Run the complete `--verify-only` quarter audit against the new copy with `--identity-quarantine-audit /scratch/failed-complete-audit.json` and `--identity-quarantine-sha256 <failed-audit-sha256>`. Supply the same filing-date evidence if the checkpoint used it. This audit checks that the unsupported filings are absent, verifies the remaining eligible positions and preserves the excluded accessions, hashes, counts and original reported amounts in the report. The stage discloses the quarantined fund count. Keep the source database and evidence for review. Future identity corrections still belong in the upstream archive.

## Hand off a private checkpoint

Package an audited candidate with its verified Parquet snapshot and the source evidence files named by the audit. Keep the bundle under a private directory and record the printed bundle manifest checksum in the reviewed release evidence.

```bash
python scripts/bundle_ownership_checkpoint.py package /scratch/ownership-candidate.duckdb \
  /scratch/ownership-parquet /scratch/ownership-audit.json /scratch/ownership-bundle \
  --filing-date-audit /scratch/source-dates-enriched.json \
  --identity-audit /scratch/failed-complete-audit.json
python scripts/bundle_ownership_checkpoint.py verify /scratch/received-bundle \
  --bundle-sha256 <reviewed-bundle-manifest-sha256>
python scripts/bundle_ownership_checkpoint.py restore /scratch/received-bundle \
  /scratch/received-ownership.duckdb --bundle-sha256 <reviewed-bundle-manifest-sha256>
```

Omit the optional evidence files when the audit has no corresponding corrections or quarantine. Receiver verification covers the file inventory, digests, source commit, quarter and both classes of evidence. The bundle restore checks the entire received set before and after reconstructing the database. It publishes only a new local file and emits a receipt with its SHA-256, byte size, exact table counts and restore duration. Run the full source audit against that physical file using the evidence inside the bundle before staging reads. Retain the previous reviewed generation separately for rollback. Keep the bundle and the restored file on authorized private storage.

For storage rehearsal, leave the previous database in place and restore on the proposed destination volume. The receipt includes filesystem free bytes before the restore and with the rebuilt database present. Use `--reserve-free-bytes N` to exercise a required free-space reserve. The restore rejects a shortfall before opening the transfer when the volume is already below the reserve, and removes any staged output if keeping that output would leave too little space. These measurements cover the destination filesystem at those points in the run. Evaluate provider quotas and any separate temporary volume independently.

For a retrieved ZIP containing the bundle files at its root, use `restore-zip <archive> <new-database> --archive-sha256 <reviewed-zip-sha256> --bundle-sha256 <reviewed-manifest-sha256>`. The command checks both pins and the ZIP member names and sizes before writing temporary files. It verifies the unpacked bundle and rebuilt database through the usual restore path, removes the temporary files, and leaves any existing database untouched.

## Compare the pinned pilot before replacing a product read

The draft pilot uses an explicitly selected manager cohort and aggregates multiple share lines from an accession. Check each legacy position against the candidate's normalized source, SEC filing date and source URL, and record whether its effective position appears in the candidate projection.

```bash
python scripts/compare_ownership_pilot.py /scratch/ownership-restored.duckdb \
  /scratch/ownership-restored-audit.json --pilot-ref <pilot-commit> \
  --period 2026-09-30 --as-of 2026-12-09
```

The command writes the full comparison as JSON. A nonzero exit after the report means at least one pilot position differed in source evidence or would be absent or changed in the replacement. Review rank-limit exclusions and multiple effective lines before authorizing a product switch. Keep the exact pilot data and its HTML available to rehearse rollback without publishing either version.

### Stage verified multi-line manager positions

Use the pilot comparison to select same-accession share lines for review. The allocation audit rereads the archived SEC information table, requires distinct reported discretion/other-manager combinations, and matches each original share/value pair to one effective normalized row. It holds out duplicate or ambiguous pairs, mismatched dates, and groups spanning different accessions.

```bash
python scripts/audit_ownership_allocations.py /scratch/ownership-restored.duckdb \
  /scratch/pilot-comparison.json /scratch/allocation-evidence.json --raw-root /scratch/existing-archive \
  --period 2026-09-30
```

Pass `--allocation-audit /scratch/allocation-evidence.json` and `--allocation-audit-sha256 <reviewed-sha256>` to the stager and parity checker. A consolidated position retains its source accession and every normalized row ordinal. Totals describe what the manager reported within that filing. The stage does not combine related managers or estimate beneficial ownership.

When the refreshed checkpoint audit carries the original evidence revision, pass `--carry-reviewed-allocations` to both commands to cover unchanged SEC allocations. The commands confirm the cited raw submission checksum and unchanged normalized Git blob, then reconcile every effective line against the reviewed allocation. If a filing or its effective lines changed, collect fresh allocation evidence before staging the affected issuer.

### Preserve ranked reads beyond the first page

Pass `--ranked-pages` to the stager to supplement the existing first-page JSON. The new files live under `CapitalSignal/ownership/data/pages/<ticker>/`. Each ticker index lists the page checksums, row counts and total eligible managers. The pages retain the candidate digest, reporting period and absolute ranks. Ordering is reported USD descending, then manager CIK ascending.

Pass `--ranked-pages <stage>/CapitalSignal/ownership/data/pages` to the pilot comparison with the same page size and allocation evidence. It compares every emitted page, position and rank to the audited candidate, then checks pilot parity against the complete paged view. The existing first-page JSON and HTML remain available with their prior contract. Adding a browser pager uses the separate product review and release.

### Stage a separate ranked N-PORT fund view

Pass `--fund-pages` to the stager to emit the separate `CapitalSignal/ownership/data/funds/<ticker>/` index and pages. Fund ranks reflect reported USD on effective N-PORT equity share lines, with fund ID as the tie-breaker. The files retain the source accession, normalized row, registrant, filed date and denomination currency. A missing share balance stays null. Multiple qualifying lines for one fund remain withheld, and the index discloses those exclusions and the identity quarantine count.

Use `--fund-pages <stage>/CapitalSignal/ownership/data/funds` with the pilot comparison to verify each emitted fund row and rank against the same audited candidate. Keep the firm ranked-pages argument to assess firm pilot parity too. Do not add positions across the firm and fund lanes. The data handoff requires a separate reviewed browser integration for the selector and fund table.

### Pass position changes to the browser integration

Pass `--prior-period YYYY-MM-DD` to the stager to emit separate firm and fund comparison pages under `CapitalSignal/ownership/data/changes/<lane>/<ticker>/`. Each index identifies both reporting periods and the exact audited candidate. The index also records page checksums and coverage by comparison status. Position rows carry both accessions, dates and source row numbers where available. Share and USD changes remain exact decimal strings. Unobserved or ambiguous rows retain null changes.

Pass the same `--prior-period` and `--change-pages <stage>/CapitalSignal/ownership/data/changes` to the pilot comparison to verify every emitted comparison page against the database. This handoff leaves the existing first-page, ranked and fund feeds intact. The product UI can present these pages after its separate review.

### Stage ownership percentage evidence

Pass `--issuer-facts-ref <reviewed-git-ref>` to stage denominator context under `CapitalSignal/ownership/data/denominators/<ticker>.json`. It records the pinned SEC Company Facts cache and the most recent eligible issuer share observation, including its as-of date and source filing. Issuer share counts alone are contextual.

To supply reviewed share-class evidence, pass `--share-class-evidence <json>` and `--share-class-evidence-sha256 <reviewed-sha256>`. The file holds a `denominators` array of the existing market-input schema with the checksum of the class evidence in each row's `class_evidence_sha256`. Only a positive verified count for the same CUSIP and holdings report date, available by the cutoff, can be used. Conflicting same-date values are withheld. The sidecar includes separate first-page firm and fund percentages when supported. An unavailable denominator leaves those percentages unavailable. Percentages refer to individual reported positions and do not estimate combined beneficial ownership.

### Include reported filing context

Pass `--filing-context` to the stager to emit `CapitalSignal/ownership/data/filing-context.json`. It joins the visible first-page firm and fund positions by accession and covers each filing once across the pilot issuers. The context carries the reported filing address where present, the exact USD position sum from the normalized filing, and reported N-PORT total assets when available. It verifies the pinned normalized payload, filing identity, row count and stored value before emitting. These fields carry the scope of the underlying filing. They do not estimate EAUM, manager style, orientation, or turnover.

### Rehearse the reviewed public publisher

The shared site publisher collects the ownership page, the existing top-level ticker JSON, filing context, and the exact pilot issuer page/index paths for ranked firm, fund, change and denominator feeds. It excludes work files, raw archives, analytical databases and logs from the ownership data tree. The public validator checks page checksums, consecutive page names, declared row counts and a common candidate, source commit and period across the page families.

For staged ranked feeds the validator also checks rank bounds, requires the legacy firm JSON to match the ranked first page, and confirms that optional filing context agrees with the first-page filing dates and source links. A publication with mixed legacy and ranked assets therefore fails before release.

Rehearse a candidate in a disposable source tree and run the existing public staging and validation scripts. Use the staged mirror output for browser smoke and rollback. Publish only through the reviewed release process after the browser integration, serving and approval steps are complete.

### Rehearse the browser pager against the audited stage

The browser rehearsal injects `scripts/ownership_pager_preview.js` into a disposable page served from the verified stage. It checks page bytes against the ticker index before rendering, keeps firm and fund ranks separate, and exports the filtered visible rows. The preview is outside the public publisher's allowlist. It does not replace the existing ownership page.

```bash
node tests/ownership_pager_browser.cjs /scratch/ownership-stage /scratch/pinned-pilot
```

Use a local Playwright installation and browser. Override the module or browser path with `OWNERSHIP_PLAYWRIGHT_MODULE` or `OWNERSHIP_BROWSER_EXECUTABLE` when necessary. The rehearsal checks the pinned September 2026 pilot fixtures for the NVDA position beyond rank 100, KDP fund paging, a deliberately altered page, mobile table scrolling and rollback.
