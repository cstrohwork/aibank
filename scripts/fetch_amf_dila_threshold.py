#!/usr/bin/env python3
"""Serial, checkpointed public OAM/DILA category-023000 batch; #20 only."""
from __future__ import annotations
import argparse
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from stage_amf_dila_threshold import API, source_url, stage

MAX_DOCS = 12
MAX_BYTES = 16 * 1024 * 1024
# A 2026 public technical-transmission window, not portfolio or publication dates.
FILTER = "informationdeposee_inf_stp_pri = '023000' AND uin_dat_amf >= '2026-01-01' AND uin_dat_amf < '2027-01-01'"

def index_url(limit=5, offset=0):
    if not 1 <= limit <= MAX_DOCS or offset < 0 or offset+limit > 10000:
        raise ValueError("invalid bounded query")
    return API+'?'+urllib.parse.urlencode({"where":FILTER,
             "order_by":"uin_dat_amf DESC, uin_idt_uin ASC","limit":limit,
             **({"offset":offset} if offset else {})})

def now(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def atomic(path: Path, raw: bytes):
    t=path.with_suffix(".tmp");t.write_bytes(raw);t.replace(path)

def get(url: str):
    p=urllib.parse.urlparse(url)
    if p.scheme!="https" or p.netloc not in ("www.info-financiere.gouv.fr","fr.ftp.opendatasoft.com") or p.fragment:
        raise ValueError("unapproved host")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    opener=urllib.request.build_opener(NoRedirect())
    request=urllib.request.Request(url,headers={"User-Agent":"CapitalSignal public-source research/1.0 (bounded serial retrieval)"})
    for attempt in range(2):
        try:
            with opener.open(request,timeout=30) as response: raw=response.read(MAX_BYTES+1)
            break
        except urllib.error.HTTPError as e:
            if attempt or e.code not in (429,500,502,503,504): raise
            after=e.headers.get("Retry-After")
            if after and (not after.isdigit() or int(after)>30): raise
            time.sleep(max(2+random.random(),int(after or "0")))
        except (urllib.error.URLError,TimeoutError):
            if attempt: raise
            time.sleep(2+random.random())
    if len(raw)>MAX_BYTES: raise ValueError("source exceeds byte budget")
    return raw

def validate_index(raw,limit):
    d=json.loads(raw)
    rows=d.get("results")
    total=d.get("total_count")
    if not isinstance(total,int) or total<0 or not isinstance(rows,list) or len(rows)>limit or len(rows)>total:
        raise ValueError("invalid API response")
    urls=[source_url(x) for x in rows]
    if len(set(urls))!=len(urls) or len({r["uin_idt_uin"] for r in rows})!=len(rows):
        raise ValueError("duplicate document IDs in response")
    return d

def batch(root:Path,*,limit=5,offset=0):
    query=index_url(limit,offset)
    root.mkdir(parents=True,exist_ok=True)
    index=root/"index.json"
    checkpoint=root/"index-checkpoint.json"
    if index.exists():
        cp=json.loads(checkpoint.read_text());raw=index.read_bytes()
        if cp["query"]!=query or hashlib.sha256(raw).hexdigest()!=cp["sha256"]:
            raise ValueError("index checkpoint mismatch")
    else:
        raw=get(query);validate_index(raw,limit)
        cp={"query":query,"sha256":hashlib.sha256(raw).hexdigest(),"retrieved_at":now()}
        atomic(index,raw);atomic(checkpoint,json.dumps(cp).encode())
    d=validate_index(raw,limit)
    receipt={"source":API,"index_sha256":cp["sha256"],"index_retrieved_at":cp["retrieved_at"],
        "query":query,"source_category_document_denominator":d["total_count"],
        "denominator_basis":"API total_count for category 023000 in 2026 technical transmission window at retrieval; not unique notices, issuers, equity or market coverage",
        "offset":offset,"limit":limit,"canonical_merge_performed":False,"results":[]}
    if not d["results"]: raise ValueError("no source documents in bounded selection")
    for row in d["results"]:
        key=row["uin_idt_uin"];u=source_url(row)
        result={"source_record_id":key,"source_url":u}
        try:
            check=root/(key+".json")
            if check.exists():
                doc=json.loads(check.read_text())
                pdf=root/(key+"-"+doc["sha256"]+".pdf")
                if hashlib.sha256(pdf.read_bytes()).hexdigest()!=doc["sha256"]: raise ValueError("PDF checkpoint checksum mismatch")
            else:
                time.sleep(1)
                data=get(u)
                if not data.startswith(b"%PDF-"): raise ValueError("not a PDF")
                digest=hashlib.sha256(data).hexdigest()
                pdf=root/(key+"-"+digest+".pdf");atomic(pdf,data)
                doc={"sha256":digest,"retrieved_at":now()};atomic(check,json.dumps(doc).encode())
            dest=stage(pdf,root/"staged",row,doc["retrieved_at"],cp["sha256"])
            manifest=json.loads((dest/"manifest.json").read_text())
            for name,info in manifest["files"].items():
                b=(dest/name).read_bytes()
                if hashlib.sha256(b).hexdigest()!=info["sha256"] or len(b)!=info["bytes"]:
                    raise ValueError("staged digest/size mismatch")
                if info["rows"] is not None and len(b.splitlines())!=info["rows"]:
                    raise ValueError("staged row count mismatch")
            sd=json.loads((dest/"source_documents.jsonl").read_text())
            if sd["source_index_sha256"]!=cp["sha256"] or sd["source_record_id"]!=key:
                raise ValueError("stage metadata lineage mismatch")
            result.update(doc,status="staged",counts=manifest["counts"],
                manifest_sha256=hashlib.sha256((dest/"manifest.json").read_bytes()).hexdigest(),
                notice_number=sd["amf_notice_number"],notice_document_date=sd["amf_notice_document_date"])
        except Exception as e: result.update(status="failed",error=type(e).__name__+": "+str(e))
        receipt["results"].append(result)
        atomic(root/"receipt.json",(json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode())
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("--limit",type=int,default=5);p.add_argument("--offset",type=int,default=0)
    a=p.parse_args();r=batch(a.root,limit=a.limit,offset=a.offset)
    print(json.dumps(r,sort_keys=True));raise SystemExit(0 if all(x["status"]=="staged" for x in r["results"]) else 2)
