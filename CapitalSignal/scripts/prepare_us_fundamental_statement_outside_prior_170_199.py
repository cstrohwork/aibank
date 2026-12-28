#!/usr/bin/env python3
"""Cache-only outside-prior US statement screen; exact continuation 170–199.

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
import prepare_us_fundamental_statement_outside_prior_145_169 as prev
p=prev.p

w=p.w
equity_screen=p.equity_screen
write_new=p.write_new
review_unit=p.review_unit
need=p.need
MAIN="af62fd4882f3f5ab2e314f8a0dfdaf90fbdcfc67"
PARENT="7560928301819af7b4db4adb288d8d51d5b16791"
REGISTRY="ee64758c442b5e01c4bcc7c41c9d0e3de1c0575e"
SOURCE_TREES=p.SOURCE_TREES
UNIVERSE=p.UNIVERSE
LISTED=p.LISTED
ASOF="2026-12-28"
SCOPE_PIN="48d9fad19aca6e5c06e57f6870de9cc0d0061a232dca8dd09f84f14394fb93bb"
LAST_RECEIPT="2026-12-28-us-current-statement-outside-prior-145-169-receipt.json"
LAST_RECEIPT_SHA="618d2dd54d7773a338dc79f039138115cbf7a7edeb72bc273b08182ca32a8626"
HELPERS={**prev.HELPERS,"prepare_us_fundamental_statement_outside_prior_145_169.py":"709419d7e3a141de6a38ac89ee5c28a3c6e70d7b"}
def classify_issuer(raw,cik,ticker,listed):
    status,forms,name=prev.classify_issuer(raw,cik,ticker,listed)
    # Cached SEC legal name can retain foreign domicile indicators absent from
    # the exchange alias. Fail closed rather than treating a 10-K as US domicile.
    if status=="domestic_form_candidate" and prev.prev.FOREIGN_LISTED_NAME.search(raw.get("entity_name","")):
        status="held_companyfacts_legal_name_domicile_review"
    return status,forms,name

def scope_input(path):
    j=json.loads(path.read_bytes());scope=j.get("selection_scope",j)
    exact=(json.dumps(scope,sort_keys=True,separators=(",",":"))+"\n").encode()
    need(hashlib.sha256(exact).hexdigest()==SCOPE_PIN,"scope_pin")
    return scope

def verified_scope(inp,scope):
    need(w.pin(inp/LAST_RECEIPT)["sha256"]==LAST_RECEIPT_SHA,"previous_receipt_pin")
    last=json.loads((inp/LAST_RECEIPT).read_bytes());old_scope=last["selection_scope"]
    prior,pairs=prev.verified_scope(inp,old_scope)
    last_screens=last["source_screen"]; screened={x["cik"] for x in last_screens}
    need(len(last_screens)==len(screened)==100 and screened=={x["cik"] for x in old_scope["selection"]},"prior_screen")
    for cohort in last["cohorts"]:
        need(not prior.intersection(cohort["ciks"]),"prior_overlap")
        prior.update(cohort["ciks"])
    need(len(prior)==668 and last["denominator"]["cumulative_statement_CIK"]==668,"prior_count")
    root_scope=json.loads((inp/"2026-12-27-us-current-statement-outside-prior-113-124-receipt.json").read_bytes())["selection_scope"]
    pool=p.scope_pool(json.loads((inp/"universe.json").read_bytes()),json.loads((inp/"sec_listed_universe.json").read_bytes()),
       p.tree_entries(inp/"companyfacts-tree.json",SOURCE_TREES["companyfacts"]),
       p.tree_entries(inp/"filed-tree.json",SOURCE_TREES["filed_statements"]),
       root_scope["prior_metric_population"],root_scope["foreign_stage_exclusions"])
    need(scope["prior_pool_scope_sha256"]==prev.SCOPE_PIN and scope["offset"]==228,"offset_pin")
    need(len(pool)==scope["pool_count"]==1022 and pool[228:348]==scope["selection"],"exact_scope_selection")
    current={x["cik"] for x in scope["selection"]}
    screened_all={x["cik"] for x in pool[:228]}
    need(len(current)==120 and not current.intersection(prior|screened_all|set(root_scope["prior_metric_population"])|set(root_scope["foreign_stage_exclusions"]))
         and not any(x["filed"] is not None for x in scope["selection"]),"scope_nonoverlap")
    return prior,pairs

def prepare(cache,inp,scope,out):
    prior,listed_by_pair=verified_scope(inp,scope)
    scripts=Path(__file__).resolve().parent
    need(all(w.pin(scripts/n)["git_blob"]==sha for n,sha in HELPERS.items()),"helper_pin")
    need(not out.exists(),"immutable_output_exists")
    out.mkdir(parents=True)
    screens=[];cohorts=[];cursor=[];total=Counter();reason=Counter();per_period=Counter();excluded=[];screened=[]
    refs=0;acc=set();repaired=0
    for i in range(30):
        batch=scope["selection"][i*4:i*4+4];members=[];pins=[]
        for x in batch:
            cik=x["cik"];f=cache/"companyfacts"/x["source"]["path"];pin=w.pin(f)
            need(pin["git_blob"]==x["source"]["sha"] and pin["bytes"]==x["source"]["size"],"cache_pin")
            raw=json.loads(gzip.decompress(f.read_bytes()));status,forms,listed_name=classify_issuer(raw,cik,x["ticker"],listed_by_pair)
            rec={"cik":cik,"ticker":x["ticker"],"source_pin":pin,"forms":forms,"listed_name":listed_name,"companyfacts_entity_name":raw.get("entity_name"),"status":status,"canonical_admitted":0}
            screened.append(rec)
            if status!="domestic_form_candidate":excluded.append(rec);continue
            members.append(cik);pins.append(x["source"])
        need(bool(members),"empty_cohort")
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
            cursor.append(review_unit(cik,issuer,f"2026-12-28-us-current-statement-outside-prior-{170+i}.json",[x for x in screens if x["cik"]==cik]))
        path=out/f"2026-12-28-us-current-statement-outside-prior-{170+i}.json"
        cohorts.append({**write_new(path,cohort),"ciks":members,"counts":cohort["disposition_counts"]})
    n=len(cursor)
    need(n+len(excluded)==120 and len(screened)==120 and len(screens)==n*2 and sum(total.values())==n*80,"denominator_conservation")
    need(len({x["cik"] for x in cursor})==n and not prior.intersection(x["cik"] for x in cursor),"issuer_overlap")
    need(sum(x["candidate_source_refs"] for x in cursor)==refs,"review_ref_conservation")
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"registry_pin":REGISTRY,"as_of":ASOF,"source_trees":SOURCE_TREES,
       "universe_git_pins":{"proxy":UNIVERSE,"sec_listed":LISTED},"scope_sha256":SCOPE_PIN,"selection_scope":scope,
       "previous_receipt_pins":{**p.prev.PRIOR,p.LAST_RECEIPT:p.LAST_RECEIPT_SHA,prev.prev.LAST_RECEIPT:prev.prev.LAST_RECEIPT_SHA,prev.LAST_RECEIPT:prev.LAST_RECEIPT_SHA,LAST_RECEIPT:LAST_RECEIPT_SHA},"helper_git_pins":HELPERS,
       "lease_comments":[8142796188,8142796472,8142796723],"cohorts":cohorts,"source_screen":screened,"excluded_issuers":excluded,
       "counts":dict(total),"period_counts":[{"period":p,"status":s,"rows":v} for (p,s),v in sorted(per_period.items())],
       "hold_reasons":dict(reason),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(acc),"proxy_to_10k_repaired_rows":repaired,
       "equity_screen_status_counts":dict(Counter(x["status"] for x in screens)),"equity_scope_screen":screens,
       "review_cursor":{"issuer_count":n,"units":cursor,"source_bytes":sum(x["raw_source_pin"]["bytes"] for x in cursor),
                        "fiscal_anchor_refs":sum(x["fiscal_anchor_refs"] for x in cursor)},
       "denominator":{"bounded_proxy_pool":1022,"screened_cache_CIK":120,"cumulative_screened_proxy_pool_CIK":348,"remaining_unscreened_in_proxy_pool":674,
                      "new_statement_CIK":n,"whole_issuer_hold_count":len(excluded),"new_slots":n*80,
                      "prior_statement_CIK":668,"cumulative_statement_CIK":668+n,"cumulative_statement_slots":53440+n*80,
                      "prior_metric_CIK":460,"approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "structural_rejects":0,"canonical_admitted":0,"estimate_rows":0,"source_acquisition_requests":0,
       "limitations":["S&P1500 USD proxy and exact listed mapping, domestic-form proxy only; not independent domicile or original filing authentication.",
                      "Exact listed or cached SEC entity-name foreign legal suffix and explicitly unresolved domicile candidates held. No cross-CIK predecessor substitution or FY from Q-only source. Entire incomplete/form issuer scope held separately.",
                      "Financial/REIT statement rows only; no sector-unmeaningful growth/valuation or weighted-average shares used.",
                      "Full source review, canonical eligibility/admission, SQL, serving, rollback and independent QA remain #84. All existing null reasons preserved."]}
    write_new(out/"2026-12-28-us-current-statement-outside-prior-170-199-receipt.json",r)
    return r

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","input","scope","output"):cli.add_argument("--"+k,type=Path,required=True)
    a=cli.parse_args();r=prepare(a.cache,a.input,scope_input(a.scope),a.output)
    print(json.dumps({k:r[k] for k in ("counts","denominator","hold_reasons","raw_input_exact_references","distinct_issuer_accessions")},sort_keys=True))
