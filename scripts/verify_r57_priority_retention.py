#!/usr/bin/env python3
"""Verify two already-retained international artifacts and produce a minimal
attributed factual retention envelope, not a canonical loader/writer.

Usage: python verify_r57_priority_retention.py TW_ARTIFACT.zip HU_ARTIFACT.zip
Requires pdftotext (for verifying TW raw PDF ranks). Emits JSON; never downloads.
"""
import collections
import decimal
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from zipfile import ZipFile

D = decimal.Decimal
PINS = {
    "tw": (17764949201, 51580792992, "2027-01-23T12:02:35Z", "aee086a2369395e841f2b3fe11cab767d09568e4cbe61c3f50033e0570023516"),
    "hu": (17888298670, 51887942298, "2027-01-25T03:05:36Z", "92538ed68651357ec28b8106f12c5fdbaed2d0a4696a6c123b3fa72d520fbdc9"),
}
DATE = "2026-06-30"

def sha(b): return hashlib.sha256(b).hexdigest()
def req(ok, reason):
    if not ok: raise ValueError(reason)
def parse_lines(b):
    return [(json.loads(line), sha(line)) for line in b.splitlines(keepends=True)]
def normal(s): return unicodedata.normalize("NFKC", s).strip()
def select(obj, keys): return {k: obj[k] for k in keys}
def load_bundle(z, name, msha):
    raw = z.read(name); m = json.loads(raw)
    req(sha(raw) == msha, "manifest hash mismatch")
    req(m["schema_version"] == "international-ownership-stage-v1" and not m["canonical_merge_performed"], "not source-only")
    prefix = name.rsplit("/",1)[0]+"/"; docs = {}
    req(m["handoff_owner"] == "issue-75-centralized-ownership", "wrong owner")
    for file, facts in m["files"].items():
        b = z.read(prefix+file)
        req(len(b) == facts["bytes"] and sha(b)==facts["sha256"], "payload byte/hash mismatch "+file)
        if facts["rows"] is not None:
            docs[file] = parse_lines(b)
            req(len(docs[file]) == facts["rows"], "line count mismatch "+file)
    for k, name2 in (("entities","entities"),("positions","positions"),("quarantined","quarantine"),("securities","securities"),("source_documents","source_documents")):
        req(len(docs[name2+".jsonl"]) == m["counts"][k], "manifest count mismatch")
    req(len(docs["source_documents.jsonl"]) == 1, "unexpected document count")
    doc = docs["source_documents.jsonl"][0][0]
    ps = docs["positions.jsonl"]; qs = docs["quarantine.jsonl"]
    req(len(set(p["position_id"] for p,h in ps)) == len(ps), "duplicate position ID")
    req(set(p["position_id"] for p,h in ps) == set(q["position_id"] for q,h in qs if "position_id" in q), "quarantine linkage mismatch")
    for p,h in ps:
        req(p["source_document_id"]==doc["source_document_id"] and p["portfolio_as_of_date"]==DATE, "position document/date mismatch")
        req(p["source_document_publication_date"]==doc["source_document_publication_date"] and p["source_vintage_available_from"]==doc["source_vintage_available_from"], "position public/capture mismatch")
        req(p["latest_position_specific_amendment_date"] is None and p["trade_date"] is None and p["ultimate_parent_id"] is None and p["native_currency"] is None and p["reported_share_class"] is None and p["reported_isin"] is None, "fabricated date, ID, currency or parent")
        req(p["aggregation_eligibility"].startswith("withheld"), "position not held")
    req(all(e["canonical_entity_id"] is None and e["ultimate_parent_id"] is None for e,h in docs["entities.jsonl"]), "unexpected entity master")
    req(all(s["canonical_security_id"] is None for s,h in docs["securities.jsonl"]), "unexpected security master")
    return {"stage_manifest_path":name,"stage_manifest_sha256":msha,"stage_payloads":m["files"],"stage_counts":m["counts"]},doc,ps,qs,prefix

