#!/usr/bin/env python3
"""Prepare a bounded, private cache-only N-PORT handoff (never canonical admission).

Git-pinned normalized positions are not raw SEC evidence. Preserve one line per
source ordinal; use canonical-compatible identifier *candidates*, not resolved
issuer/parent assignments. Dates not verified against the original stay null.
No network, acquisition, database, or deployment writes.
"""
import argparse
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
import gzip
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

SHA1 = re.compile(r"[a-f0-9]{40}")
SHA256 = re.compile(r"[a-f0-9]{64}")
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
SERIES = re.compile(r"S[0-9]{9}")
PERIOD = "2026-03-31"
FILENAME = re.compile(r"CapitalSignal/data/history/normalized/funds/([0-9]{10}-[0-9]{2}-[0-9]{6})\.json\.gz")
PILOT = {"037833100": "AAPL", "49271V100": "KDP", "67066G104": "NVDA", "78409V104": "SPGI"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git_sha(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def strict_json(data):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result
    def nonfinite(value):
        raise ValueError(f"nonfinite JSON token: {value}")
    return json.loads(data, parse_float=Decimal, object_pairs_hook=unique_pairs, parse_constant=nonfinite)


def cik(value):
    value = str(value or "")
    return "cik:" + value if re.fullmatch(r"[0-9]{10}", value) and int(value) else None


def valid_cusip(value):
    if not re.fullmatch(r"[0-9A-Z*@#]{8}[0-9]", value) or value == "000000000":
        return False
    total = 0
    for index, char in enumerate(value[:8]):
        n = int(char) if char.isdigit() else ord(char) - 55 if char.isalpha() else {"*":36,"@":37,"#":38}[char]
        n *= 1 if index % 2 == 0 else 2
        total += n // 10 + n % 10
    return (10-total % 10) % 10 == int(value[-1])


def valid_lei(value):
    if not re.fullmatch(r"[A-Z0-9]{20}", value) or value == "0"*20:
        return False
    return int("".join(str(ord(c)-55) if c.isalpha() else c for c in value)) % 97 == 1


def valid_isin(value):
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", value):
        return False
    expanded = "".join(str(ord(c)-55) if c.isalpha() else c for c in value)
    total = 0
    for i,c in enumerate(reversed(expanded)):
        n = int(c) * (2 if i % 2 else 1)
        total += n//10+n%10
    return total % 10 == 0


def reporter(doc):
    registrant = cik(doc.get("registrant_cik"))
    if not registrant:
        return None, None, "invalid_registrant"
    identity_cik = doc.get("identity_registrant_cik")
    if identity_cik is not None and cik(identity_cik) != registrant:
        return None, registrant, "conflicting_registrant"
    series = doc.get("series_id") or ""
    basis = doc.get("identity_basis")
    key = doc.get("fund_id")
    if SERIES.fullmatch(series) and series != "S000000000" and key == series and basis == "sec_series_id":
        return "series:" + series, registrant, "source_series_candidate"
    # Only the exact standalone evidence form observed in this bounded batch.
    lei = str(doc.get("registrant_lei") or "")
    if (not series and basis == "matching_registrant_series_lei_and_name"
            and identity_cik == doc["registrant_cik"] and key == "CIK" + doc["registrant_cik"]
            and valid_lei(lei) and doc.get("series_lei_reported") == lei
            and doc.get("series_name_reported") == doc.get("fund_name") == doc.get("registrant_name")):
        return "fund:registrant:" + doc["registrant_cik"], registrant, "source_standalone_lei_name_candidate"
    return None, registrant, "unverified_fund_identity"


def exact_amount(value, *, optional=False):
    if value in (None, "", "N/A"):
        if optional:
            return None
        raise ValueError("missing required amount")
    if isinstance(value, bool):
        raise ValueError("boolean amount")
    try:
        d = Decimal(str(value))
    except InvalidOperation as e:
        raise ValueError("invalid decimal") from e
    if not d.is_finite():
        raise ValueError("nonfinite amount")
    # Fixed precision of the current fund-holdings schema.
    try:
        if abs(d) >= Decimal("1e20") or d != d.quantize(Decimal("1e-18")):
            raise ValueError("unsupported decimal(38,18)")
    except InvalidOperation as e:
        raise ValueError("unsupported decimal(38,18)") from e
    return format(d, "f")


def prepare(pins_path, prior_path, input_dir, output, *, expected_pins_sha256,
            expected_prior_sha256, max_filings=105, max_rows=40000):
    pins_bytes, prior_bytes = pins_path.read_bytes(), prior_path.read_bytes()
    if not SHA256.fullmatch(expected_pins_sha256) or digest(pins_bytes) != expected_pins_sha256:
        raise ValueError("cohort pin mismatch")
    if not SHA256.fullmatch(expected_prior_sha256) or digest(prior_bytes) != expected_prior_sha256:
        raise ValueError("prior accession pin mismatch")
    pins, prior = strict_json(pins_bytes), strict_json(prior_bytes)
    if not SHA1.fullmatch(pins["source_revision"]):
        raise ValueError("invalid source revision")
    if type(max_filings) is not int or type(max_rows) is not int or max_filings < 1 or max_rows < 1:
        raise ValueError("invalid bounds")
    records = pins["paths"]
    if not records or len(records) > max_filings:
        raise ValueError("filing bound exceeded or empty")
    prior_union = set()
    for item in prior.values():
        if not SHA256.fullmatch(item["zip_sha256"]) or not SHA256.fullmatch(item["member_sha256"]):
            raise ValueError("unverified prior artifact pin")
        accessions = item["accessions"]
        if len(accessions) != len(set(accessions)) or not all(ACCESSION.fullmatch(a) for a in accessions):
            raise ValueError("invalid prior accessions")
        prior_union.update(accessions)
    prepared, filings, seen, total = [], [], set(), 0
    rejection_counts, identity_counts, pilots, units = Counter(), Counter(), Counter(), Counter()
    eligible, overlaps = 0, []
    with localcontext() as ctx:
        ctx.prec = 70
        for record in sorted(records,key=lambda row: row["path"]):
            match = FILENAME.fullmatch(record["path"])
            if not match or not SHA1.fullmatch(record["sha"]) or record.get("error"):
                raise ValueError("invalid cache path or Git pin")
            accession = match[1]
            if accession in seen:
                raise ValueError("duplicate accession")
            seen.add(accession)
            path = input_dir / (accession+".json.gz")
            compressed = path.read_bytes()
            if git_sha(compressed) != record["sha"]:
                raise ValueError(f"cache blob pin mismatch: {accession}")
            raw = gzip.decompress(compressed)
            doc = strict_json(raw)
            if doc.get("accession") != accession or doc.get("form") != "NPORT-P":
                raise ValueError(f"unexpected accession or filing form: {accession}")
            if doc.get("report_date") != PERIOD or date.fromisoformat(doc["filing_date"]) < date.fromisoformat(PERIOD):
                raise ValueError(f"invalid portfolio/date scope: {accession}")
            if doc["position_coverage"] != "parsed_supported_positions" or type(doc["reported_position_count"]) is not int or len(doc["holdings"]) != doc["reported_position_count"]:
                raise ValueError(f"cached row count/coverage mismatch: {accession}")
            total += len(doc["holdings"])
            if total > max_rows:
                raise ValueError("row bound exceeded")
            reporter_id, registrant, identity_status = reporter(doc)
            expected_url = f"https://www.sec.gov/Archives/edgar/data/{int(doc['registrant_cik'])}/{accession}.txt" if registrant else None
            if expected_url is None or doc.get("source") != expected_url:
                raise ValueError(f"accession source URL disagreement: {accession}")
            previous = accession in prior_union
            if previous:
                overlaps.append(accession)
            identity_counts[identity_status] += 1
            normalized_hash = digest(raw)
            rows = []
            for index, row in enumerate(doc["holdings"],1):
                c = str(row.get("cusip") or "").strip().upper()
                i = str(row.get("isin") or "").strip().upper()
                sid = "cusip:"+c if valid_cusip(c) else None
                holds = []
                if previous:
                    holds.append("prior_accession_overlap")
                if not reporter_id:
                    holds.append("unverified_fund_identity")
                if sid is None:
                    holds.append("invalid_or_missing_cusip")
                if i and not valid_isin(i):
                    holds.append("invalid_reported_isin")
                if i.startswith(("US","CA")) and valid_isin(i) and sid and i[2:11] != c:
                    holds.append("reported_isin_cusip_disagreement")
                # Retain signed value, balance and native instrument unit independently.
                # No assumption that balance=ordinary shares, no issuer-id inferred from name.
                try:
                    value = exact_amount(row.get("reported_value_usd"))
                    quantity = exact_amount(row.get("balance"), optional=True)
                    percentage = exact_amount(row.get("reported_percentage"), optional=True)
                except ValueError:
                    holds.append("unsupported_numeric_representation")
                    value = quantity = percentage = None
                units[str(row.get("balance_units") or "")] += 1
                if c in PILOT:
                    pilots[PILOT[c]] += 1
                rows.append({
                    "accession":accession,"source_row":index,"security_id_candidate":sid,
                    "reporter_id_candidate":reporter_id,"registrant_id_candidate":registrant,
                    "issuer_reported":row.get("issuer"),"cusip_reported":row.get("cusip"),
                    "isin_reported":row.get("isin"),"asset_category":row.get("asset_category"),
                    "quantity":quantity,"balance_units":row.get("balance_units"),
                    "balance_units_description":row.get("balance_units_description"),
                    "currency_code":row.get("currency_code"),"value_usd":value,
                    "reported_percentage":percentage,
                    "portfolio_date_cached":doc["report_date"],"filing_date_cached":doc["filing_date"],
                    "verified_portfolio_date":None,"official_public_filing_date":None,"accepted_at":None,
                    "first_public_disclosure_date":None,"latest_position_specific_update_date":None,
                    "effective_date":None,"trade_date":None,"revision_reported":"original",
                    "position_change_classification":None,"canonical_issuer_id":None,
                    "source_url":doc["source"],"normalized_sha256":normalized_hash,
                    # Keep all raw-cache literals in the included immutable input; reject
                    # ambiguous identity fields without deleting or combining source rows.
                    "row_holds":holds,"release_hold":"original_raw_header_and_lineage_unverified",
                    "canonical_eligible":False,
                })
            repeats = Counter(r["security_id_candidate"] for r in rows if r["security_id_candidate"])
            for r in rows:
                if r["security_id_candidate"] and repeats[r["security_id_candidate"]] > 1:
                    r["row_holds"].append("multiple_source_lines_same_fund_cusip")
                r["normalized_candidate"] = not r["row_holds"]
                eligible += int(r["normalized_candidate"])
                rejection_counts.update(r["row_holds"])
            prepared.extend(rows)
            filings.append({"accession":accession,"fund_id_candidate":reporter_id,
                "registrant_id_candidate":registrant,"identity_status":identity_status,
                "portfolio_date_cached":doc["report_date"],"filing_date_cached":doc["filing_date"],
                "source_url":doc["source"],"normalized_sha256":normalized_hash,
                "compressed_sha256":digest(compressed),"git_blob":record["sha"],"position_rows":len(rows),
                "normalized_candidate_rows":sum(r["normalized_candidate"] for r in rows),
                "canonical_eligible_rows":0,"prior_accession_overlap":previous,
                "reported_coverage":doc["position_coverage"],"original_raw_header_verified":False,
                "position_specific_lineage_verified":False})
    # Competing originals for the same reported fund/period are not an
    # amendment ordering. Hold every affected position until full lineage review.
    fund_counts = Counter(f["fund_id_candidate"] for f in filings if f["fund_id_candidate"])
    competing = {f["accession"] for f in filings if fund_counts[f["fund_id_candidate"]] > 1}
    if competing:
        for r in prepared:
            if r["accession"] in competing:
                if r["normalized_candidate"]:
                    eligible -= 1
                r["normalized_candidate"] = False
                r["row_holds"].append("competing_originals_same_fund_period")
                rejection_counts["competing_originals_same_fund_period"] += 1
        for f in filings:
            if f["accession"] in competing:
                f["normalized_candidate_rows"] = 0
    row_keys={(r["accession"],r["source_row"]) for r in prepared}
    if len(row_keys) != total or len(prepared) != total:
        raise ValueError("lost or repeated row ordinal")
    # Explicitly compare *whole* exact output bytes on replay; never overwrite a
    # discrepant existing handoff or publish partial output.
    payloads={
        "fund_holdings_cache_rows.jsonl.gz":gzip.compress(b"".join(encode(row) for row in prepared),mtime=0),
        "filing_candidates.json":encode(filings),
        "row_rejections.jsonl.gz":gzip.compress(b"".join(encode({"accession":r["accession"],"source_row":r["source_row"],"reasons":r["row_holds"]}) for r in prepared if r["row_holds"]),mtime=0),
    }
    receipt={"contract":"ownership-cache-only-handoff/v1","source_revision":pins["source_revision"],
        "source_pins_sha256":expected_pins_sha256,"prior_accessions_sha256":expected_prior_sha256,
        "portfolio_scope":PERIOD,"filing_count":len(filings),"fund_rows":total,"firm_rows":0,
        "normalized_candidate_rows":eligible,"normalized_rejected_rows":total-eligible,
        "nonexclusive_rejection_reasons":dict(rejection_counts),"fund_identity_status":dict(identity_counts),
        "prior_accession_count":len(prior_union),"prior_accession_overlap":overlaps,
        "competing_original_accessions":sorted(competing),
        "literal_pilot_cusip_row_counts":dict(pilots),"balance_units":dict(units),
        "source_header_verified_filings":0,"position_lineage_verified_rows":0,
        "canonical_eligible_rows":0,"release_held_rows":total,
        "payloads":{name:{"bytes":len(data),"sha256":digest(data)} for name,data in sorted(payloads.items())},
        "scope_limitations":"This is a pinned normalized cache cohort, not the whole SEC population, a verified raw original, first disclosure, complete holdings, canonical data, or production.",
    }
    payloads["receipt.json"]=encode(receipt)
    if output.exists() or output.is_symlink():
        if output.is_symlink() or not output.is_dir() or set(p.name for p in output.iterdir())!=set(payloads):
            raise ValueError("existing private handoff differs")
        for name,b in payloads.items():
            if (output/name).is_symlink() or (output/name).read_bytes()!=b:
                raise ValueError("existing private handoff differs")
        return receipt
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".march-cache-",dir=output.parent) as temp:
        stage=Path(temp)/"stage"
        stage.mkdir()
        for name,data in payloads.items():
            (stage/name).write_bytes(data)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        stage.rename(output)
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("prior",type=Path)
    p.add_argument("input_dir",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--pins-sha256",required=True)
    p.add_argument("--prior-sha256",required=True)
    p.add_argument("--max-filings",type=int,default=105)
    p.add_argument("--max-rows",type=int,default=40000)
    a=p.parse_args()
    print(json.dumps(prepare(a.pins,a.prior,a.input_dir,a.output,expected_pins_sha256=a.pins_sha256,
       expected_prior_sha256=a.prior_sha256,max_filings=a.max_filings,max_rows=a.max_rows),sort_keys=True,indent=2))


if __name__=="__main__":
    main()
