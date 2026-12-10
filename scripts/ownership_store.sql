CREATE TABLE IF NOT EXISTS entities (
    entity_id VARCHAR PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS entity_observations (
    entity_id VARCHAR REFERENCES entities(entity_id),
    accession VARCHAR,
    role VARCHAR,
    reported_name VARCHAR,
    PRIMARY KEY (entity_id, accession, role)
);
CREATE TABLE IF NOT EXISTS funds (
    fund_id VARCHAR PRIMARY KEY REFERENCES entities(entity_id)
);
CREATE TABLE IF NOT EXISTS securities (
    security_id VARCHAR PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS issuer_observations (
    security_id VARCHAR REFERENCES securities(security_id),
    issuer_id VARCHAR REFERENCES entities(entity_id),
    observed_on DATE,
    source VARCHAR,
    resolution_status VARCHAR,
    PRIMARY KEY (security_id, issuer_id, observed_on, source)
);
CREATE TABLE IF NOT EXISTS filings (
    accession VARCHAR PRIMARY KEY,
    reporter_id VARCHAR NOT NULL REFERENCES entities(entity_id),
    registrant_id VARCHAR NOT NULL REFERENCES entities(entity_id),
    form VARCHAR NOT NULL,
    family VARCHAR NOT NULL CHECK (family IN ('firm', 'fund')),
    report_date DATE NOT NULL,
    filing_date DATE NOT NULL,
    accepted_at TIMESTAMPTZ,
    revision VARCHAR NOT NULL CHECK (revision IN ('original', 'replace', 'add', 'unknown')),
    source_url VARCHAR NOT NULL,
    normalized_sha256 VARCHAR NOT NULL,
    source_position_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS filing_date_evidence (
    accession VARCHAR PRIMARY KEY REFERENCES filings(accession),
    normalized_filing_date DATE NOT NULL,
    official_filing_date DATE NOT NULL,
    acceptance_date DATE NOT NULL,
    raw_sha256 VARCHAR NOT NULL,
    release_sha256 VARCHAR NOT NULL,
    source_commit VARCHAR NOT NULL,
    audit_sha256 VARCHAR NOT NULL,
    CHECK (normalized_filing_date = acceptance_date AND official_filing_date <> normalized_filing_date)
);
CREATE TABLE IF NOT EXISTS firm_holdings (
    accession VARCHAR REFERENCES filings(accession),
    source_row INTEGER,
    security_id VARCHAR REFERENCES securities(security_id),
    reported_issuer VARCHAR,
    reported_class VARCHAR,
    quantity DECIMAL(38, 12),
    quantity_unit VARCHAR,
    option_side VARCHAR,
    value_usd DECIMAL(38, 12) NOT NULL,
    PRIMARY KEY (accession, source_row)
);
CREATE TABLE IF NOT EXISTS fund_holdings (
    accession VARCHAR REFERENCES filings(accession),
    source_row INTEGER,
    security_id VARCHAR REFERENCES securities(security_id),
    reported_issuer VARCHAR,
    reported_cusip VARCHAR,
    reported_isin VARCHAR,
    asset_category VARCHAR,
    quantity DECIMAL(38, 18),
    quantity_unit VARCHAR,
    denomination_currency VARCHAR,
    value_usd DECIMAL(38, 18) NOT NULL,
    PRIMARY KEY (accession, source_row)
);
CREATE INDEX IF NOT EXISTS firm_by_security ON firm_holdings(security_id);
CREATE INDEX IF NOT EXISTS fund_by_security ON fund_holdings(security_id);
CREATE INDEX IF NOT EXISTS filings_by_reporter ON filings(reporter_id, report_date);

-- An ambiguous same-day sequence after the latest clear baseline is withheld.
-- Older records stay queryable in filings and the original holdings tables.
CREATE OR REPLACE VIEW ownership_revision_status AS
WITH days AS (
    SELECT *, count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS same_day,
        count(accepted_at) OVER (PARTITION BY family, reporter_id, report_date, filing_date) AS timed_on_day,
        count(*) OVER (PARTITION BY family, reporter_id, report_date, filing_date, accepted_at) AS tied
    FROM filings
), ordered AS (
    SELECT *, row_number() OVER (
        PARTITION BY family, reporter_id, report_date
        ORDER BY filing_date, accepted_at NULLS LAST, accession
    ) AS sequence
    FROM days
), baselines AS (
    SELECT *, max(sequence) FILTER (WHERE revision IN ('original', 'replace')
        AND (same_day = 1 OR (timed_on_day = same_day AND tied = 1))) OVER (
        PARTITION BY family, reporter_id, report_date
    ) AS baseline
    FROM ordered
), chain AS (
    SELECT *, bool_or(coalesce(sequence >= baseline, true) AND (
        revision = 'unknown' OR (same_day > 1 AND (timed_on_day <> same_day OR tied > 1))
    )) OVER (PARTITION BY family, reporter_id, report_date) AS ambiguous
    FROM baselines
)
SELECT accession, reporter_id, family, report_date,
    CASE WHEN baseline IS NULL THEN 'missing_baseline'
         WHEN ambiguous THEN 'ambiguous_revision'
         WHEN sequence < baseline THEN 'superseded'
         ELSE 'effective' END AS status
FROM chain;

CREATE OR REPLACE VIEW effective_firm_holdings AS
SELECT f.reporter_id AS manager_id, f.report_date, h.*
FROM firm_holdings h JOIN ownership_revision_status f USING (accession)
WHERE f.status = 'effective';

CREATE OR REPLACE VIEW effective_fund_holdings AS
SELECT f.reporter_id AS fund_id, f.report_date, h.*
FROM fund_holdings h JOIN ownership_revision_status f USING (accession)
WHERE f.status = 'effective';
