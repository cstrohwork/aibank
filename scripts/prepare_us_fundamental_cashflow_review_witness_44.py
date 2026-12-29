#!/usr/bin/env python3
"""Bounded #227 mixed-YTD cache witness; reviewer-only, never admission.

Use exact current/prior original-vintage *cached* facts, not original-filing
authentication. Preserve #570 held row's status/value; add a separately gated
review candidate, original-vintage tuple links, and precise failure reason.
"""
import argparse
import collections
import json
from pathlib import Path

import prepare_us_fundamental_russell_review_cursor_355_563 as cursor
import prepare_us_fundamental_ttm_bridge_290_309 as ttm

core=cursor.yoy
ASOF="2026-12-28"
VERSION="cs227-mixed-ytd-review-witness-44-1.0.0"
PARENT="1b86a9c760a74d962b6cba6c0447b324f252adb1"
SOURCE_MAIN="3e5486e4475b107b7ac230dcf9aa7452e3a0f5c5"
REGISTRY="ae0ecb7605c0ff0d129546db66b7a0a64bf49706"
RECEIPT_SHA="6af71fc23b5c227be72734b8c89fd1209c44dd706810d3bd1c5cccf9ac437de8"
RECEIPT_BLOB="d0991c00d55379e80dc320c3de2fdb233d50f94d"
LEASE=[8176856758,8176857084,8176857372]
PREFIX="2026-12-29-us-cashflow-review-witness-44-"
SCOPE=("0001026655","0001027838","0001044777","0001496443","0001860543",
       "0001875444","0000945114","0001401521","0000925528","0001828962",
       "0000945983","0001841156","0001317685","0001846576","0000216085")
METRICS=("operating_cash_flow","capital_expenditure","depreciation_amortization")
TARGETS=tuple(("quarterly",m) for m in METRICS)+tuple(("ttm",m) for m in METRICS+("free_cash_flow",))
QR_HOLD="current_statement_mixed_ytd_filing_vintages_review"
TTM_HOLD="quarterly_statement_review_hold"
HELPERS={**cursor.HELPERS,"prepare_us_fundamental_russell_review_cursor_355_563.py":"095a097db4645426021d5584fae2dbbe73fa2495"}
CATALOG={
    "version":VERSION,
    "quarterly_yoy":"(current Q YTD - current preceding Q YTD)/(prior Q comparative YTD - prior preceding Q comparative YTD)-1. Both prior comparative YTDs must equal original year filing cache facts. Nonpositive baseline/sign change held.",
    "ttm":"prior FY + current Q YTD - prior Q comparative YTD; exact FY and prior original YTD matches, only additive cash measures.",
    "fcf":"TTM operating cash flow minus positive disclosed PP&E purchases; identical filing vintages and intervals.",
    "gate":"All original #570 statuses and nulls immutable. Reviewer candidate is not an available metric, not original-filing authentication, not a release approval."
}

class Hold(Exception):
    pass

def check(condition,reason):
    if not condition: raise Hold(reason)

def pick(facts,reason,unique_filing=False):
    facts=list(facts)
    check(bool(facts),reason+"_missing")
    check(len({(x["start"],x["end"],x["val"]) for x in facts})==1,reason+"_ambiguous")
    if unique_filing:
        check(len({(x["accn"],x["filed"],x["form"],x["fy"],x["fp"]) for x in facts})==1,reason+"_filing_ambiguous")
    return min(facts,key=lambda x:(x["filed"],x["accn"],str(x.get("frame") or "")))

def eligible(raw,m,reference):
    return [x for x in raw["fields"].get(m,[]) if ttm.valid_fact(x,ASOF) and ttm.same_concept(x,reference)]

def fact_in_filing(facts,filing,start,end,label):
    return pick((x for x in facts if ttm.same_filing(x,filing) and x["start"]==start and x["end"]==end),label)

def original_revenue(facts,fy,fp,start,end,label,earliest,latest):
    return pick((x for x in facts if x["form"]=="10-Q" and x["fy"]==fy and x["fp"]==fp
                 and x["start"]==start and x["end"]==end and earliest<=x["filed"]<latest),
                label,unique_filing=True)

def no_vintage_conflict(facts,reference,label,observe=lambda f: None):
    # Every exact same-concept, same-period literal in the retained cache is
    # examined; do not silently select one vintage if a later value disagrees.
    conflicts=[x for x in facts if x["start"]==reference["start"] and x["end"]==reference["end"] and x["val"]!=reference["val"]]
    for f in conflicts:observe(f)
    check(not conflicts,label+"_vintage_conflict")

