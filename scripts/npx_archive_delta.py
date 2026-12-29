#!/usr/bin/env python3
"""N-PX calendar archive incremental reconciliation (read-only; never admits).

Bind exact current/previous archive Git bytes and immutable retained filing ledger.
New sources are archive-index-only pending verified raw/SQL review. Never silently
treat them as notices, zero votes, reconciliation failures or annual coverage.
Emit a separate source inventory sidecar; do not rewrite the frozen candidate.
"""
import argparse
import collections
import datetime
import gzip
import hashlib
import json
import pathlib
import re
import sqlite3

def digest(b): return hashlib.sha256(b).hexdigest()
def git_blob(b): return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()
def canonical(x): return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()

def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result

def exact_archive(path, expected):
    raw = pathlib.Path(path).read_bytes()
    if git_blob(raw) != expected:
        raise ValueError("archive Git pin mismatch")
    records = json.loads(gzip.decompress(raw), object_pairs_hook=unique_pairs)
    if not isinstance(records, dict):
        raise ValueError("unexpected archive shape")
    return records, {"git_blob": expected, "bytes": len(raw), "sha256": digest(raw), "all_archive_index_records": len(records)}

def filter_calendar(records, year):
    result = {}
    for key, row in records.items():
        if row.get("form") not in ("N-PX", "N-PX/A"):
            continue
        d = row.get("filing_date")
        if not isinstance(d, str):
            raise ValueError(f"missing N-PX filing date: {key}")
        try:
            dt = datetime.date.fromisoformat(d)
        except ValueError:
            raise ValueError(f"invalid N-PX filing date: {key}") from None
        if dt.isoformat() != d:
            raise ValueError(f"noncanonical N-PX filing date: {key}")
        if dt.year != year:
            continue
        if key != row.get("accession") or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", key):
            raise ValueError(f"invalid accession identity: {key}")
        if not re.fullmatch(r"\d{10}", row.get("cik", "")) or not re.fullmatch(r"[0-9a-f]{64}", row.get("sha256", "")):
            raise ValueError(f"invalid source identity: {key}")
        source = f"https://www.sec.gov/Archives/edgar/data/{int(row['cik'])}/{key}.txt"
        if row.get("source") != source or row.get("status") != "archived":
            raise ValueError(f"unverified archive index identity: {key}")
        result[key] = row
    return result

def source_tuple(row):
    return (row["accession"], "cik:"+row["cik"], row["form"], row["filing_date"], row["source"], row["sha256"])

def ledger_tuple(row):
    return tuple(row[k] for k in ("accession","reporting_investor_id","form","filing_date","source_url","source_raw_sha256"))

def quarter_counts(rows):
    counts = collections.Counter((f"Q{(int(r['filing_date'][5:7])-1)//3+1}", r["form"]) for r in rows)
    return {q: {f: counts[q,f] for f in ("N-PX","N-PX/A")} for q in ("Q1","Q2","Q3","Q4")}

