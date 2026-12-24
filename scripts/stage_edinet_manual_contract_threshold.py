#!/usr/bin/env python3
"""Offline EDINET pre-May-2026 special-category corporate threshold facts.

Only individually selected public downloads; never scrape or use network.
Retain numerical/legal-entity facts and PDF digest, not third-party PDF copies
or personal contact details. This is contractual authority, not owned shares.
"""
from __future__ import annotations
import argparse
import json
import re
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id

SOURCE = "edinet_manual_threshold"
TERMS = "https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/WZEK0030.html"
PDL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
URL = "https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/"
MAX_BYTES=2*1024*1024
MAX_DOCS=3
NUM=r"([0-9][0-9,]*)"
JDATE=r"令和([0-9]+)年([0-9]+)月([0-9]+)日"
KEYS=set("format document_id source_url pdf_sha256 pdf_bytes retrieved_at filer_name filer_edinet_code issuer_name securities_code obligation_date filing_date denominator_date holder_count direct_stock contract_stock other_total direct_total contract_total deductions_transfer deductions_joint reported_total potential_total issued_shares reported_pct".split())

def one(p,t,label):
    hits=re.findall(p,t,re.M)
    if len(hits)!=1: raise StageError("missing or ambiguous "+label)
    return hits[0]
def n(s):
    if not re.fullmatch(r"\d+|\d{1,3}(?:,\d{3})+",s): raise StageError("bad integer")
    return int(s.replace(",",""))
def day(m): return date(int(m[0])+2018,int(m[1]),int(m[2])).isoformat()
def value(label,code,t):
    return n(one(r"^\s*"+label+r"\s*\n\s*"+code+r"\s+"+NUM+r"\s*$",t,label))
def parse_pdf(pdf,retrieved_at):
    raw=pdf.read_bytes()
    if not raw.startswith(b"%PDF-") or not 0<len(raw)<=MAX_BYTES: raise StageError("invalid manual PDF")
    t=subprocess.run(["pdftotext","-layout",str(pdf),"-"],capture_output=True,check=True,timeout=30).stdout.decode()
    c=t.split("\f")[0]
    if "EDINET提出書類" not in c or "大量保有報告書（特例対象株券等）" not in c: raise StageError("not special category")
    one(r"^【提出書類】\s+大量保有報告書\s*$",c,"initial")
    one(r"^【根拠条文】\s+法第27条の26第1項\s*$",c,"statute")
    filer,code=one(r"^\s*(.+株式会社)\((E\d{5})\)\s*$",c,"corporate filer")
    if one(r"^\s*氏名又は名称\s+(.+株式会社)\s*$",t,"corporate holder")!=filer.strip(): raise StageError("holder mismatch")
    one(r"^\s*個人・法人の別\s+法人（株式会社）\s*$",t,"corporate")
    one(r"^\s*投資信託、投資一任契約に基づく運用を目的として保有するもの\s*$",t,"contract management purpose")
    stock=one(r"^\s*株券又は投資証券等（株・口）[ \t]+"+NUM+r"[ \t]+"+NUM+r"[ \t]*$",t,"direct and contract stock")
    sums=one(r"^\s*合計（株・口）\s+O\s+"+NUM+r"\s+P\s+"+NUM+r"\s+Q\s+"+NUM+r"\s*$",t,"statutory columns O/P/Q")
    # Layout must explicitly label all three columns in statutory order.
    one(r"法第27条の23\s+法第27条の23\s+法第27条の23\s*\n\s*第3項本文\s+第3項第1号\s+第3項第2号",t,"column labels")
    f={"format":"edinet-contract-threshold-facts-v1","document_id":pdf.stem,"source_url":URL+pdf.stem+".pdf",
       "pdf_sha256":sha256_bytes(raw),"pdf_bytes":len(raw),"retrieved_at":iso_timestamp(retrieved_at,field="retrieved_at"),
       "filer_name":filer.strip(),"filer_edinet_code":code,"issuer_name":one(r"^\s*発行者の名称\s+((?:株式会社[^\n]+|[^\n]+株式会社))\s*$",t,"issuer").strip(),
       "securities_code":one(r"^\s*証券コード\s+([0-9A-Z]{4})\s*$",t,"security code"),
       "holder_count":int(one(r"^【提出者及び共同保有者の総数（名）】\s+(\d+)\s*$",c,"holder count")),
       "obligation_date":day(one(r"^【報告義務発生日】\s+"+JDATE+r"\s*$",c,"obligation date")),
       "filing_date":day(one(r"^【提出日】\s+"+JDATE+r"\s*$",c,"filing date")),
       "denominator_date":day(one(r"^\s*（"+JDATE+r"現在）\s*$",t,"denominator date")),
       "direct_stock":n(stock[0]),"contract_stock":n(stock[1]),"direct_total":n(sums[0]),"other_total":n(sums[1]),"contract_total":n(sums[2]),
       "deductions_transfer":n(one(r"信用取引により譲渡したことにより\s*\n\s*R\s+"+NUM+r"\s*$",t,"transfer deductions")),
       "deductions_joint":n(one(r"共同保有者間で引渡請求権等の権利が\s*\n\s*S\s+"+NUM+r"\s*$",t,"joint deductions")),
       "reported_total":value("保有株券等の数（総数）","T",t),"potential_total":value("保有潜在株券等の数","U",t),
       "issued_shares":value("発行済株式等総数（株・口）","V",t),
       "reported_pct":one(r"上記提出者の株券等保有割合（％）\s*\n\s*(\d+\.\d{2})\s*\n\s*（T/",t,"percentage")}
    check(f);return f
