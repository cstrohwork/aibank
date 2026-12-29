#!/usr/bin/env python3
"""Offline incremental Dec 28 SEC intake witness (scope 39); never admits rows."""
import argparse, collections, gzip, json, re, tarfile
from pathlib import Path
from xml.etree import ElementTree as ET
from decimal import Decimal
import prepare_ownership_march_raw_witness as w
import prepare_ownership_current_october_fund_handoff as f

MAIN="4cb03c8bf494a69fd7f3796221686abc0185f71a"
INTAKE="ccd2e215bfd2f708cc99838f38a91acd7aa12431"
REGISTRY="76649776d1066404952dc6d748e50995eaa5b272"
PARENT="82ef3b9b6ff86f9f4c17607a1a0e3d1a6cf0bb8a"
LEASE=[8177996282,8177996561]
LEDGER=("9750f7219bbe6fa64de280a8888a71cec866ca30","eb271abf615d0fc58acbcb2bc32b810c028a3558a411521d64a1c381428d6dd3")
SHARD="c4cd9892dc2a28d9f80e6ded3a54b6b9c04c291b7df723ad26f071cd780e9003"
ROSTER="28549184023ca9a00cd6244470d5bdc1961250d9a7f4c557224e4fade33ff3b8"
MARKET="8bda8de92ecc1ccb2b2c265b08a2a7a6144daaec"
HELPERS={"prepare_ownership_march_raw_witness.py":"409f71b4b74059a6dd49e96700feffa69851b464","prepare_ownership_current_october_fund_handoff.py":"013c918351273fbc8d64aea5d1570c3c5ca52065"}
FIRM={f"0002170497-26-{i:06d}":(n,p) for i,(n,p) in enumerate(((75,"2025-12-31"),(73,"2026-03-31"),(79,"2026-06-30"),(84,"2026-09-30")),1)}
FUND={"0001410368-26-"+a:(n,"2026-10-31",s,"NPORT-P") for a,n,s in (
("137991",5864,"S000075204"),("137992",367,"S000033603"),("137993",2034,"S000075207"),
("138001",2466,"S000050373"),("138004",2662,"S000050372"),("138008",152,"S000087850"),("138014",117,"S000070274"),
("138035",828,"S000049319"),("138044",3304,"S000075203"),("138052",135,"S000087852"))}
FUND.update({"0002000324-26-"+a:(n,"2026-07-31",s,"NPORT-P/A") for a,n,s in (("007789",74,"S000065272"),("007790",152,"S000065273"))})
SCOPE=set(FIRM)|set(FUND)
PILOTS={"037833100":"AAPL","49271V100":"KDP","67066G104":"NVDA","78409V104":"SPGI"}
ECON_FIELDS={"cache_issuer_mismatch","cache_class_mismatch","cache_asset_category_mismatch","cache_units_mismatch","cache_option_mismatch","cache_currency_mismatch","cache_units_description_mismatch","cache_pct_mismatch","cache_quantity_mismatch","cache_value_mismatch"}
def need(ok,reason):
    if not ok: raise ValueError(reason)
def pin(b):return {"sha256":w.h(b),"git_blob":w.git(b),"bytes":len(b)}
FNS="{http://www.sec.gov/edgar/thirteenffiler}"
TNS="{http://www.sec.gov/edgar/document/thirteenf/informationtable}"
def unique_keys(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"duplicate_json_key")
        out[k]=v
    return out
def load(b):return json.loads(b,object_pairs_hook=unique_keys)
def only(parent,name,ns=FNS):
    found=[x for x in parent if w.local(x)==name.lower()]
    need(len(found)==1 and found[0].tag==ns+name,"direct_xml_scope:"+name)
    return found[0]
def literal(parent,name,ns=FNS):
    x=only(parent,name,ns); need(not len(x) and x.text is not None,"scalar_xml_scope:"+name)
    return x.text
