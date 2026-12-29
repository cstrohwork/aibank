#!/usr/bin/env python3
"""#227 next 128 retained actual US issuer candidate metrics, disjoint from #561/#563/#564/#566.
The exact five source receipts and four predecessor metric receipts must verify.
"""
import argparse
import collections
import json
from pathlib import Path

import prepare_us_fundamental_russell_review_cursor_131_226 as old
prior=old.prior
yoy=old.yoy
review_gate=old.review_gate
verify_actual=old.verify_actual
choose=old.choose

VERSION="cs227-russell-review-cursor-227-354-1.0.0"
ASOF="2026-12-28"
SOURCE_MAIN="2ca5223075aa25b92e9e94db554848f775f39694"
REGISTRY="5f82cb4ddc9e9e81c21ff36cb9223adb2062b7de"
PARENT="b9246960867d9b947d04dcddd5c43c964d2d70d7"
SOURCE=prior.SOURCE
COMPANYFACTS_TREE="9ae3ac49e9c832c50206638e02873f715e6ad1a6"
FILED_STATEMENTS_TREE="cd34e1d6e4b74bd94a7d2d488fbd163ec6e4c80f"
PREVIOUS_RECEIPT=old.PREFIX+"receipt.json"
PREVIOUS_SHA="a1038b90eca81f38a7dd755eecbfdf04e9f7f911040d830dd0d4669cf0f4f3f5"
PREVIOUS_BLOB="bdb8eacbab64d0f968102a1c865f1f1e13519de9"
PREFIX="2026-12-28-us-russell-review-cursor-227-354-"
HELPERS={**old.HELPERS,"prepare_us_fundamental_russell_review_cursor_131_226.py":"615404c12de73e07c60635bc892199c17035ea63"}
LEASE=[8174298650,8174298945,8174299275]
SCOPE=('0000063296', '0001021561', '0001001385', '0001285550', '0001286613', '0001425450', '0001555279', '0001833197', '0001836981', '0000884144', '0001016281', '0001023731', '0001388658', '0001401257', '0000099302', '0000724004', '0000872912', '0000886206', '0001299130', '0001447362', '0001477720', '0001570562', '0001581280', '0001611115', '0001680247', '0001772016', '0001816581', '0001860160', '0001907982', '0000842633', '0001010086', '0001116463', '0001121484', '0001505952', '0001579878', '0001784570', '0001822492', '0000101538', '0001370450', '0001464521', '0001517413', '0001606163', '0001639723', '0001753539', '0001759631', '0001768267', '0001831651', '0001836833', '0001839839', '0001861107', '0001899287', '0002032966', '0000105418', '0000748268', '0000768899', '0001083301', '0001130713', '0001167419', '0001393883', '0001604821', '0001628908', '0001779128', '0001789029', '0001828016', '0001873529', '0001883313', '0001888447', '0000876427', '0000902791', '0001301787', '0001651562', '0001667011', '0001746618', '0001819848', '0001826600', '0001839341', '0001092796', '0001158324', '0001434647', '0001528287', '0001628171', '0001717115', '0001804176', '0001819790', '0001823144', '0001865631', '0001956955', '0002042022', '0001034842', '0001201792', '0001332349', '0001362004', '0001377630', '0001560327', '0001655759', '0001720116', '0001759425', '0001766400', '0001772921', '0001849056', '0000805928', '0001821769', '0001831828', '0001347178', '0001522540', '0001524566', '0001601830', '0001653087', '0001714899', '0001727196', '0001780312', '0001828108', '0001393434', '0001840856', '0001847367', '0001876042', '0001883685', '0001937653', '0000783412', '0001439222', '0001745999', '0001816736', '0000314203', '0001304492', '0001557746', '0001831097', '0002012593', '0002022626')
CATALOG={**old.CATALOG,"version":VERSION}

