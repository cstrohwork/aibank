#!/usr/bin/env python3
"""Six disjoint retained Oct31 N-PORT originals, private per-filing handoffs.

No acquisition, storage/database writes or canonical admission. Explicitly
distinguish raw/normalized conservation from a selected snapshot and fail the
whole filing closed on material source/identity contradictions. Missing
selected snapshots are source-only holds, not generated selected views.
"""
import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
from xml.etree import ElementTree as ET

import prepare_ownership_current_october_fund_handoff as h
from prepare_ownership_march_raw_witness import git, h as sha256, number

SCOPE = {
    "0001410368-26-136722": ("0000351601", "S000037466", 515),
    "0001410368-26-136723": ("0000351601", "S000045902", 754),
    "0001410368-26-136724": ("0000351601", "S000001571", 772),
    "0001410368-26-136731": ("0000351601", "S000001570", 384),
    "0000035402-26-008296": ("0000754510", "S000007196", 94),
    "0000035402-26-008422": ("0000754510", "S000015587", 237),
}
CODE_PINS = {
    "prepare_ownership_current_october_fund_handoff.py": "013c918351273fbc8d64aea5d1570c3c5ca52065",
    "prepare_ownership_march_raw_witness.py": "409f71b4b74059a6dd49e96700feffa69851b464",
}
LEAD_CONFLICT_GATE = "de8f6e7c6f1ef191705ac355069e2e73dae0e3c5"
require = h.require


def apply_filing_gate(rows, accession, snapshot_state, lineage_ok):
    """Conserve each ordinal; record source-ready vs actual selected view."""
    require(rows and all(r["accession"] == accession for r in rows), "mixed_filing_scope")
    require([r["source_row"] for r in rows] == list(range(1, len(rows)+1)), "ordinal_scope")
    h.classify_duplicates(rows)
    fatal = sorted({reason for row in rows for reason in row["holds"]
                    if reason.startswith("row_rejected:")
                    or reason.startswith("cache_") and reason.endswith("_mismatch")
                    or reason in ("cusip_isin_conflict", "multiple_source_isins", "native_currency_cache_conflict",
                                  "cache_rounded_source_amount")})
    global_holds = []
    if fatal:
        global_holds.append("whole_filing_source_identity_or_cache_conflict")
    if not lineage_ok:
        global_holds.append("whole_filing_retained_lineage_unverified")
    if snapshot_state != "exact_current_selected_snapshot":
        global_holds.append(snapshot_state)
    source_potential = 0
    for r in rows:
        r["source_ready_before_selected_view"] = not r["holds"] and not fatal and lineage_ok
        source_potential += r["source_ready_before_selected_view"]
        r["holds"] = sorted(set(r["holds"] + global_holds))
    h.classify_duplicates(rows)
    return {"source_ready_before_selected_view": source_potential,
            "whole_filing_hold_reasons": global_holds, "fatal_source_reasons": fatal}


def source_snapshot(root, tree, sid, normalized, primary_url):
    roster = sorted(k for k in tree if k.startswith(sid+"-") and k.endswith(".json"))
    latest = sid+"-"+h.PERIOD+".json"
    if latest not in tree:
        # Exact Git tree absence, not a failed lookup or an invented selected view.
        require(not (root/latest).exists(), "unexpected_unpinned_selected_snapshot")
        return "selected_current_snapshot_missing", roster, None, 0
    if not roster or roster[-1] != latest:
        return "selected_current_snapshot_superseded", roster, None, 0
    b = h.exact_blob(root/latest, tree[latest])
    try:
        n = h.snapshot_correspondence(h.json_value(b), normalized, primary_url)
    except ValueError:
        return "selected_current_snapshot_mismatch", roster, h.pin(b), 0
    return "exact_current_selected_snapshot", roster, h.pin(b), n


