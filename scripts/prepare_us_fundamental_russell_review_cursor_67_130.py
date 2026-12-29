#!/usr/bin/env python3
"""#227 next 64 retained actual US issuer candidate metrics, disjoint from #561/#563.
The exact five source receipts and both predecessor metric receipts must verify.
"""
import argparse
import collections
import json
from pathlib import Path

import prepare_us_fundamental_russell_review_cursor_19_66 as old
prior=old.prior
yoy=old.yoy
review_gate=old.review_gate
verify_actual=old.verify_actual
choose=old.choose

VERSION="cs227-russell-review-cursor-67-130-1.0.0"
ASOF="2026-12-28"
SOURCE_MAIN="fddffd87e215d0e4280af94010886fba9854527b"
REGISTRY="3c45bd2bd30996e259999ee59d68442fbaa8dba8"
PARENT="89e71281795fc0c18881b218087ad9a8676ef2b6"
SOURCE=prior.SOURCE
COMPANYFACTS_TREE="9ae3ac49e9c832c50206638e02873f715e6ad1a6"
FILED_STATEMENTS_TREE="cd34e1d6e4b74bd94a7d2d488fbd163ec6e4c80f"
PREVIOUS_RECEIPT=old.PREFIX+"receipt.json"
PREVIOUS_SHA="06272ca108b4dcbec566ca7086a52089739f034d01f11fd777daaf1f8cda4d90"
PREVIOUS_BLOB="d74dfe1bbbeea6385ae1f7ae38a18d8504e68a7c"
PREFIX="2026-12-28-us-russell-review-cursor-67-130-"
HELPERS={**old.HELPERS,"prepare_us_fundamental_russell_review_cursor_19_66.py":"c86431492be9befcde7e4c7e5ec8837e45fb5a17"}
LEASE=[8171809835,8171810140,8171810407]
SCOPE=('0000042682', '0000716314', '0000724910', '0001124796', '0001438533', '0001547459', '0001805385', '0002070849', '0000008063', '0001579684', '0001616707', '0001712463', '0001788999', '0000317788', '0001360214', '0001434621', '0001603015', '0001851003', '0001906324', '0002019410', '0002063196', '0001062822', '0001422143', '0001477815', '0001758009', '0000033002', '0000788965', '0000899923', '0001145986', '0001366868', '0001495932', '0001832332', '0001832483', '0000874015', '0001281895', '0001710340', '0001776661', '0001838359', '0001846253', '0000899460', '0001289945', '0001401667', '0001477449', '0001517375', '0001635282', '0001640428', '0001801169', '0002018064', '0001606366', '0001623526', '0001754195', '0001001614', '0001386570', '0001398733', '0001520358', '0001625101', '0001652130', '0001671858', '0001772177', '0001923891', '0001984086', '0002007919', '0001514416', '0001664710')
CATALOG={**old.CATALOG,"version":VERSION}

def read_scope(statements):
    previous,desc,pins,first_pin,_=old.read_scope(statements)
    p=statements/PREVIOUS_RECEIPT
    second_pin=yoy.pin(p)
    yoy.need(second_pin["sha256"]==PREVIOUS_SHA and second_pin["git_blob"]==PREVIOUS_BLOB,"second prior receipt pin")
    r=json.loads(p.read_bytes())
    yoy.need(r["scope_ciks"]==list(old.SCOPE) and r["candidate_issuer_denominator"]==48 and r["metric_slot_denominator"]==1200,"second prior scope")
    yoy.need(r["source_receipt_pins"]==pins and r["prior_metric_receipt_pin"]==first_pin and r["source_revision"]==SOURCE,"prior source linkage")
    excluded=set(r["scope_ciks"])|set(prior.SCOPE)
    yoy.need(len(excluded)==66 and {u["cik"] for u in previous}==set(old.SCOPE),"disjoint prior rosters")
    all_units=[]
    for bounds in prior.RECEIPTS:
        data=json.loads((statements/(prior.RECEIPT_PREFIX+bounds+"-receipt.json")).read_bytes())
        all_units.extend(data["review_cursor"]["units"])
    eligible=choose(all_units,excluded)
    yoy.need(len(eligible)==497,"remaining candidate denominator")
    units=eligible[:64]
    yoy.need(tuple(u["cik"] for u in units)==SCOPE and not excluded.intersection(SCOPE),"exact next leased roster")
    counts=collections.Counter()
    for u in units:
        counts.update(u["counts"])
        yoy.need(u["cik"] in desc[u["cohort"]]["ciks"],"receipt cohort membership")
    yoy.need(counts=={"candidate":3052,"review_hold":256,"source_hold":1812},"scoped statement slots")
    return units,desc,pins,{"first":first_pin,"second":second_pin},len(eligible)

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
    yoy.need(sum(totals.values())==1600 and recomputed==totals["available"]==sum(metric_counts.values()),"total slot conservation")
    return yoy.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,parent=PARENT,
      source_revision=SOURCE,source_main=SOURCE_MAIN,registry=REGISTRY,source_receipt_pins=receipt_pins,
      prior_metric_receipt_pins=prior_pin,companyfacts_tree=COMPANYFACTS_TREE,filed_statements_tree=FILED_STATEMENTS_TREE,helper_git_pins=HELPERS,lease_comments=LEASE,scope_ciks=list(SCOPE),
      candidate_issuer_denominator=64,approved_us_denominator=None,prior_pool_candidate_issuers=858,prior_cursor_issuers=66,
      remaining_preliminary_equity_screen_candidates=n_eligible-64,other_prior_pool_candidates=858-66-64,
      statement_source_candidates=3052,statement_review_holds=256,statement_source_holds=1812,metric_slot_denominator=1600,
      status_counts=dict(totals),period_status_counts=dict(period_counts),available_by_period_metric=dict(metric_counts),
      quarterly_review_gated_numeric=gate,issuers_with_any_available=len(valid),evidence_items=evn,exact_raw_evidence_tuples=rawrefs,
      recomputed_available_rows=recomputed,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,cohorts=panels))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.output))
