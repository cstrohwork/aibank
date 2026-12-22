# Standalone security fundamentals read database

This read model uses the existing SEC companyfacts caches and original filing statement tables. It contains **no investor or fund holdings**. The original caches stay authoritative; the SQLite file can be rebuilt. This first increment is an isolated local pilot, not a production endpoint or complete coverage claim.

## Run the pilot

```bash
python scripts/security_fundamentals_db.py --db /tmp/security-fundamentals.sqlite build --limit 3
python scripts/security_fundamentals_db.py --db /tmp/security-fundamentals.sqlite history 0001045810 revenue --frequency annual --asof 2026-12-19
python scripts/security_fundamentals_db.py --db /tmp/security-fundamentals.sqlite statements 0001418135 --period quarterly
python scripts/security_fundamentals_db.py --db /tmp/security-fundamentals.sqlite metrics 0000320193
python -m unittest tests/test_security_fundamentals_db.py -v
```

Omit `--limit` to ingest every locally available `companyfacts/*.json.gz` cache. Each issuer refresh is transactional. Unchanged source hashes skip replay, while changed hashes replace only that issuer's active derived facts; removed observations are retained separately for audit. Original filing tables are separate and preserve the SEC report URL, accession, period, filing date and cell layout. Lookup indexes cover issuer, metric, period and filing vintage.

`history` requires both the financial period end and filing date to precede `--asof`. Annual and quarterly duration filters avoid presenting YTD cash flow as a discrete quarter. The latest eligible filing of each period is chosen; original vintages remain in `fact` for earlier as-of queries. Derived margins require matching revenue and earnings start/end dates and expose input accessions. The API currently marks market multiples unavailable, because the existing cache has no validated dated security prices and enterprise value inputs. Never infer prices or historical ticker identity from current universe holdings.

## Production gates

1. Extend source extraction and reconciliation to complete balance sheets and cash flow concepts, including debt, cash and the share basis needed for source-backed multiples. Obtain an authorized dated price source, with currency and timestamp, before computing valuation multiples.
2. Validate annual and quarterly statements and amended facts for NVDA, AAPL and KDP; compare selected values to linked original filings. Measure full universe coverage and query p50/p95 latency. Keep unavailable fields explicit.
3. Run the database build in a separate worker with independent storage and checkpoint from ownership reconstruction. Verify both make durable progress during overlapping runs and respect the shared SEC request budget. Avoid generated database files in Git history.
4. Add a reviewed read-only serving endpoint and connect the fundamentals site to it, with bounded pagination, release switching and rollback. Smoke production lookups and source links for NVDA, AAPL and KDP before claiming completion.

The ownership database is neither a prerequisite nor a target of this schema. Any future combined product needs a separately reviewed scope and dated identifier contract.

## Catalog v2 (branch candidate)

The next ordinary SEC cache refresh extracts additional exact US-GAAP concepts for income, current/noncurrent balance sheet and cash flow, including separate continuing/discontinued operating cash flow, EPS and weighted-average diluted shares. It does not force a second SEC request lane or upgrade stale caches by inference. Older caches remain valid and missing new concepts remain unavailable until refreshed. Weighted-average diluted shares are a period denominator, not a current share count for market capitalization. Current and noncurrent long-term debt are separate line items, not total debt. The existing total operating cash flow tag is not replaced by a continuing-only tag, and no total is inferred from partial segments. No new concept coverage is claimed from the synthetic extraction test.

## Isolated snapshot publication candidate

`python scripts/security_fundamentals_db.py snapshot --destination /path/to/fundamentals-snapshots --source-revision <pinned-cache-commit>` builds from the complete available cache checkout (no limit or network). An exclusive local refresh lock prevents concurrent writers. The previous checksum-verified database is copied into staging for incremental refresh; corrupt inputs or disappearing prior coverage fail before pointer replacement. Each version is a checksum-named SQLite file and generation manifest, with atomic current.json replacement and previous generation retained for rollback. Consumers must pin the manifest's generation for a request and open read-only. The denominator is available cache issuers, not S&P 1500 coverage. The caller must supply a pinned source revision and authorized persistent filesystem; this branch does not provision storage, schedule a live worker, or alter production. Retention, remote serving and independent deployment verification remain release gates.

