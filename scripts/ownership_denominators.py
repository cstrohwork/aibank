"""Keep issuer-level SEC facts separate from a verified ownership denominator."""
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
import hashlib
import json
import re
import subprocess

from audit_ownership_shadow import read_batch
from market_inputs import denominator


def issuer_share_facts(record, issuer, period, as_of):
    if record["cik"] != issuer:
        raise ValueError("issuer share-facts cache has a different CIK")
    eligible = []
    for row in record["fields"].get("shares_outstanding", []):
        if (
            row.get("unit") != "shares" or type(row.get("val")) is not int or row["val"] <= 0
            or row.get("form") not in {"10-K", "10-K/A", "10-Q", "10-Q/A"}
            or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", str(row.get("accn")))
            or row.get("tag") not in {"CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"}
        ):
            continue
        if date.fromisoformat(row["end"]) <= period and date.fromisoformat(row["filed"]) <= as_of:
            eligible.append(row)
    if not eligible:
        return []
    latest = max(row["end"] for row in eligible)
    unique = {(row["accn"], row["tag"], row["filed"], row["val"]) for row in eligible if row["end"] == latest}
    return [
        {"date": latest, "filed": filed, "accession": accession, "tag": tag, "issuer_shares": str(shares),
         "filing_index_url": f"https://www.sec.gov/Archives/edgar/data/{int(issuer)}/{accession.replace('-', '')}/{accession}-index.htm"}
        for accession, tag, filed, shares in sorted(unique)
    ]


def class_denominator(rows, cusip, period, as_of):
    security = "cusip:" + cusip
    eligible = [
        row for row in rows
        if denominator(row, security, as_of.isoformat(), "outstanding", period.isoformat(), max_age_days=0)
        and type(row["value"]) is int
        and re.fullmatch(r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[A-Za-z0-9._/-]+", row["source_url"])
        and re.fullmatch(r"[0-9a-f]{64}", str(row.get("class_evidence_sha256")))
    ]
    if not eligible:
        return None, "share_class_denominator_unavailable"
    if len({row["value"] for row in eligible}) != 1:
        return None, "conflicting_share_class_denominators"
    return max(eligible, key=lambda row: (row["available_at"], row["source_url"])), "verified_share_class_denominator"


def reported_ownership_pct(shares, verified):
    if shares is None or verified is None:
        return None
    quantity = Decimal(shares)
    if not quantity.is_finite() or not 0 <= quantity <= verified["value"]:
        return None
    with localcontext() as ctx:
        ctx.prec = 50
        pct = (quantity * 100 / Decimal(verified["value"])).quantize(Decimal("0.000001"), ROUND_HALF_EVEN)
    return format(pct, "f")


def context_from_checkpoint(ref, issuers, period, as_of, evidence):
    ref = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], text=True,
    ).strip()
    contexts = {}
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        for ticker, (_, cusip, issuer_id) in issuers.items():
            issuer = issuer_id[4:]
            path = f"CapitalSignal/data/fundamentals/companyfacts/{issuer}.json.gz"
            try:
                raw = read_batch(process, ref, path)
            except FileNotFoundError:
                cache, candidates = None, []
            else:
                record = json.loads(raw)
                candidates = issuer_share_facts(record, issuer, period, as_of)
                cache = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(),
                         "source_url": record["source_url"]}
            verified, status = class_denominator(evidence, cusip, period, as_of)
            contexts[ticker] = {
                "ticker": ticker, "cusip": cusip, "issuer_id": issuer_id,
                "report_date": period.isoformat(), "available_through": as_of.isoformat(),
                "facts_commit": ref, "issuer_facts_cache": cache, "issuer_share_observations": candidates,
                "status": status, "verified_denominator": verified,
                "basis": ("Only a verified share-class denominator dated to the holdings reporting period "
                          "may be used for a reported-position percentage."),
            }
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    return contexts
