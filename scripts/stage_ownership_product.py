#!/usr/bin/env python3
"""Materialize review-only, bounded public ownership payloads from one shadow store."""
import argparse
from datetime import date
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from audit_ownership_allocations import effective_lines
from ownership_change_pages import change_files
from ownership_denominators import context_from_checkpoint, reported_ownership_pct
from ownership_reporting_context import reporting_context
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


def validate_carried_allocations(report, audit):
    origin, current = report["source_commit"], audit["source_commit"]
    if origin != audit.get("evidence_source_commit") or any(
        not re.fullmatch(r"[0-9a-f]{40}", ref) for ref in (origin, current)
    ) or subprocess.run(["git", "merge-base", "--is-ancestor", origin, current], check=False).returncode:
        raise ValueError("prior allocation evidence does not belong to the audited archive lineage")
    archive = json.loads(gzip.decompress(subprocess.check_output(
        ["git", "show", f"{current}:CapitalSignal/data/history/archive_state.json.gz"],
    )))
    for group in report["groups"]:
        accession = group["accession"]
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
            raise ValueError("invalid accession in prior allocation evidence")
        if archive.get(accession, {}).get("sha256") != group["raw_sha256"]:
            raise ValueError(f"raw source differs for prior allocation {accession}")
        path = f"CapitalSignal/data/history/normalized/13f/{accession}.json.gz"
        blobs = [
            subprocess.check_output(["git", "rev-parse", "--verify", f"{ref}:{path}"], text=True).strip()
            for ref in (origin, current)
        ]
        if blobs[0] != blobs[1]:
            raise ValueError(f"normalized source differs for prior allocation {accession}")


def allocation_groups(raw, digest, audit, period, *, carry_reviewed=False):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("allocation audit checksum differs")
    report = json.loads(raw)
    if report["schema_version"] != 1 or report["report_date"] != period.isoformat():
        raise ValueError("allocation audit differs from staged checkpoint or reporting period")
    if (report["source_commit"], report["candidate_sha256"]) != (audit["source_commit"], audit["database_sha256"]):
        if not carry_reviewed:
            raise ValueError("allocation audit differs from staged checkpoint or reporting period")
        validate_carried_allocations(report, audit)
    groups = {}
    for group in report["groups"]:
        key = group["cusip"], group["manager_cik"]
        if key in groups:
            raise ValueError("duplicate certified manager allocation")
        groups[key] = group
    return groups


def consolidate(db, group, period):
    observed = effective_lines(db, group["manager_cik"], group["cusip"], period)
    expected = group["lines"]
    if len(observed) != len(expected) or len(expected) < 2 or len({
        (r["discretion"], tuple(r["other_manager_ids"])) for r in expected
    }) != len(expected):
        raise ValueError("certified allocation does not identify distinct effective share lines")
    for row, proof in zip(observed, expected):
        if (
            (row[0], row[1], row[2], row[3], row[4]) !=
            (group["accession"], proof["source_row"], Decimal(proof["shares"]),
             Decimal(proof["value_usd"]), group["normalized_sha256"])
            or row[2] <= 0 or row[2] != row[2].to_integral_value() or row[3] < 0
        ):
            raise ValueError("certified allocation differs from effective positions")
    accession, _, _, _, _, url, filed, name = observed[0]
    if not name or not name.strip() or not re.fullmatch(SEC_PATH, url):
        raise ValueError("certified allocation lacks a verified manager name or SEC URL")
    return {
        "institution": name, "manager_cik": group["manager_cik"],
        "shares": str(sum(int(r[2]) for r in observed)),
        "value_usd": format(sum(r[3] for r in observed), "f"),
        "period": period.isoformat(), "filed_at": filed.isoformat(), "source_url": url,
        "accession": accession, "source_rows": [r[1] for r in observed],
    }


def issuer_security(db, ticker, as_of):
    company, cusip, issuer = ISSUERS[ticker]
    security = "cusip:" + cusip
    mapped = db.execute("""
        SELECT DISTINCT issuer_id, resolution_status
        FROM issuer_observations WHERE security_id = ? AND observed_on <= ?
    """, [security, as_of]).fetchall()
    if set(mapped) != {(issuer, "observed_mapping_only")}:
        raise ValueError(f"unresolved security-to-issuer mapping for {ticker}")
    return company, cusip, security


