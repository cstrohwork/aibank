#!/usr/bin/env python3
"""Read-only QA of four permanently pinned manual EDINET extracts, no network.

Use original fixture bytes (not reconstructed PDFs). Output is a field-policy
receipt for #75, not an import, corrected vintage, or canonical writer.
"""
import argparse
import hashlib
import io
import json
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

PINS = {
    "artifact139": "6293872a1c705e1e3ff37e7fd96146933cfc2ccdc4defa348704aa1bad1c170e",
    "facts139": "dd2c77557af7156bb292b8f93eca9257536d37fd5ef7d13580cb28588b1f01f4",
    "status139": "f9277d18f87d37aa46b78d550b0a4fe8f215212065c779b1e12d1d91f02c0247",
    "facts275": "31d137dbf9b48506a8627590404988eb95dbd5481f9f929cadf04a4d4208bd4b",
    "envelope275": "6816b137ab0d458fad4e54c05154071abaa1eee9ffe9b159ea22f183fcfcd75f",
}
MANIFEST275 = "f083fad2f17bd3fb02f126675688ba7af698d80ccd6bfea9f6e817cc70d37cda"
FACTS139 = "edinet-manual-facts-2026-12-23.json"
STATUS139 = "edinet-manual-status.json"
NULL_POSITION = ("portfolio_as_of_date", "shares", "market_value", "trade_date", "voting_rights",
                 "reported_isin", "reported_share_class", "ultimate_parent_id", "latest_position_specific_amendment_date")
def require(condition, message):
    if not condition:
        raise ValueError(message)
def digest(value):
    return hashlib.sha256(value).hexdigest()
def verify_pin(value, key):
    require(digest(value) == PINS[key], "external pin mismatch: " + key)
def lines(value):
    return [json.loads(line) for line in value.splitlines() if line.strip()]
def same(a,b,message):
    require(a == b, message)