def prepare(root, shards, output):
    require(not output.exists() or not any(output.iterdir()), "output_must_be_empty")
    output.mkdir(parents=True, exist_ok=True)
    code = {p: h.pin((Path(__file__).parent/p).read_bytes()) for p in CODE_PINS}
    require(all(code[p]["git_blob"] == x for p,x in CODE_PINS.items()), "helper_pin")
    lb = (root/"current-ledger.gz").read_bytes()
    require(git(lb)==h.LEDGER_BLOB and sha256(lb)==h.LEDGER_SHA, "ledger_pin")
    ledger = json.loads(gzip.decompress(lb))
    nt = h.checked_tree(root/"normalized-funds-tree.json", h.NORMALIZED_TREE)
    ft = h.checked_tree(root/"funds-tree.json", h.FUND_TREE)
    old_scope = h.SCOPE
    try:
        h.SCOPE = SCOPE
        context = h.context_census(root, ledger, nt)
    finally:
        h.SCOPE = old_scope
    mb = (root/"market-manifest.json").read_bytes()
    require(git(mb)==h.MARKET_MANIFEST_BLOB, "market_manifest_pin")
    market = json.loads(mb); cb=(root/"catalog.json.gz").read_bytes()
    desc=market["assets"]["catalog.json.gz"]
    require(sha256(cb)==desc["sha256"] and len(cb)==desc["bytes"], "market_catalog_pin")
    cat=json.loads(gzip.decompress(cb))
    require(len(cat)==desc["rows"], "market_catalog_count")
    catalog={x[1]:x for x in cat if x[0]=="security"}
    require(len(catalog)==sum(x[0]=="security" for x in cat)
            and all(catalog[k][-1]==v for k,v in h.PILOTS.items()), "catalog_scope")
    ctxpin=h.write_jsonl(output/"context_census.jsonl.gz",context)
    summary=[]; totals=Counter(); allreasons=Counter(); pilots=Counter()
    for a,(cik,sid,n) in sorted(SCOPE.items()):
        r=ledger[a]
        require(r["cik"]==cik and r["form"]=="NPORT-P" and r["status"]=="archived","target_ledger_scope")
        name=a+".json.gz"; b=h.exact_blob(root/name,nt[name]); d=h.json_value(gzip.decompress(b))
        require(d["accession"]==a and d["series_id"]==d["fund_id"]==sid and d["identity_basis"]=="sec_series_id"
                and d["reported_position_count"]==len(d["holdings"])==n and d["report_date"]==h.PERIOD
                and d["source"]==r["source"]==f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{a}.txt","target_cache_scope")
        asset=shards/(r["release_asset_sha256"]+".tar")
        require(asset.stat().st_size<=160_000_000,"shard_bound")
        with asset.open("rb") as f:require(hashlib.file_digest(f,"sha256").hexdigest()==r["release_asset_sha256"],"shard_sha")
        with tarfile.open(asset,"r:") as tar:
            mm=[m for m in tar.getmembers() if m.name==r["raw_file"]]
            require(len(mm)==1 and mm[0].isfile() and mm[0].size==r["archive_bytes"],"member_scope")
            member=tar.extractfile(mm[0]).read()
        with gzip.GzipFile(fileobj=io.BytesIO(member)) as f:raw=f.read(r["raw_bytes"]+1)
        require(len(raw)==r["raw_bytes"] and sha256(raw)==r["sha256"],"raw_submission_pin")
        meta,nodes=h.xml_fund(raw,r)
        require(meta["series_id"]==sid and meta["portfolio_date"]==d["report_date"]
                and meta["public_filing_date"]==d["filing_date"] and len(nodes)==n
                and number(meta["total_assets_reported_usd"])==number(d["total_assets_reported"]),"raw_cache_fund_identity")
        ss,roster,sp,sn=source_snapshot(root,ft,sid,d,meta["primary_xml_source_url"])
        lok,lreason=h.verify_lineage(context,sid,a,cik)
        meta.update(normalized=h.pin(b),source_position_count=n,selected_snapshot_state=ss,
                    snapshot=sp,snapshot_rows_exact=sn,series_snapshot_roster=roster,
                    lineage_ok=lok,lineage_hold_reason=lreason)
        rows=[];rejected=[]
        for ordinal,(node,cr) in enumerate(zip(nodes,d["holdings"]),1):
            try:v=h.project_position(node,cr,catalog,meta,ordinal,lok)
            except (ValueError,InvalidOperation,ArithmeticError) as exc:
                v={"accession":a,"source_row":ordinal,"reporter_id":meta["reporter_id"],
                   "security_id_candidate":None,"public_filing_date":meta["public_filing_date"],
                   "source_row_xml_sha256":sha256(ET.tostring(node)),"holds":["row_rejected:"+str(exc)],
                   "separately_sourced_effective_date":None,"trade_date":None}
                rejected.append({"accession":a,"source_row":ordinal,"reason":str(exc)})
            rows.append(v)
        gate=apply_filing_gate(rows,a,ss,lok)
        issuer,reporter=h.reciprocal(rows,{a:meta})
        count=Counter(x["candidate_status"] for x in rows)
        reasons=Counter(v for x in rows for v in x["holds"])
        require(len(rows)==n and len(issuer)==len(reporter)==count["source_witnessed_admission_candidate"],"scope_conservation")
        require(all(x.get("trade_date") is None and x.get("separately_sourced_effective_date") is None for x in rows),"no_inferred_dates")
        out=output/a;out.mkdir()
        (out/"raw_submission.txt.gz").write_bytes(member)
        (out/"normalized.json.gz").write_bytes(b)
        if sp is not None:(out/"selected_snapshot.json").write_bytes((root/(sid+"-"+h.PERIOD+".json")).read_bytes())
        pins={k:h.write_jsonl(out/k,v) for k,v in {
            "source_rows.jsonl.gz":rows,"issuer_candidates.jsonl.gz":issuer,
            "reporter_candidates.jsonl.gz":reporter,"filing_witness.jsonl.gz":[meta],
            "rejected_rows.jsonl.gz":rejected}.items()}
        for k in ("raw_submission.txt.gz","normalized.json.gz","selected_snapshot.json"):
            if (out/k).exists():pins[k]=h.pin((out/k).read_bytes())
        z={"accession":a,"series_id":sid,"registrant_cik":cik,"portfolio_date":h.PERIOD,
           "public_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],
           "source_rows":n,"snapshot_exact_ordinals":sn,"selected_snapshot_state":ss,
           "lineage_ok":lok,"source_row_rejects":len(rejected),"counts":dict(count),
           "hold_reasons_nonexclusive":dict(reasons),**gate,
           "currency_witnesses":sum(bool(x.get("conditional_currency_recovered")) for x in rows),
           "isin_witnesses":sum(bool(x.get("isin_attribute_recovery")) for x in rows),
           "us_reported_investment_country_candidates":sum(not x["holds"] and x.get("source_reported_investment_country")=="US" for x in rows),
           "pilot_candidates":dict(Counter(h.PILOTS[x["security_id"]] for x in issuer if x["security_id"] in h.PILOTS)),
           "series_share_classes":len(meta["series_share_class_ids"]),
           "raw_tar_sha256":r["release_asset_sha256"],"raw_member":r["raw_file"],"raw_sha256":r["sha256"],
           "output_pins":pins,"canonical_admitted":0}
        (out/"receipt.json").write_bytes(h.stable(z)+b"\n")
        summary.append({**z,"receipt_pin":h.pin((out/"receipt.json").read_bytes())})
        totals.update(source_rows=n,snapshot_exact_ordinals=sn,source_ready_before_selected_view=gate["source_ready_before_selected_view"],
                      candidates=count["source_witnessed_admission_candidate"],held=count["held"],rejected_source_rows=len(rejected),
                      currency_witnesses=z["currency_witnesses"],isin_witnesses=z["isin_witnesses"],
                      us_reported_investment_country_candidates=z["us_reported_investment_country_candidates"])
        allreasons.update(reasons);pilots.update(z["pilot_candidates"])
    require(totals["source_rows"]==sum(v[2] for v in SCOPE.values())==totals["candidates"]+totals["held"],"batch_conservation")
    receipt={"status":"private_per_filing_source_witnessed_candidates_not_canonical","main_revision":h.MAIN,"portfolio_date":h.PERIOD,
             "ledger":h.pin(lb),"normalization_tree":h.NORMALIZED_TREE,"selected_fund_tree":h.FUND_TREE,
             "market_manifest":h.pin(mb),"market_catalog":h.pin(cb),"market_security_count":len(catalog),
             "lead_whole_filing_conflict_gate":LEAD_CONFLICT_GATE,"existing_helper_pins":code,
             "scope_filing_denominator":len(SCOPE),"context_filing_denominator":len(context),"context_census":ctxpin,
             "totals":dict(totals),"hold_reasons_nonexclusive":dict(allreasons),"pilot_candidates":dict(pilots),
             "filings":summary,"canonical_admitted":0,"approved_market_denominator":None,
             "limitations":["Exact current retained original/normalized per-filing witness only; missing selected snapshot is explicitly held, not invented.",
                            "Source ready before selected view is not admissible or canonical. Source rows may include non-equity and non-US reported investment country.",
                            "Private staging retains actual per-filing scoped original disclosure date; no trade/effective inference; no class or parent duplication."]}
    (output/"receipt.json").write_bytes(h.stable(receipt)+b"\n")
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True);p.add_argument("--shards",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();v=prepare(a.input,a.shards,a.output)
    print(json.dumps({k:v[k] for k in ("totals","hold_reasons_nonexclusive","pilot_candidates")},sort_keys=True))


if __name__=="__main__":main()