TW_FIELDS = ("position_id","holder_observation_id","security_id","source_document_id","source_record_id","source_pdf_page","source_row","source_rank","reported_holder_name","reported_security_name","reported_issuer_name","reported_asset_class_weight_pct","reported_weight_denominator","reported_scope_exclusions","portfolio_scope","portfolio_scope_id","aggregation_eligibility","coverage_type","frequency","portfolio_as_of_date","source_document_publication_date","source_vintage_available_from","original_public_filing_date","latest_position_specific_amendment_date","trade_date","shares","reported_holding_pct","pct_portfolio","market_value","native_currency","market_value_currency","reported_isin","reported_ticker","reported_share_class","ultimate_parent_id")
HU_FIELDS = ("position_id","source_position_group_id","source_record_id","source_document_id","holder_observation_id","security_id","reported_holder_name","reported_issuer_name","source_role","reported_group_label","shares","ownership_denominator_shares","ownership_percentage","reported_voting_pct","aggregation_eligibility","coverage_type","frequency","portfolio_as_of_date","original_public_filing_date","original_public_filing_scope","source_document_publication_date","source_vintage_available_from","latest_position_specific_amendment_date","trade_date","market_value","native_currency","reported_isin","reported_share_class","ultimate_parent_id")

def verify_tw(z, r):
    req(r["source_rows"] == 90 and r["quarantine_entries"]==90 and r["canonical_eligible_rows"]==0 and not r["canonical_merge_performed"], "TW receipt mismatch")
    doc_results=[]; allrows=[]
    for x in sorted(r["source_documents"], key=lambda x:x["source_record_id"]):
        b,doc,ps,qs,prefix=load_bundle(z,x["manifest_path"],x["manifest_sha256"])
        req(doc["source_sha256"] == x["source_sha256"] == sha(z.read(prefix+"source.pdf")), "TW source hash mismatch")
        req(doc["license_page_sha256"] == sha(z.read("license.html")), "TW license hash mismatch")
        req("Open Government Data License v1.0" in doc["source_license_statement"], "TW grant absent")
        pdf = z.read(prefix+"source.pdf")
        kind = "retirement" if len(ps)==60 else "insurance"
        req(z.read(kind+".pdf")==pdf, "TW duplicate source raw mismatch")
        pages=collections.defaultdict(list)
        for p,h in ps:
            req(all(p[k] is None for k in ("shares","reported_holding_pct","pct_portfolio","market_value","native_currency","market_value_currency","reported_isin","reported_ticker","reported_share_class","original_public_filing_date","ownership_denominator_shares")), "TW false quantity, ownership, currency, ID or filing")
            pages[p["source_pdf_page"]].append((p,h))
        req(len(pages)==(6 if kind=="retirement" else 3),"TW page count mismatch")
        for page_index, (page, rows) in enumerate(sorted(pages.items())):
            extracted=subprocess.run(["pdftotext","-f",str(page),"-l",str(page),"-layout","-","-"],input=pdf,check=True,capture_output=True).stdout
            txt=extracted.decode()
            saved=z.read(f"{kind}-page-{page}.txt")
            # Extract fresh source PDF, require exact visible page text to retained extraction.
            req(extracted==saved,"TW page extraction differs")
            req("115 年 6 月 30 日" in txt,"TW source date mismatch")
            if kind=="retirement": req("(資料時間 115.6.30)" in txt,"TW data date mismatch")
            source=[]
            for line in txt.splitlines():
                mm=re.fullmatch(r"\s*(.+?)[ \t]+(\d+\.\d{2})\s*",line)
                if mm: source.append((normal(mm.group(1)),D(mm.group(2))))
            req(len(source)==len(rows)==10,"TW rank count mismatch")
            sortedrows=sorted(rows,key=lambda v:v[0]["source_rank"])
            req([p["source_rank"] for p,h in sortedrows]==list(range(1,11)), "TW rank sequence")
            for i,((p,h),(nm,val)) in enumerate(zip(sortedrows,source),1):
                req(p["source_row"]==page_index*10+i and normal(p["reported_security_name"])==nm and D(p["reported_asset_class_weight_pct"])==val,"TW PDF fact mismatch "+str(page)+" "+str(i))
                req(normal(p["reported_holder_name"])==normal([l for l in txt.splitlines() if l.strip()][0]),"TW PDF holder mismatch")
                allrows.append({**select(p,TW_FIELDS),"source_stage_line_sha256_including_newline":h})
            req(sum(v for _,v in source)<=100,"TW source scope weights exceed 100")
        scopes={k:format(sum(D(p["reported_asset_class_weight_pct"]) for p,h in ps if p["portfolio_scope_id"]==k),"f") for k in {p["portfolio_scope_id"] for p,h in ps}}
        req(sorted(map(D,scopes.values()))==sorted(map(D,x["source_scope_weight_sum_pct"].values())),"TW reported scope total mismatch")
        md=select(doc,("source_record_id","source_document_id","source_url","source_sha256","source_bytes","source_catalog_url","source_catalog_verification_basis","source_document_publication_date_basis","source_document_publication_date","source_vintage_available_from","source_row_denominator","source_scope_denominators","source_license_statement","source_license_url","license_page_sha256","attribution","portfolio_as_of_date","source_payload_kind"))
        doc_results.append({**b,**md,"scope_weight_sum_pct":scopes,"fresh_pdf_pages_verified":sorted(pages)})
    key=lambda p:(p["reported_holder_name"],normal(p["reported_security_name"]))
    cross=collections.defaultdict(set)
    for p in allrows: cross[key(p)].add(p["portfolio_scope_id"])
    perissuer=collections.defaultdict(set)
    for p in allrows: perissuer[normal(p["reported_security_name"])].add(p["reported_holder_name"])
    req(len(allrows)==90 and len({r["position_id"] for r in allrows})==90,"TW aggregate exact observation count")
    return dict(source="tw_blf_ranked_domestic_equity",license_state="permitted_attributed",transformation="Independent fresh PDF page extraction compared to retained staged facts; only public source-reported names, weights, ranks, scopes, IDs and hashes preserved. No raw PDF, page text, other content or third-party materials republished.",source_documents=doc_results,rows=allrows,observations=90,unique_reported_name_labels=len(perissuer),nonadditive_scopes=9,cross_scope_same_holder_name_groups=sum(len(v)>1 for v in cross.values()),cross_holder_name_groups=sum(len(v)>1 for v in perissuer.values()),quarantines=90,canonical_eligible=0,marketwide_denominator=None,scope_warning="Top ten per three fund labels and all/direct/outsourced asset-class scopes. Nonadditive; no full holdings, shares, ownership or class IDs. This ZIP is 90 of the June 120 observations; separate 30-report artifact not part of expiry handoff.",issuer_test="NVDA/AAPL/KDP unavailable; exact domestic labels only")

