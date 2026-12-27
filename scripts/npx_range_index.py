#!/usr/bin/env python3
"""Hash-pinned, two-level range index for immutable N-PX research packs.

A small root selects one hashed directory bucket; a query reads only that
bucket and the requested page frames. No whole SQLite or whole index download.
Transport is injected and must be a bounded read of an approved immutable asset,
not an arbitrary URL proxy. This is a nonproduction serving primitive.
"""
import argparse
from collections import defaultdict
from datetime import date
import gzip
import hashlib
import io
import json
from pathlib import Path
import re

import npx_range_pack as p
from npx_voting import cusip_id

PAGE_DIRECTORY_CHUNK=500
MAX_ROOT_BYTES=256_000
MAX_BUCKET_RAW_BYTES=4_000_000
MAX_INDEX_PACK_BYTES=64_000_000
MAX_REQUEST_BYTES=24_000_000
MAX_LIMIT=1000
MAX_OFFSET=10000
HEX=re.compile(r"[a-f0-9]{64}")
COVER_KEYS=("archive_inventory","archived","unarchived","filings","proposals","annual_votes","unattempted_archived","held_error_accessions")

def bucket_id(period,key):
    return hashlib.sha256(p.encode([period,key])).hexdigest()[:2]

def checked_int(v,lower,upper):
    if type(v) is not int or not lower<=v<=upper:
        raise ValueError("invalid bounded range descriptor")
    return v

def checkhash(v):
    if not isinstance(v,str) or not HEX.fullmatch(v):
        raise ValueError("invalid digest descriptor")
    return v

def checkpage(page,pack_bytes):
    off=checked_int(page["offset"],0,pack_bytes-1)
    length=checked_int(page["length"],1,min(p.MAX_FRAME_BYTES,pack_bytes-off))
    checkhash(page["sha256"]);checkhash(page["raw_sha256"])
    checked_int(page["rows"],1,p.PAGE_SIZE)
    return off,length

def verify_group(g,pack_bytes):
    if type(g["id"]) is not str or not g["id"] or len(g["id"])>256:
        raise ValueError("invalid index key")
    if g["period"] is not None and date.fromisoformat(g["period"]).isoformat()!=g["period"]:
        raise ValueError("invalid report period")
    count=checked_int(g["count"],1,100_000_000)
    pages=g["pages"]
    if not isinstance(pages,list) or not pages:
        raise ValueError("missing range pages")
    total=0;last=-1
    for i,page in enumerate(pages):
        off,length=checkpage(page,pack_bytes)
        if last!=-1 and off!=last:raise ValueError("noncontiguous group pages")
        if i<len(pages)-1 and page["rows"]!=p.PAGE_SIZE:raise ValueError("short intermediate page")
        last=off+length;total+=page["rows"]
    if total!=count:raise ValueError("group count mismatch")

