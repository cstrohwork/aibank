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
import prepare_us_fundamental_statement_outside_prior_290_368 as prev
p=prev.p

w=p.w
equity_screen=p.equity_screen
write_new=p.write_new
review_unit=p.review_unit
need=p.need
MAIN="d3dab71cb6f0fbd86370acaf35212abed9766bf0"
PARENT="272476120154c183048b381810b2f01acd28a367"
REGISTRY="503de3d72766f0e5ad8991ffe2be1258e05fc84c"
SOURCE_TREES={"companyfacts":"9ae3ac49e9c832c50206638e02873f715e6ad1a6","filed_statements":"cd34e1d6e4b74bd94a7d2d488fbd163ec6e4c80f"}
UNIVERSE="1dbc20f7cb0f0384d588d06bc7fe8ac26f240ca9"
LISTED=prev.LISTED
ASOF="2026-12-28"
SCOPE_PIN="ca4792e5c1bbc8d440e02bace3630b3bfa45baae64f78acc652064a3f3798a9e"
LAST_RECEIPT="2026-12-28-us-current-statement-outside-prior-290-368-receipt.json"
LAST_RECEIPT_SHA="79998e383dfa9b6c698528942d2b336dedeca649b9d69c5f40b401df9a7873eb"
HELPERS={**prev.HELPERS,"prepare_us_fundamental_statement_outside_prior_290_368.py":"2c27b60229fa7989f23045657592bfeb3f4e144e"}
classify_issuer=prev.classify_issuer

def scope_pool(universe,listed,cache,filed,exclusion):
    pairs={(x["cik"],x["ticker"]) for x in listed["securities"] if x["mapping_status"]=="unique_sec_exchange_ticker_match_current"}
    seen=set(exclusion); pool=[]
    for x in sorted(universe["securities"],key=lambda x:(-x.get("weight_pct",0),x.get("cik") or "",x.get("ticker") or "")):
        c=x.get("cik");t=x.get("ticker");m=x.get("universe_memberships",[])
        if (c and c not in seen and c in cache and c not in filed and (c,t) in pairs and x.get("currency")=="USD"
            and "Russell3000_proxy" in m and "S&P1500_proxy" not in m
            and x.get("mapping_status")=="unique_sec_ticker_match_current" and not p.NAME_HOLD.search(x["name"])):
            seen.add(c);pool.append(dict(cik=c,ticker=t,name=x["name"],weight_pct=x["weight_pct"],source=cache[c],filed=None,memberships=m))
    return pool

def partitions(selection):
    need(len(selection)==96,"scope_bound")
    return [selection[i:i+4] for i in range(0,len(selection),4)]

def scope_input(path):
    j=json.loads(path.read_bytes());scope=j.get("selection_scope",j)
    exact=(json.dumps(scope,sort_keys=True,separators=(",",":"))+"\n").encode()
    need(hashlib.sha256(exact).hexdigest()==SCOPE_PIN,"scope_pin")
    return scope

