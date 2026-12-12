#!/usr/bin/env python3
"""Reconcile two private ownership checkpoints before a reviewed switch."""
import argparse
from collections import Counter
from decimal import Decimal, localcontext
import json
from pathlib import Path

from ownership_store import candidate_digest, open_store


def inventory(path):
    with open_store(path, read_only=True) as db:
        digest = candidate_digest(db)
        query = db.execute("""
            WITH amounts AS (
                SELECT accession, 'firm' AS lane, count(*) AS rows, CAST(sum(value_usd) AS VARCHAR) AS usd
                FROM firm_holdings GROUP BY accession
                UNION ALL
                SELECT accession, 'fund' AS lane, count(*) AS rows, CAST(sum(value_usd) AS VARCHAR) AS usd
                FROM fund_holdings GROUP BY accession
            )
            SELECT f.accession, f.family, f.normalized_sha256, f.filing_date::VARCHAR AS filing_date,
                   f.report_date::VARCHAR AS report_date, f.reporter_id, f.registrant_id,
                   f.form, f.accepted_at::VARCHAR AS accepted_at, f.source_url, f.revision,
                   s.status, f.source_position_count, a.lane, coalesce(a.rows, 0) AS rows,
                   coalesce(a.usd, '0') AS usd
            FROM filings f JOIN ownership_revision_status s USING (accession)
            LEFT JOIN amounts a USING (accession)
            ORDER BY f.accession
        """)
        fields = [column[0] for column in query.description]
        records = {}
        for entry in query.fetchall():
            record = dict(zip(fields, entry))
            accession = record.pop("accession")
            lane = record.pop("lane")
            if (accession in records or record["rows"] != record["source_position_count"]
                    or lane not in (None, record["family"])):
                raise ValueError(f"holdings do not reconcile for accession {accession}")
            records[accession] = record
    return digest, records


def totals(records):
    result = {}
    with localcontext() as context:
        context.prec = 55
        for family in ("firm", "fund"):
            entries = [row for row in records if row["family"] == family]
            result[family] = {
                "filings": len(entries),
                "holdings_rows": sum(row["rows"] for row in entries),
                "reported_usd": format(sum((Decimal(row["usd"]) for row in entries), Decimal(0)), "f"),
                "revision_status": dict(Counter(row["status"] for row in entries)),
            }
    return result


def compare(previous, candidate):
    old_sha, old = inventory(previous)
    new_sha, new = inventory(candidate)
    changes = {}
    for accession in sorted(old.keys() & new.keys()):
        before, after = old[accession], new[accession]
        differences = {
            field: {"previous": value, "candidate": after[field]}
            for field, value in before.items()
            if (Decimal(value) != Decimal(after[field]) if field == "usd" else value != after[field])
        }
        if differences:
            changes[accession] = differences
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    return {
        "previous_database_sha256": old_sha,
        "candidate_database_sha256": new_sha,
        "previous": totals(list(old.values())),
        "candidate": totals(list(new.values())),
        "added": {"accessions": added, "totals": totals([new[key] for key in added])},
        "removed": {"accessions": removed, "totals": totals([old[key] for key in removed])},
        "retained_changes": changes,
        "retained_change_fields": dict(Counter(field for change in changes.values() for field in change)),
        "unchanged_accessions": len(old.keys() & new.keys()) - len(changes),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.previous, args.candidate), sort_keys=True))


if __name__ == "__main__":
    main()
