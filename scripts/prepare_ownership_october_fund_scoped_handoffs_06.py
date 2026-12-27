#!/usr/bin/env python3
"""Independent latest-checkpoint Fidelity October equity-fund handoff.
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

h=p.h
require=p.require
MAIN="d7e16fa8e13a0a46ea3e2a97d0b81fb2ea458910"
LEDGER_BLOB="4b5f11f8fa5277734be8f89b0ec789157f88964b"
LEDGER_SHA="3b44cee3d7cec5b69fd08177bcf44e9dc09a26b6492cede93122ab95b0f0db62"
NORMALIZED_TREE="d2e2da4e9e678f9239b791741ede2b1b9d1abc09"
PRIOR_CODE_BLOB="43c7ccc44044cbe0124608587f6f33ebf8c8e31e"
SCOPE04_CODE_BLOB="77690f66befbe659b81701685abe4c346ef7eef2"
SCOPE05_CODE_BLOB="996a867533c7a9a23185de1752a11bd59d2a9d2d"
SCOPE={
    "0000035402-26-008269":('0000275309','S000005450',169),
    "0000035402-26-008275":('0000315700','S000005325',53),
    "0000035402-26-008276":('0000315700','S000005327',74),
    "0000035402-26-008287":('0000722574','S000017687',185),
    "0000035402-26-008288":('0000275309','S000005451',127),
    "0000035402-26-008291":('0000315700','S000005329',158),
    "0000035402-26-008295":('0000315700','S000005321',136),
    "0000035402-26-008328":('0000275309','S000005452',39),
}
SELECTED={
    "S000005321":"5374e29e21769c936f99940188cfa216f4074115",
    "S000005325":"86649cce46a81370d7e32ea7a1ef5b8646751b1b",
    "S000005327":"3e3594724aa5d7a7a9e48fcf540ddb635cfe3890",
    "S000005329":"dcaab581be4bb64d35d830ff37502724f0b68fd8",
    "S000005450":"4d928646066fe55877704aae41273865a1a180ba",
    "S000005451":"43dc25efdb951e8a04b21b8387365d57e1ca6b7d",
    "S000005452":"d7a8303b1fded855056fd8ff48b4d9fcda3d0da5",
    "S000017687":"64a8d75787fcb1e8f90e775f9fc7a2a071d28cfa",
}
DENOM=941


def verify_scope(root):
    require(not set(SCOPE).intersection(set(p.SCOPE)|set(prior.SCOPE)|set(h.SCOPE)|set(scope04.SCOPE)|set(scope05.SCOPE)),"prior_scope_overlap")
    require(len(SCOPE)==len(SELECTED)==8 and sum(x[2] for x in SCOPE.values())==DENOM
            and {x[1] for x in SCOPE.values()}==set(SELECTED),"scope_denominator")
    require(h.pin(Path(p.__file__).read_bytes())["git_blob"]==prior.PREDECESSOR_BLOB
            and h.pin(Path(prior.__file__).read_bytes())["git_blob"]==PRIOR_CODE_BLOB
            and h.pin(Path(scope04.__file__).read_bytes())["git_blob"]==SCOPE04_CODE_BLOB
            and h.pin(Path(scope05.__file__).read_bytes())["git_blob"]==SCOPE05_CODE_BLOB,"predecessor_pins")
    ledger_bytes=(root/"current-ledger.gz").read_bytes()
    pin=h.pin(ledger_bytes)
    require(pin["git_blob"]==LEDGER_BLOB and pin["sha256"]==LEDGER_SHA,"updated_ledger_pin")
    ledger=json.loads(gzip.decompress(ledger_bytes))
    context={a:r for a,r in ledger.items() if r.get("cik") in {"0000315700","0000275309","0000722574"} and r.get("form","").startswith("NPORT")
             and h.PERIOD<=r.get("filing_date","")<=h.CUTOFF}
    require(len(context)==14 and set(SCOPE)<=set(context),"registrant_context_denominator")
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


def pilot_review_cursor(rows,issuer,reporter):
    """Exact direct-CUSIP review queue at source ordinal grain, no canonical IDs or approval."""
    def by_key(records):
        d={(v["accession"],v["source_row"]):v for v in records}
        require(len(d)==len(records),"pilot_duplicate_ordinal")
        return d
    source,iv,rv=by_key(rows),by_key(issuer),by_key(reporter)
    require(iv==rv,"pilot_reciprocal_mismatch")
    require(set(iv)=={k for k,v in source.items() if v["candidate_status"]=="source_witnessed_admission_candidate"},"pilot_candidate_scope")
    out=[]
    for k,v in sorted(source.items()):
        direct="cusip:"+(v.get("cusip_reported") or "")
        if direct not in h.PILOTS:
            continue
        eligible=v["candidate_status"]=="source_witnessed_admission_candidate"
        if eligible:
            q=iv[k]
            require(not v["holds"] and v["security_id_candidate"]==direct==q["security_id"]
                    and v["reporter_id"]==q["reporter_id"] and v["quantity"]==q["shares"]
                    and v["value_usd"]==q["value_usd"] and v["public_filing_date"]==q["filing_date"]
                    and v["portfolio_date"]==q["report_period"] and v["source_url"]==q["source_url"],"pilot_source_link")
        else:
            require(k not in iv and bool(v["holds"]),"pilot_held_leak")
        require(v.get("trade_date") is None and v.get("separately_sourced_effective_date") is None,"pilot_dates")
        out.append({"ticker":h.PILOTS[direct],"direct_source_cusip":direct,"accession":k[0],"source_row":k[1],
                    "reporter_id":v.get("reporter_id"),"portfolio_date":v.get("portfolio_date"),
                    "public_filing_date":v.get("public_filing_date"),"accepted_at":v.get("accepted_at"),
                    "source_row_xml_sha256":v["source_row_xml_sha256"],"normalized_row_sha256":v.get("normalized_row_sha256"),
                    "raw_submission_sha256":v.get("raw_submission_sha256"),"candidate_status":v["candidate_status"],
                    "hold_reasons":v["holds"],"reciprocal_source_candidate":iv[k] if eligible else None,
                    "independent_review":"pending","canonical_admitted":0})
    return out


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
            and receipt["totals"]["source_rows"]==DENOM and receipt["scope_filing_denominator"]==8
            and receipt["context_filing_denominator"]==14 and receipt["canonical_admitted"]==0,"receipt_scope")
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
    scope={"scope_version":"06","source_main":MAIN,"new_ledger":{"git_blob":LEDGER_BLOB,"sha256":LEDGER_SHA},
           "normalized_tree":NORMALIZED_TREE,"prior_scope03_blob":PRIOR_CODE_BLOB,"prior_scope04_blob":SCOPE04_CODE_BLOB,"prior_scope05_blob":SCOPE05_CODE_BLOB,
           "lease_comments":[8132010606,8132010843],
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