def check(f):
    if set(f)!=KEYS or f["format"]!="edinet-contract-threshold-facts-v1": raise StageError("unexpected fact fields")
    if not re.fullmatch(r"S[0-9A-Z]{7}",f["document_id"]) or f["source_url"]!=URL+f["document_id"]+".pdf" or not re.fullmatch(r"[a-f0-9]{64}",f["pdf_sha256"]) or type(f["pdf_bytes"]) is not int or not 0<f["pdf_bytes"]<=MAX_BYTES: raise StageError("invalid source provenance")
    if f["holder_count"]!=1 or not re.fullmatch(r"E\d{5}",f["filer_edinet_code"]) or not re.fullmatch(r"[0-9A-Z]{4}",f["securities_code"]):raise StageError("ambiguous identity")
    if not all(re.fullmatch(r"(?:株式会社[^\n\r]+|[^\n\r]+株式会社)",f[x]) for x in ("filer_name","issuer_name")):raise StageError("not corporate identity")
    if not (date.fromisoformat(f["denominator_date"])==date.fromisoformat(f["obligation_date"])<=date.fromisoformat(f["filing_date"])<date(2026,5,1)): raise StageError("unsupported chronology/layout")
    counts=[f[k] for k in ("direct_stock","contract_stock","direct_total","other_total","contract_total","deductions_transfer","deductions_joint","reported_total","potential_total","issued_shares")]
    if not all(type(x) is int and x>=0 for x in counts):raise StageError("invalid count")
    if any((f["direct_stock"],f["direct_total"],f["other_total"],f["deductions_transfer"],f["deductions_joint"],f["potential_total"])) or not 0<f["reported_total"]==f["contract_stock"]==f["contract_total"]<=f["issued_shares"]:raise StageError("mixed/ambiguous statutory exposure")
    if not re.fullmatch(r"\d+\.\d{2}",f["reported_pct"]) or abs(Decimal(f["reported_total"])*100/f["issued_shares"]-Decimal(f["reported_pct"]))>Decimal("0.01"):raise StageError("threshold mismatch")
    iso_timestamp(f["retrieved_at"],field="retrieved_at")

