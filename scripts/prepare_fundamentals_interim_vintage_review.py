#!/usr/bin/env python3
"""#227 additional cache-only interim-vintage witness, never an admission gate override.

Group exact 70–310 day US-GAAP duration contexts, including discrete quarters
and comparative YTD, across distinct retained filing accessions. A changed
value is evidence of a comparison review need, not of filing error or cause.
All candidate values remain immutable and unadmitted.
"""
import argparse
import collections
import datetime as dt
import gzip
import json
import math
from pathlib import Path

import prepare_fundamentals_cache_vintage_review as annual
import verify_fundamentals_normalized_batch as verify

FORMS = {"10-Q", "10-Q/A", "10-K", "10-K/A"}

def interim_witnesses(raw, as_of):
    groups = collections.defaultdict(set)
    for metric, facts in raw["fields"].items():
        for f in facts:
            if (f.get("taxonomy") != "us-gaap" or f.get("form") not in FORMS
                or f.get("unit") not in {"USD", "USD/shares"}
                or not all(f.get(k) for k in ("start","end","filed","accn"))):
                continue
            start,end,filed = f["start"],f["end"],f["filed"]
            if not start <= end <= filed <= as_of:
                continue
            days = (dt.date.fromisoformat(end)-dt.date.fromisoformat(start)).days+1
            if not 70 <= days <= 310:
                continue
            v=f["val"]
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):
                raise ValueError("invalid retained fact value")
            groups[annual.key(metric,f)].add((filed,f["accn"],f["form"],v))
    return {k:[{"filed":f,"accession":a,"form":form,"value":v}
               for f,a,form,v in sorted(obs)]
            for k,obs in sorted(groups.items())
            if len({r[1] for r in obs})>1 and len({r[3] for r in obs})>1}

def exact_inputs(e):
    p=e["payload"]
    if e["kind"]=="normalized_observation":
        return p["inputs"]
    if e["kind"]=="same_filing_comparative_ytd":
        return [p["current"],p["prior"]]
    raise ValueError("unexpected evidence kind")

def row_matches(row, evidence, raw_conflicts, ids):
    matches=set()
    for eid in row["input_ids"]:
        for p in exact_inputs(evidence[eid]):
            if p["cik"] != row["cik"]:
                raise ValueError("cross-issuer evidence")
            k=annual.key(p["metric"],p,normalized=True)
            if k not in ids:
                continue
            source={"filed":p["filed"],"accession":p["accession"],
                    "form":p["form"],"value":p["value"]}
            if source not in raw_conflicts[k]:
                raise ValueError("selected interim input not in exact witness")
            matches.add((ids[k],eid,annual.canonical(source)))
    return [{"witness_id":w,"evidence_id":eid,"selected_input":json.loads(s)}
            for w,eid,s in sorted(matches)]

def review(path,cache,scripts,annual_review=None):
    verified=verify.validate(path,cache,scripts)
    doc=json.loads(path.read_bytes())
    prior=annual_review if annual_review is not None else annual.review(path,cache,scripts)
    if prior["artifact"]!=verified["artifact"]:
        raise ValueError("annual review artifact pin mismatch")
    prior_keys={tuple(r["slot"]) for r in prior["review_holds"]}
    flags=[]; all_witnesses={}; issuers={}; used=set()
    for cik in sorted(doc["issuers"]):
        raw_path=cache/"companyfacts"/(cik+".json.gz")
        raw=json.loads(gzip.decompress(raw_path.read_bytes()))
        if raw["cik"]!=cik or doc["source_pins"][cik]["companyfacts"]!=verify.pin(raw_path):
            raise ValueError("issuer/source mismatch")
        conflicts=interim_witnesses(raw,doc["as_of"]); ids={}
        for k,obs in conflicts.items():
            w={"cik":cik,"exact_context":list(k),"observations":obs}
            wid=annual.identity(w); ids[k]=wid; all_witnesses[wid]=w
        count=overlap=0
        for row in doc["rows"]:
            if row["cik"]!=cik or row["status"]!="available":
                continue
            matches=row_matches(row,doc["evidence"],conflicts,ids)
            if not matches:
                continue
            slot=[cik,row["period_type"],row["period_end"],row["metric"],
                  row["calculation"],row["as_of"],row["formula_version"]]
            old=tuple(slot) in prior_keys; overlap+=old; count+=1
            used.update(x["witness_id"] for x in matches)
            flags.append({"slot":slot,"already_flagged_annual":old,
                          "status":"hold_pending_original_filing_interim_vintage_scope_reconciliation",
                          "matches":matches})
        issuers[cik]={"conflicting_contexts":len(conflicts),"flagged_slots":count,
                      "overlapping_annual_slots":overlap,"additional_distinct_slots":count-overlap}
    keys={tuple(r["slot"]) for r in flags}
    if len(keys)!=len(flags):
        raise ValueError("duplicate interim hold")
    return {"schema_version":1,"status":"interim_vintage_review_only_no_admission",
            "artifact":verified["artifact"],"source_revision":doc["source_revision"],
            "as_of":doc["as_of"],"available_candidates":verified["available"],
            "annual_review_slots":len(prior_keys),"interim_review_slots":len(keys),
            "overlapping_annual_slots":len(keys & prior_keys),
            "additional_distinct_interim_review_slots":len(keys-prior_keys),
            "union_review_slots_subset_of_available":len(keys|prior_keys),
            "issuer_counts":issuers,"review_holds":flags,
            "referenced_witnesses":{w:all_witnesses[w] for w in sorted(used)},
            "limitations":["Distinct filing accessions, same exact metric/taxonomy/tag/unit/start/end, 70–310 days, USD or USD/shares; changed value is not proof of misstatement.",
                           "Both normalized and same-filing YTD evidence are traced; all actuals and comparisons dependent on a flagged context require review; all candidates remain unadmitted.",
                           "No original filing authentication, reason for change, share basis, or business scope comparability is inferred."]}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifacts",nargs="+",type=Path)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--scripts",required=True,type=Path)
    a=p.parse_args()
    print(annual.canonical([review(x,a.cache,a.scripts) for x in a.artifacts]))
