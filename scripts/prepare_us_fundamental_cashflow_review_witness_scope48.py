#!/usr/bin/env python3
"""Scope48: exact #570 retained current cashflow review HOLD recovery.
Original #570 rows remain byte-logically unchanged. Only nested, independently
source-reviewable cache witness; no acquisition, serving or admission.
"""
import argparse,collections,importlib,json
from pathlib import Path
import prepare_us_fundamental_russell_review_cursor_355_563 as cursor
import prepare_us_fundamental_cashflow_review_witness_44 as witness44
ttm=witness44.ttm
core=cursor.yoy
PARENT="1b86a9c760a74d962b6cba6c0447b324f252adb1"
MAIN="fac5ffac5025a21bdac083eea3f9167921eb4c89"
REGISTRY="159ebd895dca16ed45eabd1815871ded9d853137"
LEASE=[8181480359,8181480705,8181481018]
VERSION="cs227-us-cashflow-review-witness-scope48-1.0.0"
PREFIX="2026-12-29-us-cashflow-review-witness-scope48-"
ASOF=witness44.ASOF
SCOPE=tuple("0001625641,0001638826,0001643615,0001647639,0001708055,0001770787,0001811935,0001122904,0001611052,0000708821,0001035092,0001806837,0001124524,0001280263,0001459839,0001577526,0001588978,0001783183,0001831915,0002030781,0001549346,0000708781,0000074046,0001580560,0001834488,0000921557,0001018979,0001624322,0001828105,0000720858,0000913277,0001367644".split(","))
HELPERS={**witness44.HELPERS,"prepare_us_fundamental_cashflow_review_witness_44.py":"6554d96b578e320e0bcba270d07d37a4b1b65426"}
TARGETS=witness44.TARGETS
CATALOG={**witness44.CATALOG,"package_version":VERSION,"prior_formula_reused":witness44.VERSION,"replay_gate":"Exact source roles from original Q2/Q3 and preceding original Q1/Q2 plus corresponding prior originals; every metric role same native USD, exact fiscal filing and interval as revenue anchor, retained vintage conflict checks; existing original #570 status/value/input IDs unchanged."}

ROLE_TO_ANCHOR={"fy":"annual","current_ytd":"current_ytd","current_preceding_ytd":"current_preceding_ytd","prior_comparative_ytd":"prior_comparative_ytd","prior_preceding_comparative_ytd":"prior_comparative_preceding_ytd","prior_original_ytd":"prior_original_ytd","prior_original_preceding_ytd":"prior_original_preceding_ytd"}
def same_period(a,b):return (a["start"],a["end"])==(b["start"],b["end"])
def aligned(a,b):return same_period(a,b) and ttm.same_filing(a,b)
def fact(ev,eid,m):
    item=ev[eid];p=item["payload"];i=p["inputs"][0]
    core.need(core.sha(item)==eid and len(p["inputs"])==1 and p["metric"]==i["metric"]==m and p["unit"]==i["unit"]=="USD" and p["value"]==i["value"],"source operand exact role")
    return dict(zip(core.FIELDS,core.ikey(i)))
def role_source_validation(metric,roles,anchors,rawfields):
    core.need(set(roles)==set(ROLE_TO_ANCHOR),"seven metric source roles")
    core.need(all(aligned(roles[k],anchors[v]) for k,v in ROLE_TO_ANCHOR.items()),"metric roles not aligned to exact revenue source filing/period")
    fy=roles["fy"]
    core.need(all(ttm.valid_fact(f,ASOF) and ttm.same_concept(f,fy) for f in roles.values()),"metric role currency/concept")
    for f in roles.values():
        witness44.no_vintage_conflict([x for x in rawfields if ttm.valid_fact(x,ASOF) and ttm.same_concept(f,x)],f,"verify_metric")
    core.need(roles["prior_comparative_ytd"]["val"]==roles["prior_original_ytd"]["val"] and roles["prior_preceding_comparative_ytd"]["val"]==roles["prior_original_preceding_ytd"]["val"],"original comparative value mismatch")
    a,c,cp,p,pp=(roles[k]["val"] for k in ("fy","current_ytd","current_preceding_ytd","prior_comparative_ytd","prior_preceding_comparative_ytd"))
    cur,prev,trail=c-cp,p-pp,a+c-p
    core.need(all(core.finite(v) for v in (cur,prev,trail)),"nonfinite cashflow")
    if metric=="capital_expenditure":core.need(fy["tag"]=="PaymentsToAcquirePropertyPlantAndEquipment" and min(a,c,cp,p,pp,cur,prev,trail)>=0,"capex sign/concept")
    return cur,prev,trail