def build(pack,manifest_path,index,root_path):
    pack,manifest_path,index,root_path=map(Path,(pack,manifest_path,index,root_path))
    if index.exists() or root_path.exists():raise ValueError("output already exists")
    if manifest_path.stat().st_size>p.MAX_INDEX_BYTES+1:raise ValueError("oversized source range manifest")
    m=json.loads(manifest_path.read_text())
    if p.sha(pack)!=m["pack_sha256"] or pack.stat().st_size!=m["pack_bytes"]:
        raise ValueError("pack source hash/size mismatch")
    if m["kind"] not in p.SUPPORTED.get(m["scope"],set()) or m["key_field"]!=p.SCOPES[m["scope"]]:
        raise ValueError("unsupported route")
    if m["page_size"]!=p.PAGE_SIZE or not m["partitions"] or m["partition_count"]!=64:
        raise ValueError("invalid snapshot or page size")
    parts=m["partitions"]
    if parts!=sorted(set(parts)) or set(map(str,parts))!=set(m["reader_pins"]) or set(map(str,parts))!=set(m["coverage_by_partition"]):
        raise ValueError("inconsistent snapshot partition pins")
    for n in parts:checked_int(n,0,63);checkhash(m["reader_pins"][str(n)])
    buckets=defaultdict(list);keys=set();total=last=0
    for g in m["groups"]:
        verify_group(g,m["pack_bytes"]);k=(g["period"],g["id"])
        if k in keys or g["pages"][0]["offset"]!=last:raise ValueError("duplicate key or noncontiguous pack")
        keys.add(k);total+=g["count"];last=g["pages"][-1]["offset"]+g["pages"][-1]["length"]
        buckets[bucket_id(*k)].append(g)
    if total!=m["rows"] or last!=m["pack_bytes"] or len(keys)!=m["group_count"]:
        raise ValueError("global pack coverage mismatch")
    root={k:m[k] for k in ("schema","kind","scope","key_field","page_size","partitions","partition_count","source_commit","archive_commit","reader_pins","coverage_by_partition","pack_sha256","pack_bytes","rows","group_count")}
    root.update({"index_schema":2,"source_manifest_sha256":p.sha(manifest_path),"buckets":{}})
    try:
        with index.open("xb") as out:
            def frame_write(value):
                raw=p.encode(value)
                if len(raw)>MAX_BUCKET_RAW_BYTES:raise ValueError("directory frame exceeds bounded size")
                frame=gzip.compress(raw,compresslevel=6,mtime=0)
                if out.tell()+len(frame)>MAX_INDEX_PACK_BYTES:raise ValueError("directory pack exceeds bounded size")
                result={"offset":out.tell(),"length":len(frame),"sha256":p.digest(frame),"raw_sha256":p.digest(raw)}
                out.write(frame)
                return result
            for bucket,groups in sorted(buckets.items()):
                descriptors=[]
                for g in groups:
                    if len(g["pages"])<=PAGE_DIRECTORY_CHUNK:
                        descriptors.append(g)
                        continue
                    # Keep the full hot key addressable without decompressing
                    # its entire page directory. Each window has its own pin.
                    chunks=[]
                    for start in range(0,len(g["pages"]),PAGE_DIRECTORY_CHUNK):
                        pages=g["pages"][start:start+PAGE_DIRECTORY_CHUNK]
                        chunks.append({**frame_write(pages),"first_page":start,"pages":len(pages)})
                    descriptors.append({k:g[k] for k in ("period","id","count")}|{"page_count":len(g["pages"]),"chunks":chunks})
                root["buckets"][bucket]={**frame_write(descriptors),"groups":len(groups)}
        root["index_bytes"]=index.stat().st_size;root["index_sha256"]=p.sha(index)
        raw=p.encode(root)
        if len(raw)>MAX_ROOT_BYTES:raise ValueError("root exceeds bounded size")
        with root_path.open("xb") as f:f.write(raw+b"\n")
        return root
    except BaseException:
        index.unlink(missing_ok=True);root_path.unlink(missing_ok=True);raise

def root_open(raw,expected_sha):
    if len(raw)>MAX_ROOT_BYTES+1 or p.digest(raw)!=checkhash(expected_sha):
        raise ValueError("root bytes differ from trusted release pin")
    r=json.loads(raw)
    if r["index_schema"] not in (1,2) or r["partition_count"]!=64 or r["page_size"]!=p.PAGE_SIZE:
        raise ValueError("unsupported directory version")
    if r["kind"] not in p.SUPPORTED.get(r["scope"],set()) or r["key_field"]!=p.SCOPES[r["scope"]]:
        raise ValueError("unsupported route")
    if r["partitions"]!=sorted(set(r["partitions"])) or set(map(str,r["partitions"]))!=set(r["coverage_by_partition"]):
        raise ValueError("invalid root coverage")
    checked_int(r["pack_bytes"],0,p.MAX_PACK_BYTES);checked_int(r["index_bytes"],0,MAX_INDEX_PACK_BYTES)
    checkhash(r["index_sha256"]);checkhash(r["pack_sha256"])
    if len(r["buckets"])>256:raise ValueError("too many index buckets")
    return r

