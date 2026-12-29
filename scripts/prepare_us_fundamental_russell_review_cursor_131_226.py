#!/usr/bin/env python3
"""#227 next 96 retained actual US issuer candidate metrics, disjoint from #561/#563/#564.
The exact five source receipts and three predecessor metric receipts must verify.
"""
import argparse
import collections
import json
from pathlib import Path

import prepare_us_fundamental_russell_review_cursor_67_130 as old
prior=old.prior
yoy=old.yoy
review_gate=old.review_gate
verify_actual=old.verify_actual
choose=old.choose

VERSION="cs227-russell-review-cursor-131-226-1.0.0"
ASOF="2026-12-28"
SOURCE_MAIN="d06081d7a45392232353f2ebff2140fcd5ad5b25"
REGISTRY="91950351c190b5df1e3639d0cffc878c2c0468d1"
PARENT="65d72e35b10ae5b0304799af62607da8aa6b3098"
SOURCE=prior.SOURCE
COMPANYFACTS_TREE="9ae3ac49e9c832c50206638e02873f715e6ad1a6"
FILED_STATEMENTS_TREE="cd34e1d6e4b74bd94a7d2d488fbd163ec6e4c80f"
PREVIOUS_RECEIPT=old.PREFIX+"receipt.json"
PREVIOUS_SHA="a67d125e7227045dd88e80f42ef3738062b356a7893dce8d77b4cfe382f0b7e3"
PREVIOUS_BLOB="55da9742867291779e07af96c183dc63fa1a95ab"
PREFIX="2026-12-28-us-russell-review-cursor-131-226-"
HELPERS={**old.HELPERS,"prepare_us_fundamental_russell_review_cursor_67_130.py":"27b0f6508336f623f0eeb1b837405d350e0efeff"}
LEASE=[8173035477,8173035857,8173036175]
SCOPE=('0001674632', '0001687187', '0001709941', '0001712189', '0001830081', '0001177648', '0001395937', '0001549595', '0001568651', '0001672688', '0001699031', '0001737953', '0001789940', '0001981535', '0001650664', '0001768224', '0001953926', '0001326190', '0001501989', '0001590877', '0001658551', '0001703647', '0001811414', '0002028336', '0001325964', '0001806310', '0001841387', '0001894562', '0001944558', '0001999480', '0002067129', '0000050493', '0001160308', '0001582313', '0001603454', '0001650648', '0001680367', '0001689375', '0001842295', '0001534120', '0001691082', '0001770121', '0001817713', '0001761918', '0001807120', '0001841968', '0000023795', '0001622229', '0001672619', '0001933414', '0001707502', '0001709442', '0001817229', '0002023658', '0001519449', '0001796280', '0002036042', '0000739421', '0001273685', '0001518715', '0001812364', '0001852353', '0000102212', '0000743367', '0000930236', '0000944745', '0001374690', '0001531031', '0001538716', '0001789972', '0000945394', '0001050743', '0001090009', '0000712534', '0000798783', '0000875357', '0001075415', '0001228454', '0001645469', '0000907654', '0000800457', '0001166928', '0001462120', '0001636282', '0001867949', '0001666291', '0002071778', '0000003499', '0000752642', '0001493761', '0001484778', '0001759824', '0000065270', '0001818201', '0001866633', '0000018498')
CATALOG={**old.CATALOG,"version":VERSION}

