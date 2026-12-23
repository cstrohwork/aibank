PRAGMA foreign_keys=ON;
-- Separate private D1 store. No passwords or bearer tokens.
CREATE TABLE IF NOT EXISTS organizations (
 org_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
 stripe_customer_id TEXT UNIQUE, billing_state TEXT NOT NULL DEFAULT 'manual' CHECK(billing_state IN ('manual','pending','current')),
 billing_valid_until INTEGER NOT NULL DEFAULT 0,
 billing_retry_at INTEGER NOT NULL DEFAULT 0, billing_failures INTEGER NOT NULL DEFAULT 0,
 billing_revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS memberships (
 org_id TEXT NOT NULL REFERENCES organizations(org_id), issuer TEXT NOT NULL, subject TEXT NOT NULL,
 enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
 PRIMARY KEY(org_id,issuer,subject)
);
CREATE TABLE IF NOT EXISTS product_grants (
 org_id TEXT NOT NULL REFERENCES organizations(org_id), product TEXT NOT NULL,
 source TEXT NOT NULL CHECK(source IN ('manual','stripe')),
 enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
 starts_at INTEGER NOT NULL, ends_at INTEGER,
 CHECK(ends_at IS NULL OR ends_at>starts_at), PRIMARY KEY(org_id,product,source)
);
CREATE INDEX IF NOT EXISTS grants_lookup ON product_grants(org_id,product,enabled);
