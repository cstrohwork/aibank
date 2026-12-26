#!/usr/bin/env python3
"""NZ Super Fund disclosed direct equity positions, isolated #75 candidate stage.

No canonical IDs, instrument/class, parent or trade-date inference. The NZ
Equities tab repeats Global Equities and contributes percentage evidence only.
Do not include the GICS column, other sheets, personal workbook properties, or
the complete original workbook in public artifacts (third-party rights).
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from xml.etree import ElementTree as ET
from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, read_xlsx_rows, sha256_bytes, stable_id
)

SOURCE = "nz_super_fund_direct_equities"
INDEX = "https://www.nzsuperfund.nz/publications/disclosures/annual-equity-listings/"
TERMS = "https://www.nzsuperfund.nz/copyright/"
ATTRIBUTION = "© Guardians of New Zealand Superannuation; source: NZ Super Fund portfolio disclosures; factual extraction and reconciliation by CapitalSignal"
HOLDER = "New Zealand Superannuation Fund"
FUND_ID = "institution:new-zealand-superannuation-fund"
MAX_WORKBOOK_BYTES=2*1024*1024
MAX_XML_BYTES=25*1024*1024
CENTS=Decimal("0.01")
GLOBAL_HEADER=["Country","Long Name","Number of shares","GAAP Value NZD","GICSIndustry Descr"]
NZ_HEADER=["Country","Security Name","Number of shares","","Value in \nNew Zealand Dollars","NZSF % Holding"]
SOURCE_DATE_PATTERN="%d %B %Y"


def decimal(s, label):
    try: v=Decimal(s)
    except (InvalidOperation,TypeError) as e: raise StageError("invalid "+label) from e
    if not v.is_finite() or v<0:
        raise StageError("invalid "+label)
    return v


def money(s):
    value=decimal(s,"NZD value")
    normalized=value.quantize(CENTS,rounding=ROUND_HALF_UP)
    # Excel binary floating artefacts are kept in source raw strings, but
    # published cell format is currency with two decimal digits. Reject real
    # subcent values rather than silently changing positions.
    if abs(normalized-value)>Decimal("0.00001"):
        raise StageError("unexpected precision in NZD value")
    return normalized


def quantity(s):
    v=decimal(s,"share count")
    if v<=0: raise StageError("nonpositive reported share count")
    # Decimal quantities really occur in the source. Retain exact raw,
    # separately normalize at two decimal places only for floating noise.
    n=v.quantize(CENTS,rounding=ROUND_HALF_UP)
    if abs(v-n)>Decimal("0.00001"):raise StageError("unexpected share precision")
    return format(n.normalize(),"f")


def text_money(v): return format(v,".2f")


def check_workbook(path):
    raw=path.read_bytes()
    if not 0<len(raw)<=MAX_WORKBOOK_BYTES:
        raise StageError("workbook byte budget exceeded")
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>250 or sum(i.file_size for i in z.infolist())>MAX_XML_BYTES:
            raise StageError("expanded workbook budget exceeded")
        if z.testzip() is not None:
            raise StageError("corrupt workbook")
        core=ET.fromstring(z.read("docProps/core.xml"))
        modified=core.find("{http://purl.org/dc/terms/}modified")
        meta=modified.text if modified is not None else None
    return raw,meta


def parse_tables(records, as_of):
    tabs=collections.defaultdict(list)
    for sheet, row, values in records:
        if sheet in {"Global Equities","NZ Equities"}:tabs[sheet].append((row,values))
    if set(tabs)!={"Global Equities","NZ Equities"}:
        raise StageError("missing equity sheets")
    target=date.fromisoformat(as_of)
    title=f"New Zealand Superannuation Fund Equity Listing as at {target.strftime(SOURCE_DATE_PATTERN)}"
    # Relevant header/title cells are exact. Other workbook sheets are excluded.
    g=dict(tabs["Global Equities"]);nz=dict(tabs["NZ Equities"])
    if g.get(2,[])[1:2]!=[title] or g.get(6,[])[1:6]!=GLOBAL_HEADER:
        raise StageError("global equity title/date/header mismatch")
    if nz.get(3,[])[1:2]!=["NZ Equities only - Percentage of issued holding"] or nz.get(5,[])[1:7]!=NZ_HEADER:
        raise StageError("NZ percentage sheet/header mismatch")
    intro=g.get(4,[])[1:2]
    if not intro or "direct exposure to listed companies, by country of risk" not in intro[0] or "indirect exposure" not in intro[0]:
        raise StageError("direct exposure scope not explicit")
    holding=[]; nz_holding=[]; country=None; subtotal={}; counts=collections.Counter(); grand=None
    pending=False
    for row,v in tabs["Global Equities"]:
        if row<7:continue
        v=(v+[""]*6)[:6]
        _,risk,name,shares,value,_third_party=v
        if not any(v):continue
        if risk=="Grand Total":
            if pending or grand is not None or name or shares or not value:
                raise StageError("ambiguous grand total")
            # Exact June-2025 aggregate has a binary summation tail;
            # position values still require original tighter precision.
            total=decimal(value,"NZD grand total").quantize(CENTS,rounding=ROUND_HALF_UP)
            if abs(total-decimal(value,"NZD grand total"))>Decimal("0.0002"):
                raise StageError("unexpected precision in NZD grand total")
            grand={"row":row,"raw_value":value,"value_nzd":text_money(total)}
            continue
        if grand is not None:
            if risk.startswith(("* Russian equities have been valued at nil","**Subsequently excluded")) and not any(v[2:5]):
                continue
            raise StageError("unrecognized nonblank row after grand total")
        if risk:
            if pending or risk in subtotal or not name:raise StageError("unclosed or repeated country block")
            country=risk
            pending=True
        if not country or not pending:raise StageError("no country context")
        if name=="Total":
            if shares or not value or country in subtotal:raise StageError("invalid country subtotal")
            subtotal[country]={"row":row,"raw_value":value,"value_nzd":text_money(money(value))}
            pending=False
            continue
        if not name or not shares or not value:raise StageError("unrecognized position row")
        holding.append({"row":row,"country_of_risk":country,"reported_name":name,
                        "reported_shares_raw":shares,"shares":quantity(shares),
                        "reported_value_raw":value,"value_nzd":text_money(money(value))})
        counts[country]+=1
    if grand is None or pending or not holding or set(counts)!=set(subtotal):
        raise StageError("incomplete global table")
    totals=collections.defaultdict(Decimal)
    for p in holding:totals[p["country_of_risk"]]+=Decimal(p["value_nzd"])
    if any(totals[c]!=Decimal(subtotal[c]["value_nzd"]) for c in totals):
        raise StageError("global country subtotal mismatch")
    if sum(totals.values())!=Decimal(grand["value_nzd"]):
        raise StageError("grand total mismatch")
    nz_total=None; nz_context=False
    for row,v in tabs["NZ Equities"]:
        if row<6:continue
        v=(v+[""]*7)[:7]
        _,country,name,shares,reserved,value,pct=v
        if not any(v):continue
        if nz_total is not None or reserved:
            raise StageError("unrecognized NZ sheet row")
        if country:
            if country!="New Zealand" or nz_context:raise StageError("unknown NZ subset country")
            nz_context=True
        if not nz_context:raise StageError("missing NZ country")
        if name=="Total":
            if shares or pct or not value:raise StageError("invalid NZ subtotal")
            nz_total={"row":row,"raw_value":value,"value_nzd":text_money(money(value))}
            continue
        if not name or not shares or not value:raise StageError("invalid NZ position row")
        frac=decimal(pct,"NZ holding percentage fraction") if pct else None
        if frac is not None and frac>1:raise StageError("invalid ownership fraction")
        nz_holding.append({"row":row,"reported_name":name,"reported_shares_raw":shares,
                           "shares":quantity(shares),"reported_value_raw":value,"value_nzd":text_money(money(value)),
                           "reported_ownership_fraction_raw":pct if pct else None,"reported_ownership_pct":format(frac*100,"f") if frac is not None else None})
    if not nz_total or not nz_holding:
        raise StageError("missing domestic percentage subtotal")
    if sum(Decimal(p["value_nzd"]) for p in nz_holding)!=Decimal(nz_total["value_nzd"]):
        raise StageError("NZ percentage subtotal mismatch")
    if totals.get("New Zealand")!=Decimal(nz_total["value_nzd"]):
        raise StageError("NZ subset not same global country value")
    global_nz=[p for p in holding if p["country_of_risk"]=="New Zealand"]
    key=lambda p:(p["reported_name"],p["shares"],p["value_nzd"])
    if len({key(p) for p in global_nz})!=len(global_nz) or collections.Counter(map(key,global_nz))!=collections.Counter(map(key,nz_holding)):
        raise StageError("NZ subset mismatch; refuse double count")
    return {"global_rows":holding,"nz_subset_rows":nz_holding,"country_subtotals":subtotal,
            "global_grand_total":grand,"nz_subset_total":nz_total,"country_row_counts":dict(counts)}


def verify_bundle(bundle, raw, rows):
    m=json.loads((bundle/"manifest.json").read_text())
    expected={"source.json":raw}
    for n,r in rows.items():
        expected[n]="".join(json.dumps(x,ensure_ascii=False,sort_keys=True)+"\n" for x in r).encode()
    if m["source_sha256"]!=sha256_bytes(raw) or set(m["files"])!=set(expected):
        raise StageError("immutable stage manifest mismatch")
    for n,b in expected.items():
        e=m["files"][n]
        if ((bundle/n).read_bytes()!=b or e["sha256"]!=sha256_bytes(b) or e["bytes"]!=len(b)
            or e["rows"]!=(None if n=="source.json" else len(rows[n]))):
            raise StageError("stage payload mismatch: "+n)
    return m


def stage(path, output, descriptor):
    raw,modified=check_workbook(path)
    if sha256_bytes(raw)!=descriptor["original_workbook_sha256"] or len(raw)!=descriptor["original_workbook_bytes"]:
        raise StageError("source workbook changed: retain different raw vintage and review before staging")
    return stage_from_capture(read_xlsx_rows(path),modified,output,descriptor)

def stage_from_capture(records,modified,output,descriptor):
    """Normalize captured factual cells; caller verifies exact capture/source proof.
    Never treats a redacted cell envelope as the original workbook.
    """
    as_of=date.fromisoformat(descriptor["portfolio_as_of_date"]).isoformat()
    source_url=descriptor["source_url"]
    if not source_url.startswith("https://www.nzsuperfund.nz/assets/") or not source_url.endswith(".xlsx"):
        raise StageError("unexpected official workbook URL")
    if not re.fullmatch(r"[a-f0-9]{64}",descriptor["source_index_sha256"]):
        raise StageError("missing index digest")
    retrieved=iso_timestamp(descriptor["retrieved_at"],field="retrieval timestamp")
    tables=parse_tables(records,as_of)
    for field in ("global_rows","nz_subset_rows"):
        if len(tables[field])!=descriptor["expected_"+field]:
            raise StageError("unexpected source row count")
    if tables["global_grand_total"]["value_nzd"]!=descriptor["expected_global_total_nzd"]:
        raise StageError("unexpected source grand total")
    # Redacted factual extract preserves every direct equity and all NZ subset
    # quantities/values/percentages, and the original workbook SHA. No raw
    # XLSX, workbook author property, GICS or other third-party classification.
    facts={"format":"nzsf-direct-equity-facts-v1","descriptor":descriptor,
           "workbook_metadata_modified_at":modified,**tables}
    payload=(json.dumps(facts,ensure_ascii=False,sort_keys=True)+"\n").encode()
    digest=sha256_bytes(payload)
    source_id=stable_id("source",SOURCE,source_url,descriptor["original_workbook_sha256"],digest)
    doc={"source_document_id":source_id,"source":SOURCE,"jurisdiction":"NZ","source_url":source_url,
         "source_record_id":as_of,"source_sha256":digest,"original_workbook_sha256":descriptor["original_workbook_sha256"],
         "original_workbook_bytes":descriptor["original_workbook_bytes"],"source_payload_kind":"redacted_factual_extract_not_original_xlsx",
         "source_index_url":INDEX,"source_index_sha256":descriptor["source_index_sha256"],
         "source_license_sha256":descriptor.get("source_license_sha256"),"valuation_currency":"NZD","native_currency":None,
         "source_vintage_available_from":retrieved,
         "license_url":TERMS,"license_status":"publisher allows accurate, non-misleading reproduction with attribution, third-party rights excluded",
         "attribution":ATTRIBUTION,"frequency":"semiannual","retrieved_at":retrieved,
         "portfolio_as_of_date":as_of,"reported_index_upload_date":descriptor["reported_index_upload_date"],
         "workbook_metadata_modified_at":modified,"original_public_filing_date":None,
         "latest_position_specific_amendment_date":None,"coverage_type":"reported_direct_listed_equity_exposure_only",
         "source_global_row_denominator":len(tables["global_rows"]),
         "reported_nz_subset_rows":len(tables["nz_subset_rows"]),
         "reported_source_grand_total_nzd":tables["global_grand_total"]["value_nzd"],
         "denominator_basis":"published Global Equities direct listed equity rows, not full portfolio or market",
         "limitations":["Country of risk is not issuer domicile, exchange or security class.",
             "Indirect swaps and pooled investment exposures are excluded from this direct table.",
             "NZ Equities sheet is overlapping subset; do not add to global rows.",
             "Index upload and workbook modification dates are not verified initial publication or position-specific amendments.",
             "No security identifiers or share classes supplied; all canonical mappings withheld. GICS and other tabs excluded."]}
    entity={"entity_observation_id":FUND_ID,"reported_name":HOLDER,"entity_type":"institutional_asset_owner",
            "canonical_entity_id":None,"resolution_status":"source_named_unreconciled_no_manager_parent",
            "source_document_id":source_id}
    name_counts=collections.Counter(p["reported_name"].strip().casefold() for p in tables["global_rows"])
    nz_map={(p["reported_name"],p["shares"],p["value_nzd"]):p for p in tables["nz_subset_rows"]}
    positions,securities,q=[],[],[]
    for p in tables["global_rows"]:
        name=p["reported_name"]
        # Date/source-row-scoped ID, no false security identity across periods.
        security_id=stable_id("reported-security",SOURCE,descriptor["original_workbook_sha256"],p["row"])
        repeated=name_counts[name.strip().casefold()]>1
        observation_id=stable_id("position",SOURCE,descriptor["original_workbook_sha256"],"Global Equities",p["row"])
        reason="same_reported_name_multiple_rows_or_risk_countries" if repeated else "missing_security_identifiers_share_class_unresolved"
        sec={"security_id":security_id,"reported_issuer_name":name,"reported_country_of_risk":p["country_of_risk"],
             "reported_isin":None,"reported_ticker":None,"reported_share_class":None,"canonical_security_id":None,
             "resolution_status":reason,"source_document_id":source_id}
        securities.append(sec)
        q.append({"source_document_id":source_id,"position_id":observation_id,"security_id":security_id,
                  "source_sheet":"Global Equities","source_row":p["row"],"reported_name":name,
                  "reported_country_of_risk":p["country_of_risk"],"reason":reason,
                  "disposition":"hold_from_canonical_linkage_and_aggregation"})
        nz=nz_map.get((name,p["shares"],p["value_nzd"])) if p["country_of_risk"]=="New Zealand" else None
        positions.append({"position_id":observation_id,"source_document_id":source_id,"holder_observation_id":FUND_ID,
                          "reported_holder_name":HOLDER,"reported_manager_observation_id":None,"reported_manager_name":None,
                          "ultimate_parent_id":None,"parent_rollup_status":"unknown_not_inferred",
                          "security_id":security_id,"reported_issuer_name":name,"reported_country_of_risk":p["country_of_risk"],
                          "reported_isin":None,"reported_ticker":None,"reported_share_class":None,
                          "portfolio_as_of_date":as_of,"original_public_filing_date":None,
                          "latest_position_specific_amendment_date":None,"reported_index_upload_date":descriptor["reported_index_upload_date"],
                          "trade_date":None,"effective_or_transaction_date":None,
                          "shares":str(p["shares"]),"market_value":p["value_nzd"],
                          "reported_shares_raw":p["reported_shares_raw"],"reported_value_raw":p["reported_value_raw"],
                          "native_currency":None,"native_currency_basis":"underlying trading currency not reported",
                          "valuation_currency":"NZD","valuation_currency_basis":"reported GAAP Value NZD",
                          "source_vintage_available_from":retrieved,
                          "reported_holding_pct":nz["reported_ownership_pct"] if nz else None,
                          "reported_holding_pct_basis":"source NZ percentage of issued holding; no denominator shares inferred" if nz and nz["reported_ownership_pct"] is not None else None,
                          "reported_ownership_fraction_raw":nz["reported_ownership_fraction_raw"] if nz else None,
                          "ownership_denominator_shares":None,"pct_portfolio":None,
                          "source_sheet":"Global Equities","source_row":p["row"],
                          "nz_percentage_source_sheet":"NZ Equities" if nz else None,
                          "nz_percentage_source_row":nz["row"] if nz else None,
                          "coverage_type":"reported_direct_listed_equity_exposure_only",
                          "aggregation_eligibility":"withheld_pending_security_share_class_parent_and_cross_source_reconciliation",
                          "confidence":"source_reported_name_only_unreconciled"})
    bundle=finalized_bundle(output,SOURCE,payload,".json",doc,positions,[entity],securities,q,retrieved)
    m=verify_bundle(bundle,payload,{"source_documents.jsonl":[doc],"positions.jsonl":positions,"entities.jsonl":[entity],
                     "securities.jsonl":securities,"quarantine.jsonl":q})
    return bundle,{"source_document_id":source_id,"portfolio_as_of_date":as_of,"retrieved_at":retrieved,
                   "source_global_row_denominator":len(positions),"source_value_total_nzd":tables["global_grand_total"]["value_nzd"],
                   "country_row_counts":tables["country_row_counts"],"nz_overlap_rows_reconciled":len(tables["nz_subset_rows"]),
                   "nz_overlap_nzd":tables["nz_subset_total"]["value_nzd"],"overlap_rows_added":0,
                   "ambiguous_repeated_name_rows":sum(1 for x in q if x["reason"].startswith("same_reported")),
                   "missing_identifier_only_rows":sum(1 for x in q if x["reason"].startswith("missing")),
                   "eligible_canonical_positions":0,"counts":m["counts"],
                   "original_workbook_sha256":descriptor["original_workbook_sha256"],"derived_source_sha256":digest,
                   "workbook_metadata_modified_at":modified,"reported_index_upload_date":descriptor["reported_index_upload_date"],
                   "manifest_path":str(bundle.relative_to(output)/"manifest.json"),
                   "manifest_sha256":sha256_bytes((bundle/"manifest.json").read_bytes()),
                   "issuer_smoke_tests":{entity:[{"reported_name":p["reported_issuer_name"],"shares":p["shares"],
                                               "market_value_nzd":p["market_value"]}
                                               for p in positions if p["reported_issuer_name"].casefold().startswith(match)]
                                         for entity,match in (("AAPL","apple inc"),("NVDA","nvidia corp"),("KDP","keurig dr pepper"))}}


def run(input_dir, descriptor_path, output):
    descriptors=json.loads(descriptor_path.read_text())
    if not isinstance(descriptors,list) or not 1<=len(descriptors)<=2 or len({d["portfolio_as_of_date"] for d in descriptors})!=len(descriptors):
        raise StageError("batch outside two-workbook source budget")
    result=[]
    for d in sorted(descriptors,key=lambda d:d["portfolio_as_of_date"]):
        _,r=stage(input_dir/(d["portfolio_as_of_date"]+".xlsx"),output,d)
        result.append(r)
    return {"source":SOURCE,"status":"verified_source_factual_stage_only","canonical_merge_performed":False,
            "source_license_url":TERMS,"source_index_url":INDEX,"source_docs":len(result),
            "portfolio_periods":[r["portfolio_as_of_date"] for r in result],
            "source_observations":sum(r["source_global_row_denominator"] for r in result),
            "nz_subset_overlap_rows":sum(r["nz_overlap_rows_reconciled"] for r in result),
            "canonical_eligible_rows":0,"results":result}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input_dir",type=Path);p.add_argument("descriptors",type=Path)
    p.add_argument("output",type=Path);p.add_argument("receipt",type=Path)
    a=p.parse_args();r=run(a.input_dir,a.descriptors,a.output)
    a.receipt.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":main()