def verify_hu(z,r):
    req(r["selected_documents"]==2 and r["source_row_groups"]==5 and r["corporate_reported_groups"]==3 and r["canonical_eligible"]==0 and not r["canonical_merge_performed"] and not r["raw_payload_redistributed"],"HU receipt mismatch")
    doc_results=[]; rows=[]; extras=[]; tuples=[]
    for x in sorted(r["staged"],key=lambda x:x["record_id"]):
        b,doc,ps,qs,prefix=load_bundle(z,"staged/"+x["bundle"]+"/manifest.json",x["manifest_sha256"])
        raw=z.read(prefix+"source.json")
        s=json.loads(raw)
        req(sha(raw)==doc["source_sha256"],"HU redacted source hash mismatch")
        req(doc["raw_source_sha256"]==s["raw_pdf_sha256"]==x["raw_pdf_sha256"],"HU original PDF digest mismatch")
        req(doc["raw_metadata_sha256"]==s["raw_metadata_sha256"]==x["raw_metadata_sha256"],"HU original metadata digest mismatch")
        req(doc["source_payload_kind"]=="transformed_redacted_factual_extract","HU wrong source payload")
        req(s["portfolio_as_of_date"]==DATE and s["reported_gross_capital_shares"]==280000010 and len(s["reported_rows"])==len(ps)==5,"HU source scope mismatch")
        req(s["record_id"]==doc["source_record_id"] and s["related_source_record_id"]==doc["related_source_record_id"] and s["document_origin"]==doc["source_document_origin"] and s["publication_display_local"]==doc["source_document_publication_display"],"HU document lineage mismatch")
        version=[]
        for i,((p,h),rawrow) in enumerate(zip(ps,s["reported_rows"]),1):
            keys=("reported_holder_name","source_role","shares","ownership_percentage","reported_voting_pct")
            req(all(p[k]==rawrow[k] for k in keys) and p["source_record_id"]==s["record_id"]+":"+str(i),"HU row mismatch")
            req(p["ownership_denominator_shares"]==s["reported_gross_capital_shares"] and p["original_public_filing_date"]==doc["original_public_filing_date"] and p["original_public_filing_scope"]=="this_report_not_first_position_disclosure","HU denominator/report date mismatch")
            req(abs(D(p["ownership_percentage"])-(D(p["shares"])*100/D(p["ownership_denominator_shares"])))<D("0.01"),"HU owner ratio mismatch")
            version.append(tuple(p[k] for k in ("source_position_group_id",*keys)))
            rows.append({**select(p,HU_FIELDS),"source_stage_line_sha256_including_newline":h})
        groupsum=sum(p["shares"] for p,h in ps if p["source_role"]=="reported_corporate_holder_group_component")
        req(groupsum==next(p["shares"] for p,h in ps if p["source_role"]=="source_reported_group_aggregate"),"HU overlapping group components mismatch")
        req(s["joint_employee_scheme_current_shares"] is None and s["joint_employee_scheme_vote_influence_pct"]=="5.17","HU vote footnote mismatch")
        other=[q for q,h in qs if not q.get("position_id")]
        req(len(other)==1 and other[0]["reason"]=="joint_employee_scheme_vote_only_footnote_not_additive" and other[0]["reported_voting_pct"]==s["joint_employee_scheme_vote_influence_pct"] and other[0]["shares"] is None,"HU footnote hold mismatch")
        extras.extend(other)
        tuples.append(version)
        md=select(doc,("source_record_id","source_document_id","source_url","source_sha256","raw_source_sha256","raw_source_bytes","raw_metadata_sha256","raw_metadata_bytes","source_document_origin","related_source_record_id","report_original_source_record_id","report_amended_source_record_id","source_document_publication_date","source_document_publication_display","source_document_publication_display_timezone","original_public_filing_date","original_public_filing_scope","source_vintage_available_from","source_named_row_denominator","reported_gross_capital_shares","license_status","license_url","attribution","portfolio_as_of_date","source_payload_kind"))
        doc_results.append({**b,**md,"issuer_registry_id":s["issuer_registry_id"],"attachment_id":s["attachment_id"],"attachment_url":s["attachment_url"]})
    req(tuples[0]==tuples[1],"HU different source version tuple cannot collapse")
    req(len(rows)==10 and len({r["position_id"] for r in rows})==10 and len({r["source_position_group_id"] for r in rows})==5,"HU lineage group counts mismatch")
    return dict(source="hu_mnb_otp_quarterly_reported_shareholders",license_state="conditional",transformation="Minimal transformed factual extract; preserve exact corporate report facts and hashes but no third-party original report, original page, metadata HTML, personal information or framing. Canonical/public-release rights separately reviewed.",source_documents=doc_results,rows=rows,vote_only_nonadditive_footnotes=extras,observations=10,unique_source_position_groups=5,corporate_reported_groups=3,quarantines=12,identical_row_tuples_across_report_versions=5,position_specific_amendments_verified=0,canonical_eligible=0,marketwide_denominator=None,scope_warning="Issuer-reported major-shareholder table, not beneficial, complete registrar, manager portfolio, net voting denominator or market population. The Groupama group equals two constituent rows, treasury is not institutional, employee voting footnote is not shares. Same five reported tuples across two distinct documents, never add.",issuer_test="NVDA/AAPL/KDP unavailable; source only for OTP Bank Nyrt.")