def document(raw,types):
    roots=[]
    for doc in re.findall(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.S):
        kinds=re.findall(rb"^<TYPE>[ \t]*([^\r\n<]+)\r?$",doc,re.M)
        if not any(x.strip() in types for x in kinds):continue
        need(len(kinds)==1,"document_type_scope")
        xml=re.findall(rb"<XML>\s*(.*?)\s*</XML>",doc,re.S)
        need(len(xml)==1,"document_xml_scope");roots.append(ET.fromstring(xml[0]))
    need(len(roots)==1,"document_cardinality")
    return roots[0]
def output(path,rows):
    data=b"".join(w.enc(r) for r in rows); comp=gzip.compress(data,mtime=0)
    path.write_bytes(comp);return dict(pin(comp),uncompressed_sha256=w.h(data),rows=len(rows))
def scope_class(a):
    if a in FIRM:return "current_latest_retained_firm" if FIRM[a][1]=="2026-09-30" else "older_firm_context_only"
    return "amendment_prior_lineage_not_verified" if FUND[a][3]=="NPORT-P/A" else "new_october_original_fund_retained"
def strict_firm(raw,meta,nodes,n):
    root=document(raw,{b"13F-HR"})
    need(root.tag==FNS+"edgarSubmission","firm_primary_namespace")
    head,body=only(root,"headerData"),only(root,"formData")
    fi=only(head,"filerInfo");cred=only(only(fi,"filer"),"credentials")
    need("cik:"+literal(cred,"cik")==meta["reporter_id"],"firm_credential_cik")
    cover,summary=only(body,"coverPage"),only(body,"summaryPage")
    for x in (head,body,fi,cred,cover,summary):
        need(sum(w.local(y)==w.local(x) for y in root.iter())==1,"unique_primary_scope")
    report=literal(cover,"reportType")
    need(report=="13F HOLDINGS REPORT" and int(literal(summary,"otherIncludedManagersCount"))==0,"firm_clean_role_scope")
    need(not any(w.local(x) in ("amendmentno","amendmentinfo","amendmenttype","othermanagers2info","othermanagersinfo","othermanager","othermanager2") for x in root.iter()),"unexpected_amendment_or_manager")
    flags=[x for x in cover if w.local(x)=="isamendment"]
    need(len(flags)<=1 and (not flags or flags[0].tag==FNS+"isAmendment" and flags[0].text=="false"),"amendment_flag")
    tab=document(raw,{b"INFORMATION TABLE",b"INFORMATION TABLE/A"});checked=list(tab)
    need(tab.tag==TNS+"informationTable" and len(checked)==len(nodes)==n==int(literal(summary,"tableEntryTotal")) and all(x.tag==TNS+"infoTable" for x in checked) and sum(w.local(x)=="infotable" for x in tab.iter())==n and all(ET.tostring(x)==ET.tostring(y) for x,y in zip(checked,nodes)),"firm_table_scope")
    need(not any(w.local(y)=="othermanager" for x in checked for y in x.iter()),"unexpected_manager_reference")
    total=int(literal(summary,"tableValueTotal"))
    need(sum(int(literal(x,"value",TNS)) for x in checked)==total,"firm_cover_value")
    meta.update(report_type=report,reported_entry_total=n,reported_value_total_usd=str(total),source_role="reporting_manager_no_other_manager_declaration",reported_coverage="reported_13f_holdings_table_not_market_completeness")
    return checked
