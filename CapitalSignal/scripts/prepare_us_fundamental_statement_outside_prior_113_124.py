#!/usr/bin/env python3
"""#84 source-only expansion to previously unscreened US-proxy issuers.

No acquisition, canonical write, market metrics, security-class inference, or
automatic scope admission. Reuse the exact prior normalizer/witness contract.
Missing full domestic form scope is a whole-issuer hold, not a zero filing.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re

import prepare_us_fundamental_statement_handoff as w
import prepare_us_fundamental_statement_cohort_extension_94_112 as prev
from prepare_us_fundamental_statement_cohort_extension import equity_screen, write_new
from prepare_us_fundamental_statement_cohort_extension_30_42 import review_unit

MAIN="40ee227f8a98aa79e2559ac81780eb24f9763228"
PARENT="dd1d150e7c07e93f7626e0ede51ebc16b0401149"
REGISTRY="03381cbfc35ba3ff82c463d46aec1c8cc11c1bf6"
SOURCE_TREES=prev.SOURCE_TREES
UNIVERSE="120697b712fa89f032a0dabf8aaebe9fb4932630"
LISTED="4e8cd5e763710a458241974a581758f22464cc81"
PRIOR_METRIC_SCOPE_SHA="a5c9ab112ab7d9318d471d747055b4136cb6dfc32fc507bb4e7b6eaf828c736b"
SCOPE_PIN="92517d21d294bdd20dd13a1e633ba9e02d16fb66fa030d3bc97df7f03778005b"
LAST_RECEIPT="2026-12-27-us-current-statement-admission-94-112-receipt.json"
LAST_RECEIPT_SHA="c46a90b63ceb1141e82cb8fdd698caeeeddda74b7c67c90cbc7c2eb487520e9e"
HELPERS={**prev.PINS,"prepare_us_fundamental_statement_cohort_extension_94_112.py":"168cb325c2ad0faca6e34b4ec1fc6d60a545bbe7"}
FOREIGN_FORM={"20-F","20-F/A","40-F","40-F/A","6-K","6-K/A"}
UNRESOLVED_DOMICILE=frozenset({"0001137789","0000833444","0002011641"})
NAME_HOLD=re.compile(r"\b(?:PLC|LTD|LIMITED|NV|N V|SA|S A|AG|SE|LP|L P)\b")
ASOF="2026-12-27"
need=prev.require

def tree_entries(path,pin):
    j=json.loads(path.read_bytes());entries=j["tree"]
    need(j["sha"]==pin and not j["truncated"],"source_tree_pin")
    need(len(entries)==len({x["path"] for x in entries}),"source_tree_duplicate")
    need(all(re.fullmatch(r"[0-9a-f]{40}",e["sha"]) and "/" not in e["path"] and e["type"]=="blob" and e["mode"]=="100644" for e in entries),"source_tree_entry")
    body=b"".join((e["mode"]+" "+e["path"]).encode()+b"\0"+bytes.fromhex(e["sha"]) for e in sorted(entries,key=lambda e:e["path"]))
    need(hashlib.sha1(f"tree {len(body)}\0".encode()+body).hexdigest()==pin,"source_tree_content")
    return {e["path"].split(".")[0]:e for e in entries}

def scope_pool(universe,listed,cache,filed,roster,foreign):
    pairs={(e["cik"],e["ticker"]) for e in listed["securities"] if e["mapping_status"]=="unique_sec_exchange_ticker_match_current"}
    seen=set(roster)|set(foreign)|UNRESOLVED_DOMICILE;pool=[]
    for x in sorted(universe["securities"],key=lambda x:(-x.get("weight_pct",0),x.get("cik") or "",x.get("ticker") or "")):
        c=x.get("cik");t=x.get("ticker");name=x["name"]
        if (c and c not in seen and c in cache and (c,t) in pairs and x.get("currency")=="USD"
                and "S&P1500_proxy" in x.get("universe_memberships",[])
                and x.get("mapping_status")=="unique_sec_ticker_match_current" and not NAME_HOLD.search(name)):
            seen.add(c);pool.append(dict(cik=c,ticker=t,name=name,weight_pct=x["weight_pct"],source=cache[c],filed=filed.get(c)))
    return pool

def scope_input(path):
    j=json.loads(path.read_bytes());scope=j.get("selection_scope",j)
    exact=(json.dumps(scope,sort_keys=True,separators=(",",":"))+"\n").encode()
    need(hashlib.sha256(exact).hexdigest()==SCOPE_PIN,"scope_pin")
    return scope

def verified_scope(inp,scope):
    prior=prev.verify_previous(inp)
    p=inp/LAST_RECEIPT;need(w.pin(p)["sha256"]==LAST_RECEIPT_SHA,"previous_last_receipt_pin")
    newest=json.loads(p.read_bytes())
    for c in newest["cohorts"]:
        need(not prior.intersection(c["ciks"]),"prior_issuer_overlap")
        prior.update(c["ciks"])
    roster=set(scope["prior_metric_population"])
    need(len(prior)==447 and len(roster)==460 and prior<=roster,"prior_scope")
    need(hashlib.sha256(("\n".join(sorted(roster))+"\n").encode()).hexdigest()==PRIOR_METRIC_SCOPE_SHA,"prior_metric_roster_pin")
    need(set(scope["foreign_stage_exclusions"])==prev.FOREIGN_STAGED and set(scope["unresolved_domicile_proxy_exclusions"])==UNRESOLVED_DOMICILE,"exclusions")
    need(w.pin(inp/"universe.json")["git_blob"]==UNIVERSE and w.pin(inp/"sec_listed_universe.json")["git_blob"]==LISTED,"universe_pin")
    cache=tree_entries(inp/"companyfacts-tree.json",SOURCE_TREES["companyfacts"])
    filed=tree_entries(inp/"filed-tree.json",SOURCE_TREES["filed_statements"])
    pool=scope_pool(json.loads((inp/"universe.json").read_bytes()),json.loads((inp/"sec_listed_universe.json").read_bytes()),cache,filed,roster,prev.FOREIGN_STAGED)
    need(len(pool)==scope["pool_count"]==1022 and pool[:48]==scope["selection"],"exact_scope_selection")
    need(len({x["cik"] for x in scope["selection"]})==48 and not any(x["filed"] is not None for x in scope["selection"]),"scope_selection_bounds")
    return prior

def classify_forms(raw,cik):
    need(raw["cik"]==cik and raw["source_url"]==f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json","source_identity")
    forms={f.get("form") for rows in raw["fields"].values() for f in rows}
    if forms.intersection(FOREIGN_FORM):return "held_foreign_or_mixed_filing_forms",sorted(str(x) for x in forms)
    if not {"10-K","10-Q"}<=forms:return "held_missing_domestic_annual_or_interim_form",sorted(str(x) for x in forms)
    return "domestic_form_candidate",sorted(str(x) for x in forms)

def prepare(cache,inp,scope,out):
    prior=verified_scope(inp,scope)
    scripts=Path(__file__).resolve().parent
    need(all(w.pin(scripts/n)["git_blob"]==sha for n,sha in HELPERS.items()),"helper_pin")
    need(not out.exists(),"immutable_output_exists")
    out.mkdir(parents=True)
    screens=[];cohorts=[];cursor=[];total=Counter();reason=Counter();per_period=Counter();excluded=[];screened=[]
    refs=0;acc=set();repaired=0
    for i in range(12):
        batch=scope["selection"][i*4:i*4+4];members=[];pins=[]
        for x in batch:
            cik=x["cik"];f=cache/"companyfacts"/x["source"]["path"];pin=w.pin(f)
            need(pin["git_blob"]==x["source"]["sha"] and pin["bytes"]==x["source"]["size"],"cache_pin")
            raw=json.loads(gzip.decompress(f.read_bytes()));status,forms=classify_forms(raw,cik)
            rec={"cik":cik,"ticker":x["ticker"],"source_pin":pin,"forms":forms,"status":status,"canonical_admitted":0}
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
            cursor.append(review_unit(cik,issuer,f"2026-12-27-us-current-statement-outside-prior-{113+i}.json",[x for x in screens if x["cik"]==cik]))
        p=out/f"2026-12-27-us-current-statement-outside-prior-{113+i}.json"
        cohorts.append({**write_new(p,cohort),"ciks":members,"counts":cohort["disposition_counts"]})
    n=len(cursor)
    need(n+len(excluded)==48 and len(screened)==48 and len(screens)==n*2 and sum(total.values())==n*80,"denominator_conservation")
    need(len({x["cik"] for x in cursor})==n and not prior.intersection(x["cik"] for x in cursor),"issuer_overlap")
    need(sum(x["candidate_source_refs"] for x in cursor)==refs,"review_ref_conservation")
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"registry_pin":REGISTRY,"as_of":ASOF,"source_trees":SOURCE_TREES,
       "universe_git_pins":{"proxy":UNIVERSE,"sec_listed":LISTED},"scope_sha256":SCOPE_PIN,"selection_scope":scope,
       "previous_receipt_pins":{**prev.PRIOR,LAST_RECEIPT:LAST_RECEIPT_SHA},"helper_git_pins":HELPERS,
       "lease_comments":[8139048942,8139049268,8139049532],"cohorts":cohorts,"source_screen":screened,"excluded_issuers":excluded,
       "counts":dict(total),"period_counts":[{"period":p,"status":s,"rows":v} for (p,s),v in sorted(per_period.items())],
       "hold_reasons":dict(reason),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(acc),"proxy_to_10k_repaired_rows":repaired,
       "equity_screen_status_counts":dict(Counter(x["status"] for x in screens)),"equity_scope_screen":screens,
       "review_cursor":{"issuer_count":n,"units":cursor,"source_bytes":sum(x["raw_source_pin"]["bytes"] for x in cursor),
                        "fiscal_anchor_refs":sum(x["fiscal_anchor_refs"] for x in cursor)},
       "denominator":{"bounded_proxy_pool":1022,"screened_cache_CIK":48,"remaining_unscreened_in_proxy_pool":974,
                      "new_statement_CIK":n,"whole_issuer_hold_count":len(excluded),"new_slots":n*80,
                      "prior_statement_CIK":447,"cumulative_statement_CIK":447+n,"cumulative_statement_slots":35760+n*80,
                      "prior_metric_CIK":460,"approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "structural_rejects":0,"canonical_admitted":0,"estimate_rows":0,"source_acquisition_requests":0,
       "limitations":["S&P1500 USD proxy and exact listed mapping, domestic-form proxy only; not independent domicile or original filing authentication.",
                      "No cross-CIK predecessor substitution or FY from Q-only source. Entire incomplete/form issuer scope held separately.",
                      "Financial/REIT statement rows only; no sector-unmeaningful growth/valuation or weighted-average shares used.",
                      "Full source review, canonical eligibility/admission, SQL, serving, rollback and independent QA remain #84. All existing null reasons preserved."]}
    write_new(out/"2026-12-27-us-current-statement-outside-prior-113-124-receipt.json",r)
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","input","scope","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=prepare(a.cache,a.input,scope_input(a.scope),a.output)
    print(json.dumps({k:r[k] for k in ("counts","denominator","hold_reasons","raw_input_exact_references","distinct_issuer_accessions")},sort_keys=True))