def directory_frame(root,b,read_range):
    off=checked_int(b["offset"],0,root["index_bytes"]-1)
    length=checked_int(b["length"],1,min(MAX_BUCKET_RAW_BYTES,root["index_bytes"]-off))
    data=read_range("index",off,length)
    if len(data)!=length or p.digest(data)!=checkhash(b["sha256"]):raise ValueError("index range mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(data),mode="rb") as stream:raw=stream.read(MAX_BUCKET_RAW_BYTES+1)
    if len(raw)>MAX_BUCKET_RAW_BYTES or p.digest(raw)!=checkhash(b["raw_sha256"]):raise ValueError("directory decompression/hash mismatch")
    return json.loads(raw)

def read_bucket(root,period,key,read_range):
    bucket=bucket_id(period,key);b=root["buckets"].get(bucket)
    if b is None:return None
    groups=directory_frame(root,b,read_range)
    if len(groups)!=b["groups"]:raise ValueError("directory bucket group count mismatch")
    seen=set();matched=None
    for g in groups:
        if "chunks" in g:
            if root["index_schema"]!=2 or not isinstance(g["id"],str) or not g["id"] or len(g["id"])>256:raise ValueError("invalid chunked group")
            if g["period"] is not None and date.fromisoformat(g["period"]).isoformat()!=g["period"]:raise ValueError("invalid group period")
            count=checked_int(g["count"],1,100_000_000);n=(count+p.PAGE_SIZE-1)//p.PAGE_SIZE
            if g["page_count"]!=n or n<=PAGE_DIRECTORY_CHUNK:raise ValueError("invalid chunked page count")
            next_page=0
            for chunk in g["chunks"]:
                if chunk["first_page"]!=next_page or chunk["pages"]!=min(PAGE_DIRECTORY_CHUNK,n-next_page):raise ValueError("invalid chunk directory coverage")
                next_page+=chunk["pages"]
                checked_int(chunk["offset"],0,root["index_bytes"]-1)
                checked_int(chunk["length"],1,min(MAX_BUCKET_RAW_BYTES,root["index_bytes"]-chunk["offset"]))
                checkhash(chunk["sha256"]);checkhash(chunk["raw_sha256"])
            if next_page!=n:raise ValueError("incomplete chunk directory")
        else:verify_group(g,root["pack_bytes"])
        ident=(g["period"],g["id"])
        if bucket_id(*ident)!=bucket or ident in seen:raise ValueError("directory key misroute")
        seen.add(ident)
        if ident==(period,key):matched=g
    return matched

def group_pages(root,g,first,last,read_range):
    if "pages" in g:return g["pages"][first:last]
    pages=[]
    for chunk in g["chunks"]:
        start=chunk["first_page"];end=start+chunk["pages"]
        if end<=first or start>=last:continue
        group=directory_frame(root,chunk,read_range)
        if len(group)!=chunk["pages"]:raise ValueError("directory chunk count mismatch")
        prev=None
        for j,page in enumerate(group):
            off,length=checkpage(page,root["pack_bytes"])
            if prev is not None and prev!=off:raise ValueError("noncontiguous chunk pages")
            if page["rows"]!=min(p.PAGE_SIZE,g["count"]-(start+j)*p.PAGE_SIZE):raise ValueError("chunk page row count mismatch")
            prev=off+length
        pages.extend(group[max(first,start)-start:min(last,end)-start])
    if len(pages)!=last-first:raise ValueError("requested directory page missing")
    return pages

def query(root,period,key,read_range,limit=100,offset=0):
    """Exact primary key, bounded pagination. No implicit whole-market queries."""
    checked_int(limit,1,MAX_LIMIT);checked_int(offset,0,MAX_OFFSET)
    if date.fromisoformat(period).isoformat()!=period:raise ValueError("invalid reporting period")
    scope=root["scope"]
    if not isinstance(key,str) or not key or len(key)>256:raise ValueError("invalid key")
    if scope=="security" and (not key.startswith("cusip:") or cusip_id(key[6:])!=key):
        raise ValueError("checksum-valid security required")
    if scope=="investor" and not re.fullmatch(r"cik:\d{10}",key):raise ValueError("exact reporting CIK required")
    req=[int(key[4:])%64] if scope=="investor" else list(range(64))
    parts=[n for n in req if n in root["partitions"]]
    # Count/coverage are exact for released partitions only. An absent key in a
    # partial generation is not a zero-vote claim.
    counts={k:sum(root["coverage_by_partition"][str(n)][k] for n in parts) for k in COVER_KEYS}
    counts["annual_gate_excluded_proposals"]=counts["proposals"]-counts["annual_votes"]
    direction={}
    for n in parts:
        for status,num in root["coverage_by_partition"][str(n)]["vote_metric_coverage"].items():
            direction[status]=direction.get(status,0)+num
    counts["vote_metric_coverage"]=direction
    # Filing ledger includes unknown report periods in exact CIK scope;
    # SQLite sorts NULL periods before known periods. No invented dates.
    periods=(None,period) if root["kind"]=="filings" else (period,)
    groups=[(r,g) for r in periods if (g:=read_bucket(root,r,key,read_range))]
    rows=[];transfer=0;total=sum(g["count"] for _,g in groups)
    skip=offset
    for r,g in groups:
        if scope=="investor" and not parts:raise ValueError("investor routed to absent partition")
        if skip>=g["count"]:skip-=g["count"];continue
        wanted=min(limit-len(rows),g["count"]-skip)
        if not wanted:break
        first=skip//p.PAGE_SIZE;last=min((g["count"]+p.PAGE_SIZE-1)//p.PAGE_SIZE,(skip+wanted+p.PAGE_SIZE-1)//p.PAGE_SIZE)
        chunk=[]
        for page in group_pages(root,g,first,last,read_range):
            transfer+=page["length"]
            if transfer>MAX_REQUEST_BYTES:raise ValueError("requested bounded page transfer too large")
            data=read_range("data",page["offset"],page["length"])
            chunk.extend(p.decode_frame(data,page,r,key,root["key_field"]))
        rows.extend(chunk[skip%p.PAGE_SIZE:skip%p.PAGE_SIZE+wanted]);skip=0
    if len(rows)!=max(0,min(limit,total-offset)):raise ValueError("paged result count mismatch")
    if root["kind"]=="proposals":
        for row in rows:row.pop("category",None);row.pop("topic_memberships",None)
    return {"kind":root["kind"],"report_period":period,"scope":("Calendar filing ledger; unknown report periods not inferred" if root["kind"]=="filings" else "Verified annual-gated N-PX primary scope; partial data is not all shareholder votes"),
            "security_id":key if scope=="security" else None,"reporting_investor_id":key if scope=="investor" else None,"topic":key if scope=="topic" else None,
            "partitions_available":len(parts),"partitions_required":len(req),"coverage":counts,
            "processing_coverage_complete":len(parts)==len(req) and not any(counts[k] for k in ("unarchived","unattempted_archived","held_error_accessions")),
            "offset":offset,"limit":limit,"total_observed_rows":total,"next_offset":offset+limit if offset+limit<total and offset+limit<=MAX_OFFSET else None,"rows":rows}

def local_range(data,index):
    paths={"data":Path(data),"index":Path(index)}
    def read(asset,off,length):
        with paths[asset].open("rb") as f:f.seek(off);return f.read(length)
    return read

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--pack",type=Path,required=True);a.add_argument("--manifest",type=Path,required=True)
    a.add_argument("--index",type=Path,required=True);a.add_argument("--root",type=Path,required=True)
    x=a.parse_args();r=build(x.pack,x.manifest,x.index,x.root)
    print(json.dumps({"root_sha256":p.sha(x.root),"root_bytes":x.root.stat().st_size,"index_sha256":r["index_sha256"],"index_bytes":r["index_bytes"],"buckets":len(r["buckets"])},indent=2))
if __name__=="__main__":main()
