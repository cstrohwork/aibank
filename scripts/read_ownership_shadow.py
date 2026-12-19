#!/usr/bin/env python3
"""Read a projected page from an immutable ownership shadow database."""
import argparse
import csv
from datetime import date
from decimal import Decimal, localcontext
import json
from pathlib import Path
import re
import sys

from build_identity_master import cik_id, cusip_valid
from ownership_store import candidate_digest, open_store, revision_query
from verify_ownership_snapshot import open_snapshot_reader


def valid_reporter(family, reporter):
    if family == "firm":
        return reporter.startswith("cik:") and cik_id(reporter[4:]) == reporter
    return bool(re.fullmatch(r"(?:series:S[0-9]{9}|fund:lei:[A-Z0-9]{20}|fund:registrant:[0-9]{10})", reporter))


def read_page(db, family, period, *, cusip=None, reporter=None, limit=50, after=None, from_period=None,
              filed_through=None):
    if family not in ("firm", "fund"):
        raise ValueError("unknown ownership lane")
    if filed_through is not None and family != "firm":
        raise ValueError("filing-date cutoff is supported for 13F only; fund public availability requires separate evidence")
    if not 1 <= limit <= 250:
        raise ValueError("page size must be 1 to 250")
    if cusip is None and reporter is None:
        raise ValueError("a security or reporting entity is required")
    if cusip is not None and (not cusip_valid(cusip) or cusip == "000000000"):
        raise ValueError("a verified CUSIP is required")
    if reporter is not None and not valid_reporter(family, reporter):
        raise ValueError("reporter identifier is invalid for this lane")
    historical = from_period is not None
    if historical and (from_period > period or cusip is None or reporter is None):
        raise ValueError("history requires a CUSIP, reporter and a valid reporting period range")
    if after is not None:
        if len(after) != (3 if historical else 2) or not (
            re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", after[-2]) and after[-1] > 0
        ):
            raise ValueError("invalid page cursor")
        if historical and not from_period <= after[0] <= period:
            raise ValueError("history cursor falls outside the reporting period range")

    table = "effective_firm_holdings" if family == "firm" else "effective_fund_holdings"
    entity_column = "manager_id" if family == "firm" else "fund_id"
    role = "13f_manager" if family == "firm" else "fund"
    instrument, option = ("h.reported_class", "h.option_side") if family == "firm" else ("h.asset_category", "NULL")
    if historical:
        conditions = ["h.report_date BETWEEN ? AND ?"]
        params = [role, from_period, period]
        order = "h.report_date, h.accession, h.source_row"
    else:
        conditions = ["h.report_date = ?"]
        params = [role, period]
        order = "h.accession, h.source_row"
    if cusip is not None:
        conditions.append("h.security_id = ?")
        params.append("cusip:" + cusip)
    if reporter is not None:
        conditions.append(f"h.{entity_column} = ?")
        params.append(reporter)
    if after is not None:
        marks = "?, ?, ?" if historical else "?, ?"
        conditions.append(f"({order}) > ({marks})")
        params.extend(after)
    prefix = ""
    if filed_through is not None:
        prefix = f"""
            WITH filing_revisions AS ({revision_query(filed_through=True)}), cutoff_holdings AS (
                SELECT r.reporter_id AS manager_id, r.report_date, h.*
                FROM firm_holdings h JOIN filing_revisions r USING (accession)
                WHERE r.status = 'effective'
            )
        """
        params = [filed_through, from_period or period, period, reporter, reporter] + params
        table = "cutoff_holdings"
    query = db.execute(f"""
        {prefix}
        SELECT h.{entity_column} AS reporter_id, e.reported_name AS reporter_name,
               h.security_id, h.reported_issuer, {instrument} AS reported_instrument,
               {option} AS option_side,
               h.quantity, h.quantity_unit, h.value_usd, h.report_date,
               f.filing_date, h.accession, h.source_row, f.source_url
        FROM {table} h
        JOIN filings f USING (accession)
        LEFT JOIN entity_observations e
           ON e.entity_id = h.{entity_column} AND e.accession = h.accession AND e.role = ?
        WHERE {" AND ".join(conditions)}
        ORDER BY {order}
        LIMIT ?
    """, params + [limit + 1])
    columns = [column[0] for column in query.description]
    data = query.fetchall()
    rows = [dict(zip(columns, row)) for row in data[:limit]]
    next_cursor = [rows[-1]["accession"], rows[-1]["source_row"]] if len(data) > limit else None
    if historical and next_cursor:
        next_cursor.insert(0, rows[-1]["report_date"])
    return columns, rows, next_cursor