def get_anchors(cik,u,raw,witness):
    ar=u["periods"]["annual"]; qr=u["periods"]["quarterly"]
    a,_=ttm.direct(ar,"revenue",raw["fields"].get("revenue",[]),cik)
    q,_=ttm.direct(qr,"revenue",raw["fields"].get("revenue",[]),cik)
    for f in (a,q):
        if f:witness("revenue",f)
    bridge,reason=ttm.anchors(a,q)
    check(reason is None,reason or "fiscal_anchor")
    check(q["form"]=="10-Q" and a["form"]=="10-K" and q["fp"] in ("Q2","Q3"),"original_filing_or_quarter_unsupported")
    check(a["filed"]<q["filed"],"annual_current_chronology")
    res=eligible(raw,"revenue",q)
    prior=pick((x for x in res if ttm.same_filing(x,q) and core.compare_period(q,x,"quarterly")),"quarter_revenue_comparative")
    witness("revenue",prior)
    prior_orig=original_revenue(res,a["fy"],q["fp"],prior["start"],prior["end"],"prior_quarter_original_revenue",
                                prior["end"],a["filed"])
    witness("revenue",prior_orig)
    check(prior_orig["val"]==prior["val"],"prior_quarter_revenue_restatement")
    C=bridge["current_start"].isoformat();A=bridge["annual_start"].isoformat()
    cprev=(core.day(q["start"])-ttm.DAY).isoformat()
    pprev=(core.day(prior["start"])-ttm.DAY).isoformat()
    prev_fp="Q"+str(int(q["fp"][-1])-1)
    # Locate preceding quarter original filing using the exact fiscal YTD
    # interval, not an inferred quarter end or calendar-quarter label.
    c_rev=original_revenue(res,q["fy"],prev_fp,C,cprev,"current_preceding_ytd_revenue",cprev,q["filed"])
    witness("revenue",c_rev)
    p_rev=original_revenue(res,a["fy"],prev_fp,A,pprev,"prior_preceding_ytd_revenue",pprev,prior_orig["filed"])
    witness("revenue",p_rev)
    c_comp=fact_in_filing(res,c_rev,A,pprev,"preceding_comparative_revenue")
    witness("revenue",c_comp)
    check(c_comp["val"]==p_rev["val"],"prior_preceding_revenue_restatement")
    cq_ytd=fact_in_filing(res,q,C,q["end"],"current_ytd_revenue")
    witness("revenue",cq_ytd)
    pq_ytd=fact_in_filing(res,q,A,prior["end"],"prior_ytd_comparative_revenue")
    witness("revenue",pq_ytd)
    pq_orig=fact_in_filing(res,prior_orig,A,prior["end"],"prior_ytd_original_revenue")
    witness("revenue",pq_orig)
    check(pq_ytd["val"]==pq_orig["val"],"prior_ytd_revenue_restatement")
    check(cq_ytd["val"]-c_rev["val"]==q["val"] and pq_ytd["val"]-p_rev["val"]==prior["val"],
          "revenue_ytd_discrete_mismatch")
    check(357<=(core.day(C)-core.day(A)).days<=373 and
          abs(core.duration(c_rev)-core.duration(p_rev))<=7 and
          abs(core.duration(cq_ytd)-core.duration(pq_ytd))<=7 and
          350<= (core.day(q["end"])-core.day(prior["end"])).days <=380,
          "ytd_period_not_comparable")
    for f in (a,q,prior,prior_orig,c_rev,p_rev,c_comp,cq_ytd,pq_ytd,pq_orig):
        witness("revenue",f)
        no_vintage_conflict(res,f,"revenue",lambda x:witness("revenue",x))
    return dict(annual=a,current=q,prior=prior,prior_original=prior_orig,current_previous=c_rev,
                prior_previous=p_rev,current_start=C,prior_start=A,bridge=bridge,
                revenue_role_ids={k:witness("revenue",f) for k,f in zip(
                    ("annual","current_discrete","prior_comparative_discrete","prior_original_discrete",
                     "current_preceding_ytd","prior_original_preceding_ytd","prior_comparative_preceding_ytd",
                     "current_ytd","prior_comparative_ytd","prior_original_ytd"),
                    (a,q,prior,prior_orig,c_rev,p_rev,c_comp,cq_ytd,pq_ytd,pq_orig),strict=True)})