def verify(kind,path,expected_digest=None):
    art,run,expiration,digest=PINS[kind]
    raw=Path(path).read_bytes()
    req(sha(raw)==(expected_digest or digest),"ZIP immutable pin mismatch")
    with ZipFile(path) as z:
        req(z.testzip() is None,"ZIP CRC mismatch")
        req(len(set(z.namelist()))==len(z.namelist()),"duplicate ZIP member")
        r=json.loads(z.read("receipt.json"))
        d=(verify_tw if kind=="tw" else verify_hu)(z,r)
        return dict(artifact_id=art,workflow_run_id=run,artifact_expiration_utc=expiration,artifact_sha256=sha(raw),artifact_bytes=len(raw),artifact_receipt_sha256=sha(z.read("receipt.json")),artifact_url=f"https://github.com/cstrohwork/aibank/actions/runs/{run}/artifacts/{art}",**d)

def main(tw,hu):
    return dict(schema="international-source-retention-factual-envelope-v1",review="R57 release-first",source_stage_schema="international-ownership-stage-v1",source_as_of=DATE,source_gets=0,new_rows=0,canonical_rows=0,canonical_merge_performed=False,retention_only=True,raw_payload_redistributed=False,rights_note="Attributed data facts only. No change to existing public repository rights or canonical permissions; source scope, privacy, license and identity gate remains with #75.",limitations="Factual envelope retains source row coordinates and hashes beyond artifact expiry but is not an exact ZIP or original-byte reproduction. HU original source PDF/metadata not retained in artifact; only exact digests and redacted factual extraction verified. #75 must preserve authorized private/source-only bytes before expiry if raw replay is required.",handoff_owner="issue-75-centralized-ownership",sources=[verify("tw",tw),verify("hu",hu)])
if __name__=="__main__":
    print(json.dumps(main(*sys.argv[1:]),ensure_ascii=False,indent=2,sort_keys=True))
