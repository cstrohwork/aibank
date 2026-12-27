#!/usr/bin/env python3
"""Private retained N-PORT handoff for the Dec 26 19:20 ET archive checkpoint.
No network, database, canonical admission or production writes.
Uses prior accelerator's raw witness and tree/partition helpers unchanged.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import gzip
import json
import os
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from prepare_ownership_march_raw_witness import DATES, enc, git, h, originals, position, prepare
from prepare_ownership_retained_fund_shard import accession_digest, cohort, partition, read_ledger, verify_tree

MAIN = "496b619cd33d8ead1df2dfe5f4581dcae606562a"
PRIOR = "87c67271636754592f8a09a823a5e75915f61ff1"
LEDGER = "99d3ce88b74fba4684318ad5df735fd51ca873b0"
LEDGER_SHA = "dcac0a4f7c8293b7fdb8bb90c3c84c7a10239a2db0f87b1fa1772f5d580113c0"
PRIOR_LEDGER = "79b6c1437ba3578cc71103d4c84fe8e63418389b"
PRIOR_SHA = "ea7a5e4824d2bd7caa1f3cbbe413f8b6c0da6195e532345c87bc056e7cb7ac4d"
FUND_TREE = "93c6f5cc3709425bb3f78498abda89eeaa5f51d6"
SHARD = "d3aa3092ce4ff7015939bd002665d94684843f8f045d12872db2c15b46dd8cd1"
COHORT = "326b73c9869055ca1f40b25d0a11e19e06c7e65f3cc4129f057e4cf3bc12bf8f"
SOURCE_PATH = "CapitalSignal/data/history/normalized/funds"
DEPENDENCY = "ef74b8d6c5108dc27aa8f9f36d794cfe6142260b"

def filing_holds(filings, rows):
    """Keep valid contradictory identifiers and competing original scope as entire-filing holds."""
    holds = defaultdict(set)
    groups = defaultdict(list)
    for a, f in filings.items():
        if f["disposition"] == "held":
            holds[a].add("source_scope:" + f["reason"])
        if f.get("reporter_id") and f.get("portfolio_date"):
            groups[(f["reporter_id"],f["portfolio_date"])].append(a)
    for r in rows:
        if "cusip_isin_conflict" in r["holds"]:
            holds[r["accession"]].add("whole_filing_valid_cusip_isin_conflict")
    for group in groups.values():
        if len(group)>1:
            for a in group: holds[a].add("competing_original_same_reporter_portfolio")
    return {a:sorted(v) for a,v in sorted(holds.items())}

def dispositions(filings, rows, expected):
    """Every source ordinal gets its own disposition; missing source scope is explicit."""
    holds = filing_holds(filings,rows)
    seen = set()
    counts = Counter()
    reasons = Counter()
    ledger = []
    period = Counter()
    for r in rows:
        a = r["accession"]
        key = (a,r["ordinal"])
        if a not in expected or not 1<=r["ordinal"]<=expected[a] or key in seen:
            raise ValueError("row_ordinal_denominator")
        seen.add(key)
        row_holds = sorted(set(r["holds"]+holds.get(a,[])))
        status = "held" if row_holds else "source_witness_candidate"
        counts[status]+=1
        reasons.update(row_holds)
        period[(r.get("portfolio_date") or "unverified",status)]+=1
        ledger.append({"accession":a,"ordinal":r["ordinal"],"portfolio_date":r.get("portfolio_date"),
                       "disposition":status,"reasons":row_holds,"canonical_eligible":False})
    for a,f in sorted(filings.items()):
        missing = expected[a]-sum(1 for i in range(1,expected[a]+1) if (a,i) in seen)
        if missing:
            if f["disposition"]!="held":raise ValueError("unexpected_missing_source_rows")
            for i in range(1,expected[a]+1):
                if (a,i) in seen:continue
                status="held_unmaterialized_source_scope"
                counts[status]+=1
                reasons.update(holds[a])
                period[("unverified",status)]+=1
                ledger.append({"accession":a,"ordinal":i,"portfolio_date":None,
                               "disposition":status,"reasons":holds[a],"canonical_eligible":False})
    if len(ledger)!=sum(expected.values()) or sum(counts.values())!=len(ledger):
        raise ValueError("row_ledger_not_reconciled")
    return sorted(ledger,key=lambda r:(r["accession"],r["ordinal"])),counts,reasons,holds,period

def scope_witnesses(root,records,filings):
    """Do not discard exact source rows solely because holder identity is unresolved.
    Reopen source independently; never claim raw/cache ordinal match after count/date disagreement.
    """
    summaries=[]; rows=[]
    with tarfile.open(root/(SHARD+".tar"),"r:") as tar:
        members=Counter(m.name for m in tar.getmembers())
        for a,f in sorted(filings.items()):
            if f["disposition"]!="held":continue
            r=records[a]; m=tar.getmember(r["raw_file"])
            if not m.isfile() or members[m.name]!=1 or m.size!=r["archive_bytes"]:
                raise ValueError("scope_member_pin")
            compressed=tar.extractfile(m).read()
            raw=gzip.decompress(compressed)
            if h(raw)!=r["sha256"] or len(raw)!=r["raw_bytes"]:raise ValueError("scope_original_pin")
            summary={"accession":a,"reason":f["reason"],"source_sha256":h(raw),"compressed_member_sha256":h(compressed)}
            try:meta,ps=originals(raw,r)
            except (ValueError,ET.ParseError,InvalidOperation,OverflowError):
                summary["source_reparse"]="held_unverified";summaries.append(summary);continue
            summary.update(meta,source_position_count=len(ps))
            d=json.loads(gzip.decompress((root/"fund"/(a+".json.gz")).read_bytes()),parse_float=Decimal)
            if len(ps)!=len(d["holdings"]) or (meta["portfolio_date"],meta["public_filing_date"])!=(d["report_date"],d["filing_date"]):
                summary["source_reparse"]="raw_cache_scope_not_comparable";summaries.append(summary);continue
            summary["source_reparse"]="exact_date_and_ordinal_count_held"
            for i,(p,c) in enumerate(zip(ps,d["holdings"]),1):
                try:item,why=position(p,c,"fund")
                except (ValueError,InvalidOperation,OverflowError) as e:
                    item={};why=["unresolved_row:"+str(e)]
                item.update(accession=a,ordinal=i,portfolio_date=meta["portfolio_date"],
                    public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],
                    knowledge_date=meta["knowledge_date"],reporter_id_candidate=None,
                    first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,
                    holds=[f["reason"],*why])
                if meta["portfolio_date"] not in DATES:item["holds"].append("outside_priority_portfolio")
                rows.append(item)
            summaries.append(summary)
    return summaries,rows

def assemble(root,out):
    current=read_ledger(root/"after.gz",LEDGER_SHA,LEDGER)
    prior=read_ledger(root/"before.gz",PRIOR_SHA,PRIOR_LEDGER)
    records=cohort(current,prior,SHARD)
    if len(records)!=298 or accession_digest(records)!=COHORT:raise ValueError("cohort_pin")
    delta={a:r for a,r in current.items() if r.get("status")=="archived" and prior.get(a,{}).get("status")!="archived"}
    if set(records)!={a for a,r in delta.items() if r["form"]=="NPORT-P"} or len(delta)!=302:
        raise ValueError("checkpoint_delta_pin")
    tree=verify_tree(json.loads((root/"fund-tree.json").read_bytes()),FUND_TREE)
    ordered=sorted(records,key=lambda a:(records[a]["raw_bytes"],a))
    expected={}; pins={}
    for a in ordered:
        p=root/"fund"/(a+".json.gz"); b=p.read_bytes();e=tree[p.name]
        if git(b)!=e["sha"] or len(b)!=e["size"]:raise ValueError("normalized_blob_pin")
        expected[a]=len(json.loads(gzip.decompress(b))["holdings"])
        pins[a]={"path":f"{SOURCE_PATH}/{p.name}","sha":e["sha"],"size":len(b),"sha256":h(b)}
    groups=partition(ordered,expected,max_rows=60000,max_files=114)
    with TemporaryDirectory(dir=out.parent) as td:
        stage=Path(td)/"stage";stage.mkdir()
        filings={}; rows=[]; totals=Counter(); receipts=[]
        for i,g in enumerate(groups,1):
            dest=stage/f"batch-{i:02d}"
            pin_bytes=enc({"ledger_git_blob":LEDGER,"ledger_sha256":LEDGER_SHA,"records":[pins[a] for a in g]})
            with TemporaryDirectory(dir=td) as wd:
                src=Path(wd);(src/"fund").mkdir()
                for a in g:os.link(root/"fund"/(a+".json.gz"),src/"fund"/(a+".json.gz"))
                os.link(root/"after.gz",src/"ledger.json.gz")
                os.link(root/(SHARD+".tar"),src/(SHARD+".tar"))
                (src/"pins.json").write_bytes(pin_bytes)
                receipt=prepare(src,dest,h(pin_bytes))
            (dest/"pins.json").write_bytes(pin_bytes)
            f=json.loads((dest/"filings.json").read_bytes())
            if set(f)!=set(g) or set(f)&set(filings):raise ValueError("batch_filing_denominator")
            filings.update(f);totals.update(receipt["row_counts"])
            with gzip.open(dest/"rows.jsonl.gz","rt") as s:rows.extend(json.loads(l) for l in s)
            receipts.append({"batch":dest.name,"filings":len(g),"cached_rows":sum(expected[a] for a in g),
                             "accession_set_sha256":accession_digest(g),"receipt_sha256":h((dest/"receipt.json").read_bytes())})
        if set(filings)!=set(records) or totals["input_cache_rows"]!=sum(expected.values()):
            raise ValueError("aggregate_filing_denominator")
        scope_summary,scope_rows=scope_witnesses(root,records,filings)
        all_rows=rows+scope_rows
        ledger,counts,reasons,whole_holds,period=dispositions(filings,all_rows,expected)
        (stage/"scope-witnesses.json").write_bytes(enc(scope_summary))
        (stage/"scope-rows.jsonl.gz").write_bytes(gzip.compress(b"".join(enc(x) for x in scope_rows),mtime=0))
        (stage/"filings.json").write_bytes(enc(filings))
        (stage/"cohort-pins.json").write_bytes(enc({"records":[pins[a] for a in ordered]}))
        (stage/"row-dispositions.jsonl.gz").write_bytes(gzip.compress(b"".join(enc(x) for x in ledger),mtime=0))
        (stage/"whole-filing-holds.json").write_bytes(enc(whole_holds))
        (stage/"excluded-threshold-filings.json").write_bytes(enc({a:{"form":r["form"],"reason":"not_NPORT_P","status":"outside_lease"} for a,r in sorted(delta.items()) if a not in records}))
        date_witnesses={a:x for a,x in filings.items() if x.get("knowledge_date")}
        date_witnesses.update({x["accession"]:x for x in scope_summary if x.get("knowledge_date")})
        accepted_days=Counter("same" if x["accepted_at"][:10]==x["public_filing_date"] else "different" for x in date_witnesses.values())
        knowledge_days=Counter("same" if x["knowledge_date"]==x["public_filing_date"] else "later" for x in date_witnesses.values())
        code_by_cusip={"037833100":"AAPL","67066G104":"NVDA","49271V100":"KDP","78409V104":"SPGI"}
        keyed={(x["accession"],x["ordinal"]):x for x in ledger}
        issuer_counts=Counter((code_by_cusip[x["cusip_reported"]],keyed[x["accession"],x["ordinal"]]["disposition"])
                             for x in all_rows if x.get("cusip_reported") in code_by_cusip)
        receipt={"status":"private_noncanonical_source_witness","source_commit":MAIN,"prior_commit":PRIOR,
            "ledger_git_blob":LEDGER,"ledger_sha256":LEDGER_SHA,"prior_ledger_git_blob":PRIOR_LEDGER,"prior_ledger_sha256":PRIOR_SHA,
            "fund_tree":FUND_TREE,"source_shard_sha256":SHARD,"source_shard_url":records[ordered[0]]["release_asset_url"],
            "cohort_sha256":COHORT,"dependency_commit":DEPENDENCY,"checkpoint_delta":len(delta),
            "selected_original_filings":len(records),"excluded_threshold_filings":len(delta)-len(records),
            "prior_archived_overlap":0,"prior_deferred":sum(prior.get(a,{}).get("status")=="deferred" for a in records),
            "total_cache_rows":sum(expected.values()),"materialized_ordinals":len(all_rows),"scope_supplemental_rows":len(scope_rows),
            "raw_witness_counts":dict(totals),"effective_dispositions":dict(counts),"hold_reason_occurrences":dict(reasons),
            "whole_filing_holds":len(whole_holds),"whole_filing_hold_reason_counts":dict(Counter(y for x in whole_holds.values() for y in x)),
            "period_dispositions":[{"portfolio_date":k[0],"disposition":k[1],"rows":v} for k,v in sorted(period.items())],
            "period_filings":dict(Counter((date_witnesses.get(a,{}).get("portfolio_date") or "unverified") for a in filings)),
            "acceptance_ny_vs_official_day":dict(accepted_days),"knowledge_vs_official_day":dict(knowledge_days),
            "literal_issuer_cusip_observations":[{"ticker_for_test":k[0],"disposition":k[1],"rows":v} for k,v in sorted(issuer_counts.items())],
            "batch_receipts":receipts,"canonical_admitted_rows":0,
            "limitations":["all original NPORT-P source filings; no position-specific initial, latest change, effective or trade date inferred",
              "cohort-local competing original check only; external lineage, canonical security/holder identity and overlap remain held",
              "source candidate is not eligible for canonical admission; #75 owns independent release review"]}
        receipt["payloads"]={str(p.relative_to(stage)):h(p.read_bytes()) for p in sorted(stage.rglob("*")) if p.is_file()}
        (stage/"receipt.json").write_bytes(enc(receipt))
        if out.exists():
            if not out.is_dir() or {str(p.relative_to(out)):h(p.read_bytes()) for p in out.rglob("*") if p.is_file()}!={str(p.relative_to(stage)):h(p.read_bytes()) for p in stage.rglob("*") if p.is_file()}:
                raise ValueError("immutable_output_conflict")
        else:stage.rename(out)
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args();print(json.dumps(assemble(args.input,args.output),indent=2,sort_keys=True))
