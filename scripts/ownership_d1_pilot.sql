-- Bounded public read model. The DuckDB shadow remains the source of truth.
-- Publish only audited effective rows; never combine firm and fund holdings.
CREATE TABLE IF NOT EXISTS ownership_releases (
  release_id TEXT PRIMARY KEY,
  source_database_sha256 TEXT NOT NULL,
  audit_sha256 TEXT NOT NULL,
  report_period TEXT NOT NULL,
  published_at TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('staged', 'active', 'retired'))
);
CREATE TABLE IF NOT EXISTS ownership_positions (
  release_id TEXT NOT NULL REFERENCES ownership_releases(release_id),
  lane TEXT NOT NULL CHECK (lane IN ('firm', 'fund')),
  security_id TEXT NOT NULL,
  reporter_id TEXT NOT NULL,
  reporter_name TEXT NOT NULL,
  report_period TEXT NOT NULL,
  shares TEXT,
  value_usd TEXT NOT NULL,
  accession TEXT NOT NULL,
  source_row INTEGER NOT NULL,
  filing_date TEXT NOT NULL,
  source_url TEXT NOT NULL,
  PRIMARY KEY (release_id, lane, accession, source_row)
);
CREATE INDEX IF NOT EXISTS ownership_by_security
  ON ownership_positions(release_id, lane, security_id, report_period, value_usd);
CREATE INDEX IF NOT EXISTS ownership_by_reporter
  ON ownership_positions(release_id, lane, reporter_id, report_period);
