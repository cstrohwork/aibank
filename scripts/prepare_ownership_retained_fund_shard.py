#!/usr/bin/env python3
"""Private immutable handoff of the disjoint March-fund retained source shard.
Reuses prior raw witness parser; does not admit, merge, serve or fetch anything.
The exact pins are specific to the owner-authorized Dec 26 cohort.
"""
import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import tarfile
from xml.etree import ElementTree as ET
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory
from prepare_ownership_march_raw_witness import prepare, git, h, enc, DATES, originals, direct, local, lei_valid, position

MAIN="ef1ed31f4a6caa44feaa2e950f522c4e1a38f5e3"
PRIOR="26e7a89e58c29613ddc80aae32e8f33d9c45e788"
LEDGER="79b6c1437ba3578cc71103d4c84fe8e63418389b"
LEDGER_SHA="ea7a5e4824d2bd7caa1f3cbbe413f8b6c0da6195e532345c87bc056e7cb7ac4d"
PRIOR_LEDGER="432847e6161cea27759b4d08f530f3811f658f29"
PRIOR_SHA="655f4171af84f91911484eda7def571105f8836e36b0762337c50736631f0f67"
FUND_TREE="ab7fd5913ac1fa6dcafb455a5a0baf27a79f9678"
SHARD="5d0b1c17634e229cb90e638c1858f3ebb25e16afcf5f80cd549e958693a43318"
COHORT="be0794286f427c42fa9b0f5bdd0284f2b90fe6f0de18317c672cc5b82ea0d170"
FIRST="b2d985362c46b515949a683cfc23001a475ab56345c3389b51e696cdd7d50b6b"
PATH="CapitalSignal/data/history/normalized/funds"

def accession_digest(records):
    return h(("".join(a+"\n" for a in sorted(records))).encode())

def verify_tree(doc,pin):
    entries=doc["tree"]
    if doc["sha"]!=pin or doc.get("truncated") is not False:
        raise ValueError("tree_pin_or_truncated")
    if len(entries)!=len({e["path"] for e in entries}):
        raise ValueError("tree_duplicate_path")
    data=[]
    for e in sorted(entries,key=lambda e:e["path"]):
        path=e["path"]
        if e["mode"]!="100644" or e["type"]!="blob" or not re.fullmatch(r"[^/\x00]+",path) or not re.fullmatch(r"[0-9a-f]{40}",e["sha"]):
            raise ValueError("unexpected_tree_entry")
        data.append(b"100644 "+path.encode()+b"\0"+bytes.fromhex(e["sha"]))
    b=b"".join(data)
    if hashlib.sha1(f"tree {len(b)}\0".encode()+b).hexdigest()!=pin:
        raise ValueError("tree_content_pin")
    return {e["path"]:e for e in entries}

def cohort(current,prior,shard=SHARD):
    selected={}
    for accession,r in current.items():
        if r.get("release_asset_sha256")!=shard or r.get("form")!="NPORT-P":
            continue
        if accession!=r["accession"] or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",accession):
            raise ValueError("source_accession_key")
        if r["status"]!="archived" or r.get("normalized_files")!=[f"history/normalized/funds/{accession}.json.gz"]:
            raise ValueError("source_normalized_pointer")
        if prior.get(accession,{}).get("status")=="archived":
            raise ValueError("prior_archived_overlap")
        selected[accession]=r
    return selected

def partition(records,counts,max_rows=60000,max_files=114):
    """Independent bounded processing; no dropped or duplicated keys."""
    groups=[];current=[];total=0
    for a in records:
        n=counts[a]
        if n<0 or n>max_rows:raise ValueError("single_filing_row_bound")
        if current and (len(current)>=max_files or total+n>max_rows):
            groups.append(current);current=[];total=0
        current.append(a);total+=n
    if current:groups.append(current)
    return groups

def duplicate_originals(filings):
    groups=collections.defaultdict(list)
    for a,r in filings.items():
        if r.get("disposition")=="source_witness_only":
            groups[(r["reporter_id"],r["portfolio_date"])].append(a)
    return [{"reporter_id_candidate":k[0],"portfolio_date":k[1],"accessions":sorted(v),
             "disposition":"hold_competing_originals_no_selection"} for k,v in sorted(groups.items()) if len(v)>1]

def punctuation_key(name):
    return "".join(c for c in name.casefold() if c.isalnum())

def scope_variant(reg,series,reg_lei,series_lei,series_id,cache_reg):
    # Reported same legal-entity identifier supports a review candidate only.
    # Do not synthesize an SEC series ID or promote any row.
    return (not series_id and lei_valid(reg_lei) and reg_lei==series_lei and
            bool(punctuation_key(reg)) and punctuation_key(reg)==punctuation_key(series)==punctuation_key(cache_reg))

