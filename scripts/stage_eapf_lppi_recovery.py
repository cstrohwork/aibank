#!/usr/bin/env python3
"""UK EAPF LPPI June 2026 look-through disclosure, #75 source-only.
No GICS/ICB fields, original workbook redistribution, or inferred beneficial
holdings, shares, manager/parent, underlying currency or source amendment.
"""
import argparse,collections,json,zipfile
from decimal import Decimal,InvalidOperation
from pathlib import Path
from international_ownership_stage import (
    StageError, finalized_bundle, read_xlsx_rows, sha256_bytes, stable_id,
    valid_isin, iso_timestamp, EAPF_SOURCE, EAPF_ATTRIBUTION, OGL_V3,
)
SOURCE=EAPF_SOURCE
HOLDER="Environment Agency Pension Fund"
HOLDER_ID="institution:environment-agency-pension-fund"
HEADER=["ISIN","Issuer","Security Name","GICS Sector Name","GICS Sub-Industry Name","Country","Quantity","Market Value (£)","% of Pension Fund"]
PORT_HEADER=["Group","Portfolio","Market Value (£)"]
GROUPS=["Equities","Fixed income","Other","Private markets  (incl. property)"]
INDEX="https://www.eapf.org.uk/investment/companies-we-invest-in"
VINTAGE_URLS={
    "2026-06-30":"https://www.eapf.org.uk/investment/~/media/6636A16B41214C5790595CBECA586E1F.ashx",
}

def dec(v):
    try:
        n=Decimal(v)
        if not n.is_finite():raise InvalidOperation
        return n
    except (InvalidOperation,TypeError) as e:raise StageError("invalid source decimal") from e

def fmt(v):return format(v,"f")

def parse(rows):
    tables=collections.defaultdict(list)
    for s,i,r in rows:tables[s].append((i,r))
    if set(tables)!={"Portfolio Holdings","Lookthrough Holdings","Disclaimer"}:raise StageError("unexpected workbook sheets")
    disclaimer=" ".join(x for _,r in tables["Disclaimer"] for x in r)
    if ("Open Government Licence" not in disclaimer or "LPPI" not in disclaimer
        or "third party data sources" not in disclaimer):raise StageError("source scope/rights not confirmed")
    a=tables["Lookthrough Holdings"];b=tables["Portfolio Holdings"]
    if a[0][1][1]!=HOLDER or b[0][1][1]!=HOLDER or a[1][1]!=HEADER or b[1][1]!=PORT_HEADER:raise StageError("unexpected historical header")
    pos=[];totals=[];group=None;groups=[]
    for i,r in a[2:]:
        if any(r[9:]):raise StageError("unexpected look-through column")
        r=(r+[""]*9)[:9]
        if r[0] in GROUPS and not any(r[1:]):
            if group is not None or r[0] in groups:raise StageError("unclosed/repeated group")
            group=r[0];groups.append(group);continue
        if r[0].startswith("Total"):
            expected="Total "+group+":" if group is not None else "Total:"
            if r[0]!=expected or any(r[1:7]):raise StageError("unexpected total row")
            totals.append({"row":i,"label":r[0],"group":group,"market_value_gbp_raw":r[7],"weight_fraction_raw":r[8]})
            dec(r[7]);dec(r[8]);group=None;continue
        if group is None or not r[2] or not r[6] or not r[7] or not r[8]:raise StageError("unrecognized source holding")
        # GICS fields r[3:5] are intentionally not copied.
        pos.append({"row":i,"group":group,"reported_identifier":r[0] or None,"reported_issuer_name":r[1] or None,
                    "reported_security_name":r[2],"reported_country":r[5] or None,
                    "quantity_raw":r[6],"market_value_gbp_raw":r[7],"weight_fraction_raw":r[8]})
        for v in r[6:9]:dec(v)
    if groups!=GROUPS or len(totals)!=5 or totals[-1]["label"]!="Total:" or group is not None:raise StageError("incomplete look-through groups")
    summaries=[]
    for i,r in b[2:]:
        # Excel omits trailing blank cells and may materialize styled blanks.
        # Retain all named summary rows, require no data beyond known columns.
        if not r or not r[0] or any(r[3:]):raise StageError("unexpected summary row")
        r=(r+[""]*3)[:3]
        if r[2]:dec(r[2])
        summaries.append({"row":i,"source_label":r[0],"portfolio_name":r[1] or None,"market_value_gbp_raw":r[2] or None})
    if summaries[-1]["source_label"]!="Total:":raise StageError("missing portfolio grand total")
    residuals={}
    for t in totals:
        selected=[p for p in pos if t["group"] is None or p["group"]==t["group"]]
        mv=sum((dec(p["market_value_gbp_raw"]) for p in selected),Decimal(0))
        w=sum((dec(p["weight_fraction_raw"]) for p in selected),Decimal(0))
        residual=mv-dec(t["market_value_gbp_raw"])
        if abs(residual)>Decimal(".10"):raise StageError("lookthrough value reconciliation exceeds 10p")
        residuals[t["label"]]={"rows":len(selected),"row_value_sum_gbp":fmt(mv),"reported_total_gbp":fmt(dec(t["market_value_gbp_raw"])),
                              "value_residual_gbp":fmt(residual),"row_weight_fraction_sum":fmt(w),
                              "reported_total_weight_fraction":fmt(dec(t["weight_fraction_raw"])),
                              "weight_fraction_residual":fmt(w-dec(t["weight_fraction_raw"]))}
    diff=dec(totals[-1]["market_value_gbp_raw"])-dec(summaries[-1]["market_value_gbp_raw"])
    if abs(diff)>Decimal(".25"):raise StageError("summary vs look-through total differs materially")
    return pos,totals,summaries,residuals,fmt(diff)

