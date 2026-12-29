#!/usr/bin/env python3
"""#227 source-only next 48 Russell candidate issuers, distinct from #561.
Use verified retained statement and compact Companyfacts source records.
"""
import argparse
import collections
import json
from pathlib import Path

import prepare_us_fundamental_russell_review_cursor_metrics as prior
import prepare_us_fundamental_same_filing_yoy as yoy
import prepare_us_fundamental_ttm_bridge_290_309 as ttm

VERSION="cs227-russell-review-cursor-19-66-1.0.0"
ASOF="2026-12-28"
SOURCE_MAIN="a6bd792bd0a8b25ec2b064da67353682cac26072"
REGISTRY="1a772ad55531883d48c7deb26d0833a26c030998"
PARENT="0594ec3112ca3efbebc23152586a7a8fd20d9497"
SOURCE=prior.SOURCE
PRIOR_RECEIPT=prior.PREFIX+"receipt.json"
PRIOR_SHA="c2b4b70e180c8f4b02ff061756334a4feadf3fa89f6180a9728a045150d4879f"
PREFIX="2026-12-28-us-russell-review-cursor-19-66-"
HELPERS={**prior.HELPERS,"prepare_us_fundamental_russell_review_cursor_metrics.py":"082cc244155d0f9caecf4923b7389fc6c03dca12"}
LEASE=[8170481755,8170482086,8170482340]
SCOPE=tuple(["0000896156","0001390478","0001875558","0001487952","0001867096","0001137091","0001158114","0001804745","0000882796","0001000694","0001411579","0001446847","0001811063","0001670076","0000886744","0001526119","0001831481","0001813814","0001798749","0001690585","0001211583","0001583648","0001607678","0000924805","0001400118","0001868279","0001880661","0001781730","0001042729","0001529377","0001042776","0001495240","0001631569","0001437071","0001290677","0001754170","0001376339","0001537054","0001688757","0001819994","0001024795","0001278027","0001579428","0001818331","0000030305","0000712034","0000884624","0001104506"])
CATALOG={**prior.CATALOG,"version":VERSION,"review_gate":"A numeric TTM bridge is held when the quarterly statement metric (or FCF component) has unresolved review_hold. Keep source witnesses, no value."}

def choose(units,excluded):
    eligible=[u for u in units if u["cik"] not in excluded and u["counts"].get("candidate",0)>0 and
              u["equity_screen_status"]=={"annual":"within_screen_not_scope_approval","quarterly":"within_screen_not_scope_approval"}]
    return sorted(eligible,key=lambda u:(u["counts"].get("review_hold",0),-u["counts"]["candidate"],u["cik"]))

def read_scope(statements):
    # Reuse exact #558 five predecessor receipt pins and initial 18 integrity.
    prev_units,desc,pins=prior.read_scope(statements)
    pr=statements/PRIOR_RECEIPT; prior_pin=yoy.pin(pr)
    yoy.need(prior_pin["sha256"]==PRIOR_SHA,"previous metric receipt pin")
    prj=json.loads(pr.read_bytes())
    excluded=set(prj["scope_ciks"])
    yoy.need(excluded=={u["cik"] for u in prev_units} and len(excluded)==18,"previous metric scope")
    all_units=[];status={}
    for bounds,digest in prior.RECEIPTS.items():
        path=statements/(prior.RECEIPT_PREFIX+bounds+"-receipt.json")
        r=json.loads(path.read_bytes())
        all_units.extend(r["review_cursor"]["units"])
        for x in r["source_screen"]:
            yoy.need(x["cik"] not in status,"duplicate screen")
            status[x["cik"]]=x["status"]
    yoy.need(len(all_units)==len({u["cik"] for u in all_units})==858 and len(status)==958,"complete prior bounded pool")
    yoy.need(all(status[u["cik"]]=="domestic_form_candidate" for u in all_units),"domestic source screen")
    eligible=choose(all_units,excluded)
    yoy.need(len(eligible)==545,"cursor denominator")
    units=eligible[:48]
    yoy.need(tuple(u["cik"] for u in units)==SCOPE and not excluded.intersection(SCOPE),"leased next exact roster")
    counts=collections.Counter()
    for u in units:
        counts.update(u["counts"])
        yoy.need(u["cik"] in desc[u["cohort"]]["ciks"],"receipt cohort membership")
    yoy.need(counts=={"candidate":2046,"review_hold":154,"source_hold":1640},"scoped statement slots")
    return units,desc,pins,prior_pin,len(eligible)

