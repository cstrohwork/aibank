-- Apply after ownership_d1_pilot.sql and ownership_d1_page_indexes.sql.
-- The history selector is independent of the current ownership_releases active pointer.
CREATE TABLE IF NOT EXISTS ownership_history_releases (
  release_id TEXT PRIMARY KEY REFERENCES ownership_releases(release_id),
  view_name TEXT NOT NULL CHECK (view_name IN ('knowledge_as_of', 'latest_restated')),
  cutoff_date TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
  metadata_sha256 TEXT NOT NULL CHECK (length(metadata_sha256) = 64),
  archive_evidence_sha256 TEXT NOT NULL CHECK (length(archive_evidence_sha256) = 64)
);

CREATE TABLE IF NOT EXISTS ownership_history_source_dates (
  release_id TEXT NOT NULL,
  lane TEXT NOT NULL,
  accession TEXT NOT NULL,
  source_row INTEGER NOT NULL,
  accepted_at TEXT NOT NULL,
  knowledge_date TEXT NOT NULL,
  source_revision TEXT NOT NULL,
  normalized_sha256 TEXT NOT NULL,
  initial_public_filing_date TEXT,
  initial_public_filing_accession TEXT,
  last_position_update_filing_date TEXT,
  position_evidence_sha256 TEXT NOT NULL CHECK (length(position_evidence_sha256) = 64),
  PRIMARY KEY (release_id, lane, accession, source_row),
  FOREIGN KEY (release_id, lane, accession, source_row)
    REFERENCES ownership_positions(release_id, lane, accession, source_row),
  CHECK ((initial_public_filing_date IS NULL) = (initial_public_filing_accession IS NULL))
);

CREATE TABLE IF NOT EXISTS ownership_history_scopes (
  release_id TEXT NOT NULL REFERENCES ownership_history_releases(release_id),
  lane TEXT NOT NULL CHECK (lane IN ('firm', 'fund')),
  scope_type TEXT NOT NULL CHECK (scope_type IN ('security', 'reporter')),
  scope_id TEXT NOT NULL,
  position_rows INTEGER NOT NULL CHECK (position_rows >= 0 AND (scope_type = 'security' OR position_rows > 0)),
  scope_evidence_sha256 TEXT NOT NULL CHECK (length(scope_evidence_sha256) = 64),
  PRIMARY KEY (release_id, lane, scope_type, scope_id)
);