def audit_bundle(bundle, expected_manifest, source_facts):
    mraw=bundle["manifest.json"]
    same(digest(mraw),expected_manifest,"manifest pin mismatch")
    m=json.loads(mraw)
    same(set(bundle),set(m["files"])|{"manifest.json"},"payload inventory mismatch")
    require(not m["canonical_merge_performed"],"canonical marker")
    for name,entry in m["files"].items():
        raw=bundle[name]
        same(len(raw),entry["bytes"],"payload bytes: "+name)
        same(digest(raw),entry["sha256"],"payload hash: "+name)
        if entry["rows"] is not None:
            same(len(lines(raw)),entry["rows"],"payload rows: "+name)
    f=json.loads(bundle["source.json"])["facts"]
    same(f,source_facts[f["document_id"]],"source facts differ")
    same(digest(bundle["source.json"]),m["source_sha256"],"derived source hash mismatch")
    p,=lines(bundle["positions.jsonl"]); d,=lines(bundle["source_documents.jsonl"])
    e,=lines(bundle["entities.jsonl"]); s,=lines(bundle["securities.jsonl"])
    q=lines(bundle["quarantine.jsonl"])
    for row in (p,e,s,*q):
        same(row["source_document_id"],d["source_document_id"],"cross-document reference")
    same(p["holder_observation_id"],e["entity_id"],"holder link")
    same(p["security_id"],s["security_id"],"security link")
    same(p["source_record_id"],f["document_id"],"record ID")
    same(d["source_record_id"],f["document_id"],"document ID")
    same(d["original_pdf_bytes"],f["pdf_bytes"],"PDF size metadata")
    same(d["original_pdf_sha256"],f["pdf_sha256"],"PDF digest metadata")
    same(d["source_sha256"],m["source_sha256"],"document extract hash")
    same(d["retrieved_at"],f["retrieved_at"],"retrieval mismatch")
    same(d["source_url"],f["source_url"],"source URL mismatch")
    same(e["reported_edinet_code"],f["filer_edinet_code"],"filer code")
    same(e["reported_name"],f["filer_name"],"filer name")
    same(s["reported_local_security_code"],f["securities_code"],"local issuer code")
    same(s["reported_issuer_name"],f["issuer_name"],"issuer name")
    require(e["canonical_entity_id"] is None and s["canonical_security_id"] is None,"canonical IDs inferred")
    for key in NULL_POSITION:
        require(key in p and p[key] is None,"unsafe legacy field "+key)
    require(d["portfolio_as_of_date"] is None and d.get("public_dissemination_date") is None and d["public_dissemination_timestamp"] is None,"unverified public or portfolio date")
    require(p["aggregation_eligibility"].startswith("withheld_") and q,"missing hold")
    same(d["frequency"],"event_driven_threshold_disclosure","not a portfolio schedule")
    same(p["coverage_type"],"threshold_not_full_portfolio","not full portfolio")
    same(p["reported_denominator_date"],f["denominator_date"],"denominator date")
    same(p["reported_threshold_position_date"],f["obligation_date"],"event date")
    same(p["reported_filing_date"],f["filing_date"],"submission date")
    same(d["reported_filing_date"],f["filing_date"],"document submission date")
    require(date.fromisoformat(f["denominator_date"]) == date.fromisoformat(f["obligation_date"]) <= date.fromisoformat(f["filing_date"]) <= datetime.fromisoformat(f["retrieved_at"]).date(),"chronology")
    same(int(p["reported_threshold_share_equivalent_count"]),f["reported_total"],"economic total")
    same(int(p["reported_issued_share_denominator"]),f["issued_shares"],"denominator")
    same(Decimal(p["reported_threshold_holding_pct"]),Decimal(f["reported_pct"]),"stated percentage")
    actual_ratio=Decimal(f["reported_total"])*100/Decimal(f["issued_shares"]+(f["potential_total"] or 0))
    require(abs(actual_ratio-Decimal(f["reported_pct"])) <= Decimal("0.01"),"ratio reconciliation")
    if "contract_stock" in f:
        same(int(p["reported_statutory_contract_stock_count"]),f["contract_stock"],"contract units")
        same(int(p["reported_statutory_direct_stock_count"]),f["direct_stock"],"statutory direct units")
        same(f["reported_total"],f["contract_total"],"contract total")
        require(f["direct_total"]==f["potential_total"]==0,"direct/potential contract components")
        kind="statutory_contract_authority_equivalents"
    elif f["explicit_zero_stock"]:
        require(f["reported_total"]==0 and f["potential_total"] is None and f["warrant_equivalents"] is None and f["convertible_equivalents"] is None,"explicit total zero cannot supply absent components")
        kind="explicit_reported_threshold_total_zero_not_ordinary_shares"
    else:
        same(f["warrant_equivalents"]+f["convertible_equivalents"],f["potential_total"],"potential components")
        same(f["reported_total"],f["potential_total"],"potential numerator")
        same(int(p["reported_warrant_equivalents"]),f["warrant_equivalents"],"warrants")
        same(int(p["reported_convertible_equivalents"]),f["convertible_equivalents"],"convertibles")
        kind="potential_warrants_convertibles_equivalents"
    funding=None
    if "acquisition_funds_jpy_thousands" in f:
        same(int(p["reported_acquisition_funds"]),f["acquisition_funds_jpy_thousands"]*1000,"funding unit")
        same(p["reported_acquisition_funds_currency"],"JPY","funding currency")
        same(p["native_currency"],"JPY","legacy funding-currency alias")
        funding={"amount":p["reported_acquisition_funds"],"currency":"JPY","basis":"reported acquisition funding, not position valuation"}
    original=p["original_public_filing_source_record_id"]
    if original:
        require(original in source_facts,"initial record absent")
        orig=source_facts[original]
        same(orig["filer_edinet_code"],f["filer_edinet_code"],"initial filer")
        same(orig["securities_code"],f["securities_code"],"initial local issuer")
        same(p["original_public_filing_date"],orig["filing_date"],"initial stated submission")
        if original!=f["document_id"]:
            same(orig["reported_pct"],f["previous_pct"],"source-only initial percentage")
            same(orig.get("partnership_name"),f.get("partnership_name"),"initial partnership")
    else:
        require(p["original_public_filing_date"] is None,"initial date without source")
    same(p["latest_position_specific_disclosure_date"],f["filing_date"],"legacy disclosure alias")
    # Existing source observations are intentionally unchanged. The aliases below
    # are forbidden for public-availability/valuation/ownership release.
    return {
        "source_record_id": f["document_id"], "source_document_id":d["source_document_id"],
        "position_observation_id":p["position_id"], "derived_source_sha256":m["source_sha256"],
        "manifest_sha256":expected_manifest,"original_pdf_sha256_lane_attested":f["pdf_sha256"],
        "source_url":d["source_url"],"reported_filer_code":f["filer_edinet_code"],
        "reported_local_issuer_code":f["securities_code"],"source_holder_observation_id":e["entity_id"],
        "source_security_observation_id":s["security_id"],"reported_grain":kind,
        "reported_total":str(f["reported_total"]),"reported_percentage":f["reported_pct"],
        "ratio_recomputed":str(actual_ratio.quantize(Decimal("0.000001"))),
        "reported_issued_denominator":str(f["issued_shares"]),
        "reported_obligation_date":f["obligation_date"],"reported_denominator_date":f["denominator_date"],
        "reported_submission_date":f["filing_date"],"reported_initial_submission_date":p["original_public_filing_date"],
        "related_initial_report":original,"reported_latest_position_submission_date":f["filing_date"],
        "first_observed_source_retrieval_at":f["retrieved_at"],"knowledge_cutoff_basis":"capture time only; cannot prove earlier public availability",
        "strict_public_and_portfolio_fields": { k:None for k in (*NULL_POSITION,"native_currency","original_public_filing_date","latest_position_specific_disclosure_date","public_dissemination_date","public_dissemination_timestamp","canonical_entity_id","canonical_security_id")},
        "funding":funding,"legacy_quarantine_reasons":[x["reason"] for x in q],
        "additional_hold_reasons":["public_submission_disclosure_alias_not_verified_public_availability","canonical_holder_instrument_class_unresolved","threshold_not_portfolio"]
             +(["acquisition_funding_currency_not_native_position_currency"] if funding is not None else []),
        "canonical_eligible":False,
        "raw_pdf_reopened":False,"coverage":"selected manual threshold facts only"
    }

