#!/usr/bin/env python3
"""Bounded, isolated public SEC gap acquisition and admission.

Only catalogue accessions absent from the latest shared archive are requested.
No shared archive state is written. The portable receipt and gzip originals retain
the exact source hashes; future candidate runs restore them before attempting gaps.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import threading
import time
import tempfile
import urllib.error
import urllib.request

import sec_history

MAX_FILES=50
MAX_TOTAL_BYTES=128_000_000
MAX_RAW_BYTES=256_000_000
MAX_HEADER=1_000_000
MAX_BUNDLE_BYTES=MAX_TOTAL_BYTES+2_000_000
RECEIPT="gap-receipt.json"


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def source_identity(accession, record):
    cik=str(record["cik"]).zfill(10)
    if not re.fullmatch(r"\d{10}",cik) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",accession):
        raise ValueError("invalid SEC accession/CIK")
    if record["form"] not in ("N-PX","N-PX/A") or not re.fullmatch(r"2026-\d\d-\d\d",record["filing_date"]):
        raise ValueError("outside calendar-2026 N-PX scope")
    expected=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}.txt"
    if record["source"] != expected:
        raise ValueError("not exact public SEC catalogue original URL")
    return (cik,record["form"],record["filing_date"],expected)


def verify_original(path, accession, record, expected=None):
    cik,form,date,_=source_identity(accession,record)
    digest=hashlib.sha256()
    header=bytearray()
    count=0
    with gzip.open(path,"rb") as f:
        while chunk:=f.read(1024*1024):
            count+=len(chunk)
            if count>MAX_RAW_BYTES:
                raise ValueError("gap original exceeds raw byte cap")
            digest.update(chunk)
            if len(header)<MAX_HEADER:
                header.extend(chunk[:MAX_HEADER-len(header)])
    start=header.find(b"<SEC-HEADER>")
    end=header.find(b"</SEC-HEADER>")
    if not header.startswith(b"<SEC-DOCUMENT>") or start<0 or end<=start:
        raise ValueError("gap original missing complete SEC header")
    header=header[start:end]
    def field(name):
        vals=re.findall(rb"(?m)^[ \t]*"+name+rb":[ \t]*([^\r\n]+)",header)
        return [v.strip().decode("ascii") for v in vals]
    if (field(b"ACCESSION NUMBER")!=[accession] or field(b"CONFORMED SUBMISSION TYPE")!=[form]
        or field(b"FILED AS OF DATE")!=[date.replace("-","")]
        or field(b"CENTRAL INDEX KEY")!=[cik]):
        raise ValueError("SEC header accession, form, filed date or filer CIK conflicts with catalogue")
    result={"sha256":digest.hexdigest(),"raw_bytes":count,"archive_bytes":path.stat().st_size,
            "gzip_sha256":sha(path)}
    if expected is not None and any(result[k]!=expected.get(k) for k in result):
        raise ValueError("isolated gap original size or hash conflicts with receipt")
    return result


def apply_overlay(entries, directory):
    """Prefer shared archive; fail closed on conflicting bytes; verify every gap receipt."""
    directory=Path(directory)
    receipt=json.loads((directory/RECEIPT).read_text())
    if receipt["schema"]!=1 or len(receipt["captured"])>MAX_FILES:
        raise ValueError("invalid bounded gap receipt")
    admitted=0
    for accession,record in receipt["captured"].items():
        current=entries.get(accession)
        if current is None or source_identity(accession,current)!=source_identity(accession,record):
            raise ValueError("isolated gap source identity no longer agrees with catalogue: "+accession)
        path=directory/(accession+".txt.gz")
        verify_original(path,accession,record,record)
        if current["status"]=="archived":
            if current["sha256"]!=record["sha256"]:
                raise ValueError("shared/isolated original digest conflict: "+accession)
            continue
        entries[accession]=dict(current,status="archived",sha256=record["sha256"],
                                raw_file=str(path.resolve()),isolated_gap=True)
        admitted+=1
    return admitted


def restore(bundle,directory):
    directory.mkdir(parents=True,exist_ok=True)
    if bundle.stat().st_size>MAX_BUNDLE_BYTES:
        raise ValueError("isolated gap bundle exceeds byte cap")
    with tarfile.open(bundle,"r:") as tar:
        seen=set()
        total=0
        for member in tar:
            if (not member.isfile() or member.name in seen or
                not (member.name==RECEIPT or re.fullmatch(r"\d{10}-\d{2}-\d{6}\.txt\.gz",member.name))):
                raise ValueError("unexpected member in isolated gap bundle")
            total+=member.size
            if total>MAX_BUNDLE_BYTES or len(seen)>MAX_FILES:
                raise ValueError("isolated gap bundle exceeds member/byte cap")
            seen.add(member.name)
            with tar.extractfile(member) as src,(directory/member.name).open("xb") as dst:
                shutil.copyfileobj(src,dst,1024*1024)
    if RECEIPT not in seen:
        raise ValueError("isolated gap bundle lacks receipt")


def pack(directory,bundle,receipt):
    with tarfile.open(bundle,"w") as tar:
        for name in [RECEIPT]+[a+".txt.gz" for a in sorted(receipt["captured"])]:
            tar.add(directory/name,arcname=name,recursive=False)
    if bundle.stat().st_size>MAX_BUNDLE_BYTES:
        raise ValueError("isolated gap bundle exceeds byte cap")


def acquire(entries,directory,archive_commit,latest_commit,seconds,max_files,max_bytes):
    """Require the supplied archive pin to remain main before each new SEC request."""
    directory.mkdir(parents=True,exist_ok=True)
    receipt_path=directory/RECEIPT
    prior=json.loads(receipt_path.read_text()) if receipt_path.exists() else {"schema":1,"captured":{},"errors":{}}
    # Preserve a prior raw acquisition, even when a later shared snapshot contains it.
    apply_overlay(dict(entries),directory) if receipt_path.exists() else None
    receipt=dict(prior,archive_commit=archive_commit,errors=dict(prior["errors"]))
    deadline=time.monotonic()+seconds
    stop=threading.Event()
    total=sum(r["archive_bytes"] for r in receipt["captured"].values())
    written=0
    candidates=sorted((a,r) for a,r in entries.items() if r["status"]!="archived" and a not in receipt["captured"])
    receipt["missing_before_acquisition"]=len(candidates)
    receipt["deferred_reason"]=None
    for accession,record in candidates:
        if len(receipt["captured"])>=max_files or total>=max_bytes or time.monotonic()+60>=deadline:
            receipt["deferred_reason"]="bounded acquisition budget"
            break
        try:
            head=latest_commit()
        except (OSError,subprocess.SubprocessError,ValueError):
            receipt["deferred_reason"]="unable to verify current main; no new acquisition"
            break
        if head!=archive_commit:
            receipt["deferred_reason"]="main advanced; do not acquire from stale archive snapshot"
            break
        path=directory/(accession+".txt.gz")
        try:
            source_identity(accession,record)
            # SEC client applies throttling and stops on restricted/access-limit responses.
            observed=sec_history.archive_submission(record["source"],path,max_bytes-total,
                    raw_limit=MAX_RAW_BYTES,deadline=deadline,stop_event=stop)
            verified=verify_original(path,accession,record)
            if any(observed[k]!=verified[k] for k in observed):
                raise ValueError("download and independent original digest disagree")
            receipt["captured"][accession]=dict(record,**verified,acquired_at=sec_history.dt.datetime.now(sec_history.dt.timezone.utc).isoformat())
            total+=verified["archive_bytes"]
            written+=1
            receipt["errors"].pop(accession,None)
        except Exception as exc:
            path.unlink(missing_ok=True)
            receipt["errors"][accession]={"error":str(exc)[:400],"type":type(exc).__name__}
            if stop.is_set() or isinstance(exc,urllib.error.HTTPError) and exc.code in (403,429):
                receipt["deferred_reason"]="SEC access or transient service hold; no further requests"
                break
        finally:
            receipt_path.write_text(json.dumps(receipt,indent=2)+"\n")
    receipt["new_captures"]=written
    receipt["retained_captures"]=len(receipt["captured"])
    receipt["remaining_missing"]=sum(r["status"]!="archived" and a not in receipt["captured"] for a,r in entries.items())
    receipt_path.write_text(json.dumps(receipt,indent=2)+"\n")
    return receipt


def main():
    from npx_partitioned_candidate import load_inventory,inventory_fingerprint
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive-root",type=Path,required=True)
    p.add_argument("--archive-commit",required=True)
    p.add_argument("--repo",required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--prior-bundle",type=Path)
    p.add_argument("--seconds",type=int,default=900)
    p.add_argument("--max-files",type=int,default=MAX_FILES)
    p.add_argument("--max-bytes",type=int,default=MAX_TOTAL_BYTES)
    a=p.parse_args()
    if not 0<a.max_files<=MAX_FILES or not 0<a.max_bytes<=MAX_TOTAL_BYTES or not 60<a.seconds<=1200:
        p.error("invalid public intake bounds")
    if a.prior_bundle:
        restore(a.prior_bundle,a.out)
    entries=load_inventory(a.archive_root)
    pinned_fingerprint=inventory_fingerprint(entries)
    equivalent_main_heads=[]
    cached_head=None
    cached_result=None
    def current_main():
        nonlocal cached_head,cached_result
        head=subprocess.check_output(["gh","api",f"repos/{a.repo}/commits/main","--jq",".sha"],text=True).strip()
        if head==a.archive_commit:
            return a.archive_commit
        if head==cached_head:
            return cached_result
        if not re.fullmatch(r"[0-9a-f]{40}",head) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",a.repo):
            raise ValueError("invalid repository or main commit identity")
        # Other workers may advance main for unrelated datasets. Recheck the exact
        # N-PX admissions rather than treating an unrelated commit as a source change.
        with tempfile.TemporaryDirectory(prefix="npx-gap-guard-") as temp:
            root=Path(temp)
            files=["archive_state.json.gz"]+[f"catalogue/2026Q{q}.json.gz" for q in range(1,5)]
            for name in files:
                target=root/"history"/name
                target.parent.mkdir(parents=True,exist_ok=True)
                url=f"https://raw.githubusercontent.com/{a.repo}/{head}/CapitalSignal/data/history/{name}"
                size=0
                with urllib.request.urlopen(url,timeout=30) as response,target.open("wb") as output:
                    while chunk:=response.read(1024*1024):
                        size+=len(chunk)
                        if size>64_000_000:
                            raise ValueError("shared metadata exceeds bounded guard")
                        output.write(chunk)
            latest=load_inventory(root)
        cached_head=head
        cached_result=a.archive_commit if inventory_fingerprint(latest)==pinned_fingerprint else head
        if cached_result==a.archive_commit:
            equivalent_main_heads.append(head)
        return cached_result
    receipt=acquire(entries,a.out,a.archive_commit,current_main,a.seconds,a.max_files,a.max_bytes)
    receipt["equivalent_main_heads"]=equivalent_main_heads
    (a.out/RECEIPT).write_text(json.dumps(receipt,indent=2)+"\n")
    apply_overlay(dict(entries),a.out)
    pack(a.out,a.bundle,receipt)
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("captured","errors")},indent=2))


if __name__=="__main__":
    main()
