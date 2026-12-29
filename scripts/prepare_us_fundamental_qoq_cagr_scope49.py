#!/usr/bin/env python3
"""#227 scope49: new retained US ranked cohort, comparable QoQ/margins and 3/5y FY CAGR.
Source-only candidate calculations; never modifies cursor #570 or admits canonical data."""
import argparse
import collections
import importlib
import json
from pathlib import Path
import prepare_us_fundamental_qoq_margins_scope45 as qoq
import prepare_us_fundamental_cagr_scope46 as cagr
cursor=qoq.cursor
core=cursor.yoy
PARENT=qoq.PARENT
MAIN="f0cdd94e3e48e10d1ab40624491aaa88a5f6aea0"
REGISTRY="4f7505a4f1f00024fb367b9cb803d58314078b6c"
LEASE=[8181977431,8181977756,8181978078]
ASOF=qoq.ASOF
PREFIX="2026-12-29-us-qoq-cagr-scope49-"
RANKS=(113,144)
SCOPE=("0001866692","0001928446","0001745916","0000350852","0000803164","0001829576","0000796505","0001676725","0001111485","0001386278","0001437402","0001499422","0001846069","0001157601","0000712770","0000736772","0000763901","0001025835","0001381668","0000357294","0000826154","0001341317","0001406587","0002065601","0000903419","0001630805","0001636651","0000894627","0001109116","0001425205","0001590750","0001799191")
HELPERS={**qoq.HELPERS,**cagr.HELPERS,
         "prepare_us_fundamental_qoq_margins_scope45.py":"6a72a7d5c00a5d671adcbab20af208f277daefac",
         "prepare_us_fundamental_cagr_scope46.py":"51b6466d0eb6c94f74d4828f5c9ffe7e979d40aa"}
CATALOG={"package_version":"cs227-us-qoq-cagr-scope49-1.0.0",
         "versions":[qoq.CATALOG,cagr.CATALOG],
         "metric_formula_version":"Retain the exact pinned implementation version on each row; package version identifies this cohort, not a changed formula.",
         "acceptance":"Original source-document authentication and independent QA are pending; no canonical eligibility, admission, or production claim. Native USD only. No valuation or forward/guidance without separately authorized inputs."}
def key(r):
    return (r["cik"],r["period_type"],r["period_end"],r["calculation"],r["metric"])
def merge_evidence(dst,src):
    for k,item in src.items():
        core.need(core.sha(item)==k,"evidence identity")
        core.need(k not in dst or dst[k]==item,"different payload under identical evidence ID")
        dst[k]=item
def check_slots(rows,aliases,original,cik,ev):
    core.need(len(rows)==34 and len({key(r) for r in rows})==34,"new slot conservation")
    core.need(len(aliases)==10 and len({(a["cik"],a["metric"],a["calculation"]) for a in aliases})==10,"one-year alias conservation")
    old=[r for r in original["rows"] if r["cik"]==cik]; keys={key(r) for r in old}
    core.need(not ({key(r) for r in rows}&keys),"existing metric collision")
    for r in rows:
        core.need(r["cik"]==cik and r["currency"]=="USD" and r["as_of"]==ASOF and not r["canonical_admitted"] and not r["canonical_eligible"] and r["original_filing_authentication"]=="pending","immutable review boundary")
        core.need(r["formula_version"] in (qoq.VERSION,cagr.VERSION),"formula version")
        core.need(set(r["input_ids"])<=set(ev),"witness references")
        core.need((r["status"]=="available" and core.finite(r["value"]) and r["unit"]=="ratio") or (r["status"] and r["status"]!="available" and r["value"] is None),"explicit held status / finite available")
    for a in aliases:
        core.need(a["cik"]==cik and a["calculation"]=="cagr_1y" and a["value"] is None and not a["canonical_admitted"],"alias not new numeric row")
        prior=[r for r in old if r["period_type"]=="annual" and r["calculation"]=="yoy" and r["metric"]==a["metric"]]
        core.need(len(prior)<=1 and a["source_row_sha256"]==(core.sha(prior[0]) if prior else None),"alias source fingerprint")