def stage_facts(facts,output):
    if not 1<=len(facts)<=MAX_DOCS or len({f["document_id"] for f in facts})!=len(facts):raise StageError("duplicate/budget")
    for f in facts: check(f)
    bundles=[]
    for f in facts:
        raw=(json.dumps({"facts":f,"adapter_contract":f["format"]},sort_keys=True,ensure_ascii=False)+"\n").encode()
        digest=sha256_bytes(raw)
        d=stable_id("source",SOURCE,f["document_id"],f["pdf_sha256"],digest)
        h=stable_id("reported-holder",SOURCE,f["filer_edinet_code"],None)
        s=stable_id("reported-security",SOURCE,f["securities_code"])
        dp={"source_document_id":d,"source":SOURCE,"jurisdiction":"JP","source_url":f["source_url"],"source_record_id":f["document_id"],"source_sha256":digest,"original_pdf_sha256":f["pdf_sha256"],"original_pdf_bytes":f["pdf_bytes"],"source_payload_kind":"redacted_derived_factual_extract_not_original_pdf","retrieved_at":f["retrieved_at"],"license_url":PDL,"source_terms_url":TERMS,"license_status":"PDL1.0 factual data; third-party rights retained; no mechanical website acquisition","attribution":"CapitalSignal transformed factual data from FSA EDINET public report; PDL1.0","frequency":"event_driven_threshold_disclosure","coverage_type":"selected_manual_threshold_reports_not_full_portfolio","reported_filing_date":f["filing_date"],"portfolio_as_of_date":None,"document_type":"initial_special_category","public_dissemination_timestamp":None,"public_dissemination_date":None}
        e={"entity_id":h,"reported_name":f["filer_name"],"reported_edinet_code":f["filer_edinet_code"],"entity_type":"corporate_threshold_filer","canonical_entity_id":None,"resolution_status":"unresolved_filer_fund_firm_not_beneficial_owner","source_document_id":d}
        sec={"security_id":s,"reported_issuer_name":f["issuer_name"],"reported_local_security_code":f["securities_code"],"reported_isin":None,"reported_share_class":None,"canonical_security_id":None,"resolution_status":"local_code_issuer_unreconciled_share_class","source_document_id":d}
        p={"position_id":stable_id("position-observation",SOURCE,f["document_id"],f["pdf_sha256"]),"source_document_id":d,"source_record_id":f["document_id"],"holder_observation_id":h,"security_id":s,"reported_holder_name":f["filer_name"],"reported_issuer_name":f["issuer_name"],"reported_local_security_code":f["securities_code"],"reported_isin":None,"reported_share_class":None,"portfolio_as_of_date":None,"reported_threshold_position_date":f["obligation_date"],"reported_threshold_position_date_basis":"stated reporting obligation and issued denominator date coincide","reported_denominator_date":f["denominator_date"],"reported_filing_date":f["filing_date"],"original_public_filing_date":f["filing_date"],"original_public_filing_date_basis":"stated submission date of publicly retrieved initial report; dissemination date independently unverified","original_public_filing_source_record_id":f["document_id"],"latest_position_specific_disclosure_date":f["filing_date"],"latest_position_specific_disclosure_date_basis":"stated submission date; dissemination independently unverified","latest_position_specific_amendment_date":None,"trade_date":None,"reported_statutory_direct_stock_count":"0","reported_statutory_contract_stock_count":str(f["contract_stock"]),"reported_statutory_other_total":"0","reported_threshold_share_equivalent_count":str(f["reported_total"]),"reported_potential_share_equivalents":"0","reported_issued_share_denominator":str(f["issued_shares"]),"reported_threshold_holding_pct":f["reported_pct"],"shares":None,"voting_rights":None,"market_value":None,"native_currency":None,"ultimate_parent_id":None,"parent_rollup_status":"unresolved_contract_manager_fund_firm","coverage_type":"threshold_not_full_portfolio","aggregation_eligibility":"withheld_nonadditive_contractual_authority","confidence":"reported_threshold_total_unreconciled"}
        q=[{"source_document_id":d,"reason":"contractual_authority_not_direct_beneficial_ownership","reported_edinet_filer_code":f["filer_edinet_code"],"reported_security_code":f["securities_code"]},{"source_document_id":d,"reason":"fund_firm_parent_and_share_class_unresolved","reported_edinet_filer_code":f["filer_edinet_code"],"reported_security_code":f["securities_code"]}]
        b=finalized_bundle(output,SOURCE,raw,".json",dp,[p],[e],[sec],q,f["retrieved_at"])
        manifest=json.loads((b/"manifest.json").read_text())
        expected={"source.json":raw}
        for name,rows in {"source_documents.jsonl":[dp],"positions.jsonl":[p],"entities.jsonl":[e],"securities.jsonl":[sec],"quarantine.jsonl":q}.items():expected[name]="".join(json.dumps(row,sort_keys=True,ensure_ascii=False)+"\n" for row in rows).encode()
        if set(manifest["files"])!=set(expected) or manifest["source_sha256"]!=digest:raise StageError("manifest mismatch")
        for name,payload in expected.items():
            entry=manifest["files"][name]
            if (b/name).read_bytes()!=payload or entry["sha256"]!=sha256_bytes(payload) or entry["bytes"]!=len(payload) or entry["rows"]!=(None if name=="source.json" else payload.count(b"\n")):raise StageError("payload mismatch "+name)
        bundles.append(b)
    return bundles
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sp=p.add_subparsers(dest="command",required=True)
    x=sp.add_parser("extract");x.add_argument("pdf",type=Path);x.add_argument("output",type=Path);x.add_argument("--retrieved-at",required=True)
    x=sp.add_parser("stage");x.add_argument("facts",type=Path);x.add_argument("output",type=Path)
    a=p.parse_args()
    if a.command=="extract":a.output.write_text(json.dumps([parse_pdf(a.pdf,a.retrieved_at)],ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    else:
        for b in stage_facts(json.loads(a.facts.read_text()),a.output):print(b)
if __name__=="__main__":main()
