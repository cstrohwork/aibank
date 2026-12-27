# Verify a position’s disclosure history

Use the private reviewed ownership Parquet snapshot and its manifest SHA-256. The reader reuses the canonical SEC amendment and position-eligibility rules for one reporter, security and portfolio date.

```sh
python scripts/query_ownership_position_history.py "$SNAPSHOT" "$MANIFEST_SHA256" \
  --lane firm --reporter-id cik:0001761013 --security-id cusip:49271V100 \
  --portfolio-date 2026-09-30 --filed-through 2026-12-15
```

`--filed-through` replays the official filing calendar through an inclusive date. Omit both cutoffs to see the latest restatement in the pinned archive.

Use `--known-through` instead for a historical knowledge replay. A filing is eligible on the later of its official filing date and its acceptance date in New York. The event's `knowledge_date` is that day. Source filing dates and position update dates retain their official values. The replay excludes filings without an acceptance instant and reports their count in `excluded_missing_acceptance`. Beginning on the earliest such official filing date, derived disclosure and position update dates are withheld with `missing_acceptance_in_lineage`. The cutoff result and the final CSV row carry this hold even when the last accepted source predates the gap. Earlier dated events retain their verified dates. Eligibility is a day-level lower bound from SEC metadata. Each mode reports end-of-day states. Where several events collapse to one day, the selected source stays available and derived lineage is withheld when the intermediate state could change it.

The private D1 staging command `scripts/materialize_ownership_d1.py` also accepts `--known-through`. Its immutable audit records the requested day, exact UTC acceptance instants in epoch microseconds for every published accession, and raw source-row counts excluded for missing acceptance by issuer and lane. The verifier checks both the official filing date and the New York acceptance date against the cutoff. Staged D1 rows keep their official SEC filing dates and the audit retains the cutoff evidence.

- `portfolio_date` is the period of the holdings disclosure.
- `initial_public_filing_date` is the first verified public position disclosure for this reporter, instrument and portfolio in the reviewed archive. `initial_public_filing_accession` identifies the source. A verified removal followed by a reappearance of the same instrument preserves the initial date. Prior unresolved states, an instrument identity conflict, or an earlier filing with unknown acceptance in the knowledge view withhold the initial date.
- `first_public_filing_date` is the first verified public date of the current continuous position in the reviewed archive. The date is unavailable when the filing history begins with an amendment or the position lineage cannot be resolved. An amendment can still supply the latest source line.
- `last_position_update_filing_date` is the most recent later filing that changed that position’s disclosed shares or USD value. It stays null until a change can be matched between verified source lines, including when the first disclosure date is unavailable. An unrelated amendment or republication of identical amounts does not advance it.
- `latest_source_filing_date` is the public date of the currently selected source line. A restatement may advance this date while leaving the position’s reported amounts unchanged.
- `accepted_at` is the independently retained acceptance instant when available. Archived SEC records can show acceptance before or after the official filing date. `transaction_date` stays null because this SEC holdings reader has no transaction-date evidence.

The reader preserves eligible source lines when multiple rows or missing instrument evidence prevent a unique match. When a filing marked as new holdings repeats the baseline schedule’s shares and values but changes one CUSIP at the same source ordinal, it preserves both identifiers and holds their derived dates for source review. Public D1 staging withholds the affected reporter and security rows as `ambiguous_additive_identity_change` until the source identity is resolved. Earlier filing cutoffs still show the original disclosure. Derived lineage dates remain unavailable in those cases. The output measures the pinned archive’s coverage and supports private historical validation.

Competing N-PORT originals for the same reporter and portfolio are held across filing dates. Clearing the hold requires a later explicit replacement whose SEC acceptance follows the competing originals. Acceptance order alone cannot turn an original into an amendment.

Repeated fund positions with the same security identifier inside one original or amended source schedule are retained by original ordinal. The D1 audit counts otherwise eligible rows as `multiple_same_source_instrument_lines`, and historical views mark the affected position unresolved. Different reported denominations or values alone do not establish whether the positions are disjoint. Independent filings and other securities in the same schedule remain eligible under the existing rules.

Add `--format csv` to export the same query. CSV output includes the snapshot SHA-256, selected view and cutoff. Each row identifies an eligible position source line or a dated state with no position. Dates and amounts that lack evidence are blank. A query with no admissible filings emits a `no_filing_evidence` row, with the missing-acceptance count when using the knowledge view. The `event_filings` column contains the JSON array of filings included on each replay day, with accessions, revisions, timestamps, source URLs and source SHA-256 values. Its records also explain dates when a position disappeared or the active source belongs to an earlier filing.
