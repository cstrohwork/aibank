#!/usr/bin/env python3
"""Scope50: release-prioritized US #570 original-vintage cashflow review holds.
Pinned retained sources only. Preserve old #570 rows and all available slots.
No canonical promotion, serving, acquisition, or market input fabrication.
"""
import argparse,collections,importlib,json
from pathlib import Path
import prepare_us_fundamental_cashflow_review_witness_scope48 as old48
cursor=old48.cursor
witness44=old48.witness44
core=old48.core
PARENT=old48.PARENT
MAIN="c3838378a7292d0dc7cbce213b89cb015b2cbbbb"
REGISTRY="4f7505a4f1f00024fb367b9cb803d58314078b6c"
LEASE=[8182814288,8182814582,8182814891]
VERSION="cs227-us-cashflow-review-witness-scope50-1.0.0"
PREFIX="2026-12-29-us-cashflow-review-witness-scope50-"
ASOF=old48.ASOF
SCOPE=tuple("0001866692,0001928446,0001745916,0000350852,0000803164,0001829576,0000796505,0001676725,0001111485,0001386278,0001437402,0001499422,0001846069,0001157601,0000712770,0000736772,0000763901,0001025835,0001381668,0000357294,0000826154,0001341317,0001406587,0002065601,0000903419,0001630805,0001636651,0000894627,0001109116,0001425205,0001590750,0001799191,0001991792,0001673985,0001849635,0000700565,0000726601,0000792966,0000879635,0000920427,0001071236,0001098151,0001275168,0001436425,0001472012,0001521951,0001737287,0001754226,0001795815,0001979330,0000765207,0000835324,0000854560,0001516912,0001710482,0001847398,0001294133,0000906709,0001801170,0001819133,0001691421,0001826457,0000810958,0000714562".split(","))
HELPERS={**old48.HELPERS,"prepare_us_fundamental_cashflow_review_witness_scope48.py":"b8c947859cd88da6ebd1c930079539c64fdb2c43"}
CATALOG={**old48.CATALOG,"package_version":VERSION,"preceding_source_role_validator":old48.VERSION}
RANK_START,RANK_END=113,176
TARGETS=witness44.TARGETS

def verify_rank(rec):
    order=rec["review_prioritization"]["candidate_order"]
    core.need(tuple(x["cik"] for x in order[RANK_START-1:RANK_END])==SCOPE and len(set(SCOPE))==64 and not set(SCOPE)&(set(witness44.SCOPE)|set(old48.SCOPE)),"rank nonoverlap")

def verify_slots(cik,rows,skip,prior,es,raw,pp):
    old={(r["period_type"],r["metric"]):r for r in prior["rows"] if r["cik"]==cik and (r["period_type"],r["metric"]) in TARGETS}
    keys=[(r["period_type"],r["metric"]) for r in rows]+[(r["period_type"],r["metric"]) for r in skip]
    core.need(len(keys)==len(set(keys))==len(old)==len(TARGETS)==7 and set(keys)==set(old),"exact slot conservation")
    refs,num=old48.verify_and_annotate(cik,rows,es,raw,prior["rows"],pp)
    pinned=[]
    for r in skip:
        before=old[r["period_type"],r["metric"]]
        core.need(r["prior_status"]==before["status"]=="available" and core.finite(before["value"]),"prior available slot preserved")
        core.need(all(eid in prior["evidence"] and core.sha(prior["evidence"][eid])==eid for eid in before["input_ids"]),"prior available evidence pin")
        pinned.append(dict(cik=cik,**r,prior_row_sha256=core.sha(before),prior_panel_pin=pp,prior_input_ids=before["input_ids"]))
    for r in rows:
        c=r["review_candidate"]
        core.need(c["status"] in ("cache_corroborated_pending_original_review","held") and not c["canonical_eligible"] and c["independent_review"]=="pending","review status gate")
        c["package_version"]=VERSION
    return refs,num,pinned

def build(statements,cache,previous,out):
    for n,h in HELPERS.items():
        mod=importlib.import_module(n[:-3]);core.need(core.pin(Path(mod.__file__))["git_blob"]==h,"helper drift:"+n)
    p=previous/(cursor.PREFIX+"receipt.json");pin=core.pin(p)
    core.need(pin["sha256"]==witness44.RECEIPT_SHA and pin["git_blob"]==witness44.RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads(p.read_bytes());verify_rank(rec)
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements);core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    summary=collections.Counter();old_status=collections.Counter();reasons=collections.Counter();metric=collections.Counter();outpins=[];skipped=[];nrefs=nreview=0;with_candidate=set()
    for i in range(0,len(SCOPE),8):
        batch=[];ev={};sources={}
        for cik in SCOPE[i:i+8]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]]);core.need(src==roster[cik]["source"],"prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pp=core.pin(p);core.need(pp=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            prior=json.loads(p.read_bytes());core.need(prior["source_units"][cik]==src,"prior panel source")
            rows,es,skip=witness44.issuer(cik,u,raw,prior["rows"],prior["evidence"]);core.need(len(rows)+len(skip)==7,"slot conservation")
            refs,num,skip_pins=verify_slots(cik,rows,skip,prior,es,raw,pp);nrefs+=refs;nreview+=num
            sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pp,"name":raw["entity_name"]}
            skipped.extend(skip_pins)
            for r in rows:
                c=r["review_candidate"];summary[c["status"]]+=1;old_status[r["status"]]+=1;metric[r["period_type"]+":"+r["metric"]+":"+c["status"]]+=1
                if c["reason"]:reasons[c["reason"]]+=1
                else:with_candidate.add(cik)
            batch+=rows;ev.update(es)
        name=PREFIX+f"{i//8+1:02d}.json"
        outpins.append({**core.write(out/name,dict(schema_version=1,status="review_witness_only_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=batch,evidence=ev,source_units=sources,canonical_admitted=0)),"ciks":list(sources),"held_slots":len(batch)})
    core.need(sum(summary.values())+len(skipped)==448 and nreview==summary["cache_corroborated_pending_original_review"],"global denominator")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pin,helper_git_pins=HELPERS,helper_blob_reproduction="If inherited helper absent from checkout, exact Git blob by SHA, decode base64 and verify; use PYTHONPATH; never substitute latest.",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=[RANK_START,RANK_END],approved_us_denominator=None,bounded_issuer_denominator=64,bounded_slot_denominator=448,preexisting_available_skipped=skipped,prior_held_status_counts=dict(old_status),reviewer_status_counts=dict(summary),reviewer_hold_reasons=dict(reasons),metric_review_counts=dict(metric),raw_tuple_refs=nrefs,recomputed_review_candidates=nreview,issuers_with_candidates=len(with_candidate),remaining_ranked_issuer_count=len(rec["review_prioritization"]["candidate_order"])-RANK_END,canonical_admitted=0,structural_rejects=0,estimate_rows=0,valuation_rows=0,original_filing_authentications=0,cohorts=outpins))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
