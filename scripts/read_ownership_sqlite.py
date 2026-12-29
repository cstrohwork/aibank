"""Read one finalized, approved firm or fund ownership SQLite checkpoint."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from contextlib import closing, contextmanager
import json
import re
import sqlite3

from switch_ownership_checkpoint import file_version, pinned_checkpoint, verify_sqlite_path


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

    @contextmanager
    def open(self):
        try:
            self.active.readlink()
            path = self.active.resolve(strict=True)
            version = file_version(path.lstat())
            verify_sqlite_path(path, version)
            if self.verified is None or self.verified[:2] != (path, version):
                with pinned_checkpoint(path, self.domain) as (digest, observed):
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


def read_sqlite_page(db, domain, scope, period, limit, digest, after=None):
    field, value = scope
    other, index = ("reporter_id", "by_security") if field == "security_id" else ("security_id", "by_reporter")
    order = f"{other}, accession, source_row"
    boundary = f"AND ({order}) > (?, ?, ?)" if after else ""
    rows = db.execute(f"""
        SELECT security_id, issuer_name, reporter_id, reporter_name, shares,
               value_usd, accession, source_row, filing_date, source_url, report_period,
               NULL, NULL, NULL, NULL
        FROM positions INDEXED BY {index}
        WHERE {field} = ? AND report_period = ? {boundary}
        ORDER BY {order} LIMIT ?
    """, (value, period, *(after or ()), limit + 1)).fetchall()
    if any(not isinstance(row[2], str) or not re.fullmatch(REPORTERS[domain], row[2]) for row in rows):
        raise OSError("checkpoint contains a reporter from a different domain")
    output = [dict(zip(POSITION_COLUMNS, row)) for row in rows[:limit]]
    token = None
    if len(rows) > limit:
        last = output[-1]
        token = urlsafe_b64encode(json.dumps([domain, digest, *scope, period, last[other],
                                             last["accession"], last["source_row"]],
                                            separators=(",", ":")).encode()).decode().rstrip("=")
    return output, token