def reconcile(old, new, ledger, year=2026):
    prior, current = filter_calendar(old, year), filter_calendar(new, year)
    indexed = {}
    for r in ledger:
        k = r["accession"]
        if k in indexed:
            raise ValueError(f"duplicate retained ledger accession: {k}")
        indexed[k] = r
    missing = sorted(prior.keys()-current.keys())
    changed = sorted(k for k in prior.keys() & current.keys() if prior[k] != current[k])
    if missing or changed:
        raise ValueError(f"prior archive lineage differs: removed={missing!r} changed={changed!r}")
    for k, r in prior.items():
        if k not in indexed or source_tuple(r) != ledger_tuple(indexed[k]):
            raise ValueError(f"predecessor source tuple mismatch: {k}")
    # Additions already present as isolated acquisitions are overlap, not new records.
    added = sorted(current.keys()-prior.keys())
    overlap = []
    pending = []
    for k in added:
        r = current[k]
        if k in indexed:
            if source_tuple(r) != ledger_tuple(indexed[k]):
                raise ValueError(f"new shared/isolated source tuple conflict: {k}")
            overlap.append(k)
            continue
        if not isinstance(r.get("raw_bytes"), int) or r["raw_bytes"] <= 0 or not re.fullmatch(r"[0-9a-f]{64}", r.get("release_asset_sha256","")):
            raise ValueError(f"missing retained raw or release pin: {k}")
        asset = r.get("release_asset_url", "")
        if not re.fullmatch(r"https://github\.com/cstrohwork/aibank/releases/download/[^/]+/sec-[0-9a-f]{24}\.tar", asset):
            raise ValueError(f"unexpected retained asset URL: {k}")
        if not asset.endswith("sec-"+r["release_asset_sha256"][:24]+".tar"):
            raise ValueError(f"retained asset URL/digest mismatch: {k}")
        pending.append({"accession":k,"reporting_investor_id":"cik:"+r["cik"],"filing_date":r["filing_date"],"form":r["form"],"source":r,"source_record_sha256":digest(canonical(r)),"coverage_state":"archive_index_only_raw_unverified","report_period":None,"report_type":None,"parse_state":None,"source_error":None,"as_filed_proposals":None,"annual_proposals":None,"eligible_shares":None,"non_voted_shares":None,"annual_admission":False})
    affected = {r["reporting_investor_id"] for r in pending}
    impact = {}
    for cik in sorted(affected):
        previous = [r for r in ledger if r["reporting_investor_id"] == cik]
        impact[cik] = {
            "prior_ledger_accessions":len(previous),
            "prior_loaded_filings_notices":sum(r["parse_state"] is not None for r in previous),
            "prior_held_source_errors":sum(r["source_error"] is not None for r in previous),
            "prior_as_filed_proposals":sum(r["as_filed_proposals"] or 0 for r in previous),
            "prior_annual_gated_proposals":sum(r["annual_proposals"] or 0 for r in previous),
            "new_raw_unverified":sum(r["reporting_investor_id"] == cik for r in pending),
            "candidate_accessions":sorted(r["accession"] for r in previous),
            "requires_recompute_filer_wide_gate_before_promotion":True,
        }
    loaded = sum(r["parse_state"] is not None for r in ledger)
    held = sum(r["source_error"] is not None for r in ledger)
    return {"calendar_year":year,"prior_shared":len(prior),"current_shared":len(current),"unchanged_shared":len(prior),"removed":[],"changed":[],"new_shared_accessions":added,"new_shared_previously_isolated_overlap":overlap,"new_archive_only":pending,"affected_filers":impact,
            "prior_shared_quarter_form":quarter_counts(prior.values()),"current_shared_quarter_form":quarter_counts(current.values()),"current_known_quarter_form":quarter_counts(list(ledger)+pending),
            "retained_candidate":{"known":len(ledger),"loaded_filings_notices":loaded,"held_source_errors":held,"as_filed_proposals":sum(r["as_filed_proposals"] or 0 for r in ledger),"annual_gated_proposals":sum(r["annual_proposals"] or 0 for r in ledger)},
            "current_known_inventory":len(ledger)+len(pending),"current_isolated_only":len(indexed.keys()-current.keys()),"current_unloaded_inventory":len(ledger)+len(pending)-loaded,"new_archive_only_count":len(pending),
            "new_annual_admissions":0,"new_canonical_admissions":0,"production_serving_verified":False,"final_calendar_cutoff_reconciled":False}

