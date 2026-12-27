#!/usr/bin/env python3
"""Supplemental review holds for actual calculations using conflicting annual contexts.

No data acquisition or admission. Preserve every original metric and existing
review hold; a differing retained value is not proof of filing error.
"""
import argparse
import datetime as dt
import gzip
import json
from pathlib import Path
import prepare_fundamentals_cache_vintage_review as annual
import prepare_fundamentals_interim_vintage_review as interim
import verify_fundamentals_normalized_batch as verify


def actual_witnesses(raw, asof):
    # Reuse the exact catalog context; require time-ordered filed FY evidence
    # and distinct accessions having distinct values, even if one accession
    # has conflicting observations. Never remove any pre-existing hold.
    out = {}
    for key, values in annual.annual_witnesses(raw, asof).items():
        start, end = key[-2:]
        start_day, end_day, cutoff = map(dt.date.fromisoformat, (start, end, asof))
        valid = [v for v in values
                 if start_day <= end_day <= dt.date.fromisoformat(v["filed"]) <= cutoff]
        if any(a["accession"] != b["accession"] and a["value"] != b["value"]
               for a in valid for b in valid):
            out[key] = valid
    return out


def slot(row):
    return [row[k] for k in ("cik","period_type","period_end","metric",
                             "calculation","as_of","formula_version")]


def actual_matches(row, evidence, witnesses, ids):
    if row["status"] != "available" or row["calculation"] != "actual":
        return []
    matches = set()
    for eid in row["input_ids"]:
        for p in interim.exact_inputs(evidence[eid]):
            if p["cik"] != row["cik"]:
                raise ValueError("cross-issuer evidence")
            k = annual.key(p["metric"], p, normalized=True)
            if k not in ids:
                continue
            selected = {x:p[x] for x in ("filed","accession","form","value")}
            # A later same-context comparative source is allowed; verify.validate
            # independently verifies selected tuple exists in exact retained cache.
            if selected not in witnesses[k]:
                selected["not_one_of_retained_fy_observations"] = True
            matches.add((ids[k],eid,annual.canonical(selected)))
    return [{"witness_id":w,"evidence_id":e,"selected_input":json.loads(s)}
            for w,e,s in sorted(matches)]


def review(path, cache, scripts, annual_review=None, interim_review=None):
    v = verify.validate(path, cache, scripts)
    doc = json.loads(path.read_bytes())
    ar = annual_review if annual_review is not None else annual.review(path,cache,scripts)
    ir = interim_review if interim_review is not None else interim.review(path,cache,scripts,ar)
    if ar["artifact"] != v["artifact"] or ir["artifact"] != v["artifact"]:
        raise ValueError("prior review artifact pin mismatch")
    old = {tuple(r["slot"]) for r in ar["review_holds"]} | {tuple(r["slot"]) for r in ir["review_holds"]}
    available = {tuple(slot(r)) for r in doc["rows"] if r["status"] == "available"}
    if not old <= available:
        raise ValueError("prior review not subset of available")
    flags, used, retained, counts = [],set(),{},{}
    for cik in sorted(doc["issuers"]):
        p = cache/"companyfacts"/(cik+".json.gz")
        raw = json.loads(gzip.decompress(p.read_bytes()))
        if raw["cik"] != cik or doc["source_pins"][cik]["companyfacts"] != verify.pin(p):
            raise ValueError("issuer/source mismatch")
        obs=actual_witnesses(raw,doc["as_of"]); ids={}
        for k, values in obs.items():
            w={"cik":cik,"exact_context":list(k),"observations":values}
            wid=annual.identity(w); ids[k]=wid; retained[wid]=w
        held=overlap=0
        for row in doc["rows"]:
            if row["cik"] != cik:
                continue
            matched=actual_matches(row,doc["evidence"],obs,ids)
            if not matched:
                continue
            s=slot(row); previous=tuple(s) in old
            held+=1; overlap+=previous; used.update(m["witness_id"] for m in matched)
            flags.append({"slot":s,"already_flagged":previous,
                          "status":"hold_pending_original_filing_annual_actual_vintage_scope_reconciliation",
                          "matches":matched})
        counts[cik]={"conflicting_contexts":len(obs),"flagged_actual_slots":held,
                     "overlap_existing_slots":overlap,"additional_distinct_actual_slots":held-overlap}
    keys={tuple(r["slot"]) for r in flags}
    if len(keys)!=len(flags) or not keys<=available:
        raise ValueError("duplicate/nonavailable review hold")
    return {"schema_version":1,"status":"annual_actual_vintage_review_only_no_admission",
            "artifact":v["artifact"],"source_revision":doc["source_revision"],"as_of":doc["as_of"],
            "available_candidates":len(available),"previous_union_review_slots":len(old),
            "annual_actual_review_slots":len(keys),"overlap_previous":len(keys&old),
            "additional_distinct_annual_actual_review_slots":len(keys-old),
            "union_review_slots_subset_of_available":len(keys|old),"issuer_counts":counts,
            "review_holds":flags,"referenced_witnesses":{i:retained[i] for i in sorted(used)},
            "limitations":["Flags actual calculation rows only; distinct FY 10-K/A accessions with differing same-context values and chronological filed dates.",
                           "Selected evidence is exactly cache-backed; differing figures are not proof of a misstatement, amendment reason or scope mismatch.",
                           "All candidates remain unadmitted; this ledger adds no economics and preserves prior holds."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifacts",nargs="+",type=Path)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--scripts",required=True,type=Path)
    a=p.parse_args()
    print(annual.canonical([review(x,a.cache,a.scripts) for x in a.artifacts]))
