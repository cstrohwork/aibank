"""Read-only year-end boundary audit for #52. Never admits rows or declares close.

Run only on an independently retained final-cutoff candidate source snapshot. The
existing writer grouped live feed discoveries by processing day, not literal
filing date: Q1 2027 can therefore contain calendar-2026 filings. Read the same
commit's 2027Q1 catalogue, if it exists; no new SEC request, no change to a source
file, and no assertion that a missing adjacent file proves absence.
"""
import argparse
import collections
import datetime as dt
import gzip
import hashlib
import io
import json
import re
from pathlib import Path

HEX40=re.compile(r"[0-9a-f]{40}\Z")
HEX64=re.compile(r"[0-9a-f]{64}\Z")
ACC=re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}\Z")
FORMS={"N-PX","N-PX/A"}
END=dt.datetime(2027,1,1,5,tzinfo=dt.timezone.utc)
MAX_GZIP=24_000_000
MAX_JSON=350_000_000
MAX_LEDGER=32_000_000
PATH="CapitalSignal/data/history/catalogue/2027Q1.json.gz"
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def packed(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"duplicate JSON key")
        out[k]=v
    return out
def decode(b):return json.loads(b,object_pairs_hook=unique)
def identity(x):
    return (str(x["cik"]).zfill(10),x["form"],x["filing_date"])
def review(ledger_raw,ledger_sha,adjacent_raw,pin):
    # Caller independently verifies source/tree provenance and ledger pin.
    need(0<len(ledger_raw)<=MAX_LEDGER and HEX64.fullmatch(ledger_sha) and sha(ledger_raw)==ledger_sha,"ledger bytes mismatch")
    ledger=decode(ledger_raw)
    need(ledger.get("schema")=="npx-calendar-cutoff-ledger-v1" and ledger.get("calendar_close_accepted") is False,"unreviewed base ledger schema")
    base=ledger["current_manifest"]; rows=ledger["current_full_ledger"]
    need(HEX40.fullmatch(base["main_commit"]) and isinstance(rows,dict),"base commit/ledger missing")
    need(sha(packed(rows))==ledger["current_summary"]["full_ledger_sha256"],"full ledger hash mismatch")
    need(set(pin)=={"path","main_commit","observed_utc","git_blob","sha256","compressed_bytes"} and pin["path"]==PATH and pin["main_commit"]==base["main_commit"],"adjacent exact same-commit pin required")
    t=dt.datetime.fromisoformat(pin["observed_utc"].replace("Z","+00:00"))
    need(t.tzinfo is not None and t.utcoffset()==dt.timedelta(0),"UTC timestamp required")
    need(t>=dt.datetime.fromisoformat(base["observed_utc"].replace("Z","+00:00")),"adjacent observation predates base")
    need(HEX40.fullmatch(pin["git_blob"]) and HEX64.fullmatch(pin["sha256"]) and type(pin["compressed_bytes"]) is int and 0<len(adjacent_raw)==pin["compressed_bytes"]<=MAX_GZIP and git(adjacent_raw)==pin["git_blob"] and sha(adjacent_raw)==pin["sha256"],"adjacent exact byte pin mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(adjacent_raw)) as f: raw=f.read(MAX_JSON+1)
    need(len(raw)<=MAX_JSON,"adjacent expansion bound")
    source=decode(raw);need(isinstance(source,list),"adjacent catalogue not list")
    found=collections.defaultdict(list);non_target=collections.Counter()
    for x in source:
        need(isinstance(x,dict),"invalid catalogue row")
        if x.get("form") not in FORMS:continue
        date=dt.date.fromisoformat(x["filing_date"])
        need(date.isoformat()==x["filing_date"],"noncanonical filing date")
        if date.year!=2026:
            non_target[str(date.year)]+=1
            continue
        cik=str(x["cik"]);acc=x["accession"]
        need(ACC.fullmatch(acc) and cik.isascii() and cik.isdecimal() and 0<len(cik)<=10 and int(cik)>0,"invalid target identity")
        found[acc].append({"cik":cik.zfill(10),"form":x["form"],"filing_date":x["filing_date"],"source":x.get("source"),"metadata_sha256":sha(packed(x))})
    result={}
    for acc, observed in sorted(found.items()):
        prior=rows.get(acc)
        exacts={identity(x) for x in observed}
        prior_ids={identity(x) for x in (prior["catalogue"]+prior["archive"])} if prior else set()
        reasons=["calendar_2026_filing_in_2027Q1_source_bucket"]
        if len(observed)>1:reasons.append("duplicate_adjacent_source_rows_review")
        if len(exacts)>1 or (prior and exacts!=prior_ids):reasons.append("identity_disagreement_hold")
        if prior is None:reasons.append("new_exact_accession_not_in_2026_retained_ledger_hold")
        else:
            reasons.append("already_observed_do_not_redownload_or_double_count")
            if prior.get("source_pin_in_archive_metadata") is True:reasons.append("existing_archive_metadata_pin_preserved")
        result[acc]={"adjacent_rows":observed,"prior_ledger_status":prior.get("status") if prior else None,"hold_reasons":reasons}
    return {"schema":"npx-adjacent-quarter-audit-v1","base_ledger_sha256":ledger_sha,"base_main_commit":base["main_commit"],"base_observed_known":ledger["current_summary"]["known"],"adjacent_pin":pin,
            "all_adjacent_rows":len(source),"calendar_2026_distinct_adjacent_target_accessions":len(result),"calendar_2026_additional_exact_identity_holds":sum(acc not in rows for acc in result),"already_observed_distinct":sum(acc in rows for acc in result),"other_filing_year_target_rows":dict(sorted(non_target.items())),"adjacent_review_roster_sha256":sha(packed(result)),"adjacent_review_roster":result,
            "observed_at_or_after_calendar_end":t>=END,"actual_sec_requests":0,"canonical_admission":False,"calendar_close_accepted":False,"source_writer_changed":False,"independent_tree_binding_verified_by_code":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger",type=Path,required=True);p.add_argument("--ledger-sha256",required=True)
    p.add_argument("--adjacent",type=Path,required=True);p.add_argument("--adjacent-pin",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    with a.adjacent.open("rb") as f:b=f.read(MAX_GZIP+1)
    with a.ledger.open("rb") as f:ledger=f.read(MAX_LEDGER+1)
    with a.adjacent_pin.open("rb") as f:pin_raw=f.read(4097)
    need(len(pin_raw)<=4096,"adjacent pin bound")
    r=review(ledger,a.ledger_sha256,b,decode(pin_raw))
    with a.out.open("xb") as f:f.write(packed(r)+b"\n")
if __name__=="__main__":main()