def anchor_validation(a,rawfields):
    keys={"annual","current_discrete","prior_comparative_discrete","prior_original_discrete","current_preceding_ytd","prior_original_preceding_ytd","prior_comparative_preceding_ytd","current_ytd","prior_comparative_ytd","prior_original_ytd"}
    core.need(set(a)==keys and all(ttm.valid_fact(f,ASOF) and ttm.same_concept(a["annual"],f) for f in a.values()),"ten revenue source roles")
    fy,q,p,o,cp,pp,pc,cy,py,po=(a[k] for k in ("annual","current_discrete","prior_comparative_discrete","prior_original_discrete","current_preceding_ytd","prior_original_preceding_ytd","prior_comparative_preceding_ytd","current_ytd","prior_comparative_ytd","prior_original_ytd"))
    anchor,why=ttm.anchors(fy,q)
    core.need(why is None and fy["form"]=="10-K" and q["form"]=="10-Q" and q["fp"] in ("Q2","Q3") and fy["filed"]<q["filed"],"original revenue fiscal anchor")
    core.need(ttm.same_filing(q,p) and ttm.same_filing(q,cy) and ttm.same_filing(q,py) and ttm.same_filing(o,po) and ttm.same_filing(cp,pc) and o["form"]==cp["form"]==pp["form"]=="10-Q","original/comp filing alignment")
    core.need(o["fy"]==pp["fy"]==fy["fy"] and cp["fy"]==q["fy"] and o["fp"]==q["fp"] and cp["fp"]==pp["fp"]=="Q"+str(int(q["fp"][-1])-1) and pp["filed"]<o["filed"]<=fy["filed"]<q["filed"] and cp["filed"]<q["filed"],"fiscal vintage temporal order")
    core.need(same_period(p,o) and p["val"]==o["val"] and same_period(po,py) and po["val"]==py["val"] and same_period(pc,pp) and pc["val"]==pp["val"],"comparative original revenue equality")
    core.need(cy["start"]==cp["start"]==anchor["current_start"].isoformat() and py["start"]==pp["start"]==fy["start"] and cy["end"]==q["end"] and py["end"]==p["end"] and core.day(cp["end"])+ttm.DAY==core.day(q["start"]) and core.day(pp["end"])+ttm.DAY==core.day(p["start"]),"exact YTD intervals")
    core.need(cy["val"]-cp["val"]==q["val"] and py["val"]-pp["val"]==p["val"] and abs(core.duration(cy)-core.duration(py))<=7 and abs(core.duration(cp)-core.duration(pp))<=7 and 350<=(core.day(q["end"])-core.day(p["end"])).days<=380,"revenue YTD and TTM comparability")
    for f in a.values():witness44.no_vintage_conflict([x for x in rawfields if ttm.valid_fact(x,ASOF) and ttm.same_concept(f,x)],f,"verify_revenue")
    return q,p