def read_scope(statements):
    previous,desc,pins,prior_pins,_=old.read_scope(statements)
    p=statements/PREVIOUS_RECEIPT
    third_pin=yoy.pin(p)
    yoy.need(third_pin["sha256"]==PREVIOUS_SHA and third_pin["git_blob"]==PREVIOUS_BLOB,"third prior receipt pin")
    r=json.loads(p.read_bytes())
    yoy.need(r["scope_ciks"]==list(old.SCOPE) and r["candidate_issuer_denominator"]==64 and r["metric_slot_denominator"]==1600,"third prior scope")
    yoy.need(r["source_receipt_pins"]==pins and r["prior_metric_receipt_pins"]==prior_pins and r["source_revision"]==SOURCE,"prior source linkage")
    excluded=set(r["scope_ciks"])|set(old.old.SCOPE)|set(prior.SCOPE)
    yoy.need(len(excluded)==130 and {u["cik"] for u in previous}==set(old.SCOPE),"disjoint prior rosters")
    all_units=[]
    for bounds in prior.RECEIPTS:
        data=json.loads((statements/(prior.RECEIPT_PREFIX+bounds+"-receipt.json")).read_bytes())
        all_units.extend(data["review_cursor"]["units"])
    eligible=choose(all_units,excluded)
    yoy.need(len(eligible)==433,"remaining candidate denominator")
    units=eligible[:96]
    yoy.need(tuple(u["cik"] for u in units)==SCOPE and not excluded.intersection(SCOPE),"exact next leased roster")
    counts=collections.Counter()
    for u in units:
        counts.update(u["counts"])
        yoy.need(u["cik"] in desc[u["cohort"]]["ciks"],"receipt cohort membership")
    yoy.need(counts=={"candidate":3500,"review_hold":391,"source_hold":3789},"scoped statement slots")
    return units,desc,pins,{**prior_pins,"third":third_pin},len(eligible)

def review_roster(cik, source, rows, panel):
    """Explicit per-issuer candidate/hold ledger, not admission or acceptance."""
    yoy.need(len(rows)==25 and all(r["cik"]==cik for r in rows),"issuer metric denominator")
    period_status=collections.Counter(r["period_type"]+":"+r["status"] for r in rows)
    available=sorted(r["period_type"]+":"+r["metric"]+":"+r["calculation"] for r in rows if r["status"]=="available")
    yoy.need(len(available)==len(set(available)),"duplicate available identity")
    return {"cik":cik,"panel":panel,"source":source,"metric_slots":len(rows),
            "status_counts":dict(collections.Counter(r["status"] for r in rows)),
            "period_status_counts":dict(period_status),"available_metric_identities":available,
            "independent_review":"pending","canonical_admitted":0}

def build(statements,cache,out):
    for name,blob in HELPERS.items():
        yoy.need(yoy.pin(Path(__file__).parent/name)["git_blob"]==blob,"helper source drift")
    units,desc,receipt_pins,prior_pin,n_eligible=read_scope(statements)
    yoy.need(not out.exists(),"immutable output exists");out.mkdir()
    totals=collections.Counter();period_counts=collections.Counter();metric_counts=collections.Counter()
    panels=[];roster=[];valid=set();evn=rawrefs=recomputed=gate=0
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
            roster.append(review_roster(cik,sources[cik],r,PREFIX+f"{index//4+1:02d}.json"))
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
    yoy.need(sum(totals.values())==2400 and recomputed==totals["available"]==sum(metric_counts.values()),"total slot conservation")
    yoy.need(len(roster)==96 and sum(x["metric_slots"] for x in roster)==2400 and sum(len(x["available_metric_identities"]) for x in roster)==recomputed,"issuer coverage conservation")
    return yoy.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,parent=PARENT,
      source_revision=SOURCE,source_main=SOURCE_MAIN,registry=REGISTRY,source_receipt_pins=receipt_pins,
      prior_metric_receipt_pins=prior_pin,companyfacts_tree=COMPANYFACTS_TREE,filed_statements_tree=FILED_STATEMENTS_TREE,helper_git_pins=HELPERS,lease_comments=LEASE,scope_ciks=list(SCOPE),
      candidate_issuer_denominator=96,approved_us_denominator=None,prior_pool_candidate_issuers=858,prior_cursor_issuers=130,
      remaining_preliminary_equity_screen_candidates=n_eligible-96,other_prior_pool_candidates=858-130-96,
      statement_source_candidates=3500,statement_review_holds=391,statement_source_holds=3789,metric_slot_denominator=2400,
      status_counts=dict(totals),period_status_counts=dict(period_counts),available_by_period_metric=dict(metric_counts),
      quarterly_review_gated_numeric=gate,issuers_with_any_available=len(valid),evidence_items=evn,exact_raw_evidence_tuples=rawrefs,
      recomputed_available_rows=recomputed,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,issuer_review_roster=roster,cohorts=panels))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.output))