## Read-only API candidate (isolated)

Run `python scripts/security_fundamentals_api.py /path/to/fundamentals-snapshots` for a loopback rehearsal. The WSGI factory validates the checksum and pins a generation at process start, opens SQLite read-only/immutable with query-only protection, and exposes GET /v1/fundamentals/{coverage,search,filed,normalized,history,summary,multiples}. Search accepts q/limit; issuer routes require a ten-digit CIK, annual/quarterly frequency (history also supports instant), and optional ISO asof. History requires metric and supports limit; normalized supports period_end. Responses include generation metadata and explicit missing values. Queries, row limits and JSON payload size are bounded. A restart with --manifest <generation>.sqlite.json selects a retained prior generation for rehearsal rollback; no production routing is changed. This adapter is not a configured durable hosted endpoint. WSGI dispatch benchmark is local, not HTTP latency. Full-cache coverage and market inputs remain open.

## Historical multiple candidate (reviewed SEC disclosures only)

The standalone snapshot now materializes a separate reviewed `market_inputs.json` catalog. `/v1/fundamentals/multiples?cik=0000320193&price_date=2025-09-26&asof=2026-01-08` requests a retrospective fiscal-year-end P/E, not current or point-in-time P/E. Apple disclosed the $255.46 closing price in its January 8, 2026 proxy and reported FY2025 diluted EPS of $7.46 (weighted-average diluted shares of 15,004,697,000) in its October 31, 2025 10-K. The API must reconcile the exact original annual EPS accession and disclose both sources before calculating. This is a post-filing comparison, never a backtest value available on the price date; earlier vintages and unsupported dates return unavailable. No market-cap or EV inference from weighted-average shares, no current multiples or market-feed claim. Source input changes require a new immutable generation; loss of a previously materialized catalog fails refresh. No new external requests or production jobs.

## Reproduce the four-issuer website staging projection (no publication)

After building a checksum-pinned snapshot, use a **new** output directory and
the retained generation manifest filename (replace the example arguments):

```bash
python scripts/security_fundamentals_projection.py /path/to/snapshots /path/to/new-staging \
  --manifest <database-filename>.json --asof 2026-12-19 \
  --cik 0001045810 --price-date 0001045810=2026-01-23 \
  --cik 0000320193 --price-date 0000320193=2025-09-26 \
  --cik 0001418135 --price-date 0001418135=2025-12-31 \
  --cik 0000064040 --price-date 0000064040=2025-12-31
```

The four dates identify reviewed SEC-disclosed fiscal closes, not a live price
feed. Historical P/E is retrospective and requires both disclosures available
by the cutoff. Current and unsupported multiples stay unavailable. Each
selected issuer receives a content-addressed JSON read bundle from the single
snapshot; the staging manifest lists coverage and checksums. The existing
workspace adapter can consume this manifest when placed under its reviewed
`data/fundamentals/read_projection/` location. No automatic promotion,
production routing, durable hosted snapshot or additional SEC acquisition is
performed by this command. The release engineer owns deployment and rollback;
an absent or rejected projection falls back to the legacy cache.

## Period-aligned summary candidate

The summary shares the normalized statement period selector. Missing or ambiguous same-period values stay unavailable instead of displaying a previous quarter as current. `facts` remains raw single-input SEC facts; `observations` includes explicitly derived discrete quarterly cash flows with all input lineage. Versioned net/operating/gross margins, current ratio and free cash flow require matching period contexts and USD inputs. Free cash flow is operating cash flow less reported capital expenditure (payments), not an inferred substitute for absent inputs. The workspace displays source links and the formula version. This is a branch candidate, not evidence of newly acquired facts or production deployment.

## Independent period freshness

Normalized statements and summary select the latest eligible period from either original-table metadata or reported duration anchors, subject to the filing-date cutoff. If a newer companyfacts period is available, an older rendered table does not pin normalized results. The original filed view retains its actual period and accession; it is not relabeled or fabricated to match newer facts. Explicit historical period requests remain exact. This is a branch candidate pending CI and release review.

## Bounded pilot recovery when universe discovery fails

