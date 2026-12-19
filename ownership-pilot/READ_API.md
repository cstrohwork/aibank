# Ownership pilot read API

The Worker reads the active, audited D1 release at `GET /ownership/v1/positions`. The pilot contains selected source lines for one reporting period.

- Issuer view accepts `ticker=NVDA`, `ticker=KDP` or `ticker=AAPL` with `lane=firm` or `lane=fund`.
- Firm view accepts `reporter_id=cik:0000009631&lane=firm`. Fund view accepts an SEC series identifier, for example `reporter_id=series:S000007877&lane=fund`. Reporter views return the security identifier on each source line.
- Pass either `ticker` or `reporter_id`. A reporter with no selected lines returns an empty page. A line count describes the pilot coverage and cannot establish whether the reporter holds positions outside that coverage.
- The page size defaults to 250 and accepts 1–250. Pass the returned `release_id` and non-null `next_cursor` on the next request with the same issuer or reporter and lane. Let a URL query builder encode the cursor. A null cursor ends pagination. Restart at page one after HTTP 409, which signals a release change.

Shares and USD values are returned as stored decimal text. Retain the position’s accession, source row, filing date and SEC link. Keep the firm and fund views separate because their economic exposure may overlap.

Run `node --test ownership-pilot/worker.test.mjs`. After a reviewed deployment check issuer, firm and fund queries, supported origins, one complete paginated read, a rejected wrong-scope cursor, and stale-release handling. Use the existing authorized Worker and D1 binding.
