#!/usr/bin/env python3
"""Materialize review-only, bounded public ownership payloads from one shadow store."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ownership_store import candidate_digest, open_store


ISSUERS = {
    "AAPL": ("Apple Inc.", "037833100", "cik:0000320193"),
    "KDP": ("Keurig Dr Pepper Inc.", "49271V100", "cik:0001418135"),
    "NVDA": ("NVIDIA Corporation", "67066G104", "cik:0001045810"),
}
MAX_LIMIT = 250
SEC_PATH = r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[A-Za-z0-9._/-]+"


def validate_checkpoint(db, audit):
    if (
        audit.get("schema_version") != 2 or not audit.get("verify_only") or audit.get("failures")
        or audit.get("sample_per_form") is not None
        or not re.fullmatch(r"[0-9a-f]{40}", str(audit.get("source_commit")))
        or not re.fullmatch(r"[1-9][0-9]{3}Q[1-4]", str(audit.get("quarter")))
    ):
        raise ValueError("a complete, read-only audit of the pinned checkpoint is required")
    quarantined = len(audit.get("identity_quarantine", ()))
    if audit["source_coverage"].get("identity_quarantined", 0) != quarantined:
        raise ValueError("identity quarantine count differs from the audit evidence")
    expected = audit["source_coverage"]["normalized_document_listed"] - quarantined
    if expected < 1 or audit["results"]["reconciled"] != expected:
        raise ValueError("not all listed normalized accessions were reconciled")
    digest = audit.get("database_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or candidate_digest(db) != digest:
        raise ValueError("candidate database checksum differs from the complete audit")
    year, quarter = int(audit["quarter"][:4]), int(audit["quarter"][-1])
    start = date(year, quarter * 3 - 2, 1)
    end = date(year, quarter * 3 + 1, 1) if quarter < 4 else date(year + 1, 1, 1)
    rows = db.execute("""
        SELECT family, count(*), sum(source_position_count)
        FROM filings WHERE filing_date >= ? AND filing_date < ?
        GROUP BY family ORDER BY family
    """, [start, end]).fetchall()
    observed = {family: (count, positions) for family, count, positions in rows}
    if sum(count for count, _ in observed.values()) != expected:
        raise ValueError("candidate accession count differs from audited checkpoint")
    if (
        observed.get("firm", (0, 0))[1] != audit["results"].get("13f_rows", 0)
        or observed.get("fund", (0, 0))[1] != audit["results"].get("funds_rows", 0)
    ):
        raise ValueError("candidate position counts differ from audited checkpoint")


def build_payload(db, ticker, period, as_of, limit, source_commit):
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    company, cusip, issuer = ISSUERS[ticker]
    security = "cusip:" + cusip
    mapped = db.execute("""
        SELECT DISTINCT issuer_id, resolution_status
        FROM issuer_observations WHERE security_id = ? AND observed_on <= ?
    """, [security, as_of]).fetchall()
    if set(mapped) != {(issuer, "observed_mapping_only")}:
        raise ValueError(f"unresolved security-to-issuer mapping for {ticker}")
    query = db.execute("""
        WITH firm_share_lines AS (
            SELECT h.manager_id, e.reported_name, h.quantity, h.value_usd,
                   h.accession, h.source_row, f.filing_date, f.source_url,
                   count(*) OVER (PARTITION BY h.manager_id) AS lines
            FROM effective_firm_holdings h JOIN filings f USING (accession)
            LEFT JOIN entity_observations e
                ON e.entity_id = h.manager_id AND e.accession = h.accession
                AND e.role = '13f_manager'
            WHERE h.security_id = ? AND h.report_date = ?
              AND h.quantity_unit = 'SH' AND h.option_side IS NULL
        ), eligible AS (
            SELECT *, count(*) OVER () AS eligible_total
            FROM firm_share_lines WHERE lines = 1 AND reported_name IS NOT NULL AND trim(reported_name) <> ''
              AND quantity > 0 AND quantity = trunc(quantity) AND value_usd >= 0
              AND regexp_full_match(source_url, ?)
        )
        SELECT manager_id, reported_name, quantity, value_usd, accession,
               source_row, filing_date, source_url, eligible_total
        FROM eligible ORDER BY value_usd DESC, manager_id LIMIT ?
    """, [security, period, SEC_PATH, limit]).fetchall()
    eligible = query[0][-1] if query else 0
    safe_integer = 2 ** 53 - 1
    if any(sum(row[column] for row in query) > safe_integer for column in (2, 3)):
        raise ValueError("legacy browser totals exceed its safe integer range")
    positions = [{
        "institution": name, "manager_cik": manager[4:], "shares": str(int(shares)),
        "value_usd": format(value, "f"), "period": period.isoformat(),
        "filed_at": filed.isoformat(), "source_url": source, "accession": accession,
        "source_row": source_row,
    } for manager, name, shares, value, accession, source_row, filed, source, _ in query]
    return {
        "ticker": ticker, "company": company, "cusip": cusip, "period": period.isoformat(),
        "updated_at": as_of.isoformat(), "coverage": "Bounded stage · reported firm holdings",
        "note": (f"Showing {len(positions)} of {eligible} eligible managers from the audited checkpoint and its recovered amendment baselines. "
                 "Totals and concentration describe the displayed subset. Options, non-share units, "
                 "unresolved amendment chains and managers with multiple qualifying source rows are excluded. "
                 "Fund filings remain separate. No ownership percentages are estimated."),
        "positions": positions, "eligible_managers": eligible,
        "source_commit": source_commit,
    }


def stage(db, audit, page, directory, period, as_of, limit, *, page_sha256):
    validate_checkpoint(db, audit)
    latest = db.execute("SELECT max(filing_date) FROM filings").fetchone()[0]
    if latest is None or not period <= latest <= as_of:
        raise ValueError("dates must include the candidate checkpoint and the requested reporting period")
    if not page.is_file() or page.name != "index.html" or not page.stat().st_size:
        raise ValueError("a pinned ownership index.html is required")
    html = page.read_bytes()
    if hashlib.sha256(html).hexdigest() != page_sha256:
        raise ValueError("ownership index.html checksum differs from the reviewed page")
    payloads = {
        ticker: build_payload(db, ticker, period, as_of, limit, audit["source_commit"])
        for ticker in ISSUERS
    }
    quarantined = len(audit.get("identity_quarantine", ()))
    if quarantined:
        for payload in payloads.values():
            payload["note"] += f" Fund filings withheld for unresolved identity: {quarantined}."
    if any(not payload["positions"] for payload in payloads.values()):
        raise ValueError("one or more required issuer stages have no eligible holdings")
    hashes = {}
    if directory.exists() or directory.is_symlink():
        raise FileExistsError(directory)
    with TemporaryDirectory(prefix=".ownership-stage-", dir=directory.parent) as temporary:
        staged = Path(temporary) / "stage"
        root = staged / "CapitalSignal/ownership"
        (root / "data").mkdir(parents=True)
        (root / "index.html").write_bytes(html)
        for ticker, payload in payloads.items():
            data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
            (root / f"data/{ticker}.json").write_bytes(data)
            hashes[ticker] = {"rows": len(payload["positions"]), "sha256": hashlib.sha256(data).hexdigest()}
        staged.rename(directory)
    return hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("page", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--page-sha256", required=True)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    audit = json.loads(args.audit.read_text())
    with open_store(args.database, read_only=True) as db:
        print(json.dumps(stage(db, audit, args.page, args.directory, args.period, args.as_of, args.limit,
                               page_sha256=args.page_sha256),
                         sort_keys=True))


if __name__ == "__main__":
    main()
