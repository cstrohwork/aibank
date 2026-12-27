#!/usr/bin/env python3
"""Compare two immutable #227 candidate catalogs without coalescing/admitting rows.

Only the exact same Companyfacts, market and as-of inputs may be compared.
A matching numerical result is not a lineage/vintage or production approval.
Raw-source fact tuples remain traceable, including accession and filing date.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path

DIRECT = "cs227-direct-fact-cohort-1.0.0"
NORMALIZED = {"cs227-actual-metric-batch-1.0.0","cs227-actual-metric-batch-1.1.0"}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def pin(path):
    b = path.read_bytes()
    return {"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),
            "git_blob":hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()}

def exact_pin(p):
    return {k:p[k] for k in ("bytes","sha256","git_blob")}

def fact_tuple(cik, metric, r):
    return (cik,metric,r["taxonomy"],r["tag"],r["unit"],r.get("start") or "",
            r["end"],r["filed"],r["accn"],r["form"],r.get("fy"),r.get("fp") or "",
            r.get("frame") or "",r["val"])

def norm_tuple(i):
    return fact_tuple(i["cik"],i["metric"],{"taxonomy":i["taxonomy"],
        "tag":i["tag"],"unit":i["unit"],"start":i["start_date"],"end":i["end_date"],
        "filed":i["filed"],"accn":i["accession"],"form":i["form"],
        "fy":i["fiscal_year"],"fp":i["fiscal_period"],"frame":i["frame"],"val":i["value"]})

def leaves(e):
    p=e["payload"]
    if e["kind"]=="direct_normalized_cache_fact":
        return [fact_tuple(p["cik"],p["metric"],p["fact"])]
    if e["kind"]=="normalized_observation":
        return [norm_tuple(i) for i in p["inputs"]]
    if e["kind"]=="same_filing_comparative_ytd":
        return [norm_tuple(p["current"]),norm_tuple(p["prior"])]
    raise ValueError("unknown evidence kind")

def row_key(r):
    return (r["cik"],r["period_type"],r["metric"],r["calculation"])

def row_map(d):
    m={}
    for r in d["rows"]:
        k=row_key(r)
        require(k not in m,"duplicate logical slot")
        require(r["as_of"]==d["as_of"] and r["formula_version"]==d["catalog"]["version"],"row version")
        require((r["value"] is not None)==(r["status"]=="available"),"null status")
        require(all(i in d["evidence"] for i in r["input_ids"]),"missing evidence")
        m[k]=r
    require(len(m)==d["coverage"]["metric_slots"],"slot census")
    return m

def classify(a,b,ae,be):
    dates=("period_end","start_date","end_date","unit","currency")
    if a["period_end"]!=b["period_end"]:
        return "different_latest_period_hold"
    ax,bx=a["status"]=="available",b["status"]=="available"
    if not ax and not bx:
        return "both_held"
    if ax!=bx:
        return "direct_only_review" if ax else "normalized_only_review"
    if any(a[k]!=b[k] for k in dates):
        return "unit_or_duration_conflict_hold"
    if not math.isclose(a["value"],b["value"],rel_tol=1e-12,abs_tol=1e-10):
        return "value_conflict_hold"
    if ae!=be:
        return "matching_value_different_ordered_raw_lineage_review"
    return "matching_value_and_ordered_raw_lineage_review"

def reconcile(direct_path,normal_path,cache):
    left,right=[json.loads(p.read_bytes()) for p in (direct_path,normal_path)]
    require(left["catalog"]["version"]==DIRECT and right["catalog"]["version"] in NORMALIZED,"catalog version")
    require(left["as_of"]==right["as_of"],"as-of mismatch")
    require(set(left["source_pins"])==set(right["source_pins"]),"cohort mismatch")
    require(exact_pin(left["market_input_pin"])==exact_pin(right["market_input_pin"])==pin(cache/"market_inputs.json"),"market source mismatch")
    raw=set()
    for cik in left["source_pins"]:
        p=cache/"companyfacts"/(cik+".json.gz")
        l=left["source_pins"][cik]["companyfacts"]; r=right["source_pins"][cik]["companyfacts"]
        require(exact_pin(l)==exact_pin(r)==pin(p),"source pin mismatch: "+cik)
        require(right["source_pins"][cik]["filed_statements"] is None,"noncomparable filed statements")
        source=json.loads(gzip.decompress(p.read_bytes()))
        require(source["cik"]==cik,"source CIK mismatch")
        raw.update(fact_tuple(cik,m,f) for m,fs in source["fields"].items() for f in fs)
    def ev_map(d):
        m={}
        for k,e in d["evidence"].items():
            ll=leaves(e)
            require(all(f in raw for f in ll),"evidence absent from exact source")
            m[k]=ll
        return m
    le,re=ev_map(left),ev_map(right)
    lm,rm=row_map(left),row_map(right)
    require(lm.keys()==rm.keys(),"logical slot set mismatch")
    counts=Counter(); statuses=Counter(); exceptions=[]
    for k in sorted(lm):
        a,b=lm[k],rm[k]
        al=[f for e in a["input_ids"] for f in le[e]]
        bl=[f for e in b["input_ids"] for f in re[e]]
        cat=classify(a,b,al,bl)
        counts[cat]+=1
        statuses[(a["status"],b["status"])]+=1
        # Store all differing availability, periods, lineage or values; both-held
        # and exact matching facts remain recoverable from pinned artifacts.
        if cat not in ("both_held","matching_value_and_ordered_raw_lineage_review"):
            def summary(r):
                return {k:r[k] for k in ("period_end","start_date","end_date","unit","status","value","method","input_ids")}
            exceptions.append({"slot":list(k),"classification":cat,
                               "direct":summary(a),"normalized":summary(b)})
    require(sum(counts.values())==len(lm),"classification denominator")
    return {"schema_version":1,"scope":"comparison_only_no_admission",
            "as_of":left["as_of"],"direct":pin(direct_path),"normalized":pin(normal_path),
            "direct_source_revision":left["source_revision"],"normalized_source_revision":right["source_revision"],
            "identical_issuer_source_pins":len(left["source_pins"]),
            "logical_slots":len(lm),"direct_available":left["coverage"]["available"],
            "normalized_available":right["coverage"]["available"],
            "classification_counts":dict(sorted(counts.items())),
            "status_pairs":[{"direct":a,"normalized":b,"count":n} for (a,b),n in sorted(statuses.items())],
            "direct_evidence_objects":len(le),"normalized_evidence_objects":len(re),
            "direct_raw_reference_checks":sum(map(len,le.values())),
            "normalized_raw_reference_checks":sum(map(len,re.values())),
            "exceptions":exceptions,"canonical_admitted":0,
            "limitations":"Numerical alignment is not proof of comparable business scope or original SEC filing vintage. Do not choose one catalog on availability, average results, or add cohorts. Hold conflicts for #84 original-source/period review."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("direct",type=Path);p.add_argument("normalized",type=Path)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    result=reconcile(a.direct,a.normalized,a.cache)
    with a.output.open("x") as f:
        f.write(json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
    print(json.dumps(result["classification_counts"],sort_keys=True))
