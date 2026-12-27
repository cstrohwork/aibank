#!/usr/bin/env python3
"""Independent latest-checkpoint Vanguard specialized and Windsor October equity-fund handoff.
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

h=p.h
require=p.require
MAIN="5e430fd3f442c5e1304f6c9ca4e16a5dc7eab10b"
LEDGER_BLOB="d06c417f6790ada57c5897de4d3f5bdafa53187c"
LEDGER_SHA="58308d4f481f0501e5d6d24224776dc57bfb9630bc9129a352f9f68d3e07faf3"
NORMALIZED_TREE="84e225a375f652e89ddb0559771858d3387ca2bc"
PRIOR_CODE_BLOB="43c7ccc44044cbe0124608587f6f33ebf8c8e31e"
SCOPE04_CODE_BLOB="77690f66befbe659b81701685abe4c346ef7eef2"
SCOPE={
    "0000107606-26-000112":('0000107606','S000004418',183),
    "0000107606-26-000113":('0000107606','S000004417',133),
    "0000734383-26-000394":('0000734383','S000002921',42),
    "0000734383-26-000395":('0000734383','S000002924',154),
    "0000734383-26-000397":('0000734383','S000002920',64),
    "0000734383-26-000398":('0000734383','S000002922',92),
    "0000734383-26-000399":('0000734383','S000011322',343),
}
SELECTED={
    "S000002920":"38634789b0c8b8ce80d433a4f384dcfbce266925",
    "S000002921":"b911832fb0db890dc04950db730e5798e7088f2a",
    "S000002922":"4e6540ecaf7b2193f6b5bf689b136fce2368aaa3",
    "S000002924":"df2fe9d05ca88fd657e377b4531e109ac397d1de",
    "S000004417":"d1a19079cfe2af758f0c4de99a05600bac80a349",
    "S000004418":"e4072f25a172277ed5e2c2cb338c471525459ffb",
    "S000011322":"cfcd10eb550c99913f6652017e4d79e6496428c2",
}
DENOM=1011


def verify_scope(root):
    require(not set(SCOPE).intersection(set(p.SCOPE)|set(prior.SCOPE)|set(h.SCOPE)|set(scope04.SCOPE)),"prior_scope_overlap")
    require(len(SCOPE)==len(SELECTED)==7 and sum(x[2] for x in SCOPE.values())==DENOM
            and {x[1] for x in SCOPE.values()}==set(SELECTED),"scope_denominator")
    require(h.pin(Path(p.__file__).read_bytes())["git_blob"]==prior.PREDECESSOR_BLOB
            and h.pin(Path(prior.__file__).read_bytes())["git_blob"]==PRIOR_CODE_BLOB
            and h.pin(Path(scope04.__file__).read_bytes())["git_blob"]==SCOPE04_CODE_BLOB,"predecessor_pins")
    ledger_bytes=(root/"current-ledger.gz").read_bytes()
    pin=h.pin(ledger_bytes)
    require(pin["git_blob"]==LEDGER_BLOB and pin["sha256"]==LEDGER_SHA,"updated_ledger_pin")
    ledger=json.loads(gzip.decompress(ledger_bytes))
    context={a:r for a,r in ledger.items() if r.get("cik") in {"0000734383","0000107606"} and r.get("form","").startswith("NPORT")
             and h.PERIOD<=r.get("filing_date","")<=h.CUTOFF}
    require(len(context)==9 and set(SCOPE)<=set(context),"registrant_context_denominator")
    n=h.checked_tree(root/"normalized-funds-tree.json",NORMALIZED_TREE)
    for a,r in sorted(context.items()):
        path=a+".json.gz";src=root/path if (root/path).exists() else root/"context"/path
        require(r["status"]=="archived" and r["normalized_files"]==["history/normalized/funds/"+path],"context_cache_missing")
        h.exact_blob(src,n[path])
    t=h.checked_tree(root/"funds-tree.json",h.FUND_TREE)
    for sid,sha in SELECTED.items():
        name=sid+"-"+h.PERIOD+".json"
        require(name in t and t[name]["sha"]==sha,"selected_tree_pin")
        h.exact_blob(root/name,t[name])


def prepare(root,shards,output):
    verify_scope(root)
    overrides={"MAIN":MAIN,"LEDGER_BLOB":LEDGER_BLOB,"LEDGER_SHA":LEDGER_SHA,"NORMALIZED_TREE":NORMALIZED_TREE}
    originals={name:getattr(h,name) for name in overrides}
    original_scope=p.SCOPE
    try:
        for name,value in overrides.items():setattr(h,name,value)
        p.SCOPE=SCOPE
        receipt=p.prepare(root,shards,output)
    finally:
        p.SCOPE=original_scope
        for name,value in originals.items():setattr(h,name,value)
    require(receipt["main_revision"]==MAIN and receipt["normalization_tree"]==NORMALIZED_TREE
            and receipt["totals"]["source_rows"]==DENOM and receipt["scope_filing_denominator"]==7
            and receipt["context_filing_denominator"]==9 and receipt["canonical_admitted"]==0,"receipt_scope")
    by_country=Counter()
    for a,(_,_,n) in SCOPE.items():
        with gzip.open(output/a/"source_rows.jsonl.gz","rt") as f:rows=[json.loads(x) for x in f]
        require(len(rows)==n and [r["source_row"] for r in rows]==list(range(1,n+1)),"ordinal_conservation")
        by_country.update((r.get("source_reported_investment_country") or "missing",r["candidate_status"]) for r in rows)
    require(sum(by_country.values())==DENOM and
            by_country[("US","source_witnessed_admission_candidate")]==receipt["totals"]["us_reported_investment_country_candidates"],"country_conservation")
    scope={"scope_version":"05","source_main":MAIN,"new_ledger":{"git_blob":LEDGER_BLOB,"sha256":LEDGER_SHA},
           "normalized_tree":NORMALIZED_TREE,"prior_scope03_blob":PRIOR_CODE_BLOB,"prior_scope04_blob":SCOPE04_CODE_BLOB,
           "lease_comments":[8130871408,8130871701],
           "selected_snapshot_pins":SELECTED,"source_ordinal_denominator":DENOM,"canonical_admitted":0,
           "stage_receipt_pin":h.pin((output/"receipt.json").read_bytes()),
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