def cash_operands(cik,u,raw,m,anchors,witness):
    a,q,p,o,cprev,pprev=(anchors[x] for x in ("annual","current","prior","prior_original","current_previous","prior_previous"))
    C,A=anchors["current_start"],anchors["prior_start"]
    annual,why=ttm.direct(u["periods"]["annual"],m,raw["fields"].get(m,[]),cik)
    check(why is None,why or "annual_source_hold")
    check(ttm.same_filing(annual,a),"annual_metric_filing_mismatch")
    facts=eligible(raw,m,annual)
    found={"fy":annual}
    witness(m,annual)
    for name,filing,start,end in (
            ("current_ytd",q,C,q["end"]),("current_preceding_ytd",cprev,C,cprev["end"]),
            ("prior_comparative_ytd",q,A,p["end"]),("prior_preceding_comparative_ytd",cprev,A,pprev["end"]),
            ("prior_original_ytd",o,A,p["end"]),("prior_original_preceding_ytd",pprev,A,pprev["end"])):
        f=fact_in_filing(facts,filing,start,end,m+"_"+name)
        found[name]=f
        witness(m,f)
    for name,f in found.items():no_vintage_conflict(facts,f,m+"_"+name,lambda x:witness(m,x))
    check(found["prior_comparative_ytd"]["val"]==found["prior_original_ytd"]["val"],m+"_prior_ytd_changed")
    check(found["prior_preceding_comparative_ytd"]["val"]==found["prior_original_preceding_ytd"]["val"],m+"_prior_preceding_ytd_changed")
    av,cy,cp,py,pp,_,_=(f["val"] for f in found.values())
    current,prior,ttm_value=cy-cp,py-pp,av+cy-py
    # A directly reported discrete cash amount, if any, must agree; do not
    # overwrite an explicit source value with subtraction.
    for f,ref,amount in ((q,q,current),(q,p,prior),(o,p,prior)):
        matches=[x for x in facts if ttm.same_filing(x,f) and x["start"]==ref["start"] and x["end"]==ref["end"]]
        for x in matches:
            witness(m,x)
            check(x["val"]==amount,m+"_discrete_reported_conflict")
    check(all(core.finite(v) for v in (current,prior,ttm_value)),m+"_nonfinite")
    if m=="capital_expenditure":
        check(annual["tag"]=="PaymentsToAcquirePropertyPlantAndEquipment" and
              min(av,cy,cp,py,pp,current,prior,ttm_value)>=0,"capex_sign_or_concept")
    # Cross-check slope against the existing strict annual-plus-YTD bridge,
    # independent of the new preceding-quarter corroboration.
    other,why=ttm.bridge(m,annual,raw["fields"].get(m,[]),anchors["bridge"])
    check(why is None,"predecessor_ttm_"+str(why))
    check(other["value"]==ttm_value,"predecessor_ttm_disagreement")
    return dict(facts=found,role_ids={role:witness(m,f) for role,f in found.items()},current=current,prior=prior,ttm=ttm_value,
                ttm_start=other["start_date"],ttm_end=other["end_date"])

def growth(current,prior):
    if prior==0:raise Hold("zero_growth_base")
    if prior<0:raise Hold("sign_change_growth_basis" if current>=0 else "negative_growth_basis")
    if current<0:raise Hold("sign_change_growth_basis")
    v=current/prior-1
    check(core.finite(v),"nonfinite_growth")
    return v

def linked_fcf(x,y):
    check((x["ttm_start"],x["ttm_end"])==(y["ttm_start"],y["ttm_end"]),"fcf_period_mismatch")
    check(list(x["facts"])==list(y["facts"]),"fcf_operand_mismatch")
    for f,g in zip(x["facts"].values(),y["facts"].values(),strict=True):
        check(ttm.same_filing(f,g) and (f["start"],f["end"])==(g["start"],g["end"]),"fcf_vintage_mismatch")
    return x["ttm"]-y["ttm"]