def build_payload(db, ticker, period, as_of, limit, source_commit, *, groups=None, collect_all=False):
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    company, cusip, security = issuer_security(db, ticker, as_of)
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
    """, [security, period, SEC_PATH, None if collect_all else limit]).fetchall()
    eligible = query[0][-1] if query else 0
    positions = [{
        "institution": name, "manager_cik": manager[4:], "shares": str(int(shares)),
        "value_usd": format(value, "f"), "period": period.isoformat(),
        "filed_at": filed.isoformat(), "source_url": source, "accession": accession,
        "source_row": source_row,
    } for manager, name, shares, value, accession, source_row, filed, source, _ in query]
    if groups:
        extra = [consolidate(db, group, period) for (security, _), group in groups.items() if security == cusip]
        eligible += len(extra)
        positions = sorted(positions + extra, key=lambda row: (-Decimal(row["value_usd"]), row["manager_cik"]))
    if not collect_all:
        positions = positions[:limit]
    safe_integer = 2 ** 53 - 1
    if any(sum(Decimal(row[column]) for row in positions) > safe_integer for column in ("shares", "value_usd")):
        raise ValueError("legacy browser totals exceed its safe integer range")
    return {
        "ticker": ticker, "company": company, "cusip": cusip, "period": period.isoformat(),
        "updated_at": as_of.isoformat(), "coverage": "Bounded stage · reported firm holdings",
        "note": (f"Showing {len(positions)} of {eligible} eligible managers from the audited checkpoint and its recovered amendment baselines. "
                 "Totals and concentration describe the displayed subset. Options, non-share units, "
                 "unresolved amendment chains, and uncertified multi-line manager positions are excluded. "
                 "Fund filings remain separate. No ownership percentages are estimated."),
        "positions": positions, "eligible_managers": eligible,
        "source_commit": source_commit,
    }


def build_fund_payload(db, ticker, period, as_of, source_commit):
    _, cusip, security = issuer_security(db, ticker, as_of)
    result = db.execute("""
        WITH observed AS (
            SELECT h.fund_id, e.reported_name, f.registrant_id, h.quantity, h.value_usd,
                   h.denomination_currency, h.accession, h.source_row, f.filing_date, f.source_url,
                   count(*) OVER (PARTITION BY h.fund_id) AS lines
            FROM effective_fund_holdings h
            JOIN filings f USING (accession)
            LEFT JOIN entity_observations e
                ON e.accession = h.accession AND e.entity_id = h.fund_id AND e.role = 'fund'
            WHERE h.security_id = ? AND h.report_date = ?
              AND h.asset_category = 'EC' AND h.quantity_unit = 'NS'
        )
        SELECT *
        FROM observed ORDER BY value_usd DESC, fund_id, accession, source_row
    """, [security, period]).fetchall()
    positions = []
    multiple = set()
    unverified = 0
    for fund, name, registrant, shares, value, currency, accession, ordinal, filed, url, count in result:
        if count > 1:
            multiple.add(fund)
        elif not re.fullmatch(SEC_PATH, url):
            unverified += 1
        else:
            positions.append({
                "fund_id": fund, "fund_name": name or None, "registrant_id": registrant,
                "cusip": cusip, "shares": format(shares, "f") if shares is not None else None,
                "value_usd": format(value, "f"), "denomination_currency": currency,
                "filed_at": filed.isoformat(), "source_url": url, "accession": accession, "source_row": ordinal,
            })
    return {
        "ticker": ticker, "period": period.isoformat(), "source_commit": source_commit,
        "lane": "fund", "eligible_funds": len(positions), "positions": positions,
        "coverage": {
            "scope": "Effective N-PORT equity share balances with an observed CUSIP",
            "multiple_lines_excluded": len(multiple), "unverified_links_excluded": unverified,
            "quantity_unavailable": sum(row["shares"] is None for row in positions),
        },
    }


def write_ranked_pages(directory, payload, page_size, candidate_sha256):
    directory.mkdir(parents=True)
    total = len(payload["positions"])
    fund_metadata = {}
    if payload.get("lane") == "fund":
        fund_metadata = {"lane": "fund", "coverage": payload["coverage"]}
    total_field = "eligible_funds" if fund_metadata else "eligible_managers"
    files = {}
    for offset in range(0, total, page_size):
        number = offset // page_size + 1
        rows = payload["positions"][offset:offset + page_size]
        page = {
            "ticker": payload["ticker"], "report_date": payload["period"], "source_commit": payload["source_commit"],
            "candidate_sha256": candidate_sha256,
            "page": number, "first_rank": offset + 1, "last_rank": offset + len(rows), total_field: total,
            "positions": rows,
            **fund_metadata,
        }
        path = f"{number:04}.json"
        contents = (json.dumps(page, ensure_ascii=False, indent=2) + "\n").encode()
        (directory / path).write_bytes(contents)
        files[path] = {"rows": len(rows), "sha256": hashlib.sha256(contents).hexdigest()}
    (directory / "index.json").write_text(json.dumps({
        "ticker": payload["ticker"], "report_date": payload["period"], "source_commit": payload["source_commit"],
        "candidate_sha256": candidate_sha256,
        total_field: total, "page_size": page_size, "pages": files, **fund_metadata,
    }, sort_keys=True) + "\n")
    return len(files)


def stage(db, audit, page, directory, period, as_of, limit, *,
          page_sha256, groups=None, ranked_pages=False, fund_pages=False, prior_period=None, share_context=None,
          filing_context=False):
    validate_checkpoint(db, audit)
    latest = db.execute("SELECT max(filing_date) FROM filings").fetchone()[0]
    if latest is None or not period <= latest <= as_of:
        raise ValueError("dates must include the candidate checkpoint and the requested reporting period")
    if prior_period is not None and prior_period >= period:
        raise ValueError("the comparison period must be earlier than the requested reporting period")
    if not page.is_file() or page.name != "index.html" or not page.stat().st_size:
        raise ValueError("a pinned ownership index.html is required")
    html = page.read_bytes()
    if hashlib.sha256(html).hexdigest() != page_sha256:
        raise ValueError("ownership index.html checksum differs from the reviewed page")
    payloads = {
        ticker: build_payload(db, ticker, period, as_of, limit, audit["source_commit"],
                              groups=groups, collect_all=ranked_pages)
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
        accessions = set()
        for ticker, payload in payloads.items():
            top = payload
            if ranked_pages:
                count = write_ranked_pages(root / "data/pages" / ticker, payload, limit, audit["database_sha256"])
                top = {**payload, "positions": payload["positions"][:limit]}
                top["note"] = top["note"].replace(f"Showing {len(payload['positions'])} of ",
                                                 f"Showing {len(top['positions'])} of ", 1)
            data = (json.dumps(top, ensure_ascii=False, indent=2) + "\n").encode()
            (root / f"data/{ticker}.json").write_bytes(data)
            hashes[ticker] = {"rows": len(top["positions"]), "sha256": hashlib.sha256(data).hexdigest()}
            if filing_context:
                accessions.update(row["accession"] for row in top["positions"])
            if ranked_pages:
                hashes[ticker]["ranked_pages"] = count
            if fund_pages:
                funds = build_fund_payload(db, ticker, period, as_of, audit["source_commit"])
                funds["coverage"]["identity_quarantined"] = quarantined
                hashes[ticker]["fund_pages"] = write_ranked_pages(
                    root / "data/funds" / ticker, funds, limit, audit["database_sha256"],
                )
                hashes[ticker]["eligible_funds"] = funds["eligible_funds"]
                if filing_context:
                    accessions.update(row["accession"] for row in funds["positions"][:limit])
            if prior_period is not None:
                hashes[ticker]["position_change_pages"] = {}
                for lane in ("firm", "fund"):
                    change = root / "data/changes" / lane / ticker
                    change.mkdir(parents=True)
                    pages = 0
                    for name, contents in change_files(db, ticker, ISSUERS[ticker][1], lane, period, prior_period,
                                                       limit, audit):
                        (change / name).write_bytes(contents)
                        pages += int(name != "index.json")
                    hashes[ticker]["position_change_pages"][lane] = pages
            if share_context is not None:
                context = root / "data/denominators"
                context.mkdir(exist_ok=True)
                evidence = dict(share_context[ticker])
                verified = evidence["verified_denominator"]
                if verified:
                    evidence["firm_first_page"] = [
                        {"manager_cik": row["manager_cik"], "accession": row["accession"],
                         "reported_pct_outstanding": reported_ownership_pct(row["shares"], verified)}
                        for row in top["positions"]
                    ]
                    if fund_pages:
                        evidence["fund_first_page"] = [
                            {"fund_id": row["fund_id"], "accession": row["accession"],
                             "reported_pct_outstanding": reported_ownership_pct(row["shares"], verified)}
                            for row in funds["positions"][:limit]
                        ]
                content = (json.dumps(evidence, indent=2, sort_keys=True) + "\n").encode()
                (context / f"{ticker}.json").write_bytes(content)
                hashes[ticker]["denominator_sha256"] = hashlib.sha256(content).hexdigest()
        if filing_context:
            context = reporting_context(db, audit["source_commit"], accessions)
            content = (json.dumps(context, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
            (root / "data/filing-context.json").write_bytes(content)
            hashes["filing_context"] = {"filings": len(accessions), "sha256": hashlib.sha256(content).hexdigest()}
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
    parser.add_argument("--allocation-audit", type=Path)
    parser.add_argument("--allocation-audit-sha256")
    parser.add_argument("--carry-reviewed-allocations", action="store_true")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--ranked-pages", action="store_true")
    parser.add_argument("--fund-pages", action="store_true")
    parser.add_argument("--prior-period", type=date.fromisoformat)
    parser.add_argument("--filing-context", action="store_true")
    parser.add_argument("--issuer-facts-ref", help="pinned Git ref for optional SEC issuer share-facts context")
    parser.add_argument("--share-class-evidence", type=Path)
    parser.add_argument("--share-class-evidence-sha256")
    args = parser.parse_args()
    audit = json.loads(args.audit.read_text())
    if bool(args.allocation_audit) != bool(args.allocation_audit_sha256):
        parser.error("provide both the allocation audit and its SHA-256")
    if args.carry_reviewed_allocations and not args.allocation_audit:
        parser.error("--carry-reviewed-allocations requires a pinned allocation audit")
    groups = None
    if args.allocation_audit:
        groups = allocation_groups(args.allocation_audit.read_bytes(), args.allocation_audit_sha256, audit, args.period,
                                   carry_reviewed=args.carry_reviewed_allocations)
    if bool(args.share_class_evidence) != bool(args.share_class_evidence_sha256):
        parser.error("provide both the class evidence and its SHA-256")
    if args.share_class_evidence and not args.issuer_facts_ref:
        parser.error("class evidence requires --issuer-facts-ref")
    evidence = []
    if args.share_class_evidence:
        raw = args.share_class_evidence.read_bytes()
        if hashlib.sha256(raw).hexdigest() != args.share_class_evidence_sha256:
            parser.error("share-class evidence checksum differs")
        evidence = json.loads(raw)["denominators"]
    share_context = (
        context_from_checkpoint(args.issuer_facts_ref, ISSUERS, args.period, args.as_of, evidence)
        if args.issuer_facts_ref else None
    )
    with open_store(args.database, read_only=True) as db:
        print(json.dumps(stage(db, audit, args.page, args.directory, args.period, args.as_of, args.limit,
                               page_sha256=args.page_sha256, groups=groups,
                               ranked_pages=args.ranked_pages, fund_pages=args.fund_pages,
                               prior_period=args.prior_period, share_context=share_context,
                               filing_context=args.filing_context),
                         sort_keys=True))


if __name__ == "__main__":
    main()