def build(statements,cache,previous,out):
    for name,sha in HELPERS.items():
        mod=importlib.import_module(name[:-3])
        core.need(core.pin(Path(mod.__file__))["git_blob"]==sha,"helper drift:"+name)
    path=previous/(cursor.PREFIX+"receipt.json");pp=core.pin(path)
    core.need(pp["sha256"]==qoq.RECEIPT_SHA==cagr.RECEIPT_SHA and pp["git_blob"]==qoq.RECEIPT_BLOB==cagr.RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads(path.read_bytes())
    order=tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"])
    core.need(len(order)==207 and len(set(order))==207 and order[RANKS[0]-1:RANKS[1]]==SCOPE and len(SCOPE)==len(set(SCOPE))==32,"rank scope drift")
    core.need(not(set(SCOPE)&set(qoq.SCOPE+cagr.SCOPE+order[:112])),"prior ranked scope overlap")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements)
    core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    status=collections.Counter();by=collections.Counter();aliases=collections.Counter();bycalc=collections.Counter();holds=collections.Counter();outputs=[];refs=0;recomputed=0;issuers=set();unique_evidence=0;scope_keys=set()
    for i in range(0,len(SCOPE),4):
        result=[];alias=[];evidence={};sources={}
        for cik in SCOPE[i:i+4]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]])
            core.need(src==roster[cik]["source"],"exact prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pin=core.pin(p)
            core.need(pin=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            orig=json.loads(p.read_bytes());core.need(orig["source_units"][cik]==src,"prior panel source")
            qr,qe=qoq.issuer(cik,u,raw);cr,ce=cagr.issuer(cik,u,raw)
            qn,qk=qoq.verify(cik,qr,qe,raw);cn,ck=cagr.verify(cik,cr,ce,raw)
            refs+=qn+cn;recomputed+=qk+ck
            core.need(len(qr)==14 and len(cr)==20,"per family denominator")
            ar=cagr.alias_rows(cik,orig,d["path"],pin)
            es={};merge_evidence(es,qe);merge_evidence(es,ce)
            rr=qr+cr;check_slots(rr,ar,orig,cik,es)
            core.need(not(scope_keys&{key(r) for r in rr}),"cross-cohort duplicate")
            scope_keys.update(key(r) for r in rr)
            aliases.update(a["status"] for a in ar)
            for r in rr:
                state=r["status"];status[state]+=1
                by[r["period_type"]+":"+r["calculation"]+":"+r["metric"]+":"+state]+=1
                bycalc[r["calculation"]+":"+state]+=1
                if state=="available":issuers.add(cik)
                else:holds[state]+=1
            result+=rr;alias+=ar;merge_evidence(evidence,es);sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pin,"name":raw["entity_name"]}
        unique_evidence+=len(evidence)
        name=PREFIX+f"{i//4+1:02d}.json"
        coverage=dict(slots=len(result),status_counts=dict(collections.Counter(r["status"] for r in result)),one_year_aliases=len(alias),alias_status_counts=dict(collections.Counter(a["status"] for a in alias)),canonical_admitted=0)
        outputs.append({**core.write(out/name,dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=result,one_year_aliases=alias,evidence=evidence,source_units=sources,coverage=coverage)),"ciks":list(sources),"coverage":coverage})
    core.need(sum(status.values())==len(scope_keys)==1088 and sum(aliases.values())==320 and recomputed==status["available"],"global denominator/arithmetic replay")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pp,helper_git_pins=HELPERS,helper_blob_reproduction="If an inherited helper is absent from checkout, fetch exact public Git blob by SHA, decode base64, verify Git blob SHA, import via PYTHONPATH; never substitute latest",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=list(RANKS),candidate_issuer_denominator=32,approved_us_denominator=None,metric_slot_denominator=1088,one_year_alias_denominator=320,one_year_alias_status_counts=dict(aliases),status_counts=dict(status),metric_status_counts=dict(by),calculation_status_counts=dict(bycalc),held_reasons=dict(holds),issuers_with_any_candidate=len(issuers),exact_raw_evidence_family_items=refs,unique_evidence_items=unique_evidence,recomputed_available_rows=recomputed,original_filing_authentications=0,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,remaining_ranked_nonoverlap_ciks=len(order)-RANKS[1],cohorts=outputs))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
