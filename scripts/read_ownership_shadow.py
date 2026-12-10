#!/usr/bin/env python3
"""Read a projected page from an immutable ownership shadow database."""
import argparse
import csv
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

from build_identity_master import cik_id, cusip_valid
from ownership_store import open_store


def read_page(db, family, period, *, cusip=None, reporter=None, limit=50, after=None):
    if family not in ("firm", "fund"):
        raise ValueError("unknown ownership lane")
    if not 1 <= limit <= 250:
        raise ValueError("page size must be 1 to 250")
    if cusip is None and reporter is None:
        raise ValueError("a security or reporting entity is required")
    if cusip is not None and (not cusip_valid(cusip) or cusip == "000000000"):
        raise ValueError("a verified CUSIP is required")
    if reporter is not None:
        valid = (reporter.startswith("cik:") and cik_id(reporter[4:]) == reporter if family == "firm"
                 else re.fullmatch(r"(?:series:S[0-9]{9}|fund:lei:[A-Z0-9]{20}|fund:registrant:[0-9]{10})", reporter))
        if not valid:
            raise ValueError("reporter identifier is invalid for this lane")
    if after is not None and not (
        re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", after[0]) and after[1] > 0
    ):
        raise ValueError("invalid page cursor")

    table = "effective_firm_holdings" if family == "firm" else "effective_fund_holdings"
    entity_column = "manager_id" if family == "firm" else "fund_id"
    role = "13f_manager" if family == "firm" else "fund"
    instrument, option = ("h.reported_class", "h.option_side") if family == "firm" else ("h.asset_category", "NULL")
    conditions = ["h.report_date = ?"]
    params = [role, period]
    if cusip is not None:
        conditions.append("h.security_id = ?")
        params.append("cusip:" + cusip)
    if reporter is not None:
        conditions.append(f"h.{entity_column} = ?")
        params.append(reporter)
    if after is not None:
        conditions.append("(h.accession, h.source_row) > (?, ?)")
        params.extend(after)
    query = db.execute(f"""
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
        ORDER BY h.accession, h.source_row
        LIMIT ?
    """, params + [limit + 1])
    columns = [column[0] for column in query.description]
    data = query.fetchall()
    rows = [dict(zip(columns, row)) for row in data[:limit]]
    next_cursor = [rows[-1]["accession"], rows[-1]["source_row"]] if len(data) > limit else None
    return columns, rows, next_cursor


def csv_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, str) and value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("family", choices=("firm", "fund"))
    parser.add_argument("report_date", type=date.fromisoformat)
    parser.add_argument("--cusip", type=str.upper)
    parser.add_argument("--reporter")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--after", nargs=2, metavar=("ACCESSION", "ROW"))
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    args = parser.parse_args()
    try:
        after = (args.after[0], int(args.after[1])) if args.after else None
        with open_store(args.database, read_only=True) as db:
            columns, rows, cursor = read_page(
                db, args.family, args.report_date, cusip=args.cusip, reporter=args.reporter,
                limit=args.limit, after=after,
            )
    except ValueError as exc:
        parser.error(str(exc))
    if args.format == "csv":
        writer = csv.writer(sys.stdout)
        writer.writerow(columns)
        writer.writerows([csv_value(row[column]) for column in columns] for row in rows)
        if cursor:
            print(f"Next page: --after {cursor[0]} {cursor[1]}", file=sys.stderr)
    else:
        def encode(value):
            if isinstance(value, Decimal):
                return format(value, "f")
            return value.isoformat()

        print(json.dumps({"family": args.family, "report_date": args.report_date,
                          "positions": rows, "next": cursor}, default=encode))


if __name__ == "__main__":
    main()