def write_sql(path, receipt):
    if path.exists():
        raise FileExistsError(path)
    with sqlite3.connect(path) as con:
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript("""
          CREATE TABLE pending_archive_only(
           accession TEXT PRIMARY KEY, filer TEXT NOT NULL, filing_date TEXT NOT NULL,
           form TEXT NOT NULL CHECK(form IN ('N-PX','N-PX/A')),
           source_url TEXT NOT NULL, raw_sha256 TEXT NOT NULL, raw_bytes INTEGER NOT NULL,
           asset_url TEXT NOT NULL, asset_sha256 TEXT NOT NULL,
           record_sha256 TEXT NOT NULL, source_record TEXT NOT NULL,
           report_period TEXT CHECK(report_period IS NULL), parse_state TEXT CHECK(parse_state IS NULL),
           as_filed_proposals INTEGER CHECK(as_filed_proposals IS NULL),
           annual_proposals INTEGER CHECK(annual_proposals IS NULL),
           annual_admission INTEGER NOT NULL CHECK(annual_admission=0));
          CREATE INDEX pending_by_filer_date ON pending_archive_only(filer,filing_date);
          CREATE TABLE affected_filer(filer TEXT PRIMARY KEY, details_json TEXT NOT NULL);
          CREATE TABLE provenance(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        for r in receipt["new_archive_only"]:
            s=r["source"]
            con.execute("INSERT INTO pending_archive_only VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (r["accession"],r["reporting_investor_id"],r["filing_date"],r["form"],s["source"],s["sha256"],s["raw_bytes"],s["release_asset_url"],s["release_asset_sha256"],r["source_record_sha256"],canonical(s).decode(),None,None,None,None,0))
        for k,v in receipt["affected_filers"].items():
            con.execute("INSERT INTO affected_filer VALUES(?,?)",(k,canonical(v).decode()))
        for k in ("previous_archive","current_archive","ledger_sha256","main_commit"):
            con.execute("INSERT INTO provenance VALUES(?,?)",(k,canonical(receipt[k]).decode()))
    # Independently reopen immutable, read every serialized source tuple, and reject any inferred field.
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) as con:
        assert con.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
        actual=con.execute("SELECT * FROM pending_archive_only ORDER BY accession").fetchall()
        expected=sorted(receipt["new_archive_only"],key=lambda r:r["accession"])
        assert len(actual)==len(expected)
        for a,r in zip(actual,expected):
            s=r["source"]
            assert a==(r["accession"],r["reporting_investor_id"],r["filing_date"],r["form"],s["source"],s["sha256"],s["raw_bytes"],s["release_asset_url"],s["release_asset_sha256"],r["source_record_sha256"],canonical(s).decode(),None,None,None,None,0)
        assert dict(con.execute("SELECT filer, details_json FROM affected_filer"))=={k:canonical(v).decode() for k,v in receipt["affected_filers"].items()}
        assert dict(con.execute("SELECT key, value FROM provenance"))=={k:canonical(receipt[k]).decode() for k in ("previous_archive","current_archive","ledger_sha256","main_commit")}
    return {"bytes":path.stat().st_size,"sha256":digest(path.read_bytes()),"rows":len(expected),"integrity_check":"ok","foreign_key_check":[],"exact_source_tuple_readback":True,"no_admissions":True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("old","new","old-pin","new-pin","ledger","ledger-pin","main-commit","receipt","sql"):
        p.add_argument("--"+k,required=True)
    args=p.parse_args()
    if not __debug__:
        raise RuntimeError("integrity assertions must remain enabled")
    old,oldp=exact_archive(args.old,args.old_pin);new,newp=exact_archive(args.new,args.new_pin)
    ledger=json.loads(pathlib.Path(args.ledger).read_bytes(),object_pairs_hook=unique_pairs)
    if digest(canonical(ledger)) != args.ledger_pin:
        raise ValueError("immutable ledger SHA mismatch")
    receipt=reconcile(old,new,ledger)
    receipt.update(previous_archive=oldp,current_archive=newp,ledger_sha256=args.ledger_pin,main_commit=args.main_commit)
    output=pathlib.Path(args.receipt)
    if output.exists():
        raise FileExistsError(output)
    receipt["sqlite_readback"]=write_sql(pathlib.Path(args.sql),receipt)
    output.write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps({k:receipt[k] for k in ("prior_shared","current_shared","new_archive_only_count","current_known_inventory","current_unloaded_inventory","retained_candidate","sqlite_readback")},indent=2))

if __name__=="__main__":
    main()