def verified_scope(inp,scope):
    need(w.pin(inp/LAST_RECEIPT)["sha256"]==LAST_RECEIPT_SHA,"last_receipt_pin")
    last=json.loads((inp/LAST_RECEIPT).read_bytes())
    prior,pairs,old_pool,prior_screens=prev.verified_scope(inp,last["selection_scope"])
    prev.complete_census(old_pool,prior_screens,last["source_screen"])
    for cohort in last["cohorts"]:
        need(not prior.intersection(cohort["ciks"]),"prior_overlap")
        prior.update(cohort["ciks"])
    need(len(prior)==1448==last["denominator"]["cumulative_statement_CIK"],"prior_count")
    root=json.loads((inp/"2026-12-27-us-current-statement-outside-prior-113-124-receipt.json").read_bytes())["selection_scope"]
    exclusion=set(root["prior_metric_population"])|set(root["foreign_stage_exclusions"])|set(root["unresolved_domicile_proxy_exclusions"])|{x["cik"] for x in old_pool}
    need(len(exclusion)==1527 and prior<=exclusion,"prior_exclusion_population")
    need(w.pin(inp/"current-universe.json")["git_blob"]==UNIVERSE and w.pin(inp/"sec_listed_universe.json")["git_blob"]==LISTED,"current_universe_pin")
    pool=scope_pool(json.loads((inp/"current-universe.json").read_bytes()),json.loads((inp/"sec_listed_universe.json").read_bytes()),
        p.tree_entries(inp/"current-companyfacts-tree.json",SOURCE_TREES["companyfacts"]),p.tree_entries(inp/"current-filed-tree.json",SOURCE_TREES["filed_statements"]),exclusion)
    exact=(json.dumps(pool,sort_keys=True,separators=(",",":"))+"\n").encode()
    need(len(pool)==958 and hashlib.sha256(exact).hexdigest()==scope["pool_sha256"] and scope["offset"]==0 and scope["pool_count"]==len(pool) and pool[:96]==scope["selection"],"current_pool_exact")
    selected={x["cik"] for x in scope["selection"]}
    need(len(selected)==96 and not selected.intersection(exclusion),"nonoverlap")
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
            cursor.append(review_unit(cik,issuer,f"2026-12-28-us-current-statement-russell-only-{369+i}.json",[x for x in screens if x["cik"]==cik]))
        path=out/f"2026-12-28-us-current-statement-russell-only-{369+i}.json"
        cohorts.append({**write_new(path,cohort),"ciks":members,"counts":cohort["disposition_counts"]})
    n=len(cursor)
    need(n+len(excluded)==96 and len(screened)==96 and len(screens)==n*2 and sum(total.values())==n*80,"denominator_conservation")
    need(len({x["cik"] for x in cursor})==n and not prior.intersection(x["cik"] for x in cursor),"issuer_overlap")
    need(sum(x["candidate_source_refs"] for x in cursor)==refs,"review_ref_conservation")
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"registry_pin":REGISTRY,"as_of":ASOF,"source_trees":SOURCE_TREES,
       "universe_git_pins":{"proxy":UNIVERSE,"sec_listed":LISTED},"scope_sha256":SCOPE_PIN,"selection_scope":scope,
       "previous_receipt_pins":{**json.loads((inp/LAST_RECEIPT).read_bytes())["previous_receipt_pins"],LAST_RECEIPT:LAST_RECEIPT_SHA},"helper_git_pins":HELPERS,
       "lease_comments":[8161756239,8161756745,8161757165],"cohorts":cohorts,"source_screen":screened,"excluded_issuers":excluded,
       "counts":dict(total),"period_counts":[{"period":p,"status":s,"rows":v} for (p,s),v in sorted(per_period.items())],
       "hold_reasons":dict(reason),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(acc),"proxy_to_10k_repaired_rows":repaired,
       "equity_screen_status_counts":dict(Counter(x["status"] for x in screens)),"equity_scope_screen":screens,
       "review_cursor":{"issuer_count":n,"units":cursor,"source_bytes":sum(x["raw_source_pin"]["bytes"] for x in cursor),
                        "fiscal_anchor_refs":sum(x["fiscal_anchor_refs"] for x in cursor)},
       "denominator":{"bounded_russell_only_proxy_pool":958,"screened_cache_CIK":96,"remaining_unscreened_in_russell_only_proxy_pool":862,
                      "new_statement_CIK":n,"whole_issuer_hold_count":len(excluded),"new_slots":n*80,
                      "prior_statement_CIK":1448,"cumulative_statement_CIK":1448+n,"cumulative_statement_slots":115840+n*80,
                      "prior_metric_CIK":460,"approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "bounded_pool_census":{"pool_count":len(pool),"screened_count":len(screened),"remaining_unscreened":len(pool)-len(screened),"prior_excluded_count":1527,"approved_us_eligible_denominator":None},
       "structural_rejects":0,"canonical_admitted":0,"estimate_rows":0,"source_acquisition_requests":0,
       "limitations":["Russell3000-only USD proxy and exact listed mapping, domestic-form proxy only; not independent domicile or original filing authentication.",
                      "Exact listed or cached SEC entity-name foreign legal suffix and explicitly unresolved domicile candidates held; non-numeric leading proxy CUSIP is a review flag only, not domicile determination. No cross-CIK predecessor substitution or FY from Q-only source. Entire incomplete/form issuer scope held separately; listed/cache name disagreement is an identity hold, not an adjudicated alias.",
                      "Financial/REIT statement rows only; no sector-unmeaningful growth/valuation or weighted-average shares used.",
                      "Full source review, canonical eligibility/admission, SQL, serving, rollback and independent QA remain #84. All existing null reasons preserved."]}
    write_new(out/"2026-12-28-us-current-statement-russell-only-369-392-receipt.json",r)
    return r

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","input","scope","output"):cli.add_argument("--"+k,type=Path,required=True)
    a=cli.parse_args();r=prepare(a.cache,a.input,scope_input(a.scope),a.output)
    print(json.dumps({k:r[k] for k in ("counts","denominator","hold_reasons","raw_input_exact_references","distinct_issuer_accessions")},sort_keys=True))
