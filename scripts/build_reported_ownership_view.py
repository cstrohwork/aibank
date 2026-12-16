"""Export a bounded public view from the verified #75 read-only snapshot.

Use the reviewed database branch's scripts directory on PYTHONPATH until #76
lands. Pass the expected manifest hash from the checkpoint handoff.
"""
import argparse
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from verify_ownership_snapshot import open_snapshot_reader

ISSUERS = {
    "NVDA": ("NVIDIA", "67066G104", "0001045810"),
    "KDP": ("Keurig Dr Pepper", "49271V100", "0001418135"),
    "AAPL": ("Apple", "037833100", "0000320193"),
    "SPGI": ("S&P Global", "78409V104", "0000064040"),
}
SEC_FILE = r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[A-Za-z0-9._/-]+"


def records(cursor):
    fields = [item[0] for item in cursor.description]
    return [dict(zip(fields, row)) for row in cursor.fetchall()]


def format_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def project_lane(db, lane, period, prior):
    firm = lane == "firm"
    reporter = "manager_id" if firm else "fund_id"
    role = "13f_manager" if firm else "fund"
    eligible = ("quantity_unit = 'SH' AND option_side IS NULL" if firm
                else "asset_category = 'EC' AND quantity_unit = 'NS'")
    db.execute(f"""
        CREATE OR REPLACE TEMP TABLE displayed_lines AS
        SELECT h.{reporter} AS reporter, e.reported_name AS name,
               h.security_id AS security, h.reported_issuer AS issuer,
               h.quantity AS shares, h.value_usd AS usd, h.report_date AS period,
               h.accession, h.source_row, f.filing_date AS filed, f.source_url AS source
        FROM effective_{lane}_holdings h JOIN filings f USING (accession)
        JOIN entity_observations e ON e.accession = h.accession
          AND e.entity_id = h.{reporter} AND e.role = ?
        WHERE h.report_date IN (?, ?) AND h.security_id IS NOT NULL
          AND {eligible} AND trim(e.reported_name) <> ''
          AND regexp_full_match(f.source_url, ?)
        QUALIFY count(*) OVER (PARTITION BY h.report_date, h.{reporter}, h.security_id) = 1
          AND h.quantity > 0 AND h.value_usd >= 0
    """, [role, period, prior, SEC_FILE])
    security_rows = {}
    selected = set()
    for ticker, (_, cusip, _) in ISSUERS.items():
        rows = records(db.execute("""
            SELECT c.*, p.shares AS prior_shares, p.source AS prior_source,
                   c.shares - p.shares AS share_change, count(*) OVER () AS eligible
            FROM displayed_lines c LEFT JOIN displayed_lines p
              ON c.reporter=p.reporter AND c.security=p.security AND p.period=?
            WHERE c.period=? AND c.security=? ORDER BY c.usd DESC, c.reporter LIMIT 25
        """, [prior, period, "cusip:" + cusip]))
        security_rows[ticker] = {"eligible": rows[0]["eligible"] if rows else 0, "rows": rows}
        selected.update(row["reporter"] for row in rows)
    positions = records(db.execute("""
        SELECT *, count(*) OVER (PARTITION BY reporter) AS eligible_securities
        FROM displayed_lines WHERE period=? AND reporter IN (SELECT unnest(?))
        QUALIFY row_number() OVER (PARTITION BY reporter ORDER BY usd DESC, security) <= 15
        ORDER BY reporter, usd DESC, security
    """, [period, sorted(selected)]))
    profiles = {}
    for row in positions:
        profiles.setdefault(row["reporter"], []).append(row)
    return {"securities": security_rows, "investors": profiles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--period", type=date.fromisoformat, required=True)
    parser.add_argument("--prior", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    if args.prior >= args.period:
        parser.error("prior period must precede reporting period")
    with open_snapshot_reader(args.snapshot, args.manifest_sha256) as db:
        db.execute("SET threads=2")
        for _, cusip, cik in ISSUERS.values():
            mapping = db.execute("""
                SELECT DISTINCT issuer_id, resolution_status FROM issuer_observations WHERE security_id=?
            """, ["cusip:" + cusip]).fetchall()
            if mapping != [("cik:" + cik, "observed_mapping_only")]:
                raise ValueError("Unresolved issuer identity for " + cusip)
        result = {"manifest_sha256": args.manifest_sha256, "period": args.period,
                  "prior": args.prior, "issuers": ISSUERS,
                  "lanes": {lane: project_lane(db, lane, args.period, args.prior) for lane in ("firm", "fund")}}
    args.output.write_text(json.dumps(result, default=format_value, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
