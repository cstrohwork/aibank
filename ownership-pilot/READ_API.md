# Ownership pilot read API

The Worker reads the active, audited D1 release at `GET /ownership/v1/positions`. The pilot contains selected source lines for one reporting period.

- Issuer view accepts `ticker=NVDA`, `ticker=KDP`, `ticker=AAPL` or `ticker=SPGI` with `lane=firm` or `lane=fund`. A supported ticker can have no rows in the active release. Check release coverage before enabling the view.
- Firm view accepts `reporter_id=cik:0000009631&lane=firm`. The fund view uses canonical reporter IDs from the audited positions. Supported forms are `series:S000007877` for an SEC series, `fund:lei:549300KR7BCWAQBKVZ78` for a verified standalone fund LEI and `fund:registrant:0000005094` for a verified standalone fund identified by its registrant CIK. Pass any of these IDs with `lane=fund`. Reporter views return the security identifier on each source line.
- Pass either `ticker` or `reporter_id`. A reporter with no selected lines returns an empty page. A line count describes the pilot coverage and cannot establish whether the reporter holds positions outside that coverage.
- The page size defaults to 250 and accepts 1–250. Pass the returned `release_id` and non-null `next_cursor` on the next request with the same issuer or reporter and lane. Treat the cursor as opaque and let a URL query builder encode it. The cursor includes its issuing release and selection, so changing the request’s release pin requires a new first page. A null cursor ends pagination. Restart at page one after HTTP 409, which signals a release change.

Shares and USD values are returned as stored decimal text. Retain the position’s accession, source row, filing date and SEC link. Keep the firm and fund views separate because their economic exposure may overlap.

`GET /ownership/v1/coverage` returns the active release ID, reporting period and `issuers` with ticker, security ID and separate `firm` and `fund` booleans. Each flag means at least one audited position line is served for that lane and period. A false flag means the release has no lines for the lane. It provides no conclusion about holdings outside the release. Use the returned release ID on the first positions request and refresh coverage after a 409. Coverage also accepts an optional `release_id` to check a known release pin. Pass `include_counts=1` to add `counts.firm` and `counts.fund` with `position_rows`, `distinct_reporters` and `distinct_filings` for each issuer. Counts apply only to the selected release and period. A reporter or filing can appear under more than one issuer, so keep counts scoped to the issuer and lane. The default request still returns only the availability flags.

Use `GET /ownership/v1/reporters?lane=firm&q=JPMorgan` to find a reporting entity within the active audited slice. Search accepts a literal filing-name substring or exact canonical reporter ID, matched case-insensitively for ASCII. The response includes one result per reporter ID, the report period, release ID and lane. Search requires 2–80 characters and returns up to 25 matches. If `truncated` is true, narrow the query. Pass the selected reporter ID, lane and release ID to the positions route. A stale release pin returns HTTP 409.

Run `node --test ownership-pilot/worker.test.mjs`. With Node.js 24, also run `node --test ownership-pilot/worker.integration.test.mjs` to exercise the Worker against the checked-in release SQL in a temporary SQLite database. It verifies issuer and reporter pagination, counts, search, stale pins and the retained release after a local rollback. The pull-request health workflow runs the same rehearsal when the integration test is present. After a reviewed deployment check issuer, firm and fund queries, supported origins, one complete paginated read, a rejected wrong-scope cursor, and stale-release handling. Use the existing authorized Worker and D1 binding.

Run `python scripts/probe_ownership_d1.py "$AUDIT_FILE" "$AUDIT_SHA" "$ACTIVE_RELEASE" --page-size 2` for an exact read-only check of the deployed Worker against the reviewed audit. The probe reconciles each SEC source-linked position through issuer and reporter views and checks release coverage before and after pagination. It queries all supported issuers in both lanes, including those with no audited lines, and requires empty pages to have no continuation cursor. It reports how many pinned reporter searches matched the audited IDs and filing names in each populated lane. Add `--coverage-counts` to reconcile all three counts per issuer and lane. Repeat with the prior release and its own audit after a reviewed rollback. Use `--issuer-only` to check an older Worker that serves unpaginated issuer positions. That mode only queries issuer lanes with audited positions.

## Verify the market reader independently

Obtain the exact release manifest from a reviewed source commit before checking
the public Worker. Pass its SHA-256 and a bounded set of canonical IDs.

```bash
python scripts/probe_ownership_market.py "$REVIEWED_MANIFEST" "$MANIFEST_SHA256" \
  --security cusip:594918104 --security cusip:49271V100 \
  --reporter cik:0000315066 --reporter series:S000000043
```

The probe compares the active pointer at both ends of the read, checks the
catalog and manifest denominators, and hashes the downloaded sample shards.
It reconciles each requested issuer and reporter against the catalog and
compares their overlapping source rows across both shard orientations.
The receipt lists the verified assets and emits aggregate counts. Parquet
descriptors are checked for count agreement. Download and verify every asset
separately when a release requires a whole-dataset audit.
