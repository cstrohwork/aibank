# EAPF public full-holdings acquisition and staging — 2026-12-23

## Scope and authority

- Source: Environment Agency Pension Fund public holdings workbook.
- Reuse: Open Government Licence v3.0; source workbook attribution retained.
- Retrieval used one bounded HTTPS request from an allowlisted GitHub runner. No credentials, account session, paywall bypass, outreach or paid service was used.
- This is independent staging for issue #75. It is not a canonical merge or production release.

## Immutable source and dates

- Portfolio/as-of date: `2026-06-30`.
- Initial public publication date recorded from the official dataset page: `2026-09-18`.
- Latest position-specific amendment date: unavailable (`null`).
- Trade dates: unavailable (`null`) for every staged position; none were inferred.
- Workbook: 507,630 bytes, MIME `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
- Source SHA-256: `17d8547179983d184eac83a40e26d3bf665775616c625ebf5531856eb9bd9224`.
- Acquisition/staging run: https://github.com/cstrohwork/aibank/actions/runs/51262531865
- Immutable handoff artifact: https://github.com/cstrohwork/aibank/actions/runs/51262531865/artifacts/17633621031

## Verified staging counts

- Identified positions: 4,381.
- Security observations: 4,358.
- Reported holder entities: 1 (Environment Agency Pension Fund); manager and parent identities were not inferred.
- Quarantined source rows: 490 — 304 missing security identifiers and 186 invalid reported ISIN shapes.
- Canonical/production rows: 0; issue #75 import/reconciliation/release is pending.

The corrected adapter reads `Market Value (£)` as source-disclosed GBP for all 4,381 accepted positions and converts the workbook's percent-formatted portfolio-weight fraction to the explicit percentage field while recording the basis. All parent rollups remain `unknown_not_inferred`.

## Checks actually executed

- Local: `python -m unittest tests.test_fetch_international_ownership_source tests.test_international_ownership_stage -v` — 12/12 passed after the header-unit regression assertion was corrected.
- Local: `python -m py_compile scripts/fetch_international_ownership_source.py scripts/international_ownership_stage.py` — passed.
- GitHub run 51262531865: sparse checkout, 11 then-current acquisition/staging tests, bounded source retrieval, XLSX validation, immutable staging, manifest validation and two artifact uploads all passed.
- Independent artifact readback: every manifest file SHA-256 and JSONL row count matched. The source artifact contained 4,381 unique position IDs, all trade dates `null`, all parent rollups unknown, and the quarantine totals above.
- Corrected-adapter replay of the same immutable workbook: 4,381 positions, 4,358 securities, 490 quarantines, GBP from the reported value header on all accepted positions and 4,381 non-null reported portfolio percentages; source hash unchanged.

## Failure recovery

The first workflow attempt spent more than five minutes checking out the multi-gigabyte repository and was cancelled before source access. The replacement uses a four-file sparse checkout and completed in 13 seconds. Superseded runs cancel by concurrency group. The merged workflow is manual-only so the one-workbook-per-quarter source budget cannot be consumed by unrelated pushes or pull-request updates.

## Remaining blockers

- Issue #75 must reconcile security/entity identifiers, preserve the 490 quarantines, import to the centralized schema and independently verify canonical queries/release.
- No authorized public monthly UK registrar position-level feed has been verified. Public aggregate share-register analyses and registrar client services do not establish beneficial ownership, so no nominee-to-beneficial-owner mapping was created.
- FCA TR-1 market denominator and Europe/Canada/Japan/Australia/Hong Kong/Singapore source/licensing inventories remain pending for the January 5 freeze.
