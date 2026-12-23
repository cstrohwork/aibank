#!/usr/bin/env python3
"""Stage NPS annual disclosed holdings from public unrestricted Korean CSVs.

No identifier inference or canonical merge. The source reports valuation in
100 million KRW, not share count; class, portfolio and issued-share weights
are distinct; domestic/foreign scope is not a security domicile.
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id,
)

SOURCE = "kr_nps_annual_equities"
HOLDER = "National Pension Fund (National Pension Service)"
HOLDER_ID = "reported-institution:kr-nps-national-pension-fund"
LICENSE = "https://www.data.go.kr/ugs/selectPortalPolicyView.do"
COUNTRIES = {"3070507": "domestic", "3070517": "foreign"}
HEADER = ["번호", "종목명", "평가액(억 원)", "자산군 내 비중(퍼센트)", "지분율(퍼센트)"]
MAX_BYTES = 3 * 1024 * 1024


def number(raw, label, nullable=False):
    s = raw.strip()
    if nullable and s in {"", "-"}:
        return None
    try:
        n = Decimal(s.replace(",", ""))
    except InvalidOperation as exc:
        raise StageError("invalid " + label) from exc
    if not n.is_finite() or n < 0:
        raise StageError("invalid " + label)
    if label.endswith("percentage") and n > 100:
        raise StageError("out of range " + label)
    return n


def fmt(v):
    return None if v is None else format(v, "f")


def read_csv(raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise StageError("CSV byte budget exceeded")
    for encoding in ("utf-8-sig", "cp949"):
        try:
            content = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    else:
        raise StageError("unknown CSV encoding")
    rows = csv.reader(io.StringIO(content, newline=""), strict=True)
    try:
        header = next(rows)
    except StopIteration as exc:
        raise StageError("empty CSV") from exc
    if [x.strip() for x in header] != HEADER:
        raise StageError("source schema mismatch: " + repr(header))
    positions = []
    seen = set()
    for line, row in enumerate(rows, 2):
        if not row or not any(x.strip() for x in row):
            continue
        if len(row) != 5 or not row[0].strip().isdigit() or not row[1].strip():
            raise StageError("unrecognized holdings row " + str(line))
        seq = int(row[0])
        if seq in seen or seq != len(positions) + 1:
            raise StageError("duplicate or non-sequential source record ID")
        seen.add(seq)
        val = number(row[2], "KRW 100m market value")
        weight = number(row[3], "asset class percentage", True)
        ownership = number(row[4], "issued shares percentage", True)
        positions.append({"line": line, "seq": seq, "name": row[1],
                          "raw_value": row[2], "value_krw": fmt(val * Decimal(100000000)),
                          "weight_raw": row[3], "asset_class_weight_pct": fmt(weight),
                          "ownership_raw": row[4], "ownership_pct": fmt(ownership)})
    if not positions:
        raise StageError("no holdings rows")
    return positions


def verify(bundle, raw, items):
    manifest = json.loads((bundle / "manifest.json").read_text())
    expected = {"source.csv": (raw, None)}
    for name, rows in items.items():
        payload = "".join(json.dumps(x, ensure_ascii=False, sort_keys=True)+"\n" for x in rows).encode()
        expected[name] = (payload, len(rows))
    if set(manifest["files"]) != set(expected) or manifest["source_sha256"] != sha256_bytes(raw):
        raise StageError("manifest source mismatch")
    for name, (payload, count) in expected.items():
        m = manifest["files"][name]
        if ((bundle/name).read_bytes()!=payload or m["sha256"]!=sha256_bytes(payload)
                or m["bytes"]!=len(payload) or m["rows"]!=count):
            raise StageError("immutable bundle mismatch " + name)
    return manifest


def public_observation_timestamp(value):
    """Timestamp of exact observed bytes, not the portal metadata or a scope bulletin."""
    try:
        t=datetime.fromisoformat(value.replace("Z","+00:00"))
        if t.tzinfo is None:raise ValueError("missing offset")
        return t.astimezone(timezone.utc).isoformat()
    except (AttributeError,ValueError) as exc:
        raise StageError("exact capture timestamp required") from exc

def source_visible_at(record, cutoff):
    """Source-stage PIT admission demonstration; canonical query remains #75."""
    return datetime.fromisoformat(public_observation_timestamp(cutoff))>=datetime.fromisoformat(record["source_vintage_available_from"])