def issuer(cik,u,raw,old_rows,old_ev):
    byslot={(r["period_type"],r["metric"]):r for r in old_rows if r["cik"]==cik}
    core.need(len(byslot)==25,"prior slot roster")
    evidence={};anchors_ids=[];metric_ids=collections.defaultdict(list)
    def witness(m,f):
        eid=ttm.source_evidence(evidence,cik,m,f)
        ids=anchors_ids if m=="revenue" else metric_ids[m]
        if eid not in ids:ids.append(eid)
        return eid
    anchors=None;anchor_hold=None;results={};holds={}
    try:anchors=get_anchors(cik,u,raw,witness)
    except Hold as e:anchor_hold=str(e)
    for m in METRICS:
        d,_=ttm.disposition(u["periods"]["quarterly"],m)
        if not (d["disposition"]=="review_hold" and d["reason"]=="mixed_ytd_filing_vintages_review"):
            holds[m]="not_mixed_ytd_review_hold";continue
        if anchor_hold:holds[m]=anchor_hold;continue
        try:results[m]=cash_operands(cik,u,raw,m,anchors,witness)
        except Hold as e:holds[m]=str(e)
    rows=[];skipped=[]
    for period,m in TARGETS:
        old=byslot[period,m]
        if old["status"]=="available":
            skipped.append({"period_type":period,"metric":m,"prior_status":"available"});continue
        core.need(old["value"] is None,"prior held value")
        for eid in old["input_ids"]:
            core.need(eid in old_ev and core.sha(old_ev[eid])==eid,"prior evidence pin")
            evidence[eid]=old_ev[eid]
        row=dict(old)
        deps=("operating_cash_flow","capital_expenditure") if m=="free_cash_flow" else (m,)
        ids=list(dict.fromkeys(anchors_ids+[eid for dep in deps for eid in metric_ids[dep]]))
        candidate=dict(formula_version=VERSION,status="held",value=None,unit=None,start_date=None,end_date=None,
                       input_ids=ids,original_filing_authentication="pending",canonical_admitted=False,economic_sign=None,
                       raw_operand_roles={dep:results[dep]["role_ids"] for dep in deps if dep in results},
                       revenue_anchor_roles=anchors["revenue_role_ids"] if anchors else {})
        try:
            check(old["status"]==(QR_HOLD if period=="quarterly" else TTM_HOLD),"prior_hold_outside_mixed_ytd_review")
            for dep in deps:check(dep in results,holds.get(dep,"missing_component"))
            if period=="quarterly":
                x=results[m]
                candidate.update(operands={"current_discrete":x["current"],"prior_discrete":x["prior"]})
                v=growth(x["current"],x["prior"])
                candidate.update(start_date=anchors["current"]["start"],end_date=anchors["current"]["end"],unit="ratio")
            else:
                x=results[deps[0]]
                v=x["ttm"] if m!="free_cash_flow" else linked_fcf(x,results[deps[1]])
                candidate.update(start_date=x["ttm_start"],end_date=x["ttm_end"],unit="USD",
                    operands={dep:results[dep]["ttm"] for dep in deps})
            check(core.finite(v),"nonfinite_candidate")
            candidate.update(status="cache_corroborated_pending_original_review",value=v,reason=None,
                             economic_sign="negative" if v<0 else "positive" if v>0 else "zero")
        except Hold as e:candidate.update(reason=str(e))
        # Never change existing status, value, or established input IDs.
        row.update(review_candidate=candidate)
        rows.append(row)
    return rows,evidence,skipped

def verify_rows(cik,rows,ev,raw):
    refs=0
    facts={m:{core.key(f) for f in fs} for m,fs in raw["fields"].items()}
    for eid,item in ev.items():
        core.need(core.sha(item)==eid,"witness content hash")
        for i in item["payload"]["inputs"]:
            core.need(i["cik"]==cik and core.ikey(i) in facts[i["metric"]],"raw tuple mismatch")
            refs+=1
    for r in rows:
        c=r["review_candidate"]
        core.need(r["status"]!="available" and r["value"] is None and not c["canonical_admitted"],"prior hold invariant")
        core.need(all(e in ev for e in r["input_ids"]+c["input_ids"]),"orphan witness")
        if c["status"]=="cache_corroborated_pending_original_review":
            core.need(core.finite(c["value"]) and c["end_date"]==r["period_end"] and c["original_filing_authentication"]=="pending","candidate detail")
            op=c["operands"]
            role_values={}
            for m,roles in c["raw_operand_roles"].items():
                core.need(set(roles)=={"fy","current_ytd","current_preceding_ytd","prior_comparative_ytd","prior_preceding_comparative_ytd","prior_original_ytd","prior_original_preceding_ytd"},"role set")
                core.need(all(e in c["input_ids"] and ev[e]["payload"]["metric"]==m for e in roles.values()),"operand role link")
                rv={role:ev[e]["payload"]["value"] for role,e in roles.items()}
                core.need(rv["prior_comparative_ytd"]==rv["prior_original_ytd"] and rv["prior_preceding_comparative_ytd"]==rv["prior_original_preceding_ytd"],"comparative corroboration")
                role_values[m]=dict(current=rv["current_ytd"]-rv["current_preceding_ytd"],
                      prior=rv["prior_comparative_ytd"]-rv["prior_preceding_comparative_ytd"],
                      ttm=rv["fy"]+rv["current_ytd"]-rv["prior_comparative_ytd"])
            core.need(len(c["revenue_anchor_roles"])==10 and all(e in c["input_ids"] for e in c["revenue_anchor_roles"].values()),"anchor role link")
            if r["period_type"]=="quarterly":
                x=role_values[r["metric"]]
                core.need(op=={"current_discrete":x["current"],"prior_discrete":x["prior"]},"raw quarterly recomputation")
            else:
                core.need(op=={m:x["ttm"] for m,x in role_values.items()},"raw TTM recomputation")
            expected=(op["current_discrete"]/op["prior_discrete"]-1 if r["period_type"]=="quarterly" else
                      op["operating_cash_flow"]-op["capital_expenditure"] if r["metric"]=="free_cash_flow" else op[r["metric"]])
            core.need(expected==c["value"],"candidate arithmetic")
        else:core.need(c["value"] is None and c["reason"],"explicit candidate hold")
    return refs

