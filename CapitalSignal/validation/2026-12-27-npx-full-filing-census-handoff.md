# #52 — complete retained filing-ledger census, Dec 27 ET

Nonproduction isolated successor evidence. No candidate/database/SEC acquisition,
other worker, dashboard, account, credential, DNS or production modification.
Same 64 raw/reader pairs and 14 routes of retained
[serving candidate](https://github.com/cstrohwork/aibank/releases/tag/npx-serving-candidate-52160609707-1).

At main `40ee227f8a98aa79e2559ac81780eb24f9763228` actual archive gzip
17,364,138 bytes, Git `2dad121e5f3ad0c252db1fdd50edcf9908cf4e4f`, SHA256
`8c59b2fe15d001ac0f3b560e983a6b6f42b589d7da3e3b9ba955df6cb6e3bc82`:
193,755 records (+266 overall), all 12,271 calendar N-PX shared records
field-for-field exact versus previous actual main, all eight 2026 catalogue
pins unchanged. Four exact shared/isolated overlaps and 35 remaining isolated
originals, 12,306 distinct accessions. No new N-PX population or intake.

## Actual complete filing ledger readback

New `scripts/npx_filing_census.py` independently reads and verifies full
retained release root (75,966 bytes), directory (1,098,066 bytes, SHA256
`d41a95cdd8477e4b4338828d5d9afe6485ae641de6dea6141eeda6244062f6d9`) and
pack (5,045,473 bytes, SHA256
`e49731ccdc0eef2470f7555eccfa558dba5fce489dc093247e2d5b5a3177aa13`).
All 256 directory and 11,250 compressed/raw data frames exactly verified,
byte-contiguous coverage of complete assets, 11,250 distinct period/filer
groups, 10,833 reporting CIKs. All 12,306 accession/CIK/form/filing date/SEC
URL/raw SHA source tuples and filer names match actual archive/gap ledger.
All 64 partition roster, parsed, proposal, annual and error totals independently
match the existing retained release. Per-filer amendment, unresolved and
same-period counts independently derived from the complete actual ledger.
No alternative denominator or restatement selection. Exact row-sequence hash
`a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60`.

| Calendar filing form / parse status | Accessions | As-filed proposals |
|---|---:|---:|
| N-PX original/notice | 12,128 | 19,629,258 |
| N-PX/A amendment | 178 | 1,133,009 |
| Parsed with ballots | 5,323 | 20,762,267 |
| Loaded notice | 6,555 | 0 (not a non-vote) |
| Loaded cover-only review | 9 | 0 |
| Ingestion held | 419 | unavailable |

11,887 loaded filings/notices. 20,762,267 proposals, 20,598,079 splits,
8,056,120 gated annual proposals, 16,263,726 classifications; exact earlier
107/619,817/660,390/3 baseline remains unchanged. 419 ingestion holds
(417 share, 2 required field) have unknown reporting cycle until source
accepted. Filing calendar Q3: 11,928 known, 11,516 loaded, 20,231,725
as-filed proposals (not equivalent to the annual reporting cycle). June 30,
2026 report period: 11,285 loaded, 20,597,321 as-filed and 8,028,817 gated
annual proposals; exact prior reports retained separately. 18,073 distinct
exact CUSIPs across all report periods, 17,950 June 30 period, as previously
read back; neither is an issuers count or market coverage percentage.

## Why as-filed != annual analytics

| Mutually exclusive filing disposition | Accessions | As-filed proposals |
|---|---:|---:|
| Annual admitted | 4,363 | 8,056,120 |
| Same-cycle multiple reports | 521 | 9,079,249 |
| Amendment review | 305 | 2,320,987 |
| Filer unresolved | 134 | 1,305,911 |
| Notices | 6,555 | 0 |
| Cover review | 9 | 0 |
| Ingestion held | 419 | unavailable |

The 12,706,147 excluded loaded proposals are not discarded, not additional
unique votes, and not an unsupported estimate of lost market coverage. Keep
all as-filed lineages. The complete census identifies exact review cohorts:
23 clean other-cycle-only original accessions (98,435 as-filed rows); 43
one-original/one-restatement same-cycle pairs (520,711 original and 579,029
restatement rows); 250 same-cycle multiple-original groups / 249 CIKs
(9,079,249 as-filed rows). These are review queues, not admission proposals or
incremental unique annual votes. The SEC's [Form N-PX, Special Instructions
B.1](https://www.sec.gov/files/formnpx.pdf#page=3) distinguishes complete
restatements from additions of new entries to the already public report for
the same reporting period. A filing date alone cannot determine replacement;
require original-source cover, exact period, amendment number/type, reporting
entity/series/manager scopes, ballot identity, complete no-conflict lineage,
regression and independent QA before any change to annual aggregation. A
cross-period amendment is not a restatement of another period. Existing
conservative gates are unchanged, and exceptions remain visible.

Exact receipt beside this handoff; full local row material need not be copied
into Git or create another runner/release. Existing release and prior scoped
UI/API readbacks unchanged. Current local candidate still requires independent
exact-successor review plus authenticated hosted/signature, CPU/quota/no-spend,
actual WAN latency, existing-product and rollback acceptance. No production
claim. No inference of eligibility/non-voted shares or activism risk score.
Completion Watch sole shared dashboard/registry writer; Dec 31 acceptance and
final after-intake cutoff reconciliation distinct, other sprint gates preserved.

## New exact original-source amendment and parser lineage finding

Bounded readback of two complete existing shared archive tar assets (9,431,040
and 9,256,960 bytes; independently checked entire asset SHA, member length and
raw SHA), no SEC fetch. Green Court Capital Management Ltd CIK 0001710785:
[original 0001710785-26-000005](https://www.sec.gov/Archives/edgar/data/1710785/0001710785-26-000005.txt)
filed July 31 and [N-PX/A 0001710785-26-000007](https://www.sec.gov/Archives/edgar/data/1710785/0001710785-26-000007.txt)
filed August 14, 2026. Same exact annual period June 30, 2026, reporting
person/CIK/CRD/LEI/file number/report type, full restatement amendment No. 1,
no confidential treatment. Both raw originals reparse exactly one ballot:
BeOne Medicines AG ISIN CH1391448177, 17,400 FOR, 0 loaned, same exact
proposal, date, category and direction fields. One relevant difference:
original contains nested `voteManager/otherManagers/otherManager` token
`8`; amendment removes it. Both covers state zero other included managers.
Current `npx_voting.proposal()` reads parent text and drops the nested token
in original. The restatement is not inferred from row-count similarity; it
is explicit in original cover XML. The token is filing-local and unresolved,
not an entity ID or proof of a joint voting relationship. The prior exact
Knott row 45 fixture also contains nested token `1` omitted by current
parser. Neither fact changes prior share reconciliation holds or votes.

Staged source-scoped extraction correction in
`scripts/npx_manager_reference_review.py` plus regression tests. It retains
legacy direct text and explicit nested values, preserves leading zeroes,
deduplicates only exact tokens, never looks at unrelated XML or attributes
another accession's reference. Current canonical parser/database/serving
model deliberately unchanged pending independent source-lineage review and
approved successor backfill; preserve both as-filed rows, zero annual rows.
Do not label this as completed manager attribution or resolved restatement
admission. Full source-backed receipt
`2026-12-27-npx-manager-reference-source-readback.json`. An additional
cross-cycle source tar exceeded the 20 MB per-asset bound; no bytes used or
new retrieval attempted; cohort remains queued. No competing candidate.
All 101 local N-PX Python regressions passed (97 existing + 4 new staged
manager-reference tests). No Actions run, release asset or production change.
