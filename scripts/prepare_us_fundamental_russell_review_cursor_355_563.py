#!/usr/bin/env python3
"""#227 final 209 preliminary equity-screen retained US candidate metrics, disjoint from #561/#563/#564/#566/#568.
The exact five source receipts and five predecessor metric receipts must verify.
"""
import argparse
import collections
import json
from pathlib import Path

import prepare_us_fundamental_russell_review_cursor_227_354 as old
prior=old.prior
yoy=old.yoy
review_gate=old.review_gate
verify_actual=old.verify_actual
choose=old.choose

VERSION="cs227-russell-review-cursor-355-563-1.0.0"
ASOF="2026-12-28"
PREPARATION_DATE="2026-12-29"
SOURCE_MAIN="6cd896632addbd935da1ca9adf10ea8d2a95f45b"
REGISTRY="5f82cb4ddc9e9e81c21ff36cb9223adb2062b7de"
PARENT="6244d9f2e37621925e8001d66a9bf5087c9880bf"
SOURCE=prior.SOURCE
COMPANYFACTS_TREE="9ae3ac49e9c832c50206638e02873f715e6ad1a6"
FILED_STATEMENTS_TREE="cd34e1d6e4b74bd94a7d2d488fbd163ec6e4c80f"
PREVIOUS_RECEIPT=old.PREFIX+"receipt.json"
PREVIOUS_SHA="af7a1e085899bc5b59d4c369f7ce9f32bf7848d4b2bd7704c036e24fe61dadcc"
PREVIOUS_BLOB="2908f33f7b920277fbb7cc40196dbf253037894b"
PREFIX="2026-12-29-us-russell-review-cursor-355-563-"
HELPERS={**old.HELPERS,"prepare_us_fundamental_russell_review_cursor_227_354.py":"c6977f50b0a6900e54d31ade414217b2652119d4"}
LEASE=[8175551331,8175551594,8175551895,8175649151,8175649567,8175649816]
SCOPE=('0000216085', '0000906709', '0001133869', '0001401521', '0001718405', '0001737287', '0001806837', '0001819133', '0000744218', '0001404644', '0001472012', '0001501796', '0001676725', '0001710072', '0000715579', '0001468748', '0001689548', '0001750284', '0001863127', '0001873835', '0001907108', '0001776111', '0001163370', '0001636651', '0001801170', '0001818794', '0000318300', '0000350852', '0000356171', '0000736772', '0001035092', '0001253689', '0001476034', '0001624322', '0000706129', '0000763901', '0000891166', '0001098151', '0001227500', '0001466026', '0001795815', '0001828105', '0000921557', '0001018979', '0001381668', '0001521951', '0001553643', '0000700565', '0000714395', '0000726601', '0000792966', '0000879635', '0000920427', '0001025835', '0001071236', '0001754226', '0001979330', '0001436425', '0000810958', '0001275168', '0000712770', '0001000623', '0001026655', '0000039020', '0000944809', '0001860543', '0001579733', '0000925528', '0001005229', '0001027838', '0001588978', '0001820144', '0000924822', '0001124524', '0001367644', '0001421517', '0001643615', '0001828962', '0001834488', '0000071829', '0000807863', '0000930420', '0001044777', '0001280263', '0001315257', '0001614178', '0001617553', '0001617640', '0001708055', '0001783183', '0001853145', '0001875444', '0000706698', '0001057379', '0001111485', '0001410098', '0001530979', '0000046129', '0000850429', '0001109116', '0001327688', '0001356090', '0001441236', '0001441683', '0001496443', '0001573221', '0001577526', '0001625641', '0001743725', '0001770787', '0001826470', '0001846069', '0002030781', '0000913277', '0001422930', '0001462056', '0001529274', '0001811935', '0000070487', '0000928658', '0001425205', '0001437402', '0001459839', '0001625278', '0001799191', '0001841156', '0001835830', '0001866692', '0000903651', '0000937098', '0001638826', '0001683606', '0001991792', '0001580560', '0001831915', '0000049754', '0000074046', '0001349436', '0000894627', '0001528115', '0001563880', '0001681087', '0001626971', '0001928446', '0000021175', '0001386278', '0001590750', '0001649094', '0001768446', '0001826457', '0001598665', '0001647639', '0001886428', '0000737468', '0000803164', '0001691421', '0000039311', '0000709337', '0000720858', '0001829576', '0001341317', '0001406587', '0001499422', '0001562463', '0000750686', '0000826154', '0000357294', '0000835324', '0001516912', '0001519401', '0001710482', '0001847398', '0000714562', '0000765207', '0000854560', '0002065601', '0002083785', '0000945983', '0001682745', '0001294133', '0001549346', '0001849635', '0001015383', '0001122904', '0001325618', '0001611052', '0001630805', '0001318008', '0000076267', '0001538379', '0001701758', '0001673985', '0001846576', '0001317685', '0000903419', '0001745916', '0000796505', '0000895447', '0001009829', '0001157601', '0000945114', '0001421461', '0001830214', '0001835856', '0000069488', '0001490281', '0000708781', '0001708035', '0000708821')
CATALOG={**old.CATALOG,"version":VERSION}

