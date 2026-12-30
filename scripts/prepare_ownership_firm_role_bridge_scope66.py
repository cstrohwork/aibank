"""Offline firm-only exclusion bridge for #75. Never publish the resulting audit."""
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from build_identity_master import cik_id, cusip_valid

REVIEW = "54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff"
MARKET = "cc7f34de86f30fd11e882d313f02b27c636985246b207b40d759da3ff6c41d42"
VARIANCE = "7492c0227ceb4f2cf676f9d5474804dace625e695788c756bf050b6e9727a916"
PROPOSAL = "6444cc96db4d199ef5b29c05678c3c1225ee78aa1289d078a85ebc2b3a8cffe2"
ANCHORS = {"037833100": "AAPL", "49271V100": "KDP", "67066G104": "NVDA", "78409V104": "SPGI"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def pinned(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f"input moved: {path.name}")
    return data


def classify(row):
    # Current firm projection only. Files in the review are pinned originals.
    cusip = row["cusip"].strip().upper()
    require(cusip_valid(cusip) and cusip != "000000000", "unexpected identifier")
    shares, usd = Decimal(str(row["shares"])), Decimal(str(row["value_usd"]))
    require(shares.is_finite() and usd.is_finite(), "nonfinite economics")
    unit, option = row["share_type"], row["put_call"]
    if option:
        require(unit == "SH" and option in ("Put", "Call"), "unknown option")
        reason = "option_" + option.lower()
    elif unit == "PRN":
        reason = "principal"
    else:
        require(unit == "SH" and shares >= 0 and usd >= 0, "unexpected economics")
        reason = "zero_shares" if shares == 0 else "manager_role"
    return "cusip:" + cusip, reason


def read_holds(data):
    holds = {}
    for r in csv.DictReader(io.StringIO(gzip.decompress(data).decode()), delimiter="\t"):
        if r["disposition"] == "manager_role":
            key = (r["accession"], int(r["source_row"]))
            require(key not in holds and r["revision"] == "original" and not r["native_security"]
                    and r["category"] == "market_only_revision_status:manager_role", "invalid hold")
            holds[key] = r["market_security"]
    return holds


def reconcile(doc, meta, holds):
    acc = meta["accession"]
    reporter = cik_id(doc["manager_cik"])
    require(doc["accession"] == acc and doc["report_date"] == "2026-09-30"
            and doc["form"] == "13F-HR" and not doc["amendment_type"]
            and doc["value_unit"] == "USD" and reporter and reporter == cik_id(doc["cik"])
            and len(doc["holdings"]) == meta["source_rows"], "source context")
    for ordinal, row in enumerate(doc["holdings"], 1):
        sid, reason = classify(row)
        key = (acc, ordinal)
        market = reason == "manager_role"
        require((holds.get(key) == sid if market else key not in holds), f"hold mismatch {key}")
        yield dict(accession=acc, source_row=ordinal, reporter_id=reporter, security_id=sid,
                   reported_class=row["class"], issuer=row["issuer"], shares=row["shares"],
                   value_usd=row["value_usd"], quantity_unit=row["share_type"],
                   option_side=row["put_call"] or None, source_line_sha256=digest(encode(row)),
                   market_present=market, reason=reason, admitted=False)


def check_candidate(proposal, receipt, accessions, reporters):
    total = 0
    for part in receipt["parts"]:
        for chunk in part["chunks"]:
            raw = pinned(proposal / chunk["file"], chunk["sha256_gz"])
            count = 0
            plain = hashlib.sha256()
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                for line in stream:
                    plain.update(line)
                    fields = json.loads(line)
                    require(len(fields) == 16 and fields[6] not in accessions
                            and fields[2] not in reporters, "held accession or reporter in proposal")
                    count += 1
            require(count == chunk["rows"] and plain.hexdigest() == chunk["sha256_plain"], "chunk drift")
            total += count
    return total


def build(root):
    filings = json.loads(pinned(root / "review.json", REVIEW))["filings"]
    market = json.loads(pinned(root / "market.json", MARKET))
    receipt = json.loads(pinned(root / "proposal/receipt.json", PROPOSAL))
    require(receipt["domain"] == "firm" and not receipt["production_approved"]
            and receipt["source"] == market["assets"]["ownership-firm.parquet"]["sha256"], "generation")
    holds = read_holds(pinned(root / "input/firm-checkpoint-variance.tsv.gz", VARIANCE))
    summaries, reporters, rows = {}, set(), []
    for meta in filings:
        acc = meta["accession"]
        raw = pinned(root / "normalized" / (acc + ".json.gz"), meta["normalized_archive_sha256"])
        doc = json.loads(gzip.decompress(raw))
        lines = list(reconcile(doc, meta, holds))
        reporter = lines[0]["reporter_id"]
        require(acc not in summaries and reporter not in reporters, "repeated source")
        reporters.add(reporter)
        summaries[acc] = dict(**meta, reporter_id=reporter, manager=doc["manager_name"],
                              source=doc["source"], portfolio_date=doc["report_date"],
                              normalized_filing_date=doc["filing_date"], revision="original",
                              first_public_filed_on=None, latest_public_update_on=None,
                              sec_accepted_at=None, effective_date=None, trade_date=None,
                              reasons=dict(Counter(r["reason"] for r in lines)),
                              rows_sha256=digest(b"".join(map(encode, lines))))
        rows.extend(lines)
    counts = Counter(r["reason"] for r in rows)
    require(len(summaries) == 18 and len(rows) == 7599
            and counts["manager_role"] == len(holds) == 7496, "scope mismatch")
    checked = check_candidate(root / "proposal", receipt, summaries, reporters)
    require(checked == 3426627, "proposal denominator")
    anchors = {name: dict(Counter(r["reason"] for r in rows if r["security_id"] == "cusip:" + code))
               for code, name in ANCHORS.items()}
    ledger = b"".join(map(encode, rows))
    result = dict(firm_only=True, production_approved=False, admitted=0, market=market["tag"],
                  review_sha256=REVIEW, market_sha256=MARKET, variance_sha256=VARIANCE,
                  proposal_sha256=PROPOSAL, candidate_rows_checked=checked, leaks=0,
                  normalized_rows=len(rows), counts=dict(counts), anchor_exclusions=anchors,
                  ledger_sha256=digest(ledger), filings=summaries)
    return ledger, encode(result)


if __name__ == "__main__":
    root, output = map(Path, sys.argv[1:])
    ledger, receipt = build(root)
    output.mkdir()
    (output / "exclusions.jsonl").write_bytes(ledger)
    (output / "receipt.json").write_bytes(receipt)
    print(digest(ledger), digest(receipt))
