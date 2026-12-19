-- Execute only after comparing the staged row counts against pilot-audit.json.
-- The uniqueness constraint prevents simultaneous active releases.
CREATE UNIQUE INDEX IF NOT EXISTS ownership_one_active ON ownership_releases(status) WHERE status='active';
UPDATE ownership_releases SET status='active'
WHERE release_id='pilot-20261219-07dcc223a7ab' AND status='staged'
 AND NOT EXISTS (SELECT 1 FROM ownership_releases WHERE status='active')
 AND (SELECT count(*) FROM ownership_positions WHERE release_id='pilot-20261219-07dcc223a7ab')=22
 AND (SELECT count(*) FROM ownership_positions WHERE release_id='pilot-20261219-07dcc223a7ab' AND lane='firm' AND security_id='cusip:67066G104')=5
 AND (SELECT count(*) FROM ownership_positions WHERE release_id='pilot-20261219-07dcc223a7ab' AND lane='firm' AND security_id='cusip:49271V100')=1
 AND (SELECT count(*) FROM ownership_positions WHERE release_id='pilot-20261219-07dcc223a7ab' AND lane='fund' AND security_id='cusip:67066G104')=8
 AND (SELECT count(*) FROM ownership_positions WHERE release_id='pilot-20261219-07dcc223a7ab' AND lane='fund' AND security_id='cusip:49271V100')=8;
