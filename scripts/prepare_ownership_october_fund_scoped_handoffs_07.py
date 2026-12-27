#!/usr/bin/env python3
"""Independent latest-checkpoint October mixed-credit and real-estate fund handoff.
Only retained raw/normalized/selected source witnesses; no canonical approval.
Pins the new archive checkpoint and full registrant census before preparation.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import prepare_ownership_october_fund_scoped_handoffs as p
import prepare_ownership_october_fund_scoped_handoffs_03 as prior
import prepare_ownership_october_fund_scoped_handoffs_04 as scope04
import prepare_ownership_october_fund_scoped_handoffs_05 as scope05
import prepare_ownership_october_fund_scoped_handoffs_06 as scope06

h=p.h
require=p.require
MAIN="f9c651ccd39856651d21627aac94710d966911f3"
LEDGER_BLOB="4b5f11f8fa5277734be8f89b0ec789157f88964b"
LEDGER_SHA="3b44cee3d7cec5b69fd08177bcf44e9dc09a26b6492cede93122ab95b0f0db62"
NORMALIZED_TREE="d2e2da4e9e678f9239b791741ede2b1b9d1abc09"
PRIOR_CODE_BLOB="43c7ccc44044cbe0124608587f6f33ebf8c8e31e"
SCOPE04_CODE_BLOB="77690f66befbe659b81701685abe4c346ef7eef2"
SCOPE05_CODE_BLOB="996a867533c7a9a23185de1752a11bd59d2a9d2d"
SCOPE06_CODE_BLOB="4324a456be032798014333ccb1bd0f7c8b04a2b3"
FUND_TREE="33602767e6cff40b7f8aff0de95536c9b1bde8e9"
SCOPE={'0000035402-26-008299': ('0000722574', 'S000017684', 712), '0000035402-26-008300': ('0000722574', 'S000017683', 589), '0000035402-26-008387': ('0000320351', 'S000039313', 44), '0000106444-26-000674': ('0000106444', 'S000059086', 142)}
SELECTED={'S000017684': '5a8fcdc92f032bf444968ee891f6ecd46995605a', 'S000017683': 'f76080e5a9366ba79ed2e9fd53059eb2dc111def', 'S000039313': '6af5e639ebf4cfa82077884c4ef4484ef0cbfc45', 'S000059086': '566432fca90652b9327029a7c91faf5eeff4f06c'}
DENOM=1487


def verify_scope(root):
    require(not set(SCOPE).intersection(set(p.SCOPE)|set(prior.SCOPE)|set(h.SCOPE)|set(scope04.SCOPE)|set(scope05.SCOPE)|set(scope06.SCOPE)),"prior_scope_overlap")
    require(len(SCOPE)==len(SELECTED)==4 and sum(x[2] for x in SCOPE.values())==DENOM
            and {x[1] for x in SCOPE.values()}==set(SELECTED),"scope_denominator")
    require(h.pin(Path(p.__file__).read_bytes())["git_blob"]==prior.PREDECESSOR_BLOB
            and h.pin(Path(prior.__file__).read_bytes())["git_blob"]==PRIOR_CODE_BLOB
            and h.pin(Path(scope04.__file__).read_bytes())["git_blob"]==SCOPE04_CODE_BLOB
            and h.pin(Path(scope05.__file__).read_bytes())["git_blob"]==SCOPE05_CODE_BLOB
            and h.pin(Path(scope06.__file__).read_bytes())["git_blob"]==SCOPE06_CODE_BLOB,"predecessor_pins")
    ledger_bytes=(root/"current-ledger.gz").read_bytes()
    pin=h.pin(ledger_bytes)
    require(pin["git_blob"]==LEDGER_BLOB and pin["sha256"]==LEDGER_SHA,"updated_ledger_pin")
    ledger=json.loads(gzip.decompress(ledger_bytes))
    context={a:r for a,r in ledger.items() if r.get("cik") in {"0000106444","0000320351","0000722574"} and r.get("form","").startswith("NPORT")
             and h.PERIOD<=r.get("filing_date","")<=h.CUTOFF}
    require(len(context)==19 and set(SCOPE)<=set(context),"registrant_context_denominator")
    n=h.checked_tree(root/"normalized-funds-tree.json",NORMALIZED_TREE)
    for a,r in sorted(context.items()):
        path=a+".json.gz";src=root/path if (root/path).exists() else root/"context"/path
        require(r["status"]=="archived" and r["normalized_files"]==["history/normalized/funds/"+path],"context_cache_missing")
        h.exact_blob(src,n[path])
    t=h.checked_tree(root/"funds-tree.json",FUND_TREE)
    for sid,sha in SELECTED.items():
        name=sid+"-"+h.PERIOD+".json"
        require(name in t and t[name]["sha"]==sha,"selected_tree_pin")
        h.exact_blob(root/name,t[name])


pilot_review_cursor=scope06.pilot_review_cursor


def prepare(root,shards,output):
    verify_scope(root)
    overrides={"MAIN":MAIN,"LEDGER_BLOB":LEDGER_BLOB,"LEDGER_SHA":LEDGER_SHA,"NORMALIZED_TREE":NORMALIZED_TREE,"FUND_TREE":FUND_TREE}
    originals={name:getattr(h,name) for name in overrides}
    original_scope=p.SCOPE
    try:
        for name,value in overrides.items():setattr(h,name,value)
        p.SCOPE=SCOPE
        receipt=p.prepare(root,shards,output)
    finally:
        p.SCOPE=original_scope
        for name,value in originals.items():setattr(h,name,value)
    require(receipt["main_revision"]==MAIN and receipt["normalization_tree"]==NORMALIZED_TREE and receipt["selected_fund_tree"]==FUND_TREE
            and receipt["totals"]["source_rows"]==DENOM and receipt["scope_filing_denominator"]==4
            and receipt["context_filing_denominator"]==19 and receipt["canonical_admitted"]==0,"receipt_scope")
    by_country=Counter();pilot_queue=[]
    for a,(_,_,n) in SCOPE.items():
        with gzip.open(output/a/"source_rows.jsonl.gz","rt") as f:rows=[json.loads(x) for x in f]
        require(len(rows)==n and [r["source_row"] for r in rows]==list(range(1,n+1)),"ordinal_conservation")
        by_country.update((r.get("source_reported_investment_country") or "missing",r["candidate_status"]) for r in rows)
        def load(name):
            with gzip.open(output/a/name,"rt") as q:return [json.loads(v) for v in q]
        pilot_queue.extend(pilot_review_cursor(rows,load("issuer_candidates.jsonl.gz"),load("reporter_candidates.jsonl.gz")))
    require(sum(by_country.values())==DENOM and
            by_country[("US","source_witnessed_admission_candidate")]==receipt["totals"]["us_reported_investment_country_candidates"],"country_conservation")
    pilot_counts=Counter(x["ticker"] for x in pilot_queue if x["candidate_status"]=="source_witnessed_admission_candidate")
    require(dict(pilot_counts)==receipt["pilot_candidates"],"pilot_queue_candidate_conservation")
    pilot_pin=h.write_jsonl(output/"pilot_review_cursor.jsonl.gz",pilot_queue)
    scope={"scope_version":"07","source_main":MAIN,"new_ledger":{"git_blob":LEDGER_BLOB,"sha256":LEDGER_SHA},
           "normalized_tree":NORMALIZED_TREE,"prior_scope03_blob":PRIOR_CODE_BLOB,"prior_scope04_blob":SCOPE04_CODE_BLOB,"prior_scope05_blob":SCOPE05_CODE_BLOB,"prior_scope06_blob":SCOPE06_CODE_BLOB,"selected_fund_tree":FUND_TREE,
           "lease_comments":[8133196588,8133196796],
           "selected_snapshot_pins":SELECTED,"source_ordinal_denominator":DENOM,"canonical_admitted":0,
           "stage_receipt_pin":h.pin((output/"receipt.json").read_bytes()),
           "pilot_review_cursor":{"pin":pilot_pin,"candidate_counts":dict(pilot_counts),
                                  "held":sum(r["candidate_status"]=="held" for r in pilot_queue),
                                  "status":"source_witness_only_pending_independent_owner_review"},
           "country_basis":"source reported investment country not security domicile or market coverage",
           "country_status_counts":[{"reported_investment_country":c,"status":s,"rows":n}
                                    for (c,s),n in sorted(by_country.items())]}
    (output/"scope_receipt.json").write_bytes(h.stable(scope)+b"\n")
    return receipt


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):a.add_argument("--"+k,type=Path,required=True)
    x=a.parse_args();r=prepare(x.input,x.shards,x.output)
    print(json.dumps(r["totals"],sort_keys=True))

if __name__=="__main__":main()