def read_position_changes(db, family, period, prior_period, *, cusip, limit=50, after_reporter=None):
    if family not in ("firm", "fund") or not 1 <= limit <= 250:
        raise ValueError("provide a valid ownership lane and page size")
    if prior_period >= period or not cusip or not cusip_valid(cusip) or cusip == "000000000":
        raise ValueError("provide a verified CUSIP and an earlier comparison period")
    if after_reporter is not None and not valid_reporter(family, after_reporter):
        raise ValueError("comparison cursor is invalid for this lane")

    table = "effective_firm_holdings" if family == "firm" else "effective_fund_holdings"
    if family == "firm":
        reporter, role = "manager_id", "13f_manager"
        scope = "h.quantity_unit = 'SH' AND h.option_side IS NULL"
    else:
        reporter, role = "fund_id", "fund"
        scope = "h.quantity_unit = 'NS' AND h.asset_category = 'EC'"
    query = db.execute(f"""
        WITH reports AS (
            SELECT h.{reporter} AS reporter_id, h.report_date, count(*) AS lines,
                   CASE WHEN count(*) = 1 THEN min(e.reported_name) END AS reporter_name,
                   CASE WHEN count(*) = 1 THEN min(h.quantity) END AS shares,
                   CASE WHEN count(*) = 1 THEN min(h.value_usd) END AS value_usd,
                   CASE WHEN count(*) = 1 THEN min(f.filing_date) END AS filed,
                   CASE WHEN count(*) = 1 THEN min(f.source_url) END AS source,
                   CASE WHEN count(*) = 1 THEN min(h.accession) END AS accession,
                   CASE WHEN count(*) = 1 THEN min(h.source_row) END AS source_row
            FROM {table} h
            JOIN filings f USING (accession)
            LEFT JOIN entity_observations e ON e.accession = h.accession
                AND e.entity_id = h.{reporter} AND e.role = ?
            WHERE h.security_id = ? AND h.report_date IN (?, ?) AND h.{reporter} > ? AND {scope}
            GROUP BY h.{reporter}, h.report_date
        ), current_period AS (
            SELECT * FROM reports WHERE report_date = ?
        ), previous_period AS (
            SELECT * FROM reports WHERE report_date = ?
        )
        SELECT reporter_id, coalesce(c.reporter_name, p.reporter_name) AS reporter_name,
               CAST(? AS DATE) AS current_report_date, CAST(? AS DATE) AS prior_report_date,
               coalesce(c.lines, 0) AS current_reported_lines, coalesce(p.lines, 0) AS prior_reported_lines,
               c.shares AS current_shares, p.shares AS prior_shares,
               c.value_usd AS current_value_usd, p.value_usd AS prior_value_usd,
               c.filed AS current_filed, p.filed AS prior_filed, c.source AS current_source, p.source AS prior_source,
               c.accession AS current_accession, p.accession AS prior_accession,
               c.source_row AS current_source_row, p.source_row AS prior_source_row
        FROM current_period c FULL OUTER JOIN previous_period p USING (reporter_id)
        ORDER BY reporter_id LIMIT ?
    """, [role, "cusip:" + cusip, period, prior_period, after_reporter or "",
          period, prior_period, period, prior_period, limit + 1])
    columns = [column[0] for column in query.description]
    data = query.fetchall()
    rows = [dict(zip(columns, row)) for row in data[:limit]]
    for row in rows:
        current, prior = row["current_reported_lines"], row["prior_reported_lines"]
        row["share_change"] = None
        row["reported_value_change_usd"] = None
        if current > 1 or prior > 1:
            status = "multiple_reported_lines"
        elif not current or not prior:
            status = "prior_not_observed" if current else "current_not_observed"
        else:
            status = "paired"
            with localcontext() as ctx:
                ctx.prec = 50
                row["reported_value_change_usd"] = row["current_value_usd"] - row["prior_value_usd"]
                if row["current_shares"] is None or row["prior_shares"] is None:
                    status = "reported_shares_unavailable"
                else:
                    row["share_change"] = row["current_shares"] - row["prior_shares"]
        row["comparison_status"] = status
    cursor = rows[-1]["reporter_id"] if len(data) > limit else None
    return columns + ["share_change", "reported_value_change_usd", "comparison_status"], rows, cursor