def stage(csv_path, output, descriptor, overlapping_names=frozenset()):
    raw = csv_path.read_bytes()
    digest = sha256_bytes(raw)
    if digest != descriptor["source_sha256"] or len(raw) != descriptor["source_bytes"]:
        raise StageError("source vintage changed")
    data_id = descriptor["dataset_id"]
    scope = COUNTRIES[data_id]
    as_of = date.fromisoformat(descriptor["portfolio_as_of_date"]).isoformat()
    registered = date.fromisoformat(descriptor["portal_registered_date"]).isoformat()
    modified = date.fromisoformat(descriptor["portal_modified_date"]).isoformat()
    # An earlier NPS scope-level bulletin is not demonstrated row-level first disclosure.
    if descriptor.get("original_public_filing_date") is not None:
        raise StageError("unverified row-level first filing date; use related scope disclosure separately")
    related = descriptor.get("related_scope_disclosure_date")
    related_url = descriptor.get("related_scope_disclosure_url")
    if related:
        related = date.fromisoformat(related).isoformat()
        if not related_url or not related_url.startswith("https://fund.nps.or.kr/"):
            raise StageError("related scope date without official source")
    observed = public_observation_timestamp(descriptor["retrieved_at"])
    retrieved = iso_timestamp(descriptor["retrieved_at"], field="retrieved_at")
    if not (as_of <= registered <= modified <= observed[:10]) or related and not as_of <= related <= registered:
        raise StageError("impossible temporal order")
    catalog = "https://www.data.go.kr/data/" + data_id + "/fileData.do"
    if descriptor["catalog_url"] != catalog or not descriptor["download_url"].startswith("https://www.data.go.kr/"):
        raise StageError("unverified source URL")
    if descriptor["license_statement"] != "이용허락범위 제한 없음":
        raise StageError("source license not confirmed")
    rows = read_csv(raw)
    if len(rows) != descriptor["expected_rows"]:
        raise StageError("published row denominator mismatch")
    source_id = stable_id("source", SOURCE, data_id, as_of, digest)
    coverage = ("published_domestic_equity_named_positions" if scope=="domestic"
                else "published_foreign_equity_positions_excluding_below_1bn_krw")
    doc = {"source_document_id":source_id, "source":SOURCE, "source_url":descriptor["download_url"],
           "source_catalog_url":catalog,"source_record_id":data_id+":"+as_of,
           "source_sha256":digest,"source_bytes":len(raw),"jurisdiction":"KR",
           "source_license_url":LICENSE,"license_status":"unrestricted source dataset reuse",
           "source_license_statement":descriptor["license_statement"],"attribution":"National Pension Service / Korea Public Data Portal",
           "frequency":"annual","retrieved_at":retrieved,"portfolio_as_of_date":as_of,
           "original_public_filing_date":None,"original_public_filing_url":None,
           "portal_registered_date":registered,"portal_publication_date":registered,"portal_modified_date":modified,
           "portal_date_basis":"catalog metadata, not verified availability of the exact CSV bytes",
           "related_scope_disclosure_date":related,"related_scope_disclosure_url":related_url,
           "related_scope_disclosure_basis":"scope-level bulletin; exact PDF-to-CSV row correspondence unverified",
           "original_public_filing_basis":None,"public_observed_at":observed,"source_vintage_available_from":observed,
           "source_vintage_availability_basis":"conservative exact byte capture timestamp, not source first-public date",
           "source_stage_interpretation_revision":"nps-temporal-currency-v2",
           "catalog_sha256":descriptor.get("catalog_sha256"),"related_disclosure_page_sha256":descriptor.get("disclosure_page_sha256"),
           "latest_position_specific_amendment_date":None,
           "coverage_type":coverage,"source_row_denominator":len(rows),
           "source_coverage_denominator_basis":"named rows in this published file, not the whole portfolio or market",
           "source_asset_class":scope,"underlying_trade_currency":None,
           "limitations":["Source KRW market valuations are scaled from 100 million KRW, not underlying trading currency.",
                         "No security identifiers, exchange, share classes or share counts are supplied.",
                         "Asset-class weight is not fund-wide weight; issued-share percentage does not supply denominator shares.",
                         "Portal registration/modification is not a position-level amendment or an exact-byte availability guarantee.",
                         "Related scope disclosure date is not a position first-public date. Exact observed bytes only admitted from public_observed_at for PIT.",
                         "Never aggregate domestic/foreign or other NPS filings without reconciliation.",
                         "Foreign file excludes positions below KRW 1 billion.",
                         "Zero rounded market-value rows are source observations, not evidence of active holdings or disposals."]}
    entity = {"entity_observation_id":HOLDER_ID,"reported_name":HOLDER,
              "entity_type":"institutional_asset_owner","canonical_entity_id":None,
              "resolution_status":"source_named_unreconciled_no_parent",
              "source_document_id":source_id}
    names = collections.Counter(r["name"].strip().casefold() for r in rows)
    pos, securities, quarantines = [], [], []
    for r in rows:
        name=r["name"]
        key=name.strip().casefold()
        reason = ("same_name_across_source_scopes" if key in overlapping_names else
                  "same_name_multiple_rows" if names[key]>1 else
                  "missing_security_identifiers_share_class_unresolved")
        sid=stable_id("reported-security",SOURCE,data_id,digest,r["seq"])
        pid=stable_id("position",SOURCE,data_id,digest,r["seq"])
        securities.append({"security_id":sid,"source_document_id":source_id,"reported_issuer_name":name,"reported_security_name":name,
                           "reported_isin":None,"reported_ticker":None,"reported_share_class":None,
                           "canonical_security_id":None,"resolution_status":reason})
        quarantines.append({"source_document_id":source_id,"position_id":pid,"security_id":sid,
                            "source_row":r["seq"],"reported_name":name,"reason":reason,
                            "disposition":"hold_from_canonical_linkage_and_aggregation"})
        pos.append({"position_id":pid,"source_document_id":source_id,"holder_observation_id":HOLDER_ID,
                    "reported_holder_name":HOLDER,"reported_manager_observation_id":None,
                    "ultimate_parent_id":None,"parent_rollup_status":"unknown_not_inferred",
                    "security_id":sid,"reported_issuer_name":name,"reported_security_name":name,"reported_isin":None,
                    "reported_ticker":None,"reported_share_class":None,
                    "source_asset_class":scope,"reported_issuer_country":None,"instrument_type":None,
                    "source":SOURCE,"frequency":"annual",
                    "portfolio_as_of_date":as_of,"original_public_filing_date":None,
                    "latest_position_specific_amendment_date":None,
                    "portal_registered_date":registered,"portal_publication_date":registered,"portal_modified_date":modified,
                    "original_public_filing_basis":None,"related_scope_disclosure_date":related,
                    "related_scope_disclosure_url":related_url,"public_observed_at":observed,
                    "source_vintage_available_from":observed,
                    "source_vintage_availability_basis":"conservative exact byte capture timestamp, not source first-public date",
                    "source_stage_interpretation_revision":"nps-temporal-currency-v2",
                    "trade_date":None,"effective_or_transaction_date":None,
                    "shares":None,"market_value":r["value_krw"],"market_value_currency":"KRW",
                    "zero_reported_value":Decimal(r["value_krw"]) == 0,
                    "native_currency":None,"native_currency_basis":"underlying security currency unknown; KRW reported valuation only",
                    "raw_market_value_hundred_million_krw":r["raw_value"],
                    "reported_asset_class_weight_pct":r["asset_class_weight_pct"],
                    "reported_asset_class_weight_raw":r["weight_raw"],"pct_portfolio":None,
                    "reported_holding_pct":r["ownership_pct"],"reported_holding_pct_raw":r["ownership_raw"],
                    "reported_holding_pct_basis":"source stated share of issuer-issued shares, denominator not inferred",
                    "ownership_denominator_shares":None,"source_row":r["seq"],"source_csv_line":r["line"],
                    "coverage_type":coverage,"aggregation_eligibility":"withheld_pending_security_share_class_and_cross_source_reconciliation",
                    "confidence":"source_reported_name_only_unreconciled"})
    bundle=finalized_bundle(output,SOURCE,raw,".csv",doc,pos,[entity],securities,quarantines,retrieved)
    manifest=verify(bundle,raw,{"source_documents.jsonl":[doc],"positions.jsonl":pos,
                               "entities.jsonl":[entity],"securities.jsonl":securities,"quarantine.jsonl":quarantines})
    return {"dataset_id":data_id,"scope":scope,"source_rows":len(rows),"source_sha256":digest,
            "market_value_krw_sum":fmt(sum(Decimal(x["value_krw"]) for x in rows)),
            "quarantine_reasons":dict(collections.Counter(x["reason"] for x in quarantines)),
            "canonical_eligible_rows":0,"source_vintage_available_from":observed,
            "related_scope_disclosure_date":related,"original_public_filing_date":None,
            "source_stage_interpretation_revision":"nps-temporal-currency-v2","zero_reported_value_rows":sum(Decimal(x["value_krw"])==0 for x in rows),"counts":manifest["counts"],
            "manifest_path":str((bundle/"manifest.json").relative_to(output)),
            "manifest_sha256":sha256_bytes((bundle/"manifest.json").read_bytes()),
            "source_first_row":rows[0],"source_last_row":rows[-1]}


def run(input_dir, descriptors_path, output):
    descriptors=json.loads(descriptors_path.read_text())
    if len(descriptors)!=2 or {d["dataset_id"] for d in descriptors}!=set(COUNTRIES):
        raise StageError("expected bounded two-source batch")
    files={d["dataset_id"]:input_dir/(d["dataset_id"]+".csv") for d in descriptors}
    names={k:{r["name"].strip().casefold() for r in read_csv(p.read_bytes())} for k,p in files.items()}
    overlap=set.intersection(*names.values())
    return {"source":SOURCE,"canonical_merge_performed":False,
            "overlapping_exact_reported_names":sorted(overlap),
            "results":[stage(files[d["dataset_id"]],output,d,overlap) for d in sorted(descriptors,key=lambda x:x["dataset_id"])]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input_dir",type=Path);p.add_argument("descriptor",type=Path)
    p.add_argument("output",type=Path);p.add_argument("receipt",type=Path)
    a=p.parse_args()
    a.receipt.write_text(json.dumps(run(a.input_dir,a.descriptor,a.output),ensure_ascii=False,indent=2,sort_keys=True)+"\n")

if __name__=="__main__":
    main()