def verify_and_annotate(cik,rows,ev,raw,old_rows,panel_pin):
    by={(r["period_type"],r["metric"]):r for r in old_rows if r["cik"]==cik}
    refs=witness44.verify_rows(cik,rows,ev,raw);count=0
    for r in rows:
        c=r["review_candidate"];k=(r["period_type"],r["metric"]);old=by[k]
        core.need({x:v for x,v in r.items() if x!="review_candidate"}==old,"existing #570 row mutated")
        core.need(old["status"]!="available" and old["value"] is None,"old hold preserved")
        if c["status"]=="cache_corroborated_pending_original_review":
            ar={k:fact(ev,e,"revenue") for k,e in c["revenue_anchor_roles"].items()}
            q,p=anchor_validation(ar,raw["fields"]["revenue"])
            roles={m:{k:fact(ev,e,m) for k,e in rs.items()} for m,rs in c["raw_operand_roles"].items()}
            val={m:role_source_validation(m,rs,ar,raw["fields"][m]) for m,rs in roles.items()}
            m=r["metric"]
            if r["period_type"]=="quarterly":
                cur,prior,_=val[m];core.need(prior>0 and cur>=0 and c["value"]==cur/prior-1 and c["start_date"]==q["start"] and c["end_date"]==q["end"],"Q YoY explicit sign/period replay")
            else:
                v=val[m][2] if m!="free_cash_flow" else val["operating_cash_flow"][2]-val["capital_expenditure"][2]
                core.need(c["start_date"]==(core.day(p["end"])+ttm.DAY).isoformat() and c["end_date"]==q["end"] and c["value"]==v,"TTM role and period replay")
                if m=="free_cash_flow":core.need(all(aligned(x,roles["capital_expenditure"][k]) for k,x in roles["operating_cash_flow"].items()),"FCF exact source role alignment")
            count+=1
        else:core.need(c["value"] is None and c["reason"],"explicit candidate null")
        c.update(package_version=VERSION,canonical_eligible=False,independent_review="pending",prior_row_sha256=core.sha(old),prior_panel_pin=panel_pin)
    return refs,count

def build(statements,cache,previous,out):
    for n,h in HELPERS.items():
        mod=importlib.import_module(n[:-3]);core.need(core.pin(Path(mod.__file__))["git_blob"]==h,"helper drift:"+n)
    p=previous/(cursor.PREFIX+"receipt.json");pin=core.pin(p)
    core.need(pin["sha256"]==witness44.RECEIPT_SHA and pin["git_blob"]==witness44.RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads(p.read_bytes());core.need(tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"][80:112])==SCOPE and not set(SCOPE)&set(witness44.SCOPE),"rank nonoverlap")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements);core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    summary=collections.Counter();old_status=collections.Counter();reasons=collections.Counter();metric=collections.Counter();outpins=[];skipped=[];nrefs=nreview=0;with_candidate=set()
    for i in range(0,len(SCOPE),4):
        batch=[];ev={};sources={}
        for cik in SCOPE[i:i+4]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]]);core.need(src==roster[cik]["source"],"prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pp=core.pin(p);core.need(pp=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            prior=json.loads(p.read_bytes());core.need(prior["source_units"][cik]==src,"prior panel source")
            rows,es,skip=witness44.issuer(cik,u,raw,prior["rows"],prior["evidence"]);core.need(len(rows)+len(skip)==7,"slot conservation")
            refs,num=verify_and_annotate(cik,rows,es,raw,prior["rows"],pp);nrefs+=refs;nreview+=num
            sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pp,"name":raw["entity_name"]}
            skipped.extend(dict(cik=cik,**x) for x in skip)
            for r in rows:
                c=r["review_candidate"];summary[c["status"]]+=1;old_status[r["status"]]+=1;metric[r["period_type"]+":"+r["metric"]+":"+c["status"]]+=1
                if c["reason"]:reasons[c["reason"]]+=1
                else:with_candidate.add(cik)
            batch+=rows;ev.update(es)
        name=PREFIX+f"{i//4+1:02d}.json"
        outpins.append({**core.write(out/name,dict(schema_version=1,status="review_witness_only_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=batch,evidence=ev,source_units=sources,canonical_admitted=0)),"ciks":list(sources),"held_slots":len(batch)})
    core.need(sum(summary.values())+len(skipped)==224 and not skipped and nreview==summary["cache_corroborated_pending_original_review"],"global denominator")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pin,helper_git_pins=HELPERS,helper_blob_reproduction="If inherited helper absent from checkout, exact Git blob by SHA, decode base64 and verify; use PYTHONPATH; never substitute latest.",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=[81,112],approved_us_denominator=None,bounded_issuer_denominator=32,bounded_slot_denominator=224,preexisting_available_skipped=skipped,prior_held_status_counts=dict(old_status),reviewer_status_counts=dict(summary),reviewer_hold_reasons=dict(reasons),metric_review_counts=dict(metric),raw_tuple_refs=nrefs,recomputed_review_candidates=nreview,issuers_with_candidates=len(with_candidate),canonical_admitted=0,structural_rejects=0,estimate_rows=0,valuation_rows=0,original_filing_authentications=0,cohorts=outpins))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
