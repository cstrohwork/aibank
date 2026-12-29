#!/usr/bin/env python3
"""Build an isolated ownership database from normalized, accession-scoped SEC archives."""
import argparse
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import duckdb

from build_identity_master import cik_id, cusip_valid
from ownership_fund_lei import LEI_IDENTITY_BASES, MATCHED_LEI_BASES, cik_fund_id, lei_fund_id


INVALID_MATCHED_FUND_LEI = "fund identity cites an invalid registrant or series LEI match"
MARKET_WAREHOUSE_PRESENT = """EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_catalog = current_database() AND table_schema = 'main'
      AND table_name = 'market_fund_identity_context'
)"""


def candidate_digest(db):
    path = db.execute("SELECT path FROM duckdb_databases() WHERE database_name = current_database()").fetchone()[0]
    if not path or path == ":memory:":
        raise ValueError("a persisted ownership candidate is required")
    database = Path(path)
    if Path(str(database) + ".wal").exists():
        raise ValueError("ownership candidate must be checkpointed before hashing")
    with database.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def revision_query(*, filed_through=False, family="firm"):
    query = Path(__file__).with_name("ownership_revision.sql").read_text()
    availability = ""
    scope = ""
    if filed_through:
        if family not in {"firm", "fund"}:
            raise ValueError("expected a firm or fund filing family")
        availability = f"""WHERE CASE WHEN {MARKET_WAREHOUSE_PRESENT}
            THEN error('as-filed revision queries require the canonical archive, not a period-filtered market warehouse')
            ELSE true END AND family = '{family}' AND filing_date <= ?"""
        scope = "WHERE report_date BETWEEN ? AND ? AND (? IS NULL OR reporter_id = ?)"
    return query.replace("/* filing availability */", availability).replace("/* filing scope */", scope)


def open_store(path, *, read_only=False):
    database = duckdb.connect(str(path), read_only=read_only)
    database.execute("SET TimeZone = 'UTC'")
    if not read_only:
        if database.execute(f"SELECT {MARKET_WAREHOUSE_PRESENT}").fetchone()[0]:
            database.close()
            raise ValueError("a market warehouse cannot be reopened as a writable canonical store")
        schema = Path(__file__).with_suffix(".sql").read_text().replace(
            "/* ownership revision query */", revision_query(),
        )
        legacy = database.execute("""
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema = 'main' AND table_name = 'fund_holdings'
              AND column_name IN ('quantity', 'value_usd') AND numeric_scale = 12
        """).fetchone()[0]
        database.execute("BEGIN TRANSACTION")
        try:
            if legacy:
                database.execute("DROP VIEW IF EXISTS effective_fund_holdings")
                database.execute("DROP INDEX IF EXISTS fund_by_security")
                database.execute("ALTER TABLE fund_holdings ALTER quantity TYPE DECIMAL(38, 18)")
                database.execute("ALTER TABLE fund_holdings ALTER value_usd TYPE DECIMAL(38, 18)")
            database.execute(schema)
            database.execute("COMMIT")
        except Exception:
            database.execute("ROLLBACK")
            database.close()
            raise
    return database


def fund_source_matches(source, registrant, accession):
    directory = f"https://www.sec.gov/Archives/edgar/data/{int(registrant[4:])}"
    compact = accession.replace("-", "")
    return source in (f"{directory}/{accession}.txt", f"{directory}/{compact}/primary_doc.xml")


def firm_source_matches(source, manager, accession):
    directory = f"https://www.sec.gov/Archives/edgar/data/{int(manager[4:])}/"
    if not isinstance(source, str) or not source.startswith(directory):
        return False
    locator = source[len(directory):]
    submission, separator, document = locator.partition("/")
    if not separator:
        return submission in (f"{accession}.txt", f"{accession}-index.htm", f"{accession}-index.html")
    # The accession prefix can identify a filing agent. The directory identifies
    # the manager, and the complete accession identifies the filed document.
    return submission == accession.replace("-", "") and bool(
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", document)
    )


