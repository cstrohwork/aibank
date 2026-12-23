# N-PX standalone voting database (P3B, issue #52)
Owner directive 2026-12-22: database first, then investor/security/topic analytics; independent of ownership and fundamentals. Calendar 2026 filings first; reporting year is derived from the SEC reporting-period end (normally June 30), not calendar filing or meeting year. Later cycles use the same schema. Do not infer ownership from proxy voting.

## Candidate
The SQLite database contains one immutable accession inventory, a filing table, source-ordinal proposal rows, individual vote splits, category and series/manager reference bridges, and a persistent error queue. Shared identity keys use reported CIK and checksum-valid CUSIP; unmatched identifiers remain as filed. This is reporting-person attribution, not ultimate-parent or delegated-manager attribution. Fund series can share one reported proposal, so do not add its aggregate shares across series. Manager reports cover the limited Rule 14Ad-1 disclosure scope; separately segment fund and institutional-manager reports. Management alignment is as reported, not inferred from vote direction. The filing counts are separate from proposal and split counts.
 
The candidate uses the existing quarterly metadata and checksum-backed SEC originals without redownloading SEC submissions. It has a bounded isolated candidate workflow and a versioned prerelease database, not a live customer API. Initial batch prioritizes Q3; upload references include source commit, database SHA-256 and coverage/error counts. Subsequent batches resume from a verified prior candidate; source inventory must be refreshed before production release. Large filings are explicitly queued for streaming extraction. The conservative annual view withholds filers with unresolved amendments, unparsed accessions, or more than one original per cycle. All source rows remain queryable via as_filed_votes. Full amendment resolution, included manager attribution and validation of zero-vote notices remain gates. No holdings or other production tables are modified.

## Query examples
```sql
SELECT * FROM annual_votes WHERE voting_year='2026' AND reporting_investor_id='cik:0000000001';
SELECT * FROM annual_votes WHERE voting_year='2026' AND security_id='cusip:67066G104';
SELECT * FROM annual_topic_summary ORDER BY voting_year,report_type,category;
SELECT * FROM annual_topic_vote_direction WHERE voting_year='2026';
SELECT * FROM annual_fund_proposals WHERE series_id='S000030005';
```
Category counts overlap (a proposal can carry multiple categories); split counts are not distinct proposal counts or share-weighted rates. Shares are exact decimal strings, not float; aggregate only with exact decimal arithmetic and defined report-type/identity scope. No proposal totals should be described as unique market-wide ballot measures. Reports are source-linked to original SEC submission.
 
## Release gates
1. Reconcile 2026 Q1–Q4 accession denominators against SEC masters, archive and amendments; validate reporting cycles and notice types.
2. Parse and match actual filings, normalize and verify included managers and fund series against the shared master; resolve amendments (restatement/addition) and duplicate voting authority without suppressing legitimate distinct entities.
3. Validate true proposal and split totals against original records, benchmark common queries, test NVDA/KDP, independently review and release immutable full snapshots.
4. Populate dashboard counts/rate/errors and publication freshness; deploy a protected query API and issuer/investor/topic UI only when accepted.
 
SEC schema example: https://www.sec.gov/Archives/edgar/data/1501825/000110465926099017/proxytable.xml
SEC Form N-PX: https://www.sec.gov/about/forms/formnpx.pdf