A failure of ETF universe discovery no longer necessarily blocks the four
known SEC CIKs. Within the existing ingestion process (no new job or schedule),
the failure path attempts at most four missing/stale/old-catalog pilot caches,
honoring the caller's limit and time budget. Provider 403/429 stops further
requests; an initial 403/429 conservatively skips the fallback. Valid pilot
observations are atomically stored and read back; incorrect identity or empty
pilot data cannot overwrite the previous cache. The existing last_attempt.json
records the original universe failure and the pilot evidence, and the existing
checkpoint publisher may preserve the caches. The overall universe refresh
still fails; a cached universe is not presented as newly observed. This is
an isolated candidate with mocked regression coverage, not a new SEC acquisition
or production worker change.

## Checkpoint catalog coverage reconciliation

The existing fresh-head checkpoint publisher recomputes extraction-catalog version
counts from the merged valid caches rather than trusting the worker's potentially
stale status counters. The mapped issuer denominator excludes out-of-universe
pilots, while all four fixed pilot CIKs are checked separately. A cache with all
catalog keys but no observations is extraction-complete, not financial-statement
coverage. This does not add a schedule or request any SEC data.

## Incremental original-filing history

A refresh of the collector's latest annual and quarterly tables retains previously
observed accessions in the incremental SQLite snapshot. An updated parse of the
same accession replaces only the corresponding table. The filed read endpoint
selects one eligible accession (latest period, then filed date and deterministic
accession tie-break), not a mixture of different filings. Optional ISO
`period_end` selects an exact historical period, subject to the filing cutoff.
A partial newer amendment stays partial. A cold build from latest-only caches
cannot reconstruct filings that were never retained; acceptance timestamps and
historical backfill remain separate gates. No new source data is claimed.

## Incremental fact removal and correction audit

A changed companyfacts cache retains the set difference from the preceding active
cache in fact_archive, including its exact cached-file SHA-256 and retrieval
timestamp. Unchanged rows are not duplicated. A corrected same-accession value
or withdrawn observation is retained as audit evidence, not automatically
relabeled as an SEC amendment or used as an active normalized input. The archive
and replacement happen in one issuer transaction; replay and failed refresh do
not change retained evidence. The snapshot manifest counts active and archived
facts separately. A cold build cannot reconstruct prior cache captures; date-only
filing as-of queries are not full capture-time vintage queries. Archived facts
are currently available for local database audit, not a hosted API. No new SEC
acquisition, storage provisioning or production change is claimed.

## Cash-flow presentation changes (catalog v3 candidate)

SPGI's [June 2026 10-Q](https://www.sec.gov/Archives/edgar/data/64040/000006404026000045/spgi-20260630.htm) presented consolidated YTD cash flows; its [September 2026 10-Q](https://www.sec.gov/Archives/edgar/data/64040/000006404026000058/spgi-20260930.htm) separated continuing and discontinued operations. Catalog v3 adds four distinct investing/financing scope concepts ([taxonomy definitions](https://xbrl.us/data-rule/dqc_0060/)). The quarterly fallback adds both explicit same-filing scope components and subtracts a compatible preceding consolidated YTD amount, preserving three input facts. Missing/ambiguous components are not zero; a reported total takes precedence. The regression fixture transcribes filed amounts using representative standard tags, not verified live Companyfacts tagging. Actual source cache refresh and deployment remain unverified. Compare versioned coverage denominators, not raw counts.

## Reviewed original-filing cash flow bridge (SPGI only)

