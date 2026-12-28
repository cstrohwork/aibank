#!/usr/bin/env python3
"""Independent October US fund source witnesses and exact normalized-tree delta recovery.
Only retained raw/normalized/selected source witnesses; no canonical approval.
Pins last readable ledger and current exact normalized tree; latest ledger census remains held.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

import prepare_ownership_october_fund_scoped_handoffs as p
import prepare_ownership_october_fund_scoped_handoffs_03 as prior
import prepare_ownership_october_fund_scoped_handoffs_04 as scope04
import prepare_ownership_october_fund_scoped_handoffs_05 as scope05
import prepare_ownership_october_fund_scoped_handoffs_06 as scope06
import prepare_ownership_october_fund_scoped_handoffs_07 as scope07
import prepare_ownership_october_fund_scoped_handoffs_08 as scope08
import prepare_ownership_october_fund_scoped_handoffs_09 as scope09

h=p.h
require=p.require
MAIN="95b5c2f3ef10ad42557464d040504984ee1aa372"
DELTA_MAIN="a2aa35e74697c5731666ebbe9e6100f63825fbe9"
CURRENT_MAIN="207b6ea655c704622a126c90be0d2cff185977b3"
SCOPE09_CODE_BLOB="1a8ed42465c35cb990b9205336654c3ddfdd1b49"
CURRENT_LEDGER_BLOB="3ca0db9872daac69e2f4ab1732a656dd305feb39"
CURRENT_NORMALIZED_TREE="6a8bdeb9c5855af28ed4d7cd5bfd0bda15684ffd"
DELTA_PINS_SHA="39dd3da336a455429c2c26b8fc79e752bd7731b34e92816e4f6fbec18b07a0e2"
SCOPE08_CODE_BLOB="01dbf327f457efc1ce6fb54884c47ef07e39f69a"
LEDGER_BLOB="31bfcc1c19913fcd6839619cc688c030d2be7327"
LEDGER_SHA="f92b574746e48b3f51d22360a5410d9d01fdcb03944431e1558a1ad6853c6b56"
NORMALIZED_TREE="b18f716ed7f2dd5a663992f163269917eecee198"
PRIOR_CODE_BLOB="43c7ccc44044cbe0124608587f6f33ebf8c8e31e"
SCOPE04_CODE_BLOB="77690f66befbe659b81701685abe4c346ef7eef2"
SCOPE05_CODE_BLOB="996a867533c7a9a23185de1752a11bd59d2a9d2d"
SCOPE07_CODE_BLOB="fb0d6825a2e8a35349d1c190399516e74a88a3de"
SCOPE06_CODE_BLOB="4324a456be032798014333ccb1bd0f7c8b04a2b3"
FUND_TREE="33602767e6cff40b7f8aff0de95536c9b1bde8e9"
SCOPE={'0001410368-26-136506': ('0000355437', 'S000000982', 2281), '0001410368-26-136513': ('0000355437', 'S000039438', 119)}
SELECTED={'S000000982': '966b087bb67254cb525d7cad19e193a82a599435', 'S000039438': '81291140a7d418defbf1a4edc2c3cc4a9ea0da22'}
DENOM=2400
CONTEXT_DENOM=103
CONTEXT_CHUNK=100
ORIGINAL_CENSUS=h.context_census


def partitioned_context(root,ledger,normalized):
    """Verify every retained context entry in disjoint bounded chunks.
    Restore helper globals after failure; run lineage on the full union only.
    """
    scope=h.SCOPE
    ciks={v[0] for v in scope.values()}
    selected={a:r for a,r in ledger.items() if r.get("cik") in ciks and
              r.get("form","").startswith("NPORT") and h.PERIOD<=r.get("filing_date","")<=h.CUTOFF}
    require(len(selected)==CONTEXT_DENOM and set(scope)<=set(selected),"complete_partition_denominator")
    keys=sorted(selected)
    result=[]
    try:
        for i in range(0,len(keys),CONTEXT_CHUNK):
            subset={a:selected[a] for a in keys[i:i+CONTEXT_CHUNK]}
            # Every entry is explicitly required by the original helper;
            # no target/accession can disappear through partition filtering.
            h.SCOPE={a:(r["cik"],"",0) for a,r in subset.items()}
            records=ORIGINAL_CENSUS(root,subset,normalized)
            require([r["accession"] for r in records]==list(subset),"context_partition_conservation")
            result.extend(records)
    finally:
        h.SCOPE=scope
    require([r["accession"] for r in result]==keys and len(result)==CONTEXT_DENOM,"context_union_conservation")
    return result


def git_tree_digest(entries):
    raw=b"".join(b"100644 "+name.encode("ascii")+b"\0"+bytes.fromhex(sha)
                 for name,sha in sorted(entries.items()))
    return hashlib.sha1(b"tree "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def reconcile_normalized_delta(root, old_tree):
    """Recover exact current Git tree without substituting an unreadable ledger.
    New normalized files must all be outside the leased registrants.
    This proves tree integrity, NOT complete latest amendment census.
    """
    raw=(root/"delta-pins.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest()==DELTA_PINS_SHA,"delta_manifest_pin")
    d=json.loads(raw)
    require((d["base"],d["head"],d["current_ledger"],d["current_normalized_tree"])==
            (MAIN,DELTA_MAIN,CURRENT_LEDGER_BLOB,CURRENT_NORMALIZED_TREE),"delta_scope_pins")
    m={name:r["sha"] for name,r in old_tree.items()}
    require(len(m)==61024 and all(r["mode"]=="100644" for r in old_tree.values())
            and git_tree_digest(m)==NORMALIZED_TREE,"prior_tree_object_pin")
    targets={x[0] for x in SCOPE.values()}
    seen=set()
    for entry in d["files"]:
        name=entry["path"].rsplit("/",1)[-1]
        require(entry["path"]=="CapitalSignal/data/history/normalized/funds/"+name
                and name not in m and name.endswith(".json.gz"),"delta_unexpected_path")
        b=(root/"delta"/name).read_bytes()
        require(h.pin(b)["git_blob"]==entry["sha"],"delta_blob_pin")
        v=json.loads(gzip.decompress(b))
        require(v.get("accession")+".json.gz"==name and v.get("registrant_cik")=="0000353905"
                and v["registrant_cik"] not in targets and v.get("form")=="NPORT-P","delta_lease_overlap")
        m[name]=entry["sha"];seen.add(name)
    require(len(seen)==27 and len(m)==61051 and git_tree_digest(m)==CURRENT_NORMALIZED_TREE,"current_tree_object_pin")
    return {"prior_entries":61024,"current_entries":61051,"added_outside_scope":27,
            "current_tree":CURRENT_NORMALIZED_TREE,"delta_main":DELTA_MAIN,"current_main":CURRENT_MAIN,
            "current_ledger_blob":CURRENT_LEDGER_BLOB,"latest_ledger_status":"held_unreadable_full_ledger",
            "status":"exact_tree_recovered_from_prior_tree_and_new_blob_pins"}


def verify_scope(root):
    require(not set(SCOPE).intersection(set(p.SCOPE)|set(prior.SCOPE)|set(h.SCOPE)|set(scope04.SCOPE)|set(scope05.SCOPE)|set(scope06.SCOPE)|set(scope07.SCOPE)|set(scope08.SCOPE)|set(scope09.SCOPE)),"prior_scope_overlap")
    require(len(SCOPE)==len(SELECTED)==2 and sum(x[2] for x in SCOPE.values())==DENOM
            and {x[1] for x in SCOPE.values()}==set(SELECTED),"scope_denominator")
    require(h.pin(Path(p.__file__).read_bytes())["git_blob"]==prior.PREDECESSOR_BLOB
            and h.pin(Path(prior.__file__).read_bytes())["git_blob"]==PRIOR_CODE_BLOB
            and h.pin(Path(scope04.__file__).read_bytes())["git_blob"]==SCOPE04_CODE_BLOB
            and h.pin(Path(scope05.__file__).read_bytes())["git_blob"]==SCOPE05_CODE_BLOB
            and h.pin(Path(scope06.__file__).read_bytes())["git_blob"]==SCOPE06_CODE_BLOB
            and h.pin(Path(scope07.__file__).read_bytes())["git_blob"]==SCOPE07_CODE_BLOB
            and h.pin(Path(scope08.__file__).read_bytes())["git_blob"]==SCOPE08_CODE_BLOB
            and h.pin(Path(scope09.__file__).read_bytes())["git_blob"]==SCOPE09_CODE_BLOB,"predecessor_pins")
    ledger_bytes=(root/"current-ledger.gz").read_bytes()
    pin=h.pin(ledger_bytes)
    require(pin["git_blob"]==LEDGER_BLOB and pin["sha256"]==LEDGER_SHA,"updated_ledger_pin")
    ledger=json.loads(gzip.decompress(ledger_bytes))
    context={a:r for a,r in ledger.items() if r.get("cik") in {"0000355437"} and r.get("form","").startswith("NPORT")
             and h.PERIOD<=r.get("filing_date","")<=h.CUTOFF}
    require(len(context)==CONTEXT_DENOM and set(SCOPE)<=set(context),"registrant_context_denominator")
    n=h.checked_tree(root/"normalized-funds-tree.json",NORMALIZED_TREE)
    for a,r in sorted(context.items()):
        path=a+".json.gz";src=root/path if (root/path).exists() else root/"context"/path
        require(r["status"]=="archived" and r["normalized_files"]==["history/normalized/funds/"+path],"context_cache_missing")
        h.exact_blob(src,n[path])
    delta=reconcile_normalized_delta(root,n)
    t=h.checked_tree(root/"funds-tree.json",FUND_TREE)
    for sid,sha in SELECTED.items():
        name=sid+"-"+h.PERIOD+".json"
        require(name in t and t[name]["sha"]==sha,"selected_tree_pin")
        h.exact_blob(root/name,t[name])
    return delta


pilot_review_cursor=scope06.pilot_review_cursor


def prepare(root,shards,output):
    delta=verify_scope(root)
    overrides={"MAIN":MAIN,"LEDGER_BLOB":LEDGER_BLOB,"LEDGER_SHA":LEDGER_SHA,"NORMALIZED_TREE":NORMALIZED_TREE,"FUND_TREE":FUND_TREE}
    originals={name:getattr(h,name) for name in overrides}
    original_scope=p.SCOPE
    original_census=h.context_census
    try:
        for name,value in overrides.items():setattr(h,name,value)
        p.SCOPE=SCOPE
        h.context_census=partitioned_context
        receipt=p.prepare(root,shards,output)
    finally:
        p.SCOPE=original_scope
        h.context_census=original_census
        for name,value in originals.items():setattr(h,name,value)
    require(receipt["main_revision"]==MAIN and receipt["normalization_tree"]==NORMALIZED_TREE and receipt["selected_fund_tree"]==FUND_TREE
            and receipt["totals"]["source_rows"]==DENOM and receipt["scope_filing_denominator"]==2
            and receipt["context_filing_denominator"]==CONTEXT_DENOM and receipt["canonical_admitted"]==0,"receipt_scope")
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
    scope={"scope_version":"10","context_partitions":[100,3],"current_source_main":CURRENT_MAIN,"source_main":MAIN,"current_normalized_delta_reconciliation":delta,"current_ledger_amendment_refresh":"held_pending_full_current_ledger_readback","new_ledger":{"git_blob":LEDGER_BLOB,"sha256":LEDGER_SHA},
           "normalized_tree":NORMALIZED_TREE,"prior_scope03_blob":PRIOR_CODE_BLOB,"prior_scope04_blob":SCOPE04_CODE_BLOB,"prior_scope05_blob":SCOPE05_CODE_BLOB,"prior_scope06_blob":SCOPE06_CODE_BLOB,"prior_scope07_blob":SCOPE07_CODE_BLOB,"prior_scope08_blob":SCOPE08_CODE_BLOB,"prior_scope09_blob":SCOPE09_CODE_BLOB,"selected_fund_tree":FUND_TREE,
           "lease_comments":[8136679556,8136679823],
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