def audit(zipraw, facts139, status139, facts275, envelope275):
    for key, raw in (("artifact139",zipraw),("facts139",facts139),("status139",status139),("facts275",facts275),("envelope275",envelope275)):
        verify_pin(raw,key)
    facts=json.loads(facts139)+json.loads(facts275)
    source_facts={f["document_id"]:f for f in facts}
    same(len(source_facts),4,"duplicate document IDs")
    status=json.loads(status139)
    checked=0; output=[]
    with ZipFile(io.BytesIO(zipraw)) as z:
        require(z.testzip() is None,"ZIP CRC")
        same(len(z.namelist()),23,"ZIP path count")
        same(z.read(FACTS139),facts139,"branch fact file vs artifact")
        same(z.read(STATUS139),status139,"branch receipt vs artifact")
        for item in status["manifests"]:
            manifest_path="staged/"+item["path"]
            prefix=manifest_path.rsplit("/",1)[0]+"/"
            bundle={n.removeprefix(prefix):z.read(n) for n in z.namelist() if n.startswith(prefix)}
            output.append(audit_bundle(bundle,item["sha256"],source_facts))
            checked+=6
        require(not any(n.endswith(".pdf") for n in z.namelist()),"raw PDF redistributed")
    env=json.loads(envelope275)
    bundle={name:value.encode("utf-8") for name,value in env["files"].items()}
    same(env["bundle_source_sha256"],digest(bundle["source.json"]),"envelope source SHA")
    output.append(audit_bundle(bundle,MANIFEST275,source_facts))
    checked+=6
    output.sort(key=lambda row:row["source_record_id"])
    same(set(row["source_record_id"] for row in output),set(source_facts),"selected ID coverage")
    same(len(set(row["position_observation_id"] for row in output)),4,"position ID collision")
    require(all(not row["canonical_eligible"] for row in output),"all observations held")
    return {"schema":"edinet-retained-source-release-hold-r59-v1",
      "purpose":"independent source-only admission field-policy receipt for #75; original immutable evidence unchanged",
      "main_pin":"8868310bc1e50d0d9521dac7be5f36f2d150aac0","pr139":"50f088922819bf41447864fbb7229fbe27cc903b",
      "pr275":"7f393bc72fc086735967b048579a2552f3b5d107","artifact139_id":17650219277,
      "artifact139_run":51305073943,"external_pins":PINS,"manifest_payload_checks":checked,
      "raw_source_pdf_checks":0,"source_acquisition_gets":0,"new_positions":0,"canonical_writes":0,
      "selected_documents":4,"distinct_reported_filer_codes":len(set(row["reported_filer_code"] for row in output)),
      "distinct_local_issuer_codes":len(set(row["reported_local_issuer_code"] for row in output)),
      "original_public_date_aliases":sum(bool(row["reported_initial_submission_date"]) for row in output),
      "latest_disclosure_date_aliases":len(output),"currency_aliases":sum(row["funding"] is not None for row in output),
      "existing_quarantine_flags":sum(len(row["legacy_quarantine_reasons"]) for row in output),
      "held_positions":len(output),"canonical_eligible":0,"portfolio_as_of_coverage":0,
      "marketwide_denominator":None,"coverage_denominator":"four retained selected documents, not population",
      "attribution":"Japan FSA EDINET PDL1.0 transformed factual extracts; §2.2 no mechanical acquisition outside permitted API; no new accounts; PDF rights/privacy preserved",
      "rows":output,
      "next_action":"#75 review typed threshold source-only stage admission; no public PIT timestamp, portfolio/ordinary shares, parent/fund or canonical identifiers; #53 dated identity crosswalk required; no automated government source requests"}
def read_inputs(root):
    return tuple((root/name).read_bytes() for name in ("edinet139.zip",FACTS139,STATUS139,"edinet-contract-threshold-facts-2026-12-24.json","edinet-contract-threshold-handoff-2026-12-24.json"))
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    print(json.dumps(audit(*read_inputs(args.root)),indent=2,sort_keys=True,ensure_ascii=False))
