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
-- Bare source reporter IDs may be observed under distinct legal registrants.
-- Market builds also read source-linked identity context through their filing cutoff.
CREATE OR REPLACE VIEW fund_reporter_registrant_conflicts AS
WITH fund_registrants AS (
    SELECT accession, reporter_id, registrant_id FROM filings WHERE family = 'fund'
    /* market fund identity context */
)
SELECT reporter_id, count(DISTINCT registrant_id) AS registrant_count,
       count(DISTINCT accession) AS observed_accessions
FROM fund_registrants
GROUP BY reporter_id
HAVING count(DISTINCT registrant_id) > 1;

CREATE OR REPLACE VIEW ownership_revision_status AS
/* ownership revision query */;

CREATE OR REPLACE VIEW effective_firm_holdings AS
SELECT f.reporter_id AS manager_id, f.report_date, h.*
FROM firm_holdings h JOIN ownership_revision_status f USING (accession)
WHERE f.status = 'effective';

CREATE OR REPLACE VIEW effective_fund_holdings AS
SELECT f.reporter_id AS fund_id, f.report_date, h.*
FROM fund_holdings h JOIN ownership_revision_status f USING (accession)
WHERE f.status = 'effective';
