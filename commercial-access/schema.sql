PRAGMA foreign_keys=ON;
-- Separate private D1 store. No passwords or bearer tokens.
-- Provision exactly one marker on an EMPTY database under reviewed operator control.
-- No automatic/default environment: a wrong or uninitialized binding denies access.
CREATE TABLE IF NOT EXISTS access_environment (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 mode TEXT NOT NULL CHECK(mode IN ('staging','production'))
);
CREATE TRIGGER IF NOT EXISTS prevent_environment_update
BEFORE UPDATE ON access_environment BEGIN SELECT RAISE(ABORT,'immutable access environment'); END;
CREATE TRIGGER IF NOT EXISTS prevent_environment_delete
BEFORE DELETE ON access_environment BEGIN SELECT RAISE(ABORT,'immutable access environment'); END;
-- Prevent INSERT OR REPLACE from silently replacing an existing marker.
CREATE TRIGGER IF NOT EXISTS prevent_environment_reinsert
BEFORE INSERT ON access_environment WHEN EXISTS(SELECT 1 FROM access_environment)
BEGIN SELECT RAISE(ABORT,'immutable access environment'); END;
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
-- Store only event ID and receipt metadata, never webhook payloads or secrets.
CREATE TABLE IF NOT EXISTS stripe_webhook_events (
 event_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, received_at INTEGER NOT NULL,
 processed INTEGER NOT NULL DEFAULT 0 CHECK(processed IN (0,1))
);
CREATE INDEX IF NOT EXISTS stripe_event_retention ON stripe_webhook_events(received_at);
-- An operator mapping change is a security boundary, not ordinary metadata.
-- Invalidate the old customer's paid grants and every in-flight reconciliation
-- in the same transaction. Manual licenses remain independent.
CREATE TRIGGER IF NOT EXISTS invalidate_stripe_customer_mapping
AFTER UPDATE OF stripe_customer_id ON organizations
WHEN OLD.stripe_customer_id IS NOT NEW.stripe_customer_id
BEGIN
 UPDATE organizations SET billing_state=CASE WHEN NEW.stripe_customer_id IS NULL THEN 'manual' ELSE 'pending' END,
 billing_valid_until=0,billing_retry_at=0,billing_failures=0,
 billing_revision=MAX(OLD.billing_revision,NEW.billing_revision)+1
 WHERE org_id=NEW.org_id;
 UPDATE product_grants SET enabled=0 WHERE org_id=NEW.org_id AND source='stripe';
END;