def strict_fund(raw,meta,nodes,r,n):
    root=document(raw,{r["form"].encode()})
    need(root.tag==f.NS+"edgarSubmission","fund_primary_namespace")
    h,form=f.direct(root,"headerData"),f.direct(root,"formData")
    need(f.scalar(h,"submissionType")==r["form"] and f.scalar(h,"isConfidential")=="false","fund_public_form")
    gen=f.direct(form,"genInfo"); items=f.direct(form,"invstOrSecs")
    checked=list(items)
    need(len(checked)==len(nodes)==n and all(x.tag==f.NS+"invstOrSec" and ET.tostring(x)==ET.tostring(y) for x,y in zip(checked,nodes)),"fund_direct_position_scope")
    series=f.direct(f.direct(h,"filerInfo"),"seriesClassInfo")
    sid=f.scalar(series,"seriesId")
    header=raw.split(b"<DOCUMENT>",1)[0]
    classes=[x.text.strip() for x in series if x.tag==f.NS+"classId" and x.text and not len(x)]
    hdrclasses=[v.decode() for v in re.findall(rb"<CLASS-CONTRACT-ID>(C\d{9})\b",header)]
    need(classes and len(classes)==len(set(classes)) and sorted(classes)==sorted(hdrclasses) and all(re.fullmatch(r"C\d{9}",x) for x in classes),"fund_class_roster")
    need(sid==meta["series_id"]==f.scalar(gen,"seriesId") and set(re.findall(rb"<SERIES-ID>(S\d{9})\b",header))=={sid.encode()},"fund_series_identity")
    need(f.scalar(gen,"regCik")==r["cik"] and f.scalar(gen,"repPdDate")==meta["portfolio_date"],"fund_registrant_portfolio")
    assets=w.number(f.scalar(f.direct(form,"fundInfo"),"totAssets"))
    meta.update(series_share_class_ids=sorted(classes),series_share_class_scope="source series roster; no position multiplication by class",total_assets_reported_usd=w.decstr(assets),report_period_end_field=f.scalar(gen,"repPdEnd"),is_final_filing=f.scalar(gen,"isFinalFiling"),reported_coverage="direct_reported_positions_only_not_market_completeness")
    return checked
def tuple_witness(node,cache,family):
    row,issues=w.position(node,cache,family)
    cusip_literal=w.direct(node,"cusip"); cache_literal=cache.get("cusip")
    row.update(cusip_reported_literal=cusip_literal,cusip_normalized_literal=cache_literal,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache)),canonical_security_id=None,canonical_entity_id=None)
    if family=="firm":
        need(all(x.tag.startswith(TNS) for x in node.iter()),"firm_row_namespace")
        need(set(cache)=={"issuer","cusip","class","share_type","put_call","shares","value_usd","value_thousands"},"firm_normalized_schema")
        need(w.number(cache["value_usd"])==w.number(cache["value_thousands"]),"firm_legacy_usd_unit")
        votes=only(node,"votingAuthority",TNS)
        row.update(voting_authority_reported={k:literal(votes,k,TNS) for k in ("Sole","Shared","None")},reported_native_currency="USD",reported_value_currency="USD",source_role="reporting_manager_no_other_manager_declaration")
    else:
        try:
            row.update(f.currency(node,cache.get("currency_code")))
            if row["normalized_currency_disagrees"]:issues.append("cache_currency_mismatch")
        except (ValueError,ArithmeticError) as e:
            issues.append("currency_source_hold:"+str(e)); row.update(reported_native_currency=None,reported_value_currency="USD")
        # These are preserved source observations, never a class-level or beneficial owner attribution.
        row["source_role"]="series_reported_position_only"
    econ=not any(v in ECON_FIELDS or v.startswith("currency_source_hold:") for v in issues)
    identity=not any(v not in ECON_FIELDS and not v.startswith("currency_source_hold:") for v in issues)
    row.update(source_economic_tuple_verified=econ,source_identity_tuple_verified=identity,source_tuple_issues=sorted(set(issues)))
    return row