def fund_identity(doc, registrant):
    series = doc.get("series_id") or ""
    key = doc.get("fund_id") or ""
    basis = doc.get("identity_basis")
    identity_cik = doc.get("identity_registrant_cik")
    if identity_cik is not None and cik_id(identity_cik) != registrant:
        raise ValueError("conflicting fund registrant")
    legacy = not any(field in doc for field in ("fund_id", "identity_basis", "identity_registrant_cik"))
    if (re.fullmatch(r"S[0-9]{9}", series) and series != "S000000000"
            and (legacy or (key == series and basis == "sec_series_id"))):
        return "series:" + series
    if cik_id(identity_cik) != registrant:
        raise ValueError("unverified fund registrant")
    if basis in LEI_IDENTITY_BASES:
        verified = lei_fund_id(doc, registrant)
        if verified is None:
            if basis in MATCHED_LEI_BASES:
                raise ValueError(INVALID_MATCHED_FUND_LEI)
            raise ValueError("unverified standalone fund series LEI")
        return verified
    verified = cik_fund_id(doc, registrant)
    if verified is not None:
        return verified
    raise ValueError("unverified fund identity")


def revision_kind(doc):
    form = doc["form"]
    if form in ("13F-HR", "NPORT-P"):
        return "original"
    if form == "NPORT-P/A":
        return "replace"
    return {"RESTATEMENT": "replace", "NEW HOLDINGS": "add"}.get(
        str(doc.get("amendment_type") or "").strip().upper(), "unknown"
    )


def decimal_value(value, *, allow_unavailable=False, scale=12):
    if value is None or value == "" or (allow_unavailable and value == "N/A"):
        return None
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("position has non-finite value")
    _, digits, exponent = number.as_tuple()
    if exponent < -scale and any(digits[max(0, len(digits) + exponent + scale):]):
        raise ValueError("position has non-finite or unsupported precision")
    return number


def position_rows(doc, family, security_ids=None):
    for index, row in enumerate(doc["holdings"], 1):
        cusip = str(row.get("cusip") or "").strip().upper()
        sid = "cusip:" + cusip if cusip_valid(cusip) and cusip != "000000000" else None
        if security_ids is not None and sid not in security_ids:
            continue
        if family == "firm":
            value = decimal_value(row.get("value_usd"))
            if value is None and doc.get("legacy_value_thousands_field_contains") == "USD":
                value = decimal_value(row.get("value_thousands"))
            quantity = decimal_value(row.get("shares"))
            yield (doc["accession"], index, sid, row.get("issuer"), row.get("class"),
                   quantity, row.get("share_type"), row.get("put_call") or None, value)
        else:
            yield (doc["accession"], index, sid, row.get("issuer"), cusip or None,
                   row.get("isin"), row.get("asset_category"), decimal_value(row.get("balance"), allow_unavailable=True, scale=18),
                   row.get("balance_units"), row.get("currency_code"),
                   decimal_value(row.get("reported_value_usd"), scale=18))


def insert_rows(db, table, rows, ignore_conflicts=False):
    if rows:
        columns = list(zip(*rows))
        expressions = ", ".join("unnest(?)" for _ in columns)
        mode = " OR IGNORE" if ignore_conflicts else ""
        db.execute(f"INSERT{mode} INTO {table} SELECT {expressions}", [
            [str(value) if isinstance(value, Decimal) else value for value in column]
            for column in columns
        ])


@dataclass(frozen=True)
class FilingDateEvidence:
    normalized_filing_date: date
    official_filing_date: date
    acceptance_date: date
    raw_sha256: str
    release_sha256: str
    source_commit: str
    audit_sha256: str

    def values(self):
        return (self.normalized_filing_date, self.official_filing_date, self.acceptance_date,
                self.raw_sha256, self.release_sha256, self.source_commit, self.audit_sha256)


def check_filing_date(db, accession, evidence):
    persisted = db.execute("SELECT * FROM filing_date_evidence WHERE accession = ?", [accession]).fetchone()
    canonical = db.execute("SELECT filing_date FROM filings WHERE accession = ?", [accession]).fetchone()
    if persisted != (accession, *evidence.values()) or canonical != (evidence.official_filing_date,):
        raise ValueError(f"filing-date evidence differs for {accession}")