def held_scope_witness(root,records,filings):
    summaries=[]; rows=[]
    with tarfile.open(root/(SHARD+".tar"),"r:") as tar:
        members=collections.Counter(m.name for m in tar.getmembers())
        for a,held in sorted(filings.items()):
            if held.get("reason")!="cached_fund_scope_conflict":continue
            r=records[a]; member=tar.getmember(r["raw_file"])
            if not member.isfile() or members[member.name]!=1 or member.size!=r["archive_bytes"]:
                raise ValueError("scope_member_pin")
            compressed=tar.extractfile(member).read()
            raw=gzip.decompress(compressed)
            meta,ps=originals(raw,r)
            cached=json.loads(gzip.decompress((root/"fund"/(a+".json.gz")).read_bytes()),parse_float=Decimal)
            if (cached["report_date"],cached["filing_date"])!=(meta["portfolio_date"],meta["public_filing_date"]) or len(ps)!=len(cached["holdings"]) or cached.get("registrant_cik")!=r["cik"]:
                raise ValueError("scope_cache_source_conflict")
            primary=[]
            for doc in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.I|re.S):
                block=doc.group(1)
                if re.search(rb"<TYPE>\s*NPORT-P(?:\s|<)",block,re.I):
                    xml=re.search(rb"<XML>\s*(.*?)\s*</XML>",block,re.I|re.S)
                    if xml:primary.append(ET.fromstring(xml.group(1)))
            gens=[x for p in primary for x in p.iter() if local(x)=="geninfo"]
            if len(gens)!=1:raise ValueError("scope_geninfo")
            g=gens[0]
            reg=direct(g,"regname"); series=direct(g,"seriesname"); rl=direct(g,"reglei"); sl=direct(g,"serieslei"); sid=direct(g,"seriesid")
            variant=scope_variant(reg,series,rl,sl,sid,cached.get("registrant_name") or "")
            summaries.append({"accession":a,"portfolio_date":meta["portfolio_date"],"official_filing_date":meta["public_filing_date"],
                "accepted_at":meta["accepted_at"],"source_sha256":r["sha256"],"compressed_member_sha256":h(compressed),
                "registrant_name_reported":reg,"series_name_reported":series,"registrant_lei_reported":rl,"series_lei_reported":sl,
                "series_id_reported":sid or None,"cached_registrant_name":cached.get("registrant_name"),
                "candidate_same_reported_lei_punctuation_variant":variant,"row_count":len(ps),
                "disposition":"held_scope_review_not_canonical"})
            for i,(p,c) in enumerate(zip(ps,cached["holdings"]),1):
                try:item,reasons=position(p,c,"fund")
                except (ValueError,InvalidOperation,OverflowError) as e:item={};reasons=["unresolved_row:"+str(e)]
                item.update(accession=a,ordinal=i,portfolio_date=meta["portfolio_date"],public_filing_date=meta["public_filing_date"],
                    accepted_at=meta["accepted_at"],reporter_id_candidate=None,first_public_disclosure=None,
                    latest_position_specific_update=None,effective_date=None,trade_date=None,
                    holds=["cached_fund_scope_conflict",*reasons],same_reported_lei_punctuation_variant=variant)
                rows.append(item)
    return summaries,rows

def read_ledger(path,sha,blob):
    data=path.read_bytes()
    if h(data)!=sha or git(data)!=blob:raise ValueError("ledger_pin")
    return json.loads(gzip.decompress(data))

