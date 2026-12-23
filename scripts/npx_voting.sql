PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS archive_inventory(
 accession TEXT PRIMARY KEY, filer_cik TEXT NOT NULL, filer_name TEXT NOT NULL,
 form TEXT NOT NULL CHECK(form IN ('N-PX','N-PX/A')), filing_date TEXT NOT NULL,
 source_url TEXT NOT NULL, archive_status TEXT NOT NULL, raw_sha256 TEXT
);
CREATE TABLE IF NOT EXISTS filings(
 accession TEXT PRIMARY KEY REFERENCES archive_inventory(accession), report_period TEXT NOT NULL,
 report_type TEXT NOT NULL, amendment_type TEXT, raw_sha256 TEXT NOT NULL,
 parse_state TEXT NOT NULL CHECK(parse_state IN ('parsed','notice','review')),
 proposal_count INTEGER NOT NULL CHECK(proposal_count>=0), parsed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proposals(
 accession TEXT NOT NULL REFERENCES filings(accession), ordinal INTEGER NOT NULL,
 issuer_name TEXT NOT NULL, cusip TEXT, isin TEXT, figi TEXT, security_id TEXT,
 meeting_date TEXT, description TEXT NOT NULL, sponsor TEXT,
 shares_voted TEXT, shares_loaned TEXT, other_info TEXT, raw_fields TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal)
);
CREATE TABLE IF NOT EXISTS vote_splits(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL, split_ordinal INTEGER NOT NULL,
 how_voted TEXT, shares_voted TEXT, management_alignment TEXT, raw_fields TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal,split_ordinal),
 FOREIGN KEY(accession,ordinal) REFERENCES proposals(accession,ordinal)
);
CREATE TABLE IF NOT EXISTS proposal_categories(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL, category TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal,category),
 FOREIGN KEY(accession,ordinal) REFERENCES proposals(accession,ordinal)
);
CREATE TABLE IF NOT EXISTS proposal_series(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL, series_id TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal,series_id),
 FOREIGN KEY(accession,ordinal) REFERENCES proposals(accession,ordinal)
);
CREATE TABLE IF NOT EXISTS proposal_managers(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL, manager_reference TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal,manager_reference),
 FOREIGN KEY(accession,ordinal) REFERENCES proposals(accession,ordinal)
);
CREATE TABLE IF NOT EXISTS ingestion_errors(
 accession TEXT PRIMARY KEY REFERENCES archive_inventory(accession), attempted_at TEXT NOT NULL,
 error TEXT NOT NULL, attempts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS inventory_by_filer ON archive_inventory(filer_cik,filing_date,form);
CREATE INDEX IF NOT EXISTS filing_by_period ON filings(report_period,report_type);
CREATE INDEX IF NOT EXISTS proposal_by_security ON proposals(security_id,meeting_date);
CREATE INDEX IF NOT EXISTS proposal_by_cusip ON proposals(cusip,meeting_date);
CREATE INDEX IF NOT EXISTS proposal_by_isin ON proposals(isin,meeting_date);
CREATE INDEX IF NOT EXISTS category_lookup ON proposal_categories(category,accession,ordinal);
CREATE INDEX IF NOT EXISTS series_lookup ON proposal_series(series_id,accession,ordinal);
CREATE VIEW IF NOT EXISTS as_filed_votes AS
 SELECT p.*, 'cik:'||i.filer_cik AS reporting_investor_id,i.filer_name,i.form,i.filing_date,
 f.report_period,substr(f.report_period,1,4) AS voting_year,substr(p.meeting_date,1,4) AS meeting_year,
 f.report_type,i.source_url,
 CASE WHEN EXISTS(SELECT 1 FROM archive_inventory a WHERE a.filer_cik=i.filer_cik AND a.form='N-PX/A')
 THEN 'amendment_review' ELSE 'original_only' END AS amendment_status
 FROM proposals p JOIN filings f USING(accession) JOIN archive_inventory i USING(accession);
-- Conservative default: even unparsed known amendments suppress the filer's records;
-- multiple originals in the same reporting cycle require review, not arbitrary selection.
CREATE VIEW IF NOT EXISTS annual_votes AS
 SELECT v.* FROM as_filed_votes v WHERE v.form='N-PX' AND v.amendment_status='original_only'
 AND (SELECT count(*) FROM filings f JOIN archive_inventory i USING(accession)
      WHERE i.filer_cik=substr(v.reporting_investor_id,5) AND f.report_period=v.report_period)=1
 AND NOT EXISTS (SELECT 1 FROM archive_inventory x LEFT JOIN filings f USING(accession)
      WHERE x.filer_cik=substr(v.reporting_investor_id,5) AND (f.accession IS NULL OR f.parse_state='review'));
CREATE VIEW IF NOT EXISTS annual_investor_summary AS
 SELECT voting_year,reporting_investor_id,filer_name,report_type,count(*) AS reported_proposals,
 count(DISTINCT security_id) AS matched_securities FROM annual_votes
 GROUP BY voting_year,reporting_investor_id,filer_name,report_type;
CREATE VIEW IF NOT EXISTS annual_security_summary AS
 SELECT voting_year,security_id,report_type,count(*) AS reported_proposals,
 count(DISTINCT reporting_investor_id) AS reporting_filers FROM annual_votes
 WHERE security_id IS NOT NULL GROUP BY voting_year,security_id,report_type;
CREATE VIEW IF NOT EXISTS annual_topic_summary AS
 SELECT v.voting_year,v.report_type,c.category,count(*) AS reported_proposals,
 count(DISTINCT v.reporting_investor_id) AS reporting_filers
 FROM annual_votes v JOIN proposal_categories c USING(accession,ordinal)
 GROUP BY v.voting_year,v.report_type,c.category;
CREATE VIEW IF NOT EXISTS annual_vote_direction AS
 SELECT v.voting_year,v.report_type,s.how_voted,s.management_alignment,count(*) AS reported_vote_splits
 FROM annual_votes v JOIN vote_splits s USING(accession,ordinal)
 GROUP BY v.voting_year,v.report_type,s.how_voted,s.management_alignment;
CREATE VIEW IF NOT EXISTS annual_fund_proposals AS
 SELECT v.*,s.series_id FROM annual_votes v JOIN proposal_series s USING(accession,ordinal);
-- Multiple reported series can share a proposal; do not sum proposal-level shares across series.
CREATE VIEW IF NOT EXISTS annual_topic_vote_direction AS
 SELECT v.voting_year,v.report_type,c.category,s.how_voted,s.management_alignment,count(*) AS reported_vote_splits
 FROM annual_votes v JOIN proposal_categories c USING(accession,ordinal)
 JOIN vote_splits s USING(accession,ordinal)
 GROUP BY v.voting_year,v.report_type,c.category,s.how_voted,s.management_alignment;
