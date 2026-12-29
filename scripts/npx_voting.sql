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

-- Additive migration; the as-filed tables and conservative annual gate remain immutable.
CREATE TABLE IF NOT EXISTS proposal_vote_metrics(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('reconciled','zero_voted','numeric_mismatch','missing_reported_total','missing_vote_detail','unresolved_direction')),
 reported_voted TEXT, reported_loaned TEXT, split_sum TEXT, classified_voted TEXT,
 unresolved_direction_shares TEXT, trusted_voted TEXT,
 explicit_no_vote INTEGER NOT NULL CHECK(explicit_no_vote IN (0,1)),
 PRIMARY KEY(accession,ordinal),
 FOREIGN KEY(accession,ordinal) REFERENCES proposals(accession,ordinal)
);
CREATE TABLE IF NOT EXISTS vote_split_classifications(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL, split_ordinal INTEGER NOT NULL,
 classification TEXT NOT NULL CHECK(classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS','NOT_VOTED','UNRESOLVED')),
 PRIMARY KEY(accession,ordinal,split_ordinal),
 FOREIGN KEY(accession,ordinal,split_ordinal) REFERENCES vote_splits(accession,ordinal,split_ordinal)
);
-- Optional exact-proposal evidence: eligibility excludes loaned-not-recalled shares.
-- Record date, source and exact scope must be independently verified before insertion.
CREATE TABLE IF NOT EXISTS vote_eligibility(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL, eligible_shares TEXT NOT NULL,
 record_date TEXT NOT NULL, source_url TEXT NOT NULL, source_sha256 TEXT NOT NULL,
 evidence_locator TEXT NOT NULL, source_kind TEXT NOT NULL CHECK(source_kind IN ('record_date_voting_entitlement','meeting_specific_voting_entitlement')), eligible_not_voted TEXT NOT NULL,
 participation_rate REAL CHECK(participation_rate BETWEEN 0 AND 1 OR participation_rate IS NULL),
 PRIMARY KEY(accession,ordinal),
 FOREIGN KEY(accession,ordinal) REFERENCES proposal_vote_metrics(accession,ordinal)
);
CREATE VIEW IF NOT EXISTS as_filed_vote_participation AS
 SELECT v.*,coalesce(m.status,'not_classified') AS reconciliation_status,
 m.split_sum,m.classified_voted,m.unresolved_direction_shares,m.trusted_voted,
 CASE WHEN m.status IN ('reconciled','zero_voted') THEN m.explicit_no_vote ELSE NULL END AS explicit_no_vote,
 e.eligible_shares,e.eligible_not_voted,e.participation_rate,
 CASE WHEN e.participation_rate IS NOT NULL THEN 1.0-e.participation_rate END AS eligible_non_vote_rate,
 e.record_date AS eligibility_record_date,e.source_url AS eligibility_source_url,
 e.source_sha256 AS eligibility_source_sha256,e.evidence_locator AS eligibility_evidence_locator,e.source_kind AS eligibility_source_kind,
 CASE WHEN e.accession IS NOT NULL THEN 'verified_exact_proposal' ELSE 'unavailable' END AS eligibility_status
 FROM as_filed_votes v LEFT JOIN proposal_vote_metrics m USING(accession,ordinal)
 LEFT JOIN vote_eligibility e USING(accession,ordinal);
CREATE VIEW IF NOT EXISTS annual_vote_participation AS
 SELECT p.* FROM as_filed_vote_participation p JOIN annual_votes a USING(accession,ordinal);

-- Per-proposal classifications are distinct from non-voted share counts. No share
-- count is assigned to NOT_VOTED without the verified eligibility denominator.
-- Share counts are precise text at proposal level; aggregate REAL is approximate
-- and counts proposal-share opportunities, not unique shares or portfolio holdings.
CREATE VIEW IF NOT EXISTS as_filed_vote_classifications AS
 SELECT p.accession,p.ordinal,p.voting_year,p.reporting_investor_id,p.security_id,p.report_type,
 c.classification,s.split_ordinal,s.how_voted AS as_filed_direction,
 s.shares_voted AS as_filed_split_shares,
 CASE WHEN p.reconciliation_status='reconciled' AND c.classification IN
 ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS')
 THEN s.shares_voted ELSE NULL END AS classified_shares,
 'vote_split' AS evidence_kind
 FROM as_filed_vote_participation p JOIN vote_splits s USING(accession,ordinal)
 LEFT JOIN vote_split_classifications c USING(accession,ordinal,split_ordinal)
 UNION ALL
 SELECT accession,ordinal,voting_year,reporting_investor_id,security_id,report_type,
 'NOT_VOTED',NULL,NULL,NULL,eligible_not_voted,'verified_eligibility_difference'
 FROM as_filed_vote_participation WHERE eligible_not_voted IS NOT NULL
 UNION ALL
 SELECT accession,ordinal,voting_year,reporting_investor_id,security_id,report_type,
 'NOT_VOTED',NULL,NULL,NULL,NULL,'zero_reported_voted_no_direction'
 FROM as_filed_vote_participation WHERE reconciliation_status='zero_voted' AND eligible_not_voted IS NULL
 AND NOT EXISTS(SELECT 1 FROM vote_split_classifications c
                WHERE c.accession=as_filed_vote_participation.accession AND c.ordinal=as_filed_vote_participation.ordinal
                AND c.classification='NOT_VOTED')
 UNION ALL
 SELECT accession,ordinal,voting_year,reporting_investor_id,security_id,report_type,
 'LOANED_NOT_RECALLED',NULL,NULL,NULL,shares_loaned,'as_filed_loaned'
 FROM as_filed_vote_participation WHERE shares_loaned IS NOT NULL
 UNION ALL
 SELECT accession,ordinal,voting_year,reporting_investor_id,security_id,report_type,
 'UNRESOLVED',NULL,NULL,NULL,unresolved_direction_shares,'proposal_review'
 FROM as_filed_vote_participation WHERE reconciliation_status NOT IN ('reconciled','zero_voted');

CREATE VIEW IF NOT EXISTS annual_vote_classifications AS
 SELECT c.* FROM as_filed_vote_classifications c JOIN annual_votes a USING(accession,ordinal);

-- Annual partial coverage is explicit. A general/unqualified rate is NULL unless
-- ALL proposals in that grouping have independently verified denominators.
CREATE VIEW IF NOT EXISTS annual_participation_by_security AS
 SELECT voting_year,reporting_investor_id,report_type,security_id,
 count(*) AS proposals, count(eligible_shares) AS eligible_covered_proposals,
 count(trusted_voted) AS reconciled_proposals,
 SUM(CASE WHEN eligible_shares IS NOT NULL THEN CAST(trusted_voted AS REAL) END) AS covered_voted_share_opportunities,
 SUM(CASE WHEN eligible_shares IS NOT NULL THEN CAST(eligible_shares AS REAL) END) AS covered_eligible_share_opportunities,
 SUM(CASE WHEN eligible_shares IS NOT NULL THEN CAST(trusted_voted AS REAL) END)
   / NULLIF(SUM(CAST(eligible_shares AS REAL)),0) AS covered_participation_rate,
 CASE WHEN count(*)=count(eligible_shares) THEN
 SUM(CAST(trusted_voted AS REAL))/NULLIF(SUM(CAST(eligible_shares AS REAL)),0) END AS participation_rate
 FROM annual_vote_participation WHERE security_id IS NOT NULL
 GROUP BY voting_year,reporting_investor_id,report_type,security_id;
CREATE VIEW IF NOT EXISTS annual_participation_by_investor AS
 SELECT voting_year,reporting_investor_id,report_type,
 count(*) AS proposals, count(eligible_shares) AS eligible_covered_proposals,
 count(trusted_voted) AS reconciled_proposals,
 SUM(CASE WHEN eligible_shares IS NOT NULL THEN CAST(trusted_voted AS REAL) END) AS covered_voted_share_opportunities,
 SUM(CAST(eligible_shares AS REAL)) AS covered_eligible_share_opportunities,
 SUM(CASE WHEN eligible_shares IS NOT NULL THEN CAST(trusted_voted AS REAL) END)
   / NULLIF(SUM(CAST(eligible_shares AS REAL)),0) AS covered_participation_rate,
 CASE WHEN count(*)=count(eligible_shares) THEN
 SUM(CAST(trusted_voted AS REAL))/NULLIF(SUM(CAST(eligible_shares AS REAL)),0) END AS participation_rate
 FROM annual_vote_participation GROUP BY voting_year,reporting_investor_id,report_type;
-- Share-direction rates among cast/instructed shares (not eligible shares).
-- Frequency proposals use the separate ONE/TWO/THREE_YEAR categories; do not
-- misinterpret them as support/oppose. Do not use unresolved records.
CREATE VIEW IF NOT EXISTS annual_proposal_direction_rates AS
 SELECT p.accession,p.ordinal,p.voting_year,p.reporting_investor_id,p.security_id,
 SUM(CASE WHEN c.classification='FOR' THEN CAST(s.shares_voted AS REAL) ELSE 0 END)/CAST(p.trusted_voted AS REAL) AS for_share_of_cast,
 SUM(CASE WHEN c.classification='AGAINST' THEN CAST(s.shares_voted AS REAL) ELSE 0 END)/CAST(p.trusted_voted AS REAL) AS against_share_of_cast,
 SUM(CASE WHEN c.classification='ABSTAIN' THEN CAST(s.shares_voted AS REAL) ELSE 0 END)/CAST(p.trusted_voted AS REAL) AS abstain_share_of_cast,
 SUM(CASE WHEN c.classification='WITHHOLD' THEN CAST(s.shares_voted AS REAL) ELSE 0 END)/CAST(p.trusted_voted AS REAL) AS withhold_share_of_cast
 FROM annual_vote_participation p JOIN vote_splits s USING(accession,ordinal)
 JOIN vote_split_classifications c USING(accession,ordinal,split_ordinal)
 WHERE p.reconciliation_status='reconciled' AND CAST(p.trusted_voted AS REAL)>0
 GROUP BY p.accession,p.ordinal
 HAVING SUM(CASE WHEN c.classification IN ('ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN 1 ELSE 0 END)=0;

-- ManagementRecommendation is the filer-reported alignment with management
-- (Form N-PX Item 1(l)), NOT the direction management recommended. Never compare
-- how_voted to management_alignment to infer alignment. Only explicit FOR/AGAINST
-- on reconciled, classified, positive voted-share splits enters its denominator.
-- Frequency choices are valid for management alignment, not binary opposition.
CREATE VIEW IF NOT EXISTS as_filed_proposal_opposition_counts AS
 WITH splits AS (
   SELECT p.accession,p.ordinal,
     SUM(CASE WHEN c.classification IN ('ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN 1 ELSE 0 END) AS frequency_splits,
     SUM(CASE WHEN c.classification='AGAINST' THEN CAST(s.shares_voted AS REAL) ELSE 0 END) AS against_proposal,
     SUM(CASE WHEN c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS')
       AND UPPER(TRIM(s.management_alignment))='AGAINST' THEN CAST(s.shares_voted AS REAL) ELSE 0 END) AS against_management,
     SUM(CASE WHEN c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS')
       AND UPPER(TRIM(s.management_alignment))='FOR' THEN CAST(s.shares_voted AS REAL) ELSE 0 END) AS aligned_management,
     SUM(CASE WHEN c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS')
       AND UPPER(TRIM(s.management_alignment))='NONE' THEN CAST(s.shares_voted AS REAL) ELSE 0 END) AS no_recommendation,
     SUM(CASE WHEN c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS')
       AND COALESCE(UPPER(TRIM(s.management_alignment)),'') NOT IN ('FOR','AGAINST','NONE')
       THEN CAST(s.shares_voted AS REAL) ELSE 0 END) AS unknown_management
   FROM as_filed_vote_participation p JOIN vote_splits s USING(accession,ordinal)
   JOIN vote_split_classifications c USING(accession,ordinal,split_ordinal)
   WHERE p.reconciliation_status='reconciled' AND CAST(p.trusted_voted AS REAL)>0
   GROUP BY p.accession,p.ordinal
   HAVING count(*)=(SELECT count(*) FROM vote_splits vs WHERE vs.accession=p.accession AND vs.ordinal=p.ordinal)
 )
 SELECT p.accession,p.ordinal,p.reporting_investor_id,p.filer_name,p.report_type,p.security_id,p.issuer_name,
        p.report_period,p.voting_year,p.meeting_date,p.filing_date,p.source_url,p.description,p.sponsor,
        p.reconciliation_status,p.trusted_voted AS exact_trusted_voted,
        CASE WHEN s.accession IS NOT NULL THEN CAST(p.trusted_voted AS REAL) END AS reconciled_cast_shares,
        CASE WHEN s.frequency_splits=0 THEN CAST(p.trusted_voted AS REAL) END AS proposal_opposition_denominator,
        CASE WHEN s.frequency_splits=0 THEN s.against_proposal END AS against_proposal_shares,
        s.against_management AS against_management_shares,
        s.aligned_management AS aligned_management_shares,
        s.against_management+s.aligned_management AS management_alignment_denominator,
        s.no_recommendation AS no_recommendation_shares,s.unknown_management AS unknown_management_shares
 FROM as_filed_vote_participation p LEFT JOIN splits s USING(accession,ordinal);

CREATE VIEW IF NOT EXISTS as_filed_proposal_opposition AS
 SELECT c.*,
  against_proposal_shares/NULLIF(proposal_opposition_denominator,0) AS against_proposal_rate,
  against_management_shares/NULLIF(management_alignment_denominator,0) AS against_management_rate,
  aligned_management_shares/NULLIF(management_alignment_denominator,0) AS management_alignment_rate,
  management_alignment_denominator/NULLIF(reconciled_cast_shares,0) AS management_alignment_coverage
 FROM as_filed_proposal_opposition_counts c;

CREATE VIEW IF NOT EXISTS annual_governance_proposal_opposition AS
 SELECT p.* FROM as_filed_proposal_opposition p JOIN annual_votes a USING(accession,ordinal);

-- Rates are share-weighted proposal opportunities, not unique portfolio shares or
-- issuer turnout; report period and reporting CIK/type stay separate. No rows are
-- combined across filers, joint reports, related managers or multiple fund series.
CREATE VIEW IF NOT EXISTS annual_governance_opposition_by_investor_security AS
 SELECT report_period,voting_year,reporting_investor_id,filer_name,report_type,security_id,
  count(*) AS reported_proposals,
  count(reconciled_cast_shares) AS reconciled_cast_proposals,
  count(proposal_opposition_denominator) AS applicable_proposals,
  count(CASE WHEN management_alignment_denominator>0 THEN 1 END) AS management_covered_proposals,
  SUM(reconciled_cast_shares) AS reconciled_cast_shares,
  SUM(proposal_opposition_denominator) AS proposal_opposition_denominator,
  SUM(against_proposal_shares) AS against_proposal_shares,
  SUM(management_alignment_denominator) AS management_alignment_denominator,
  SUM(against_management_shares) AS against_management_shares,
  SUM(aligned_management_shares) AS aligned_management_shares,
  SUM(no_recommendation_shares) AS no_recommendation_shares,
  SUM(unknown_management_shares) AS unknown_management_shares,
  SUM(against_proposal_shares)/NULLIF(SUM(proposal_opposition_denominator),0) AS against_proposal_rate,
  SUM(against_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS against_management_rate,
  SUM(aligned_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS management_alignment_rate,
  SUM(management_alignment_denominator)/NULLIF(SUM(reconciled_cast_shares),0) AS management_alignment_coverage,
  MAX(meeting_date) AS latest_meeting_date,MAX(filing_date) AS latest_filing_date
 FROM annual_governance_proposal_opposition WHERE security_id IS NOT NULL
 GROUP BY report_period,voting_year,reporting_investor_id,filer_name,report_type,security_id;

CREATE VIEW IF NOT EXISTS annual_governance_opposition_by_investor AS
 SELECT report_period,voting_year,reporting_investor_id,filer_name,report_type,
  count(*) AS reported_proposals,count(reconciled_cast_shares) AS reconciled_cast_proposals,
  count(proposal_opposition_denominator) AS applicable_proposals,
  count(CASE WHEN management_alignment_denominator>0 THEN 1 END) AS management_covered_proposals,
  SUM(reconciled_cast_shares) AS reconciled_cast_shares,
  SUM(proposal_opposition_denominator) AS proposal_opposition_denominator,
  SUM(management_alignment_denominator) AS management_alignment_denominator,
  SUM(against_proposal_shares) AS against_proposal_shares,
  SUM(against_management_shares) AS against_management_shares,
  SUM(aligned_management_shares) AS aligned_management_shares,
  SUM(against_proposal_shares)/NULLIF(SUM(proposal_opposition_denominator),0) AS against_proposal_rate,
  SUM(against_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS against_management_rate,
  SUM(aligned_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS management_alignment_rate,
  SUM(management_alignment_denominator)/NULLIF(SUM(reconciled_cast_shares),0) AS management_alignment_coverage,
  MAX(meeting_date) AS latest_meeting_date,MAX(filing_date) AS latest_filing_date
 FROM annual_governance_proposal_opposition
 GROUP BY report_period,voting_year,reporting_investor_id,filer_name,report_type;

-- Topic views are overlapping: a ballot with multiple categories appears once
-- in each category. Never sum across categories to recreate investor totals.
CREATE VIEW IF NOT EXISTS annual_governance_opposition_by_topic AS
 SELECT p.report_period,p.voting_year,p.reporting_investor_id,p.filer_name,p.report_type,p.security_id,t.category,
  count(*) AS reported_proposals,count(reconciled_cast_shares) AS reconciled_cast_proposals,
  count(proposal_opposition_denominator) AS applicable_proposals,
  count(CASE WHEN management_alignment_denominator>0 THEN 1 END) AS management_covered_proposals,
  SUM(reconciled_cast_shares) AS reconciled_cast_shares,
  SUM(proposal_opposition_denominator) AS proposal_opposition_denominator,
  SUM(management_alignment_denominator) AS management_alignment_denominator,
  SUM(against_proposal_shares) AS against_proposal_shares,
  SUM(against_management_shares) AS against_management_shares,
  SUM(aligned_management_shares) AS aligned_management_shares,
  SUM(no_recommendation_shares) AS no_recommendation_shares,
  SUM(unknown_management_shares) AS unknown_management_shares,
  SUM(against_proposal_shares)/NULLIF(SUM(proposal_opposition_denominator),0) AS against_proposal_rate,
  SUM(against_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS against_management_rate,
  SUM(aligned_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS management_alignment_rate,
  SUM(management_alignment_denominator)/NULLIF(SUM(reconciled_cast_shares),0) AS management_alignment_coverage,
  MAX(meeting_date) AS latest_meeting_date,MAX(filing_date) AS latest_filing_date
 FROM annual_governance_proposal_opposition p JOIN proposal_categories t USING(accession,ordinal)
 WHERE p.security_id IS NOT NULL GROUP BY p.report_period,p.voting_year,p.reporting_investor_id,p.filer_name,p.report_type,p.security_id,t.category;

-- A historical voting signal only, never inferred activism, coordination, holdings,
-- probability, or issuer risk score. Downstream models must verify campaign,
-- point-in-time holdings and financial inputs separately. No missing -> zero.
CREATE VIEW IF NOT EXISTS annual_activism_governance_signal AS
 SELECT g.*,
   CASE WHEN against_management_shares>0 THEN 'historical_dissent_observed'
        WHEN management_alignment_denominator>0 THEN 'no_dissent_in_covered_votes'
        ELSE 'management_alignment_unavailable' END AS signal_status,
   'not_scored' AS activism_risk_status
 FROM annual_governance_opposition_by_investor_security g;

-- Identifier evidence is a sparse, additive diagnostic. Existing security_id
-- remains the exact as-filed CUSIP lookup token, never a verified issuer link.
-- An absent exception is NOT evidence: inspect the per-filing coverage receipt.
CREATE TABLE IF NOT EXISTS proposal_identifier_exceptions(
 accession TEXT NOT NULL, ordinal INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pair_discordant','reported_cusip_invalid',
   'reported_cusip_missing','embedded_cusip_checksum_invalid')),
 reported_cusip TEXT, reported_isin TEXT NOT NULL, isin_embedded_token TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal),
 FOREIGN KEY(accession,ordinal) REFERENCES proposals(accession,ordinal)
);
CREATE INDEX IF NOT EXISTS identifier_exception_status ON proposal_identifier_exceptions(status,accession,ordinal);
CREATE TABLE IF NOT EXISTS filing_identifier_checks(
 accession TEXT PRIMARY KEY REFERENCES filings(accession),
 examined_rows INTEGER NOT NULL CHECK(examined_rows>=0),
 outside_comparison_scope INTEGER NOT NULL CHECK(outside_comparison_scope>=0),
 pair_consistent INTEGER NOT NULL CHECK(pair_consistent>=0),
 pair_discordant INTEGER NOT NULL CHECK(pair_discordant>=0),
 reported_cusip_invalid INTEGER NOT NULL CHECK(reported_cusip_invalid>=0),
 reported_cusip_missing INTEGER NOT NULL CHECK(reported_cusip_missing>=0),
 embedded_cusip_checksum_invalid INTEGER NOT NULL CHECK(embedded_cusip_checksum_invalid>=0),
 CHECK(examined_rows=outside_comparison_scope+pair_consistent+pair_discordant+
       reported_cusip_invalid+reported_cusip_missing+embedded_cusip_checksum_invalid)
);
CREATE VIEW IF NOT EXISTS as_filed_identifier_exceptions AS
 SELECT v.accession,v.ordinal,v.reporting_investor_id,v.report_period,v.issuer_name,
 v.security_id AS as_filed_cusip_lookup_id,e.status,e.reported_cusip,e.reported_isin,
 e.isin_embedded_token,v.source_url,CAST(NULL AS TEXT) AS verified_security_id
 FROM proposal_identifier_exceptions e JOIN as_filed_votes v USING(accession,ordinal)
 JOIN filing_identifier_checks c USING(accession);
CREATE VIEW IF NOT EXISTS annual_identifier_exceptions AS
 SELECT e.* FROM as_filed_identifier_exceptions e JOIN annual_votes a USING(accession,ordinal);