def csv_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, str) and value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="DuckDB file or a pinned Parquet snapshot directory")
    parser.add_argument("family", choices=("firm", "fund"))
    parser.add_argument("report_date", type=date.fromisoformat)
    parser.add_argument("--cusip", type=str.upper)
    parser.add_argument("--reporter")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--after", nargs="+", metavar="CURSOR",
                        help="ACCESSION ROW, or PERIOD ACCESSION ROW when reading history")
    parser.add_argument("--from-period", type=date.fromisoformat)
    parser.add_argument("--filed-through", type=date.fromisoformat,
                        help="recompute effective 13F holdings from filings dated through this day")
    parser.add_argument("--prior-period", type=date.fromisoformat)
    parser.add_argument("--after-reporter")
    pins = parser.add_mutually_exclusive_group()
    pins.add_argument("--database-sha256", help="pin the physical candidate for a read or continuation")
    pins.add_argument("--snapshot-manifest-sha256", help="read a verified Parquet snapshot without restoring it")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    args = parser.parse_args()
    if args.prior_period and (args.reporter or args.after or args.from_period or args.filed_through or not args.cusip):
        parser.error("--prior-period requires --cusip and uses --after-reporter for pagination")
    if args.after_reporter and not args.prior_period:
        parser.error("--after-reporter requires --prior-period")
    if args.database_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", args.database_sha256):
        parser.error("--database-sha256 requires a lowercase SHA-256 digest")
    if args.snapshot_manifest_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", args.snapshot_manifest_sha256):
        parser.error("--snapshot-manifest-sha256 requires a lowercase SHA-256 digest")
    try:
        after = None
        if args.after:
            if len(args.after) != (3 if args.from_period else 2):
                raise ValueError("invalid page cursor")
            position = (args.after[-2], int(args.after[-1]))
            after = (date.fromisoformat(args.after[0]), *position) if args.from_period else position
        # Resolve the serving pointer once. Opening and checking the same path
        # keeps a concurrent switch from pairing one database with another hash.
        source = args.database.resolve(strict=True)
        if args.snapshot_manifest_sha256:
            connection = open_snapshot_reader(source, args.snapshot_manifest_sha256)
        else:
            if source.is_dir():
                raise ValueError("use --snapshot-manifest-sha256 to read a snapshot directory")
            connection = open_store(source, read_only=True)
        with connection as db:
            if args.database_sha256 is not None and candidate_digest(db) != args.database_sha256:
                raise ValueError("ownership candidate changed; restart pagination on the reviewed database")
            if args.prior_period:
                columns, rows, cursor = read_position_changes(
                    db, args.family, args.report_date, args.prior_period,
                    cusip=args.cusip, limit=args.limit, after_reporter=args.after_reporter,
                )
            else:
                columns, rows, cursor = read_page(
                    db, args.family, args.report_date, cusip=args.cusip, reporter=args.reporter,
                    limit=args.limit, after=after, from_period=args.from_period, filed_through=args.filed_through,
                )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.format == "csv":
        writer = csv.writer(sys.stdout)
        writer.writerow(columns)
        writer.writerows([csv_value(row[column]) for column in columns] for row in rows)
        if cursor:
            next_option = f"--after-reporter {cursor}" if args.prior_period else "--after " + " ".join(map(str, cursor))
            if args.database_sha256:
                next_option += f" --database-sha256 {args.database_sha256}"
            if args.snapshot_manifest_sha256:
                next_option += f" --snapshot-manifest-sha256 {args.snapshot_manifest_sha256}"
            if args.filed_through:
                next_option += f" --filed-through {args.filed_through.isoformat()}"
            print(f"Next page: {next_option}", file=sys.stderr)
    else:
        def encode(value):
            if isinstance(value, Decimal):
                return format(value, "f")
            return value.isoformat()

        payload = {"family": args.family, "report_date": args.report_date, "positions": rows, "next": cursor}
        if args.database_sha256:
            payload["database_sha256"] = args.database_sha256
        if args.snapshot_manifest_sha256:
            payload["snapshot_manifest_sha256"] = args.snapshot_manifest_sha256
        if args.filed_through:
            payload.update(filed_through=args.filed_through, cutoff_basis="sec_filing_date_end_of_day")
        if args.from_period:
            payload.update(
                from_period=args.from_period, cusip=args.cusip, reporter=args.reporter,
                methodology="Observed effective filing lines by reporting period. Unobserved periods are unavailable. "
                            "Amounts and units are as reported and are not adjusted across periods.",
            )
        if args.prior_period:
            payload.update(
                prior_report_date=args.prior_period, cusip=args.cusip,
                methodology="Reported share lines from the effective filing versions. Changes require one comparable "
                            "line per reporter in each period. An unobserved line is unavailable. Values are reported USD. "
                            "Share changes are not adjusted for corporate actions.",
            )
        print(json.dumps(payload, default=encode))


if __name__ == "__main__":
    main()