def assemble(root,out):
    current=read_ledger(root/"ledger.json.gz",LEDGER_SHA,LEDGER)
    prior=read_ledger(root/"prior-ledger.json.gz",PRIOR_SHA,PRIOR_LEDGER)
    records=cohort(current,prior)
    if len(records)!=218 or accession_digest(records)!=COHORT:raise ValueError("cohort_pin")
    tree=verify_tree(json.loads((root/"fund-tree.json").read_bytes()),FUND_TREE)
    ordered=sorted(records,key=lambda a:(records[a]["raw_bytes"],a))
    if accession_digest(ordered[:114])!=FIRST:raise ValueError("initial_cohort_pin")
    counts={};pins={};prior_deferred=0
    for a in ordered:
        prior_deferred+=int(prior.get(a,{}).get("status")=="deferred")
        p=root/"fund"/(a+".json.gz"); b=p.read_bytes(); e=tree[p.name]
        if git(b)!=e["sha"] or len(b)!=e["size"]:raise ValueError("normalized_blob_pin")
        d=json.loads(gzip.decompress(b));counts[a]=len(d["holdings"])
        pins[a]={"path":f"{PATH}/{p.name}","sha":e["sha"],"size":len(b),"sha256":h(b)}
    groups=partition(ordered,counts)
    if sum(map(len,groups))!=len(records):raise ValueError("partition_denominator")
    with TemporaryDirectory(dir=out.parent) as td:
        stage=Path(td)/"stage";stage.mkdir(); all_filings={}; all_counts=collections.Counter()
        period_counts=collections.Counter();row_reasons=collections.Counter();receipts=[];ordinal_seen=set(); total_rows=0
        for i,g in enumerate(groups,1):
            name=f"batch-{i:02d}";dest=stage/name;pin_bytes=enc({
              "ledger_git_blob":LEDGER,"ledger_sha256":LEDGER_SHA,"records":[pins[a] for a in g]})
            with TemporaryDirectory(dir=td) as wd:
                src=Path(wd);(src/"fund").mkdir()
                for a in g:os.link(root/"fund"/(a+".json.gz"),src/"fund"/(a+".json.gz"))
                for f in ("ledger.json.gz",SHARD+".tar"):os.link(root/f,src/f)
                (src/"pins.json").write_bytes(pin_bytes)
                r=prepare(src,dest,h(pin_bytes))
            (dest/"pins.json").write_bytes(pin_bytes)
            rows=0
            for line in gzip.open(dest/"rows.jsonl.gz","rt"):
                x=json.loads(line);key=(x["accession"],x["ordinal"])
                if key in ordinal_seen or key[0] not in g:raise ValueError("duplicate_or_foreign_ordinal")
                ordinal_seen.add(key);rows+=1
                period_counts[(x["portfolio_date"],"held" if x["holds"] else "source_witness_candidate")]+=1
                row_reasons.update(x["holds"])
            f=json.loads((dest/"filings.json").read_bytes())
            if set(f)!=set(g) or set(f)&set(all_filings):raise ValueError("batch_filing_denominator")
            all_filings.update(f); all_counts.update(r["row_counts"]); total_rows+=rows
            receipts.append({"batch":name,"accession_set_sha256":accession_digest(g),"filings":len(g),
              "cached_rows":sum(counts[a] for a in g),"witness_rows":rows,
              "pins_sha256":h(pin_bytes),"receipt_sha256":h((dest/"receipt.json").read_bytes())})
        if len(all_filings)!=len(records) or sum(counts.values())!=all_counts["input_cache_rows"] or total_rows!=len(ordinal_seen):
            raise ValueError("aggregate_denominator")
        dup=duplicate_originals(all_filings)
        scope_summaries,scope_rows=held_scope_witness(root,records,all_filings)
        scope_keys={(x["accession"],x["ordinal"]) for x in scope_rows}
        if len(scope_keys)!=len(scope_rows) or scope_keys&ordinal_seen:raise ValueError("scope_witness_overlap")
        (stage/"held-scope-witnesses.json").write_bytes(enc(scope_summaries))
        (stage/"held-scope-rows.jsonl.gz").write_bytes(gzip.compress(b"".join(enc(x) for x in scope_rows),mtime=0))
        (stage/"competing-originals.json").write_bytes(enc(dup))
        (stage/"filing-dispositions.json").write_bytes(enc(all_filings))
        (stage/"cohort-pins.json").write_bytes(enc({"records":[pins[a] for a in ordered]}))
        release={"status":"private_source_witness_only_no_canonical_admission","main":MAIN,"prior":PRIOR,
          "ledger_git_blob":LEDGER,"ledger_sha256":LEDGER_SHA,"prior_ledger_git_blob":PRIOR_LEDGER,"prior_ledger_sha256":PRIOR_SHA,
          "source_fund_tree":FUND_TREE,"source_shard_sha256":SHARD,"cohort_sha256":COHORT,
          "source_shard_url":records[ordered[0]]["release_asset_url"],"selected_filings":len(records),
          "prior_archived_overlap":0,"prior_deferred":prior_deferred,
          "counts":dict(all_counts),"materialized_unique_ordinals":total_rows,
          "filing_scope_hold_reasons":dict(collections.Counter(x["reason"] for x in all_filings.values() if x["disposition"]=="held")),
          "period_row_counts":[{"portfolio_date":k[0],"status":k[1],"count":v} for k,v in sorted(period_counts.items())],
          "row_hold_reasons":dict(row_reasons),"supplemental_held_scope_rows":len(scope_rows),"total_distinct_materialized_ordinals":total_rows+len(scope_rows),
          "same_reported_lei_punctuation_variant_filings":sum(x["candidate_same_reported_lei_punctuation_variant"] for x in scope_summaries),
          "competing_original_cohorts":len(dup),
          "competing_original_accessions":sum(len(x["accessions"]) for x in dup),
          "batch_receipts":receipts,"canonical_admissions":0,
          "limitations":["source candidate does not resolve canonical issuer or holder",
            "all rows canonical-held pending #75 full lineage/admission and independent QA",
            "only cohort-local competing-original check, prior external series lineage unknown",
            "all NPORT-P originals, no amendment/add/remove inferred; first public disclosure and latest position-specific update unset",
            "effective and trade dates null; no inferred transaction"]}
        release["payloads"]={str(p.relative_to(stage)):h(p.read_bytes()) for p in sorted(stage.rglob("*")) if p.is_file()}
        (stage/"receipt.json").write_bytes(enc(release))
        if out.exists():
            if not out.is_dir() or {str(p.relative_to(out)):h(p.read_bytes()) for p in out.rglob("*") if p.is_file()}!={str(p.relative_to(stage)):h(p.read_bytes()) for p in stage.rglob("*") if p.is_file()}:
                raise ValueError("immutable_output_conflict")
        else:stage.rename(out)
    return release

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(json.dumps(assemble(a.input,a.output),indent=2,sort_keys=True))