def run(path,descriptor,out):
    raw=path.read_bytes()
    if not 0<len(raw)<=10*1024*1024 or len(raw)!=descriptor["bytes"] or sha256_bytes(raw)!=descriptor["sha256"]:raise StageError("source vintage pin mismatch")
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>1000 or sum(x.file_size for x in z.infolist())>120*1024*1024 or z.testzip() is not None:raise StageError("workbook budget/CRC")
    retrieved=iso_timestamp(descriptor["retrieved_at"],field="retrieved_at")
    asof=descriptor["portfolio_as_of_date"]
    if asof not in VINTAGE_URLS or descriptor["source_url"]!=VINTAGE_URLS[asof] or descriptor["sha256"]!="17d8547179983d184eac83a40e26d3bf665775616c625ebf5531856eb9bd9224":raise StageError("unreviewed vintage")
    pos,totals,summaries,residuals,diff=parse(read_xlsx_rows(path))
    if len(pos)!=4871 or len(pos)!=descriptor["expected_lookthrough_rows"]:raise StageError("source census mismatch")
    # Preserve a redacted, immutable factual source representation and original
    # workbook fingerprint. No proprietary classifications or raw XLSX in stage.
    facts={"format":"EAPF-lppi-lookthrough-facts-v1","descriptor":descriptor,
           "lookthrough_rows":pos,"lookthrough_totals":totals,"portfolio_summary_rows_nonadditive":summaries}
    payload=(json.dumps(facts,ensure_ascii=False,sort_keys=True)+"\n").encode()
    digest=sha256_bytes(payload);source_id=stable_id("source",SOURCE,descriptor["source_url"],descriptor["sha256"],digest)
    doc={"source_document_id":source_id,"source":SOURCE,"jurisdiction":"GB","source_url":descriptor["source_url"],"source_index_url":INDEX,
         "source_record_id":"eapf-lppi-"+asof,"source_sha256":digest,"original_workbook_sha256":descriptor["sha256"],"original_workbook_bytes":len(raw),
         "source_payload_kind":"redacted_factual_extract_not_original_xlsx","license_url":OGL_V3,"license_status":"OGL v3 factual holdings; third-party GICS/ICB omitted",
         "attribution":EAPF_ATTRIBUTION,"portfolio_as_of_date":asof,"retrieved_at":retrieved,"source_vintage_available_from":descriptor["retrieved_at"],"original_public_filing_date":None,
         "latest_position_specific_amendment_date":None,"frequency":"quarterly","coverage_type":"reported_fund_lookthrough_mixed_instruments_not_registered_or_beneficial_holdings",
         "source_row_denominator":len(pos),"reported_pool_name":"LPPI",
         "limitations":["Workbook links identify quarter-end; no initial public filing date verified.",
                        "Look-through rows include cash, derivatives, fixed income and private markets; quantity is not necessarily shares.",
                        "Disclosed summary vs look-through total discrepancy is retained; June-only 25p bounded threshold. Source date identified by prior exact acquisition descriptor, not download date.",
                        "Portfolio summary non-additive; do not sum with underlying look-through exposures or other EAPF fund/manager holdings.",
                        "GBP value currency only; underlying trading currency not disclosed. Source country label not confirmed domicile.",
                        "GICS and ICB proprietary fields excluded, raw workbook not in stage."]}
    entity={"entity_observation_id":HOLDER_ID,"reported_name":HOLDER,"entity_type":"institutional_asset_owner","canonical_entity_id":None,
            "resolution_status":"source_named_lookthrough_unreconciled","source_document_id":source_id}
    count=collections.Counter(p["reported_identifier"] for p in pos if p["reported_identifier"])
    positions=[];securities=[];q=[];reasons=collections.Counter()
    for p in pos:
        id=p["reported_identifier"];valid=bool(id and valid_isin(id))
        sid=stable_id("reported-security",SOURCE,digest,p["row"]);pid=stable_id("position",SOURCE,digest,p["row"])
        flags=["lookthrough_not_verified_legal_or_beneficial_holding","instrument_class_quantity_and_cross_source_unreconciled"]
        if not id:flags.append("missing_identifier")
        elif not valid:flags.append("invalid_source_isin_field")
        if id and count[id]>1:flags.append("repeated_identifier_across_or_within_group_hold")
        if dec(p["market_value_gbp_raw"])<0:flags.append("negative_reported_value")
        reasons.update(flags)
        security={"security_id":sid,"source_document_id":source_id,"reported_isin":id,"reported_isin_valid":valid,
                  "reported_issuer_name":p["reported_issuer_name"],"reported_security_name":p["reported_security_name"],
                  "reported_country":p["reported_country"],"reported_share_class":None,"canonical_security_id":None,
                  "resolution_status":"source_identifier_only_unreconciled"}
        securities.append(security)
        q.append({"source_document_id":source_id,"position_id":pid,"security_id":sid,"source_sheet":"Lookthrough Holdings",
                  "source_row":p["row"],"reasons":flags,"disposition":"hold_from_canonical_linkage_and_aggregation"})
        positions.append({"position_id":pid,"source_document_id":source_id,"source":SOURCE,"frequency":"quarterly",
                          "holder_observation_id":HOLDER_ID,"reported_holder_name":HOLDER,"reported_pool_name":"LPPI",
                          "reported_manager_observation_id":None,"ultimate_parent_id":None,"parent_rollup_status":"unknown_not_inferred",
                          "security_id":sid,"reported_isin":id,"reported_isin_valid":valid,
                          "reported_issuer_name":p["reported_issuer_name"],"reported_security_name":p["reported_security_name"],
                          "reported_country":p["reported_country"],"reported_share_class":None,"source_group":p["group"],
                          "portfolio_as_of_date":asof,"source_vintage_available_from":descriptor["retrieved_at"],"original_public_filing_date":None,"latest_position_specific_amendment_date":None,
                          "trade_date":None,"effective_or_transaction_date":None,"reported_quantity":fmt(dec(p["quantity_raw"])),
                          "shares":None,"quantity_basis":"source quantity; not verified equity shares","native_currency":None,
                          "market_value_currency":"GBP","market_value":fmt(dec(p["market_value_gbp_raw"])),
                          "pct_portfolio":fmt(dec(p["weight_fraction_raw"])*100),"source_weight_fraction_raw":p["weight_fraction_raw"],
                          "reported_holding_pct":None,"ownership_denominator_shares":None,"source_sheet":"Lookthrough Holdings","source_row":p["row"],
                          "coverage_type":doc["coverage_type"],"aggregation_eligibility":"withheld_lookthrough_class_and_cross_source_reconciliation",
                          "confidence":"source_reported_lookthrough_unreconciled"})
    bundle=finalized_bundle(out,SOURCE,payload,".json",doc,positions,[entity],securities,q,retrieved)
    m=json.loads((bundle/"manifest.json").read_text())
    expected={"source.json":payload}
    for n,rows in (("source_documents.jsonl",[doc]),("positions.jsonl",positions),("entities.jsonl",[entity]),("securities.jsonl",securities),("quarantine.jsonl",q)):
        expected[n]="".join(json.dumps(x,ensure_ascii=False,sort_keys=True)+"\n" for x in rows).encode()
    if set(m["files"])!=set(expected) or m["source_sha256"]!=digest:raise StageError("manifest mismatch")
    for n,data in expected.items():
        if (bundle/n).read_bytes()!=data or m["files"][n]["sha256"]!=sha256_bytes(data) or m["files"][n]["bytes"]!=len(data):raise StageError("immutable replay mismatch")
    return {"source":SOURCE,"original_workbook_sha256":descriptor["sha256"],"derived_source_sha256":digest,"portfolio_as_of_date":asof,
            "source_rows":len(pos),"counts":m["counts"],"quarantine_reasons":dict(reasons),"canonical_eligible_rows":0,
            "source_group_counts":dict(collections.Counter(p["group"] for p in pos)),"reconciliation":residuals,
            "portfolio_summary_nonadditive_rows":len(summaries),"summary_vs_lookthrough_grand_total_diff_gbp":diff,
            "manifest_path":str((bundle/"manifest.json").relative_to(out)),"manifest_sha256":sha256_bytes((bundle/"manifest.json").read_bytes()),
            "smokes":[{"row":p["row"],"identifier":p["reported_identifier"],"name":p["reported_security_name"],"reported_quantity":p["quantity_raw"],"value_gbp":p["market_value_gbp_raw"]} for p in pos if p["reported_identifier"] in {"US0378331005","US67066G1040","US49271V1008"}],
            "canonical_merge_performed":False,"prior_raw_artifact_id":17633621031,"recovery_source_requests":0,"supersedes_pre_correction_interpretation_only":True}

def main():
    p=argparse.ArgumentParser();p.add_argument("workbook",type=Path);p.add_argument("descriptor",type=Path);p.add_argument("output",type=Path);p.add_argument("receipt",type=Path)
    a=p.parse_args();r=run(a.workbook,json.loads(a.descriptor.read_text()),a.output)
    a.receipt.write_text(json.dumps(r,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__":main()