def materialize(r,q,comp,norm):
    a=r["accession"]; raw=gzip.decompress(comp)
    need(r["status"]=="archived" and r["release_asset_sha256"]==SHARD and r["sha256"]==q["source_sha256"]==w.h(raw) and len(raw)==r["raw_bytes"] and len(comp)==r["archive_bytes"]==q["archive_bytes"],"raw_member_pin")
    need(w.git(norm)==q["git_blob"] and r["normalized_files"]==[q["path"].removeprefix("CapitalSignal/data/")],"normalized_pin")
    no=load(gzip.decompress(norm)); family="firm" if a in FIRM else "fund"
    n,p=FIRM[a] if family=="firm" else FUND[a][:2]
    need((no["accession"],no["form"],no["source"],no["filing_date"],no["report_date"],len(no["holdings"]))==(a,r["form"],r["source"],"2026-12-28",p,n),"normalized_metadata")
    meta,nodes=w.originals(raw,r)
    need(meta["portfolio_date"]==p and meta["public_filing_date"]=="2026-12-28" and meta["knowledge_date"]=="2026-12-28","filer_date_cutoff")
    if family=="firm":
        need(no["manager_cik"]==r["cik"]=="0002170497" and no["value_unit"]==no["legacy_value_thousands_field_contains"]=="USD" and no["manager_name"]==meta["reporter_name"],"firm_cache_metadata")
        nodes=strict_firm(raw,meta,nodes,n)
    else:
        need((no["registrant_cik"],no["series_id"],no["fund_id"],no["fund_name"],no["reported_position_count"],no["form"])==(r["cik"],FUND[a][2],FUND[a][2],meta["reporter_name"],n,FUND[a][3]),"fund_cache_metadata")
        nodes=strict_fund(raw,meta,nodes,r,n)
        need(w.number(no["total_assets_reported"])==w.number(meta["total_assets_reported_usd"]),"fund_assets")
    disposition=scope_class(a); meta.update(scope_class=disposition,normalized_pin=pin(norm),compressed_member_pin=pin(comp),canonical_eligible=False,source_dates_only=True,prior_same_portfolio_amendment_lineage_verified=False)
    rows=[]; rejects=[]
    for i,(node,cache) in enumerate(zip(nodes,no["holdings"]),1):
        try: row=tuple_witness(node,cache,family)
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            rejects.append(dict(accession=a,ordinal=i,reason=str(e),source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache)),canonical_eligible=False));continue
        row.update(accession=a,ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta.get("registrant_id"),family=family,form=r["form"],portfolio_date=p,public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["git_blob"],scope_class=disposition,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,original_position_disclosure_observed=meta["public_filing_date"] if not r["form"].endswith("/A") else None,canonical_eligible=False,admission_holds=["canonical_generation_overlap_and_identity_review_pending"]+(["prior_same_portfolio_original_and_amendment_chain_unverified"] if r["form"].endswith("/A") else []))
        rows.append(row)
    need(len(rows)+len(rejects)==n,"ordinal_conservation")
    return meta,rows,rejects