def filing_totals(db, accession, family):
    table = {"firm": "firm_holdings", "fund": "fund_holdings"}[family]
    return db.execute(f"""
        SELECT f.normalized_sha256, count(h.source_row), coalesce(sum(h.value_usd), 0)
        FROM filings f LEFT JOIN {table} h USING (accession)
        WHERE f.accession = ? AND f.family = ?
        GROUP BY f.normalized_sha256
    """, [accession, family]).fetchone()


def assert_totals(expected, stored):
    if stored != expected:
        raise ValueError("database reconciliation mismatch")
    return expected[1]


def load_filing(db, doc, digest, *, date_evidence=None, source_totals=None):
    accession = doc["accession"]
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise ValueError("invalid accession")
    form = doc["form"]
    if form not in {"13F-HR", "13F-HR/A", "NPORT-P", "NPORT-P/A"}:
        raise ValueError("unsupported filing form")
    family = "firm" if form.startswith("13F") else "fund"
    registrant = cik_id(doc.get("manager_cik" if family == "firm" else "registrant_cik"))
    if registrant is None:
        raise ValueError("invalid registrant CIK")
    source = doc.get("source")
    source_matches = firm_source_matches if family == "firm" else fund_source_matches
    if not source_matches(source, registrant, accession):
        raise ValueError("filing source URL does not match reporter CIK and accession")
    reporter = registrant if family == "firm" else fund_identity(doc, registrant)
    report_date = date.fromisoformat(doc["report_date"])
    filing_date = date.fromisoformat(doc["filing_date"])
    if date_evidence is not None:
        if not filing_date == date_evidence.normalized_filing_date == date_evidence.acceptance_date:
            raise ValueError("filing-date evidence disagrees with the normalized filing")
        filing_date = date_evidence.official_filing_date

    db.execute("BEGIN TRANSACTION")
    try:
        existing = db.execute("SELECT normalized_sha256 FROM filings WHERE accession = ?", [accession]).fetchone()
        if existing:
            if existing[0] != digest:
                raise ValueError(f"normalized archive changed for {accession}")
            if date_evidence is not None:
                check_filing_date(db, accession, date_evidence)
            if source_totals is not None:
                assert_totals(source_totals, filing_totals(db, accession, family))
            db.execute("COMMIT")
            return False
        entities = sorted({(reporter,), (registrant,)})
        db.executemany("INSERT OR IGNORE INTO entities VALUES (?)", entities)
        if family == "fund":
            db.execute("INSERT OR IGNORE INTO funds VALUES (?)", [reporter])
        rows = list(position_rows(doc, family))
        db.execute("INSERT INTO filings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            accession, reporter, registrant, form, family, report_date, filing_date,
            doc.get("accepted_at") or None, revision_kind(doc), source, digest, len(rows),
        ])
        if date_evidence is not None:
            db.execute("INSERT INTO filing_date_evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (accession, *date_evidence.values()))
        if family == "firm":
            observed = [(reporter, accession, "13f_manager", doc.get("manager_name"))]
        else:
            observed = [(reporter, accession, "fund", doc.get("fund_name")),
                        (registrant, accession, "fund_registrant", doc.get("registrant_name"))]
        db.executemany("INSERT INTO entity_observations VALUES (?, ?, ?, ?)", observed)
        securities = sorted({(row[2],) for row in rows if row[2] is not None})
        insert_rows(db, "securities", securities, ignore_conflicts=True)
        table = "firm_holdings" if family == "firm" else "fund_holdings"
        insert_rows(db, table, rows)
        if source_totals is not None:
            assert_totals(source_totals, filing_totals(db, accession, family))
        db.execute("COMMIT")
        return True
    except Exception:
        db.execute("ROLLBACK")
        raise


def load_archive(db, path, filed_since=None, filed_before=None):
    raw = gzip.decompress(path.read_bytes())
    doc = json.loads(raw, parse_float=Decimal)
    if path.name != f"{doc['accession']}.json.gz":
        raise ValueError(f"archive path and accession disagree: {path}")
    filing_date = date.fromisoformat(doc["filing_date"])
    if (filed_since and filing_date < filed_since) or (filed_before and filing_date >= filed_before):
        return None
    return load_filing(db, doc, hashlib.sha256(raw).hexdigest())


def load_issuer_observations(db, path):
    items = json.loads(path.read_text())
    if isinstance(items, dict):
        items = items["records"] if items.get("collection") == "security_issuer_observations" else items["security_issuer_observations"]
    observations = {}
    for row in items:
        sid, issuer = row["security_id"], row["entity_id"]
        if not sid.startswith("cusip:") or not cusip_valid(sid[6:]):
            raise ValueError("invalid security identity master observation")
        if not issuer.startswith("cik:") or cik_id(issuer[4:]) != issuer:
            raise ValueError("invalid issuer identity master observation")
        key = (sid, issuer, row["observed_on"], row["source"])
        status = row["resolution_status"]
        if key in observations and observations[key] != status:
            raise ValueError("conflicting issuer observation status")
        observations[key] = status
    db.execute("BEGIN TRANSACTION")
    try:
        insert_rows(db, "securities", sorted({(key[0],) for key in observations}), True)
        insert_rows(db, "entities", sorted({(key[1],) for key in observations}), True)
        if observations:
            db.execute("""
                INSERT INTO issuer_observations
                SELECT unnest(?), unnest(?), unnest(?), unnest(?), unnest(?)
                ON CONFLICT DO UPDATE SET resolution_status = excluded.resolution_status
            """, [list(column) for column in zip(*(key + (status,) for key, status in observations.items()))])
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


LEGACY_SNAPSHOT_TABLES = (
    "entities", "entity_observations", "funds", "securities", "issuer_observations",
    "filings", "firm_holdings", "fund_holdings", "ownership_revision_status",
)
SNAPSHOT_TABLES = (*LEGACY_SNAPSHOT_TABLES, "filing_date_evidence")
# Export by logical key. DuckDB may insert or scan the same rows in a different physical order.
SNAPSHOT_SORT_KEYS = {
    "entities": "entity_id",
    "entity_observations": "entity_id, accession, role",
    "funds": "fund_id",
    "securities": "security_id",
    "issuer_observations": "security_id, issuer_id, observed_on, source",
    "filings": "accession",
    "firm_holdings": "accession, source_row",
    "fund_holdings": "accession, source_row",
    "ownership_revision_status": "accession",
    "filing_date_evidence": "accession",
}


def export_snapshot(db, directory):
    """Publish the complete immutable snapshot in a single directory rename."""
    if directory.exists() or directory.is_symlink():
        raise FileExistsError(f"snapshot already exists: {directory}")
    with TemporaryDirectory(prefix=".ownership-snapshot-", dir=directory.parent) as temporary:
        pending = Path(temporary)
        manifest = {"schema_version": 2, "tables": {}}
        db.execute("BEGIN TRANSACTION")
        try:
            for table in SNAPSHOT_TABLES:
                path = pending / (table + ".parquet")
                order = SNAPSHOT_SORT_KEYS[table]
                db.execute(f"COPY (SELECT * FROM {table} ORDER BY {order}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
                           [str(path)])
                expected = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                actual = db.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
                if actual != expected:
                    raise ValueError(f"snapshot count mismatch for {table}")
                with path.open("rb") as source:
                    digest = hashlib.file_digest(source, "sha256").hexdigest()
                manifest["tables"][table] = {"rows": actual, "bytes": path.stat().st_size, "sha256": digest}
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
        (pending / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        # A concurrent publisher can win, but rename cannot replace its completed directory.
        pending.rename(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("archive", type=Path, nargs="+")
    parser.add_argument("--filed-since", type=date.fromisoformat)
    parser.add_argument("--filed-before", type=date.fromisoformat)
    parser.add_argument("--issuer-observations", type=Path)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    if args.filed_since and args.filed_before and args.filed_since >= args.filed_before:
        parser.error("--filed-since must precede --filed-before")
    with open_store(args.database) as db:
        if args.issuer_observations:
            load_issuer_observations(db, args.issuer_observations)
        counts = {"inserted": 0, "unchanged": 0, "outside_window": 0}
        for path in args.archive:
            result = load_archive(db, path, args.filed_since, args.filed_before)
            counts[{True: "inserted", False: "unchanged", None: "outside_window"}[result]] += 1
        if args.snapshot:
            export_snapshot(db, args.snapshot)
        print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
