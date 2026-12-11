"""Read filing-level context from the same normalized archive as a staged position."""
import hashlib
import json
import subprocess
from decimal import Decimal

from audit_ownership_shadow import FORMS, ROOT, assert_totals, expected_totals, read_batch, stored_totals
from ownership_store import cik_id, fund_identity


def source_text(value):
    return (value.strip() or None) if isinstance(value, str) else None


def context_for_filing(raw, filing, totals):
    accession, form, family, reporter, registrant, period, filed, source, canonical_digest, source_rows = filing
    doc = json.loads(raw, parse_float=Decimal)
    manager = cik_id(doc.get("manager_cik" if family == "firm" else "registrant_cik"))
    if (doc["accession"], doc["form"], manager, doc["source"], doc["report_date"]) != (
        accession, form, registrant, source, period.isoformat(),
    ):
        raise ValueError("reporting context archive metadata differs from the candidate filing")
    expected_reporter = manager if family == "firm" else fund_identity(doc, manager)
    if expected_reporter != reporter or hashlib.sha256(raw).hexdigest() != canonical_digest:
        raise ValueError("reporting context differs from the verified filing identity or checksum")
    expected = expected_totals(raw, doc, family == "firm")
    if source_rows != expected[1]:
        raise ValueError("reporting context position count differs from the candidate")
    assert_totals(expected, totals)
    total_assets = None
    if family == "fund" and doc.get("total_assets_reported") not in (None, "", "N/A"):
        value = Decimal(str(doc["total_assets_reported"]))
        if not value.is_finite() or value < 0:
            raise ValueError("invalid reported N-PORT total assets")
        total_assets = format(value, "f")
    return {
        "accession": accession, "lane": family, "reporter_id": reporter, "registrant_id": registrant,
        "report_date": period.isoformat(), "filed_at": filed.isoformat(), "source_url": source,
        "normalized_sha256": canonical_digest, "reported_city": source_text(doc.get("city")),
        "reported_state_or_country": source_text(doc.get("state_or_country")),
        "normalized_filing_positions": expected[1], "normalized_filing_position_value_usd": format(expected[2], "f"),
        "reported_fund_total_assets_usd": total_assets,
    }


def reporting_context(db, source_commit, accessions):
    rows = db.execute("""
        SELECT accession, form, family, reporter_id, registrant_id, report_date, filing_date, source_url,
               normalized_sha256, source_position_count
        FROM filings WHERE accession IN (SELECT unnest(?)) ORDER BY accession
    """, [sorted(accessions)]).fetchall()
    if {row[0] for row in rows} != accessions:
        raise ValueError("staged reporting context references an unavailable filing")
    totals = stored_totals(db)
    contexts = {}
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        for row in rows:
            accession, form = row[:2]
            raw = read_batch(process, source_commit, f"{ROOT}normalized/{FORMS[form]}/{accession}.json.gz")
            contexts[accession] = context_for_filing(raw, row, totals.get(accession))
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    return {
        "source_commit": source_commit, "scope": "Filings underlying the staged first pages",
        "basis": ("Location is the reported filing address. The normalized filing position sum covers the archived rows in that filing. "
                  "Fund total assets are as reported. Neither field estimates equity assets under management."),
        "filings": contexts,
    }
