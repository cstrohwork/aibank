-- Apply after ownership_d1_pilot.sql. Keep the legacy read indexes in place.
CREATE INDEX IF NOT EXISTS ownership_issuer_page
  ON ownership_positions (release_id, lane, security_id, report_period, accession, source_row);
CREATE INDEX IF NOT EXISTS ownership_reporter_page
  ON ownership_positions (release_id, lane, reporter_id, report_period, accession, source_row);