def read_scope(statements):
    previous,desc,pins,prior_pins,_=old.read_scope(statements)
    p=statements/PREVIOUS_RECEIPT
    fourth_pin=yoy.pin(p)
    yoy.need(fourth_pin["sha256"]==PREVIOUS_SHA and fourth_pin["git_blob"]==PREVIOUS_BLOB,"fourth prior receipt pin")
    r=json.loads(p.read_bytes())
    yoy.need(r["scope_ciks"]==list(old.SCOPE) and r["candidate_issuer_denominator"]==96 and r["metric_slot_denominator"]==2400,"fourth prior scope")
    yoy.need(r["source_receipt_pins"]==pins and r["prior_metric_receipt_pins"]==prior_pins and r["source_revision"]==SOURCE,"prior source linkage")
    yoy.need([x["cik"] for x in r["issuer_review_roster"]]==list(old.SCOPE),"prior review roster")
    excluded=set(r["scope_ciks"])|set(old.old.SCOPE)|set(old.old.old.SCOPE)|set(prior.SCOPE)
    yoy.need(len(excluded)==226 and {u["cik"] for u in previous}==set(old.SCOPE),"disjoint prior rosters")
    all_units=[]
    for bounds in prior.RECEIPTS:
        data=json.loads((statements/(prior.RECEIPT_PREFIX+bounds+"-receipt.json")).read_bytes())
        all_units.extend(data["review_cursor"]["units"])
    eligible=choose(all_units,excluded)
    yoy.need(len(eligible)==337,"remaining candidate denominator")
    units=eligible[:128]
    yoy.need(tuple(u["cik"] for u in units)==SCOPE and not excluded.intersection(SCOPE),"exact next leased roster")
    counts=collections.Counter()
    for u in units:
        counts.update(u["counts"])
        yoy.need(u["cik"] in desc[u["cohort"]]["ciks"],"receipt cohort membership")
    yoy.need(counts=={"candidate":6049,"review_hold":640,"source_hold":3551},"scoped statement slots")
    return units,desc,pins,{**prior_pins,"fourth":fourth_pin},len(eligible)

review_roster=old.review_roster

def review_order(roster):
    """Rank actual numeric candidates for review, not for automatic admission."""
    with_values=[];held=[]
    for r in roster:
        n=len(r["available_metric_identities"])
        yoy.need(n==r["status_counts"].get("available",0),"issuer review count")
        if n:
            periods=sorted({k.split(":")[0] for k in r["available_metric_identities"]})
            with_values.append(((-n,-len(periods),r["source"]["statement_counts"].get("review_hold",0),r["cik"]),
                {"cik":r["cik"],"panel":r["panel"],"available_slots":n,"available_period_types":periods,
                 "statement_review_holds":r["source"]["statement_counts"].get("review_hold",0),"review":"pending"}))
        else:
            held.append({"cik":r["cik"],"panel":r["panel"],"reason_counts":r["status_counts"],"review":"all_slots_held"})
    return {"method":"descending available count, descending distinct period types, ascending statement review holds, CIK; review only, not eligibility",
            "candidate_order":[r for _,r in sorted(with_values,key=lambda pair:pair[0])],
            "all_slots_held":sorted(held,key=lambda r:r["cik"])}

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
    yoy.need(sum(totals.values())==3200 and recomputed==totals["available"]==sum(metric_counts.values()),"total slot conservation")
    yoy.need(len(roster)==128 and sum(x["metric_slots"] for x in roster)==3200 and sum(len(x["available_metric_identities"]) for x in roster)==recomputed,"issuer coverage conservation")
    return yoy.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,parent=PARENT,
      source_revision=SOURCE,source_main=SOURCE_MAIN,registry=REGISTRY,source_receipt_pins=receipt_pins,
      prior_metric_receipt_pins=prior_pin,companyfacts_tree=COMPANYFACTS_TREE,filed_statements_tree=FILED_STATEMENTS_TREE,helper_git_pins=HELPERS,lease_comments=LEASE,scope_ciks=list(SCOPE),
      candidate_issuer_denominator=128,approved_us_denominator=None,prior_pool_candidate_issuers=858,prior_cursor_issuers=226,
      remaining_preliminary_equity_screen_candidates=n_eligible-128,other_prior_pool_candidates=858-226-128,
      statement_source_candidates=6049,statement_review_holds=640,statement_source_holds=3551,metric_slot_denominator=3200,
      status_counts=dict(totals),period_status_counts=dict(period_counts),available_by_period_metric=dict(metric_counts),
      quarterly_review_gated_numeric=gate,issuers_with_any_available=len(valid),evidence_items=evn,exact_raw_evidence_tuples=rawrefs,
      recomputed_available_rows=recomputed,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,issuer_review_roster=roster,review_prioritization=review_order(roster),cohorts=panels))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.output))
