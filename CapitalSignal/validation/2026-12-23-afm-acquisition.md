# AFM substantial-holdings acquisition and issue #75 handoff — 2026-12-23

## Scope and authority

- Official source: [Netherlands Authority for the Financial Markets substantial-holdings register](https://www.afm.nl/en/sector/registers/meldingenregisters/substantiele-deelnemingen) and its public CSV export.
- Reuse basis: AFM website information may be copied/distributed with explicit AFM source acknowledgement. The bundle records [AFM's website terms](https://www.afm.nl/en/over-de-afm/over-deze-website) and the required attribution.
- No account, credential, paywall, paid API or outreach was used. The workflow has read-only repository permission and is manual-only after this bounded run.
- This is independent staging for issue #75. It did not write the canonical ownership database or publish production positions.

## Verified source and staging evidence

- Successful acquisition/staging run: [51268510939](https://github.com/cstrohwork/aibank/actions/runs/51268510939)
- Immutable source artifact: [17635601135](https://github.com/cstrohwork/aibank/actions/runs/51268510939/artifacts/17635601135)
- Issue #75 staging artifact: [17635034590](https://github.com/cstrohwork/aibank/actions/runs/51268510939/artifacts/17635034590)
- Acquisition evidence artifact: [17635740800](https://github.com/cstrohwork/aibank/actions/runs/51268510939/artifacts/17635740800)
- Source SHA-256: `9437dca3cc3c657adc6bd8de1ad0ee34a04a39fa826b07a1d4a32352e0a36202`
- Source bytes: 115,824,598; semicolon-delimited CP1252 CSV; source footer last-update date 2026-12-23.
- Full-export denominator: 313,466 raw disclosure-component rows, 130 issuers and 1,199 notifying persons.
- Bounded 2026 stage: 80,492 unique disclosure components, 3,515 date/issuer/notifier notification groups, 208 notifying-person observations, 451 issuer/share-class observations and 4 exact-duplicate quarantines.
- The downloaded staging artifact was independently reopened; all six manifest file digests matched.

## Semantics and safeguards

- AFM threshold records are labeled `threshold_disclosure_not_full_portfolio`. They do not establish holdings below the reporting thresholds or a complete portfolio.
- The source's `Datum meldingsplicht` is preserved as `portfolio_as_of_date` with basis `afm_date_notification_obligation`; `trade_date` remains null.
- The export does not provide an initial public filing date, a row-level amendment date or a row-level regulator notification identifier. Those dates remain null, and staging IDs are explicitly deterministic row hashes.
- Direct, indirect, actual and potential percentages; shares, votes, equivalent shares; share class; disposition method; issuer registry number; and source row are preserved as reported.
- Market value and native currency are not reported and remain null.
- Notifying persons and disposition-path names are not inferred as beneficial owners, fund managers, nominees or ultimate parents. All parent rollups remain unknown.
- Rows are withheld from aggregation pending #75 notification grouping, share-class/security resolution and entity reconciliation.
- The AFM page warns that the register is not currently fully up to date and is being updated step by step. The 2026 selection is therefore incomplete coverage, not market completeness.

## Validation and recovery

- Local: `python -m unittest tests.test_fetch_afm_substantial_holdings_source tests.test_international_ownership_stage -v` — 13/13 passed.
- Local: both Python modules compiled successfully.
- Local actual-source replay produced the same source-SHA-addressed vintage and the same 80,492/208/451/4 counts.
- Workflow validated the acquisition checksum against the staging manifest, required `canonical_merge_performed=false`, and rejected an empty stage.
- The first XML and CSV attempts hit the original 100 MiB ceiling in runs [51266433511](https://github.com/cstrohwork/aibank/actions/runs/51266433511) and [51266948966](https://github.com/cstrohwork/aibank/actions/runs/51266948966). Evidence was retained and no partial output was staged.
- The ceiling was deliberately bounded at 256 MiB after measuring the official full export. A transient edit error failed tests before acquisition in run [51267193766](https://github.com/cstrohwork/aibank/actions/runs/51267193766); the file was repaired and successful source retrieval was verified in run [51267431152](https://github.com/cstrohwork/aibank/actions/runs/51267431152).
- The final workflow is manual-only to prevent recurring 115.8 MB downloads.

## Handoff and blockers

- Issue #75 must preserve the four quarantines, reconstruct notification-level records without double-counting component rows, reconcile identifiers/share classes/entities, and independently verify canonical queries and release.
- Canonical and production AFM rows remain zero.
- The EU source inventory now has a measured first denominator, but Europe-wide coverage is not established. Canada, Japan, Australia, Hong Kong and Singapore remain pending.