The previous catalog change cannot populate concepts absent from old Companyfacts
caches. This bounded bridge uses the actual cached September SEC R6 rendered
cash-flow table, requiring its exact accession, date, USD millions header,
continuing/discontinued section labels and reviewed row amounts. The June
consolidated YTD amounts are directly reviewed from the original
[June 10-Q](https://www.sec.gov/Archives/edgar/data/64040/000006404026000045/spgi-20260630.htm)
cash-flow statement, page 7; the September
[10-Q](https://www.sec.gov/Archives/edgar/data/64040/000006404026000058/spgi-20260930.htm)
and cached R6 supply both signed components. The resulting July–September
consolidated totals as originally filed are USD 1,556m operating, 73m investing
and -3,325m financing. All three inputs carry the original accession, row label,
source URL, scale, reporting period and filing date, explicitly classified as
reviewed filed-table rows, not XBRL tags. Normalized XBRL data takes precedence.
The bridge refuses changed cached values, conflicting known XBRL inputs,
later visible filings/amendments for the reviewed periods and early cutoffs.
It does not infer continuing-only quarterly amounts, other metrics or future
periods. This is a narrow source-backed pilot bridge pending branch CI and
independent release review; actual new catalog extraction remains open.

## Read-contract generation identity

Snapshot SQLite bytes now include a singleton normalization-version and pinned
source-revision record. A normalization-only upgrade with unchanged facts
therefore creates a distinct checksum-addressed generation rather than replacing
the previous generation's manifest. Unchanged compatible replays keep the
original generation; a legacy snapshot without the record is migrated once.
An existing retained manifest is reused only if its immutable metadata agrees;
conflicting metadata fails closed before the current pointer changes. Rollback
across normalization versions requires the corresponding compatible reader code.
This is an isolated branch candidate, not a hosted storage or release change.


## Original balance-sheet row fallback (four-issuer pilot)

Normalization v2.3 uses exact original consolidated balance-sheet row labels
for a bounded set of USD balance-sheet metrics when the corresponding
Companyfacts observation is absent, never when multiple duration contexts
are ambiguous. The original filing selection and report date are shared with
the filed view. Current-column date, reporting scale, SEC accession/URL,
unique row, cell layout and signed numeric format must agree. KDP's separate
annual footnote column is explicitly supported; absent rows and dashes are
not zero. Newer visible amendments, nonmatching layouts and ambiguous labels
stay unavailable. No inference of current debt, total equity, or total debt
from broader or differently scoped lines. Source inputs are original rendered
rows, not fabricated XBRL tags; summary raw facts remain strictly XBRL and
derived current ratio can use aligned filed observations. Regressions use the
eight actual retained annual/quarterly pilot balance sheets. This does not
acquire new SEC data or claim wider normalized coverage or deployment.

## Original income statement row fallback (four-issuer pilot)

Normalization v2.4 adds six bounded exact consolidated USD income line mappings. The original annual twelve-month or quarterly three-month header, date, scale, accession, layout and same-accession SEC duration anchor must agree; no YTD substitution or synthetic fiscal start. Apple and KDP segment sections are excluded; SPGI quarterly continuing-only tax remains unavailable. No EPS, share, interest-sign or net-income-scope inference. Existing XBRL takes precedence, ambiguous observations and visible amendments stay unavailable. The rendered value is attributed to the original row with explicit duration-anchor provenance. Regression checks eight retained pilot tables, exact transcribed amounts where anchors exist, early cutoffs and invalid duration headings. No new acquisition or production deployment claimed.


## Discrete cash-flow chart history candidate

The separate bounded `cash-flow-history` API (annual/quarterly, additive cash-flow metric, 1–20 periods) enumerates observed fiscal dates using filed tables and duration anchors, including annual ends as possible fourth-quarter dates. It uses the same source-backed quarterly derivation and scoped SPGI fallback as normalized statements. A missing quarter remains explicit, not zero or a cumulative value. The static projection retains raw reported history for compatibility and adds normalized operating cash-flow and capex histories, with source inputs and methods; the workspace plots these instead of raw duration-only cash-flow charts when available. This is a read-layer addition, not new source acquisition or production hosting. Regression exercises cutoff, missing inputs, derived lineage and projection/API equality.


## Original annual cash-flow fallback (four-issuer pilot)

Normalization v2.5 adds reviewed annual consolidated cash-flow rows for exact operating, investing and financing totals, combined depreciation/amortization where explicitly reported, and PPE payments only. Current-column date, annual duration, source accession and URL, reporting scale, layout and same-accession fiscal anchor must match. KDP's separate prior-year footnote column and positive PPE-payment rendering are explicitly handled; Apple and SPGI PPE payments use the reviewed negative-to-positive sign conversion. NVDA's combined property/equipment and intangible purchases are not treated as PPE-only capex. No inference from separated continuing/discontinued sections or YTD rows. Reported XBRL observations take precedence; ambiguous or missing rows stay unavailable. Annual chart history uses the same fallback. This candidate requires exact-head CI and release review, and adds no new SEC acquisition or deployment.


## Quarterly cash-flow filing vintage correction

Normalization v2.6 selects the newest visible eligible target-period cash-flow
filing before preferring direct quarter observations or compatible cumulative
differences. An older direct value cannot silently override a newer corrected
YTD amount. Competing same-day accessions or conflicting same-concept values
remain unavailable; an incompatible newer cumulative observation cannot trigger
fallback to a stale direct value. Prior YTD observations must have been available
by the selected current filing date. Regression includes earlier as-of queries,
a later correction and ambiguity. This is a branch candidate using date-only
SEC filing metadata, not an acceptance-time vintage implementation or new
source acquisition. Exact-head CI and release review are required.

## Parent-attributable net income (normalization v2.7 candidate)

The historic extraction catalog groups US-GAAP NetIncomeLoss (parent attributable)
and ProfitLoss (including noncontrolling interests) under net_income. Raw facts
and exact source drilldown preserve both tags. Normalized history, statements
and summary accept only US-GAAP NetIncomeLoss for net_income; net_margin v1.1
uses that amount and same-period revenue. ProfitLoss alone is not a substitute.
The workspace labels the scope explicitly; old projections retain a legacy-scope
warning. No new consolidated metric, cache refresh or raw count is implied.
Scope reference: https://www.xbrlsite.com/LinkedData/GetObjectInfo_HTML.aspx?name=us-gaap%3ANetIncomeLoss .
Synthetic regression covers later consolidated-only amendments and missing parent
quarters; production release and coverage remain unverified.


## Filed per-share and weighted-average share fallback (four-issuer pilot)

Normalization v2.8 extends the exact original income-statement fallback to basic/diluted EPS and weighted-average diluted shares. It uses the discrete current column and existing same-accession duration anchor, exact issuer section labels and basic/diluted row pairs, with a separate share scale from the rendered header. EPS is never multiplied by the financial dollar scale; weighted shares are integral and positive, not period-end shares or market-cap denominators. SPGI's total net-income EPS section is used instead of continuing/discontinued EPS. Missing or altered layouts remain unavailable; existing eligible XBRL facts take precedence. Regression checks compare against all eight retained pilot originals where a duration anchor exists. No fresh SEC acquisition, production publication or market feed is implied. Exact-head CI and coverage measurement are pending.


## Annual cash distribution coverage (v2.9 candidate)

The same guarded original-filing annual cash-flow parser now recognizes exact issuer-specific dividend payment rows for NVDA, KDP and SPGI, and common-stock/treasury-share repurchase rows for AAPL and SPGI. These are positive payment amounts with the original signed number, scale, accession, row, source URL and duration anchor retained. SPGI's [2025 10-K, Note 9](https://www.sec.gov/Archives/edgar/data/64040/000006404026000013/spgi-20251231.htm) confirms the treasury shares are repurchased common stock and reports dividends of USD 1,170m. Apple dividend equivalents, KDP repurchases inclusive of excise tax, and NVDA's broader repurchase-related payment row are intentionally excluded from this fallback. Reported XBRL facts take precedence. Reversed signs, invalid layouts, ambiguous dates and missing rows fail closed; no quarterly or current-market values are inferred. Five reviewed rows, not five newly acquired facts or guaranteed newly available slots. Pending exact-head CI and independent release review.


## Source identity and durable write accounting

The read-model loader requires the exact SEC Companyfacts URL for the cache's ten-digit CIK. Nonfinite numeric source observations fail the entire issuer refresh transaction instead of silently removing or corrupting existing observations. The written-fact counter reflects successful SQLite insertions, not duplicate candidate rows. Regression coverage exercises an incorrect source CIK, duplicate input, NaN/infinity rollback, unchanged replay and successful correction. This is an isolated integrity change; existing-cache compatibility and test results must be confirmed by exact-head CI before release.


## Reported history ambiguity guard (normalization v3.0 candidate)

Date-only companyfacts history now rejects competing same-day accessions and
conflicting preferred-concept values within the latest filing vintage rather than
arbitrarily selecting one. Identical same-accession frame observations remain
eligible. Earlier as-of reads are preserved. The latest observed summary period
is retained even when its anchor is ambiguous; normalized views and annual
cash-flow history do not substitute original-row fallback for ambiguous facts.
Raw fact/source drilldown still retains the competing observations. This is an
isolated correctness change, not new source acquisition or production deployment.
Exact-head CI and independent release review remain required.
