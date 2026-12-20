# Ownership pilot read API

The Worker reads the active, audited D1 release at `GET /ownership/v1/positions`. The pilot contains selected source lines for one reporting period.

- Issuer view accepts `ticker=NVDA`, `ticker=KDP`, `ticker=AAPL` or `ticker=SPGI` with `lane=firm` or `lane=fund`. A supported ticker can have no rows in the active release. Check release coverage before enabling the view.
- Firm view accepts `reporter_id=cik:0000009631&lane=firm`. The fund view uses canonical reporter IDs from the audited positions. Supported forms are `series:S000007877` for an SEC series, `fund:lei:549300KR7BCWAQBKVZ78` for a verified standalone fund LEI and `fund:registrant:0000005094` for a verified standalone fund identified by its registrant CIK. Pass any of these IDs with `lane=fund`. Reporter views return the security identifier on each source line.
- Pass either `ticker` or `reporter_id`. A reporter with no selected lines returns an empty page. A line count describes the pilot coverage and cannot establish whether the reporter holds positions outside that coverage.
- The page size defaults to 250 and accepts 1–250. Pass the returned `release_id` and non-null `next_cursor` on the next request with the same issuer or reporter and lane. Treat the cursor as opaque and let a URL query builder encode it. The cursor includes its issuing release and selection, so changing the request’s release pin requires a new first page. A null cursor ends pagination. Restart at page one after HTTP 409, which signals a release change.

Shares and USD values are returned as stored decimal text. Retain the position’s accession, source row, filing date and SEC link. Keep the firm and fund views separate because their economic exposure may overlap.

`GET /ownership/v1/coverage` returns the active release ID, reporting period and `issuers` with ticker, security ID and separate `firm` and `fund` booleans. Each flag means at least one audited position line is served for that lane and period. A false flag means the release has no lines for the lane. It provides no conclusion about holdings outside the release. Use the returned release ID on the first positions request and refresh coverage after a 409. Coverage also accepts an optional `release_id` to check a known release pin.

Run `node --test ownership-pilot/worker.test.mjs`. After a reviewed deployment check issuer, firm and fund queries, supported origins, one complete paginated read, a rejected wrong-scope cursor, and stale-release handling. Use the existing authorized Worker and D1 binding.

Run `python scripts/probe_ownership_d1.py "$AUDIT_FILE" "$AUDIT_SHA" "$ACTIVE_RELEASE" --page-size 2` for an exact read-only check of the deployed Worker against the reviewed audit. The probe reconciles each SEC source-linked position through issuer and reporter views and checks release coverage before and after pagination. Repeat with the prior release and its own audit after a reviewed rollback. Use `--issuer-only` to check an older Worker that serves unpaginated issuer positions. That mode reports issuer evidence only.