def read_scope(statements):
    previous,desc,pins,prior_pins,_=old.read_scope(statements)
    p=statements/PREVIOUS_RECEIPT
    fifth_pin=yoy.pin(p)
    yoy.need(fifth_pin["sha256"]==PREVIOUS_SHA and fifth_pin["git_blob"]==PREVIOUS_BLOB,"fifth prior receipt pin")
    r=json.loads(p.read_bytes())
    yoy.need(r["scope_ciks"]==list(old.SCOPE) and r["candidate_issuer_denominator"]==128 and r["metric_slot_denominator"]==3200,"fifth prior scope")
    yoy.need(r["source_receipt_pins"]==pins and r["prior_metric_receipt_pins"]==prior_pins and r["source_revision"]==SOURCE,"prior source linkage")
    yoy.need([x["cik"] for x in r["issuer_review_roster"]]==list(old.SCOPE),"prior review roster")
    excluded=set(r["scope_ciks"])|set(old.old.SCOPE)|set(old.old.old.SCOPE)|set(old.old.old.old.SCOPE)|set(prior.SCOPE)
    yoy.need(len(excluded)==354 and {u["cik"] for u in previous}==set(old.SCOPE),"disjoint prior rosters")
    all_units=[]
    for bounds in prior.RECEIPTS:
        data=json.loads((statements/(prior.RECEIPT_PREFIX+bounds+"-receipt.json")).read_bytes())
        all_units.extend(data["review_cursor"]["units"])
    eligible=choose(all_units,excluded)
    yoy.need(len(eligible)==209,"remaining candidate denominator")
    units=eligible
    yoy.need(tuple(u["cik"] for u in units)==SCOPE and not excluded.intersection(SCOPE),"exact next leased roster")
    counts=collections.Counter()
    for u in units:
        counts.update(u["counts"])
        yoy.need(u["cik"] in desc[u["cohort"]]["ciks"],"receipt cohort membership")
    yoy.need(counts=={"candidate":8581,"review_hold":1261,"source_hold":6878},"scoped statement slots")
    return units,desc,pins,{**prior_pins,"fifth":fifth_pin},len(eligible)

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
        payload=dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,preparation_date=PREPARATION_DATE,
                     source_revision=SOURCE,catalog=CATALOG,source_units=sources,rows=rows,evidence=ev,coverage=cover,
                     limitations=["Preliminary source screen; not approved US denominator, original-filing authentication or release approval.",
                                  "No estimate, valuation, FX, QoQ, CAGR, production or admission. Reported EPS growth not independent split-basis proof."])
        panels.append({**yoy.write(out/(PREFIX+f"{index//4+1:02d}.json"),payload),"ciks":list(sources),"coverage":cover})
    yoy.need(sum(totals.values())==5225 and recomputed==totals["available"]==sum(metric_counts.values()),"total slot conservation")
    yoy.need(len(roster)==209 and sum(x["metric_slots"] for x in roster)==5225 and sum(len(x["available_metric_identities"]) for x in roster)==recomputed,"issuer coverage conservation")
    return yoy.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date=PREPARATION_DATE,parent=PARENT,
      source_revision=SOURCE,source_main=SOURCE_MAIN,registry=REGISTRY,source_receipt_pins=receipt_pins,
      prior_metric_receipt_pins=prior_pin,companyfacts_tree=COMPANYFACTS_TREE,filed_statements_tree=FILED_STATEMENTS_TREE,helper_git_pins=HELPERS,lease_comments=LEASE,scope_ciks=list(SCOPE),
      candidate_issuer_denominator=209,approved_us_denominator=None,prior_pool_candidate_issuers=858,prior_cursor_issuers=354,
      remaining_preliminary_equity_screen_candidates=n_eligible-209,other_prior_pool_candidates=858-354-209,
      statement_source_candidates=8581,statement_review_holds=1261,statement_source_holds=6878,metric_slot_denominator=5225,
      status_counts=dict(totals),period_status_counts=dict(period_counts),available_by_period_metric=dict(metric_counts),
      quarterly_review_gated_numeric=gate,issuers_with_any_available=len(valid),evidence_items=evn,exact_raw_evidence_tuples=rawrefs,
      recomputed_available_rows=recomputed,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,issuer_review_roster=roster,review_prioritization=review_order(roster),cohorts=panels))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.output))
