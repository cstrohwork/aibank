"""Read one finalized, approved firm or fund ownership SQLite checkpoint."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from contextlib import closing, contextmanager
import json
import re
import sqlite3

from switch_ownership_checkpoint import disclosure_verification, file_version, pinned_checkpoint, verify_sqlite_path


REPORTERS = {
    "firm": r"cik:[0-9]{10}",
    "fund": r"series:S[0-9]{9}|fund:registrant:[0-9]{10}|fund:lei:[A-Z0-9]{20}",
}
POSITION_COLUMNS = (
    "security_id", "reported_issuer", "reporter_id", "reporter_name", "quantity",
    "value_usd", "accession", "source_row", "filing_date", "source_url", "report_date",
    "native_currency", "position_first_public_filed_on", "position_latest_public_update_on",
    "sec_accepted_at",
)
SECURITY_ID = r"cusip:[0-9A-Z]{9}"
ACCESSION = r"[0-9]{10}-[0-9]{2}-[0-9]{6}"


class SQLiteOwnership:
    def __init__(self, active, domain, approved):
        self.active = active
        self.domain = domain
        self.approved = approved
        self.verified = None
        self.counted_checkpoint = None

    def readiness(self):
        """Return a physical count bound to the verified immutable checkpoint."""
        with self.open() as (db, digest, generation):
            if self.counted_checkpoint is None or self.counted_checkpoint[0] != digest:
                count, = db.execute("SELECT count(*) FROM positions INDEXED BY source_key").fetchone()
                if not count:
                    raise OSError("ownership checkpoint has no positions")
            else:
                count = self.counted_checkpoint[1]
        self.counted_checkpoint = digest, count
        return digest, generation, count

    @contextmanager
    def open(self):
        try:
            self.active.readlink()
            path = self.active.resolve(strict=True)
            version = file_version(path.lstat())
            verify_sqlite_path(path, version)
            if self.verified is None or self.verified[:2] != (path, version):
                with pinned_checkpoint(path, self.domain, verify_raw_disclosure=True) as (digest, observed):
                    if digest not in self.approved or observed != version:
                        raise OSError("unapproved or changed ownership checkpoint")
                self.verified = path, version, digest
            digest = self.verified[2]
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA query_only=ON")
                verify_sqlite_path(path, version)
                has_review = db.execute(
                    "SELECT 1 FROM pragma_table_info('generation') WHERE name='review_id'"
                ).fetchone()
                revision = "coalesce(nullif(review_id, ''), tag)" if has_review else "tag"
                meta = db.execute(f"SELECT domain, {revision}, period FROM generation LIMIT 2").fetchall()
                if len(meta) != 1 or meta[0][0] != self.domain:
                    raise OSError("ownership checkpoint domain mismatch")
                yield db, digest, meta[0]
                verify_sqlite_path(path, version)
        except ValueError:
            # Snapshot validation errors are availability failures, while page
            # validation is performed before entering this context.
            raise OSError("ownership checkpoint unavailable") from None


def query_scope(domain, cusip, reporter):
    if (cusip is None) == (reporter is None):
        raise ValueError("select a CUSIP or one domain-specific reporter")
    if cusip is not None:
        key = "cusip:" + cusip
        if not re.fullmatch(SECURITY_ID, key) or cusip == "000000000":
            raise ValueError("invalid CUSIP")
        return "security_id", key
    if not re.fullmatch(REPORTERS[domain], reporter):
        raise ValueError("invalid ownership reporter")
    return "reporter_id", reporter


class CursorCheckpointChanged(ValueError):
    """A continuation is unavailable on the selected checkpoint."""


def decode_cursor(token, scope, period, domain, digest):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,400}", token):
        raise ValueError("invalid ownership cursor")
    try:
        values = json.loads(urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    except (ValueError, UnicodeError):
        raise ValueError("invalid ownership cursor") from None
    if isinstance(values, list) and len(values) == 6 and values[:3] == [*scope, period]:
        raise CursorCheckpointChanged("older cursor requires a fresh page")
    if not isinstance(values, list) or len(values) != 8 or values[2:5] != [*scope, period]:
        raise ValueError("cursor has a different query scope")
    if values[:2] != [domain, digest]:
        raise CursorCheckpointChanged("cursor has a different checkpoint")
    part, acc, row = values[5:]
    boundary = REPORTERS[domain] if scope[0] == "security_id" else SECURITY_ID
    if not isinstance(part, str) or not re.fullmatch(boundary, part):
        raise ValueError("invalid ownership cursor boundary")
    if not isinstance(acc, str) or not re.fullmatch(ACCESSION, acc) or type(row) is not int or not 0 < row < 2**63:
        raise ValueError("invalid ownership cursor source position")
    return part, acc, row


def read_sqlite_page(db, domain, scope, period, limit, digest, after=None, *, legacy_disclosure_approved=False):
    field, value = scope
    other, index = ("reporter_id", "by_security") if field == "security_id" else ("security_id", "by_reporter")
    order = f"p.{other}, p.accession, p.source_row"
    boundary = f"AND ({order}) > (?, ?, ?)" if after else ""
    disclosure = db.execute(
        "SELECT name, type, pk FROM pragma_table_info('position_disclosure')"
    ).fetchall()
    join = ""
    clocks = "NULL, NULL, NULL"
    currency = "NULL"
    if disclosure:
        # Ordinals must use integer affinity so alternate spellings of a
        # number cannot become separate keys that join the same position.
        keys = {name: (kind.upper(), number) for name, kind, number in disclosure if number}
        if keys != {"accession": ("TEXT", 1), "source_row": ("INTEGER", 2)}:
            raise OSError("ownership disclosure is not uniquely keyed by source row")
        join = """LEFT JOIN position_disclosure AS d
                  ON d.accession = p.accession AND d.source_row = p.source_row"""
        raw, lineage = disclosure_verification(db, legacy_approved=legacy_disclosure_approved)
        dates = "d.first_public_filed_on, d.latest_public_update_on" if lineage else "NULL, NULL"
        accepted_at = "d.sec_accepted_at" if raw else "NULL"
        clocks = f"{dates}, {accepted_at}"
        columns = {name: kind.upper() for name, kind, _ in disclosure}
        if domain == "fund" and raw and "native_currency_raw_verified" in columns:
            if columns.get("native_currency") != "TEXT" or columns["native_currency_raw_verified"] != "INTEGER":
                raise OSError("ownership disclosure currency evidence has invalid types")
            currency = "CASE WHEN d.native_currency_raw_verified = 1 THEN d.native_currency END"
    rows = db.execute(f"""
        SELECT p.security_id, p.issuer_name, p.reporter_id, p.reporter_name, p.shares,
               p.value_usd, p.accession, p.source_row, p.filing_date, p.source_url, p.report_period,
               {currency}, {clocks}
        FROM positions AS p INDEXED BY {index}
        {join}
        WHERE p.{field} = ? AND p.report_period = ? {boundary}
        ORDER BY {order} LIMIT ?
    """, (value, period, *(after or ()), limit + 1)).fetchall()
    if any(not isinstance(row[2], str) or not re.fullmatch(REPORTERS[domain], row[2]) for row in rows):
        raise OSError("checkpoint contains a reporter from a different domain")
    if currency != "NULL" and any(
        row[11] is not None and (not isinstance(row[11], str) or not re.fullmatch(r"[A-Z]{3}", row[11]))
        for row in rows
    ):
        raise OSError("checkpoint contains an invalid native currency")
    output = [dict(zip(POSITION_COLUMNS, row)) for row in rows[:limit]]
    token = None
    if len(rows) > limit:
        last = output[-1]
        token = urlsafe_b64encode(json.dumps([domain, digest, *scope, period, last[other],
                                             last["accession"], last["source_row"]],
                                            separators=(",", ":")).encode()).decode().rstrip("=")
    return output, token