def build(statements,cache,previous,out):
    for name,pin in HELPERS.items():
        import importlib
        mod=importlib.import_module(name[:-3])
        core.need(core.pin(Path(mod.__file__))["git_blob"]==pin,"helper drift "+name)
    p=previous/(cursor.PREFIX+"receipt.json"); pp=core.pin(p)
    core.need(pp["sha256"]==RECEIPT_SHA and pp["git_blob"]==RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads(p.read_bytes())
    core.need(tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"][1:16])==SCOPE,"ranked lease drift")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements)
    core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt pins")
    uidx={u["cik"]:u for u in units}; roster={x["cik"]:x for x in rec["issuer_review_roster"]}
    panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"output exists");out.mkdir()
    summary=collections.Counter();old_status=collections.Counter();by_reason=collections.Counter();by_metric=collections.Counter()
    sources=[];output_pins=[];skipped=[];nrefs=0
    for i in range(0,len(SCOPE),3):
        batch=[];ev={};source_units={}
        for cik in SCOPE[i:i+3]:
            unit=uidx[cik];u,raw,s=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]])
            core.need(s==roster[cik]["source"],"exact prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"]
            core.need(core.pin(p)=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            prior=json.loads(p.read_bytes());core.need(prior["source_units"][cik]==s,"prior panel source link")
            rows,es,skip=issuer(cik,u,raw,prior["rows"],prior["evidence"])
            core.need(len(rows)+len(skip)==7,"issuer bounded slot conservation")
            nrefs+=verify_rows(cik,rows,es,raw)
            s={**s,"prior_panel":d["path"],"prior_panel_pin":core.pin(p),"name":raw["entity_name"]}
            source_units[cik]=s;sources.append(cik)
            skipped.extend(dict(cik=cik,**x) for x in skip)
            for r in rows:
                c=r["review_candidate"];summary[c["status"]]+=1;old_status[r["status"]]+=1
                by_metric[r["period_type"]+":"+r["metric"]+":"+c["status"]]+=1
                if c["reason"]:by_reason[c["reason"]]+=1
            batch+=rows;ev.update(es)
        fname=PREFIX+f"{i//3+1:02d}.json"
        payload=dict(schema_version=1,status="review_witness_only_not_production",as_of=ASOF,source_revision=cursor.SOURCE,
                     catalog=CATALOG,rows=batch,evidence=ev,source_units=source_units,canonical_admitted=0)
        output_pins.append({**core.write(out/fname,payload),"ciks":list(source_units),"held_slots":len(batch)})
    core.need(tuple(sources)==SCOPE and sum(summary.values())+len(skipped)==len(SCOPE)*7,"global denominator")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",
        parent=PARENT,source_main=SOURCE_MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,
        filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pp,helper_git_pins=HELPERS,
        source_receipt_pins=source_pins,scope_ciks=list(SCOPE),approved_us_denominator=None,bounded_issuer_denominator=len(SCOPE),
        bounded_slot_denominator=len(SCOPE)*7,preexisting_available_skipped=skipped,prior_held_status_counts=dict(old_status),
        reviewer_status_counts=dict(summary),reviewer_hold_reasons=dict(by_reason),metric_review_counts=dict(by_metric),
        raw_tuple_refs=nrefs,canonical_admitted=0,structural_rejects=0,valuation_rows=0,estimate_rows=0,
        original_filing_authentications=0,prior_candidate_count=rec["status_counts"]["available"],
        prior_held_count=rec["metric_slot_denominator"]-rec["status_counts"]["available"],cohorts=output_pins))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("statements","cache","previous","output"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