def build(inp,out,shard=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    roster=(inp/"roster.json").read_bytes(); need(w.h(roster)==ROSTER,"roster_pin")
    qs=load(roster); need(len(qs)==len(SCOPE) and {q["accession"] for q in qs}==SCOPE,"scope_roster")
    ledger_b=(inp/"current-ledger.gz").read_bytes(); need((w.git(ledger_b),w.h(ledger_b))==LEDGER,"latest_ledger_pin")
    ledger=load(gzip.decompress(ledger_b)); need(len(ledger)==197339,"ledger_denominator")
    need({a for a,v in ledger.items() if v.get("cik")=="0002170497"}==set(FIRM),"kirtland_retained_lineage_scope")
    manifest=(inp/"market-manifest.json").read_bytes();need(w.git(manifest)==MARKET,"incumbent_manifest_pin")
    gen=load(manifest);need(gen["build_fingerprint"].startswith("08d015f5ab479d2a"),"incumbent_comparison_generation")
    raw_members={}
    if shard is not None:
        need(w.h(shard.read_bytes())==SHARD,"shard_pin")
        with tarfile.open(shard,"r:") as t:
            names=collections.Counter(x.name for x in t.getmembers())
            for a in SCOPE:
                name=ledger[a]["raw_file"];need(names[name]==1,"unique_archive_member")
                raw_members[a]=t.extractfile(name).read()
    filings=[];rows=[];rejected=[];whole=[]
    for q in sorted(qs,key=lambda v:v["accession"]):
        a=q["accession"];r=ledger[a]; n,p=FIRM[a] if a in FIRM else FUND[a][:2]
        need((r["cik"],r["form"])==(q["cik"],q["form"]),"ledger_roster_identity")
        comp=(inp/"raw"/f"{a}.txt.gz").read_bytes()
        if shard is not None:need(comp==raw_members[a],"exact_shard_member")
        norm=(inp/("13f" if a in FIRM else "funds")/f"{a}.json.gz").read_bytes()
        try:m,rr,rj=materialize(r,q,comp,norm)
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=n,portfolio_date=p,reason=str(e),canonical_eligible=False));continue
        filings.append(m);rows+=rr;rejected+=rj
    den=sum(x[0] for x in FIRM.values())+sum(x[0] for x in FUND.values())
    need(len(rows)+len(rejected)+sum(x["reported_rows"] for x in whole)==den and len(filings)+len(whole)==len(qs),"scope_conservation")
    need(len({(x["accession"],x["ordinal"]) for x in rows+rejected})==len(rows)+len(rejected),"ordinal_uniqueness")
    diag=[{k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported_literal","quantity","quantity_unit","value_usd","scope_class","canonical_eligible")}|{"ticker_diagnostic":PILOTS[r["cusip_reported_literal"]]} for r in rows if r["cusip_reported_literal"] in PILOTS and r["source_economic_tuple_verified"] and r["source_identity_tuple_verified"] and r["scope_class"] in ("current_latest_retained_firm","new_october_original_fund_retained")]
    issuer=sorted(diag,key=lambda x:(x["cusip_reported_literal"],x["source_reporter_id"],x["accession"],x["ordinal"]))
    reporter=sorted(diag,key=lambda x:(x["source_reporter_id"],x["cusip_reported_literal"],x["accession"],x["ordinal"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    out.mkdir()
    pins={k:output(out/(k+".jsonl.gz"),v) for k,v in (("filings",filings),("position_witnesses",rows),("ordinal_rejections",rejected),("filing_rejections",whole),("issuer_diagnostic",issuer),("reporter_diagnostic",reporter))}
    by={}
    for a in sorted(SCOPE):
        rr=[x for x in rows if x["accession"]==a]; by[a]=dict(reported=(FIRM[a] if a in FIRM else FUND[a])[0],materialized=len(rr),economic_verified=sum(x["source_economic_tuple_verified"] for x in rr),source_identity_verified=sum(x["source_identity_tuple_verified"] for x in rr),scope_class=scope_class(a))
    economic=sum(x["source_economic_tuple_verified"] for x in rows)
    receipt=dict(schema="ownership-current-dec28-intake-scope39-v1",main=MAIN,registry=REGISTRY,intake=INTAKE,parent=PARENT,lease=LEASE,latest_ledger_git_blob=LEDGER[0],latest_ledger_sha256=LEDGER[1],ledger_entries=len(ledger),roster_sha256=ROSTER,source_shard_sha256=SHARD,incumbent_manifest_git_blob=MARKET,incumbent_comparison_generation=gen["build_fingerprint"],scope_filing_denominator=len(qs),source_filing_witnesses=len(filings),reported_rows=den,materialized_rows=len(rows),economic_tuple_verified_rows=economic,economic_unverified_or_rejected_rows=den-economic,source_identity_tuple_verified_rows=sum(x["source_identity_tuple_verified"] for x in rows),source_currency_conditional_recovered_rows=sum(bool(x.get("conditional_currency_recovered")) for x in rows),float_projection_rows=sum(bool(x.get("cache_float_projection")) for x in rows),ordinal_rejections=len(rejected),filing_rejections=len(whole),issue_counts=dict(collections.Counter(i for x in rows for i in x["source_tuple_issues"])),scope_class_counts=dict(collections.Counter(x["scope_class"] for x in rows)),current_original_source_economic_and_identity_candidates=sum(x["source_economic_tuple_verified"] and x["source_identity_tuple_verified"] and x["scope_class"] in ("new_october_original_fund_retained","current_latest_retained_firm") for x in rows),per_accession=by,pilot_diagnostic_counts=dict(collections.Counter(x["ticker_diagnostic"] for x in diag)),output_pins=pins,helper_pins=HELPERS,canonical_admitted=0,canonical_eligible_denominator=None,remaining_new_normalized_files_outside_scope=324,limitations=["Source literal/economic evidence, not independent QA or canonical eligibility; current versus incumbent overlap not verified","N-PORT July amendment positions explicitly held; original prior lineage, first/last position dates, effective and trade dates not inferred","older firm portfolio rows retained as context only","no external coverage census; no attribution to share classes or beneficial owners"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard",type=Path)
    a=p.parse_args(); print(json.dumps(build(a.input,a.output,a.shard),sort_keys=True))