def review_gate(rows,u):
    quarter=u["periods"]["quarterly"]
    held={d["metric"]:d["reason"] for d in quarter["dispositions"] if d["disposition"]=="review_hold"}
    n=0
    for r in rows:
        if r["period_type"]!="ttm" or r["status"]!="available":continue
        metrics=("operating_cash_flow","capital_expenditure") if r["metric"]=="free_cash_flow" else (r["metric"],)
        reasons=[m+":"+str(held[m]) for m in metrics if m in held]
        if reasons:
            r.update(value=None,status="quarterly_statement_review_hold",unit=None,start_date=None,end_date=None,
                     basis=["held_source_witnesses_not_arithmetic",*reasons],method=None)
            n+=1
    return n

def verify_actual(rows,ev,raw):
    """Independently re-match source tuples and recompute available arithmetic."""
    facts={m:{yoy.key(f) for f in v} for m,v in raw["fields"].items()}
    refs=0;computed=0
    for item in ev.values():
        for i in item["payload"]["inputs"]:
            yoy.need(i["cik"]==raw["cik"] and yoy.ikey(i) in facts[i["metric"]],"source evidence tuple missing")
            refs+=1
    for r in rows:
        if r["status"]!="available":continue
        e=[ev[k]["payload"] for k in r["input_ids"]]
        if r["calculation"]=="yoy":
            value=e[0]["value"]/e[1]["value"]-1
        elif r["metric"]=="free_cash_flow":
            value=(e[0]["value"]+e[1]["value"]-e[2]["value"])-(e[4]["value"]+e[5]["value"]-e[6]["value"])
        else:
            value=e[0]["value"]+e[1]["value"]-e[2]["value"]
        yoy.need(value==r["value"],"metric recomputation")
        computed+=1
    return refs,computed

def build(statements,cache,out):
    for name,blob in HELPERS.items():
        yoy.need(yoy.pin(Path(__file__).parent/name)["git_blob"]==blob,"helper source drift")
    units,desc,receipt_pins,prior_pin,n_eligible=read_scope(statements)
    yoy.need(not out.exists(),"immutable output exists");out.mkdir()
    totals=collections.Counter();period_counts=collections.Counter();metric_counts=collections.Counter()
    panels=[];valid=set();evn=rawrefs=recomputed=gate=0
    for index in range(0,len(units),4):
        sources={};rows=[];ev={}
        for unit in units[index:index+4]:
            cik=unit["cik"]
            u,raw,sources[cik]=prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]])
            r,e=prior.calculate(cik,u,raw)
            gate+=review_gate(r,u)
            prior.verify_rows(r,e,cik)
            refs,n=verify_actual(r,e,raw)
            rawrefs+=refs;recomputed+=n
            rows.extend(r);ev.update(e)
        counts=collections.Counter(r["status"] for r in rows)
        totals.update(counts);evn+=len(ev)
        for r in rows:
            period_counts[r["period_type"]+":"+r["status"]]+=1
            if r["status"]=="available":
                valid.add(r["cik"]);metric_counts[r["period_type"]+":"+r["metric"]]+=1
        cover={"slots":len(rows),"status_counts":dict(counts),"canonical_admitted":0}
        payload=dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,
                     source_revision=SOURCE,catalog=CATALOG,source_units=sources,rows=rows,evidence=ev,coverage=cover,
                     limitations=["Preliminary source screen; not approved US denominator, original-filing authentication or release approval.",
                                  "No estimate, valuation, FX, QoQ, CAGR, production or admission. Reported EPS growth not independent split-basis proof."])
        panels.append({**yoy.write(out/(PREFIX+f"{index//4+1:02d}.json"),payload),"ciks":list(sources),"coverage":cover})
    yoy.need(sum(totals.values())==1200 and recomputed==totals["available"]==sum(metric_counts.values()),"total slot conservation")
    return yoy.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,parent=PARENT,
      source_revision=SOURCE,source_main=SOURCE_MAIN,registry=REGISTRY,source_receipt_pins=receipt_pins,
      prior_metric_receipt_pin=prior_pin,helper_git_pins=HELPERS,lease_comments=LEASE,scope_ciks=list(SCOPE),
      candidate_issuer_denominator=48,approved_us_denominator=None,prior_pool_candidate_issuers=858,prior_cursor_issuers=18,
      remaining_preliminary_equity_screen_candidates=n_eligible-48,other_prior_pool_candidates=858-18-48,
      statement_source_candidates=2046,statement_review_holds=154,statement_source_holds=1640,metric_slot_denominator=1200,
      status_counts=dict(totals),period_status_counts=dict(period_counts),available_by_period_metric=dict(metric_counts),
      quarterly_review_gated_numeric=gate,issuers_with_any_available=len(valid),evidence_items=evn,exact_raw_evidence_tuples=rawrefs,
      recomputed_available_rows=recomputed,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,cohorts=panels))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.output))
