#!/usr/bin/env python3
"""Cache-only outside-prior US statement screen; additional Russell3000-only proxy cohort, after prior screened S&P1500 pool.

Reuse immutable prior selection and normalizer. A USD listing/proxy or domestic
reporting form does not establish domicile or common-equity eligibility.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import prepare_us_fundamental_statement_russell_only_393_440 as prev
p=prev.p

w=p.w
equity_screen=p.equity_screen
write_new=p.write_new
review_unit=p.review_unit
need=p.need
MAIN="d4f5188c2dc9caf272e78a429acb0a9990ffffc6"
PARENT="3fdbc951a01b8d48e133e26ce47d2b8b73ab1a6e"
REGISTRY="d9d65c153c9dfbed4664aec71d41026a4c8ae0c8"
SOURCE_TREES={"companyfacts":"9ae3ac49e9c832c50206638e02873f715e6ad1a6","filed_statements":"cd34e1d6e4b74bd94a7d2d488fbd163ec6e4c80f"}
UNIVERSE="1dbc20f7cb0f0384d588d06bc7fe8ac26f240ca9"
LISTED=prev.LISTED
ASOF="2026-12-28"
SCOPE_PIN="50080e2634d077cc8355396fcfa52c1a6ccfb4dd936fe4cac11216b8550608d6"
LAST_RECEIPT="2026-12-28-us-current-statement-russell-only-393-440-receipt.json"
LAST_RECEIPT_SHA="37e9d8885c6ef082f316ea621303ea3e5f3f4b14d8769175a2b8d56c3be615af"
HELPERS={**prev.HELPERS,"prepare_us_fundamental_statement_russell_only_393_440.py":"70766769d58a0343f38ccc6f85fec5cf652bf266"}
classify_issuer=prev.classify_issuer

scope_pool=prev.scope_pool

def partitions(selection):
    need(len(selection)==192,"scope_bound")
    return [selection[i:i+4] for i in range(0,len(selection),4)]

def scope_input(path):
    j=json.loads(path.read_bytes());scope=j.get("selection_scope",j)
    exact=(json.dumps(scope,sort_keys=True,separators=(",",":"))+"\n").encode()
    need(hashlib.sha256(exact).hexdigest()==SCOPE_PIN,"scope_pin")
    return scope

def verified_scope(inp,scope):
    need(w.pin(inp/LAST_RECEIPT)["sha256"]==LAST_RECEIPT_SHA,"last_receipt_pin")
    last=json.loads((inp/LAST_RECEIPT).read_bytes())
    prior,pairs,pool=prev.verified_scope(inp,last["selection_scope"])
    prior_screen=last["source_screen"]
    need([x["cik"] for x in prior_screen]==[x["cik"] for x in pool[96:288]],"prior_screen_exact")
    need(all(x["source_pin"]["git_blob"]==v["source"]["sha"] and x["source_pin"]["bytes"]==v["source"]["size"] for x,v in zip(prior_screen,pool[96:288])),"prior_screen_pins")
    members=[c for cohort in last["cohorts"] for c in cohort["ciks"]]
    need(len(members)==len(set(members))==187 and set(members)=={x["cik"] for x in prior_screen if x["status"]=="domestic_form_candidate"},"prior_screen_conservation")
    need(not prior.intersection(members),"prior_overlap")
    prior.update(members)
    need(len(prior)==1707==last["denominator"]["cumulative_statement_CIK"],"prior_count")
    exact=(json.dumps(pool,sort_keys=True,separators=(",",":"))+"\n").encode()
    need(len(pool)==958 and hashlib.sha256(exact).hexdigest()==scope["pool_sha256"] and scope["offset"]==288 and scope["pool_count"]==len(pool) and pool[288:480]==scope["selection"],"current_pool_exact")
    selected={x["cik"] for x in scope["selection"]}
    need(len(selected)==192 and not selected.intersection(prior|{x["cik"] for x in pool[:288]}),"nonoverlap")
    return prior,pairs,pool

def prepare(cache,inp,scope,out):
    prior,listed_by_pair,pool=verified_scope(inp,scope)
    scripts=Path(__file__).resolve().parent
    need(all(w.pin(scripts/n)["git_blob"]==sha for n,sha in HELPERS.items()),"helper_pin")
    need(not out.exists(),"immutable_output_exists")
    out.mkdir(parents=True)
    proxy={(x["cik"],x["ticker"]):x.get("cusip") for x in json.loads((inp/"current-universe.json").read_bytes())["securities"] if x.get("cik")}
    screens=[];cohorts=[];cursor=[];total=Counter();reason=Counter();per_period=Counter();excluded=[];screened=[]
    refs=0;acc=set();repaired=0
    for i,batch in enumerate(partitions(scope["selection"])):
        members=[];pins=[]
        for x in batch:
            cik=x["cik"];f=cache/"companyfacts"/x["source"]["path"];pin=w.pin(f)
            need(pin["git_blob"]==x["source"]["sha"] and pin["bytes"]==x["source"]["size"],"cache_pin")
            raw=json.loads(gzip.decompress(f.read_bytes()));need((cik,x["ticker"]) in proxy,"proxy_cusip_scope");cusip=proxy[(cik,x["ticker"])]
            status,forms,listed_name=classify_issuer(raw,cik,x["ticker"],listed_by_pair,cusip)
            rec={"cik":cik,"ticker":x["ticker"],"source_pin":pin,"forms":forms,"listed_name":listed_name,"companyfacts_entity_name":raw.get("entity_name"),"proxy_cusip":cusip,"status":status,"canonical_admitted":0}
            screened.append(rec)
            if status!="domestic_form_candidate":excluded.append(rec);continue
            members.append(cik);pins.append(x["source"])
        if not members:continue
        cohort=w.prepare(cache,{"companyfacts":pins,"filed_statements":[]},members,ASOF,MAIN)
        for cik,issuer in cohort["issuers"].items():
            raw=json.loads(gzip.decompress((cache/"companyfacts"/(cik+".json.gz")).read_bytes()))
            for period,pv in issuer["periods"].items():
                view=pv["view"]; dispositions=pv["dispositions"];need(len(dispositions)==40,"slot_denominator")
                rows={r["metric"]:r["observation"] for t in view["statements"].values() for r in t}
                for d in dispositions:
                    state=d["disposition"];o=rows[d["metric"]]
                    total[state]+=1;per_period[(period,state)]+=1
                    need((o is not None)==(state=="candidate"),"candidate_null_contradiction")
                    if o is None:reason[d["reason"]]+=1
                    else:
                        refs+=len(o["inputs"]);acc.update((cik,x["accession"]) for x in o["inputs"])
                        repaired+=d["preparation_method"]=="exact_10k_witness_corroborates_later_proxy"
                screens.append(equity_screen(raw,cik,period,view))
            cursor.append(review_unit(cik,issuer,f"2026-12-28-us-current-statement-russell-only-{441+i}.json",[x for x in screens if x["cik"]==cik]))
        path=out/f"2026-12-28-us-current-statement-russell-only-{441+i}.json"
        cohorts.append({**write_new(path,cohort),"ciks":members,"counts":cohort["disposition_counts"]})
    n=len(cursor)
    need(n+len(excluded)==192 and len(screened)==192 and len(screens)==n*2 and sum(total.values())==n*80,"denominator_conservation")
    need(len({x["cik"] for x in cursor})==n and not prior.intersection(x["cik"] for x in cursor),"issuer_overlap")
    need(sum(x["candidate_source_refs"] for x in cursor)==refs,"review_ref_conservation")
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"registry_pin":REGISTRY,"as_of":ASOF,"source_trees":SOURCE_TREES,
       "universe_git_pins":{"proxy":UNIVERSE,"sec_listed":LISTED},"scope_sha256":SCOPE_PIN,"selection_scope":scope,
       "previous_receipt_pins":{**json.loads((inp/LAST_RECEIPT).read_bytes())["previous_receipt_pins"],LAST_RECEIPT:LAST_RECEIPT_SHA},"helper_git_pins":HELPERS,
       "lease_comments":[8164875919,8164876238,8164877098],"cohorts":cohorts,"source_screen":screened,"excluded_issuers":excluded,
       "counts":dict(total),"period_counts":[{"period":p,"status":s,"rows":v} for (p,s),v in sorted(per_period.items())],
       "hold_reasons":dict(reason),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(acc),"proxy_to_10k_repaired_rows":repaired,
       "equity_screen_status_counts":dict(Counter(x["status"] for x in screens)),"equity_scope_screen":screens,
       "review_cursor":{"issuer_count":n,"units":cursor,"source_bytes":sum(x["raw_source_pin"]["bytes"] for x in cursor),
                        "fiscal_anchor_refs":sum(x["fiscal_anchor_refs"] for x in cursor)},
       "denominator":{"bounded_russell_only_proxy_pool":958,"screened_cache_CIK":192,"cumulative_screened_russell_only_CIK":480,"remaining_unscreened_in_russell_only_proxy_pool":478,
                      "new_statement_CIK":n,"whole_issuer_hold_count":len(excluded),"new_slots":n*80,
                      "prior_statement_CIK":1707,"cumulative_statement_CIK":1707+n,"cumulative_statement_slots":136560+n*80,
                      "prior_metric_CIK":460,"approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "bounded_pool_census":{"pool_count":len(pool),"screened_count":len(screened),"cumulative_screened":288+len(screened),"remaining_unscreened":len(pool)-288-len(screened),"prior_excluded_count":1527,"approved_us_eligible_denominator":None},
       "structural_rejects":0,"canonical_admitted":0,"estimate_rows":0,"source_acquisition_requests":0,
       "limitations":["Russell3000-only USD proxy and exact listed mapping, domestic-form proxy only; not independent domicile or original filing authentication.",
                      "Exact listed or cached SEC entity-name foreign legal suffix and explicitly unresolved domicile candidates held; non-numeric leading proxy CUSIP is a review flag only, not domicile determination. No cross-CIK predecessor substitution or FY from Q-only source. Entire incomplete/form issuer scope held separately; listed/cache name disagreement is an identity hold, not an adjudicated alias.",
                      "Financial/REIT statement rows only; no sector-unmeaningful growth/valuation or weighted-average shares used.",
                      "Full source review, canonical eligibility/admission, SQL, serving, rollback and independent QA remain #84. All existing null reasons preserved."]}
    write_new(out/"2026-12-28-us-current-statement-russell-only-441-488-receipt.json",r)
    return r

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","input","scope","output"):cli.add_argument("--"+k,type=Path,required=True)
    a=cli.parse_args();r=prepare(a.cache,a.input,scope_input(a.scope),a.output)
    print(json.dumps({k:r[k] for k in ("counts","denominator","hold_reasons","raw_input_exact_references","distinct_issuer_accessions")},sort_keys=True))
