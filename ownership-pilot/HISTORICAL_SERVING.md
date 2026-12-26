# Historical ownership serving

The existing ownership Worker supports bounded historical JSON and CSV pages at `/ownership/v1/history` and `/ownership/v1/history.csv` once a reviewed historical release is enabled in D1. Each request requires an immutable `release_id`, a `portfolio_date`, one `ticker` or `reporter_id`, a `lane`, and a `view`. Use `knowledge_as_of` with an exact `known_through` date. Use `latest_restated` without that parameter. Both return the source cutoff date, snapshot and audit pins, and the immutable source accession, row, and provenance. Unresolved position dates are blank in CSV and null in JSON.

Pages use the current Worker’s release-scoped cursor and row limit. Copy `next_cursor` from JSON or `X-Ownership-Next-Cursor` from CSV and preserve the release and query selection. Missing or withdrawn slices return 404. A selected page with incomplete source provenance fails closed. Counts in this bounded release remain separate from the full-market denominator.

## Prepare an isolated release

Apply `scripts/ownership_d1_history.sql` after the existing D1 schema and page indexes. Use the existing materializer to generate an audited knowledge-date candidate. Then generate the historical source-date sidecar using the exact same snapshot and audit.

```sh
python scripts/stage_ownership_history_d1.py SNAPSHOT AUDIT.json AUDIT_SHA256 HISTORY_STAGE \
  --view knowledge_as_of --max-rows 200 --max-chunk-bytes 75000
```

Use a separate candidate for each view. A latest-restated candidate needs a knowledge-date audit at the snapshot's latest complete publication cutoff. Every staged row must match the same audited source position and acceptance instant. Prior position-specific or initial dates remain unavailable when the source chronology cannot verify them.

Apply the generated sidecar after the positions SQL. It registers a disabled release and checks the existing staged release ID, snapshot checksum, audit checksum and position key before inserting provenance. Exact replay is safe before publication. Independently compare all staged positions and source dates with the pinned inputs before enabling a historical slice. The current active release pointer is separate. To roll back a historical slice, disable its exact history release ID and retain its immutable positions and provenance for follow-up review.
