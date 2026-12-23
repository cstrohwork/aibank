#!/usr/bin/env python3
"""Bounded NZ Super Fund official workbook downloads; no source-wide crawl."""
from __future__ import annotations
import argparse
import json
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime,timezone
from html.parser import HTMLParser
from pathlib import Path
from stage_nzsf_holdings import INDEX, MAX_WORKBOOK_BYTES, StageError, sha256_bytes

HOST="www.nzsuperfund.nz"
SOURCE_PATHS={
    "2025-12-31":"/assets/Disclosures/Portfolio-Disclosures/Portfolio-disclosure-as-at-Dec-2025.xlsx",
    "2026-06-30":"/assets/Publications/Annual-Reports/2026-Annual-Report/Portfolio-disclosure-as-at-Jun-2026.xlsx"}
MAX_INDEX_BYTES=2*1024*1024

def now():return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

class SourceIndex(HTMLParser):
    def __init__(self):super().__init__();self.href=None;self.parts=[];self.uploads={}
    def handle_starttag(self,tag,attrs):
        if tag!="a":return
        attr=dict(attrs)
        self.href=attr.get("href") if "download" in attr and attr.get("href") in SOURCE_PATHS.values() else None
        self.parts=[]
    def handle_data(self,data):
        if self.href:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag!="a" or self.href is None:return
        found=re.findall(r"Uploaded:\s*(\d{1,2} [A-Za-z]+ \d{4})"," ".join(self.parts))
        if len(found)!=1 or self.href in self.uploads:raise StageError("ambiguous index upload date")
        self.uploads[self.href]=datetime.strptime(found[0],"%d %B %Y").date().isoformat()
        self.href=None

def validate_index(raw,descriptors):
    parser=SourceIndex();parser.feed(raw.decode("utf-8"))
    if not 1<=len(descriptors)<=2 or len({d['portfolio_as_of_date'] for d in descriptors})!=len(descriptors):
        raise StageError("invalid batch")
    for d in descriptors:
        path=SOURCE_PATHS.get(d["portfolio_as_of_date"])
        if not path or d["source_url"]!="https://"+HOST+path:
            raise StageError("source URL outside bounded inventory")
        if parser.uploads.get(path)!=d["reported_index_upload_date"]:
            raise StageError("pinned index upload date changed or missing")
    return parser.uploads

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def get(url,max_bytes):
    p=urllib.parse.urlparse(url)
    if (p.scheme,p.netloc)!=( "https",HOST) or p.query or p.fragment or url not in [INDEX]+["https://"+HOST+x for x in SOURCE_PATHS.values()]:
        raise StageError("unapproved source URL")
    opener=urllib.request.build_opener(NoRedirect())
    req=urllib.request.Request(url,headers={"User-Agent":"CapitalSignal public data verification/1.0 (two official files)"})
    for attempt in range(2):
        try:
            with opener.open(req,timeout=30) as resp:raw=resp.read(max_bytes+1)
            break
        except urllib.error.HTTPError as e:
            if attempt or e.code not in (429,500,502,503,504):raise
            after=e.headers.get("Retry-After")
            if after and (not after.isdigit() or int(after)>30):raise
            time.sleep(max(2+random.random(),int(after or "0")))
        except (urllib.error.URLError,TimeoutError):
            if attempt:raise
            time.sleep(2+random.random())
    if not raw or len(raw)>max_bytes:raise StageError("source byte budget")
    return raw

def atomic(p,b):
    tmp=p.with_suffix(p.suffix+".tmp");tmp.write_bytes(b);tmp.replace(p)

def run(root,descriptors_path,verification_path):
    root.mkdir(parents=True,exist_ok=True)
    descriptors=json.loads(descriptors_path.read_text())
    index=root/"index.html"
    if not index.exists():atomic(index,get(INDEX,MAX_INDEX_BYTES))
    raw=index.read_bytes()
    if len(raw)>MAX_INDEX_BYTES:raise StageError("index budget exceeded")
    uploads=validate_index(raw,descriptors)
    results=[]
    for d in descriptors:
        path=root/(d["portfolio_as_of_date"]+".xlsx")
        if not path.exists():
            time.sleep(2)
            b=get(d["source_url"],MAX_WORKBOOK_BYTES)
            # Never overwrite a pinned vintage; a changed workbook is a separate
            # source vintage and must be reviewed before data staging.
            observed=sha256_bytes(b)
            if observed!=d["original_workbook_sha256"]:
                atomic(root/(d["portfolio_as_of_date"]+"-"+observed+".xlsx"),b)
                raise StageError("changed workbook vintage retained in local input only; review required")
            atomic(path,b)
        b=path.read_bytes()
        if sha256_bytes(b)!=d["original_workbook_sha256"] or len(b)!=d["original_workbook_bytes"]:
            raise StageError("pinned source checkpoint digest or length mismatch")
        results.append({"portfolio_as_of_date":d["portfolio_as_of_date"],"source_url":d["source_url"],
                        "original_sha256":sha256_bytes(b),"original_bytes":len(b),
                        "reported_index_upload_date_verified":uploads[SOURCE_PATHS[d["portfolio_as_of_date"]]]})
    result={"source_index_url":INDEX,"verification_index_sha256":sha256_bytes(raw),"verified_at":now(),
            "input_mode":"existing byte-checked checkpoint or bounded public source download",
            "raw_workbooks_not_redistributed":True,"results":results}
    atomic(verification_path,(json.dumps(result,sort_keys=True,indent=2)+"\n").encode())

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);p.add_argument("descriptors",type=Path);p.add_argument("verification",type=Path)
    a=p.parse_args();run(a.root,a.descriptors,a.verification)
