# Historical ownership serving

The existing ownership Worker supports bounded historical JSON and CSV pages at `/ownership/v1/history` and `/ownership/v1/history.csv` once a reviewed historical release is enabled in D1. Each request requires an immutable `release_id`, a `portfolio_date`, one `ticker` or `reporter_id`, a `lane`, and a `view`. Use `knowledge_as_of` with an exact `known_through` date. Use `latest_restated` without that parameter. Both return the source cutoff date, snapshot and audit pins, and the immutable source accession, row, and provenance. Unresolved position dates are blank in CSV and null in JSON.

Pages use the current Worker’s release-scoped cursor and row limit. Copy `next_cursor` from JSON or `X-Ownership-Next-Cursor` from CSV and preserve the release and query selection. Missing or withdrawn slices return 404. A selected page with incomplete source provenance fails closed. Counts in this bounded release remain separate from the full-market denominator.

## Prepare an isolated release

Apply `scripts/ownership_d1_history.sql` after the existing D1 schema and page indexes. Use the existing materializer to generate an audited knowledge-date candidate. Then generate the historical source-date sidecar using the exact same snapshot and audit.

```sh
python scripts/stage_ownership_history_d1.py SNAPSHOT AUDIT.json AUDIT_SHA256 HISTORY_STAGE \
  --view knowledge_as_of --max-rows 200 --max-chunk-bytes 75000 \
  --archive-evidence ARCHIVE_SOURCE_EVIDENCE.json EVIDENCE_SHA256 \
  --source-disposition REVIEWED_DISPOSITION.json DISPOSITION_SHA256
```

Use a separate candidate for each view. A latest-restated candidate needs a knowledge-date audit at the snapshot's latest complete publication cutoff. The exporter reruns the position selector for the declared issuer and lane scopes at the pinned knowledge cutoff. The audit must match every eligible row and its source fields before the exporter writes SQL. Every staged row must also match the audited acceptance instant. Prior position-specific or initial dates remain unavailable when the source chronology cannot verify them.

Use independently retained archive receipt SHA-256 values. Repeat `--archive-evidence` in newest-to-oldest order for every parent linked by `base_manifest_sha256`. The complete chain must match the staged snapshot. Each selected filing must match its raw archive receipt, source URL, canonical digest and acceptance instant. A hold with an unknown portfolio blocks the candidate, and a chronology or identity hold in the requested portfolio blocks latest-restated serving. A distinct portfolio or a source date that conclusively follows the knowledge cutoff does not block a point-in-time view. An older snapshot without this evidence needs source reconciliation before it can produce serving SQL.

A repeated accession across receipts must agree on the filing form, portfolio and public filing dates, acceptance instant, source URL, raw and canonical digests, shard digest and reported predecessor. Conflicts block staging in either receipt order, including conflicts on prior filings used for disclosure dates. Verified shard relocations stay in the archive relocation receipt field and cannot replace an accession's pinned filing evidence.

The canonical admission reviewer must supply an independently pinned, private disposition receipt. Its JSON has `schema_version` set to `1`, the exact `audit_sha256`, the ordered `archive_evidence_pins`, the `view`, and `positions`. Each entry in `positions` is `[lane, accession, source_row, status]`. A candidate requires exactly one `approved` decision per selected row. A `held` or missing decision blocks the entire candidate so the exported coverage stays exact. Source-witness labels require canonical review before approval. The historical sidecar receipt records the disposition SHA-256, and the archive evidence digest carried by release metadata and JSON/CSV binds both the archive chain and the disposition. Retain the original pinned receipts privately for release verification.

Use the optional `lineage_positions` array in the same receipt for decisions on prior source ordinals from the position replay. Entries use the same format as `positions` and may contain approved or held predecessors. Each replay filing must match the pinned raw archive provenance, official filing date and exact acceptance instant. A held or unreviewed replay ordinal, or an archive evidence gap in the replay, blanks the first-public date and accession and the latest position-specific update date. Independently verified fields on the selected row remain available.

When a pinned N-PORT archive receipt reports a predecessor accession, staging checks both filings against the retained snapshot for that portfolio and knowledge cutoff. The predecessor must have the same fund reporter and registrant, an earlier acceptance instant, and matching source and filing evidence. A contradictory or missing reported predecessor blocks staging. A consistent link still requires the position-ordinal dispositions before it can support historical dates.

Apply the generated sidecar after the positions SQL. It registers a disabled release and verifies the staged release pins and every audited field of each position before inserting provenance. Exact disabled replay is safe. Conflicting or enabled replay fails. Each response verifies the release metadata checksum, the returned position and provenance checksums, and the cutoff using the later of the official public filing day and the SEC acceptance day in New York. These checks cover the selected page. Independently compare all staged positions and source dates with the externally pinned inputs before enabling a historical slice. The current active release pointer is separate. To roll back a historical slice, disable its exact history release ID and retain its immutable positions and provenance for follow-up review.
