#!/usr/bin/env python3
"""Bounded offline range pack merge using one verified SQLite reader at a time.

Each route's sorted compressed spool is pinned to its precise reader. A later
streaming merge needs only the 64 compressed files, not 64 uncompressed DBs.
This is candidate release preparation only; no acquisition or deployment.
"""
import argparse
from contextlib import ExitStack, closing
import gzip
import hashlib
import heapq
import itertools
import json
from pathlib import Path
import sqlite3
import shutil

import npx_range_pack as p
from npx_governance_read_model import TABLES, validate_models

MAX_SPOOL_BYTES=400_000_000
MAX_LINE_BYTES=p.MAX_FRAME_BYTES
MAX_TOTAL_SPOOL_BYTES=5_000_000_000
MIN_FREE=2_000_000_000

def route(kind,scope):
    if kind not in p.SUPPORTED.get(scope,set()):raise ValueError("unsupported route")
    table,sort=TABLES[kind];field=p.SCOPES[scope]
    source=("SELECT p.*,c.category AS category FROM proposal p JOIN category c USING(accession,ordinal)"
            if kind=="proposals" and scope=="topic" else
            "SELECT p.*,(SELECT json_group_array(category) FROM (SELECT category FROM category c WHERE c.accession=p.accession AND c.ordinal=p.ordinal ORDER BY category)) AS topic_memberships FROM proposal p"
            if kind=="proposals" else f"SELECT * FROM {table}")
    columns=list(dict.fromkeys(["report_period",field,*sort]))
    numeric={"ordinal","split_ordinal"}
    order=", ".join("COALESCE("+c+",-1)" if c in numeric else "COALESCE("+c+",'')" for c in columns)
    def key(row):return tuple(row[c] if row[c] is not None else (-1 if c in numeric else "") for c in columns)
    return field,f"SELECT * FROM ({source}) WHERE {field} IS NOT NULL ORDER BY {order}",key

def stage(path,manifest,kind,scope,out):
    path,out=Path(path),Path(out);out.mkdir(parents=True,exist_ok=True)
    field,sql,key=route(kind,scope)
    n=manifest["partition"]
    if manifest["partition_count"]!=64 or not 0<=n<64 or p.sha(path)!=manifest["read_database_sha256"]:
        raise ValueError("unverified source reader")
    if kind=="filings" and manifest["schema_version"]<2:raise ValueError("filing ledger unavailable")
    target=out/f"{kind}-{scope}-p{n:02d}.jsonl.gz";meta=target.with_suffix(".json")
    if target.exists() or meta.exists():raise ValueError("immutable spool already exists")
    count=0;raw_digest=hashlib.sha256();last=None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db,target.open("xb") as sink:
            db.row_factory=sqlite3.Row
            with gzip.GzipFile(filename="",fileobj=sink,mode="wb",compresslevel=3,mtime=0) as gz:
                for row in db.execute(sql):
                    r=dict(row);k=key(r);line=p.encode(r)+b"\n"
                    if len(line)>MAX_LINE_BYTES or (last is not None and last>k):raise ValueError("spool row exceeds bound or order changed")
                    gz.write(line);raw_digest.update(line);count+=1;last=k
                    if count%10000==0 and (sink.tell()>MAX_SPOOL_BYTES or shutil.disk_usage(out).free<MIN_FREE):raise ValueError("bounded spool storage exceeded")
        if target.stat().st_size>MAX_SPOOL_BYTES:raise ValueError("bounded spool storage exceeded")
        d={"schema":1,"kind":kind,"scope":scope,"partition":n,"partition_count":64,
           "source_commit":manifest["source_commit"],"archive_commit":manifest["archive_commit"],
           "reader_sha256":manifest["read_database_sha256"],"reader_schema":manifest["schema_version"],"baseline_sha256":manifest["baseline_sha256"],
           "coverage":manifest["coverage"],"rows":count,"gzip_bytes":target.stat().st_size,"gzip_sha256":p.sha(target),"raw_sha256":raw_digest.hexdigest()}
        meta.write_bytes(p.encode(d)+b"\n")
        return d
    except BaseException:
        target.unlink(missing_ok=True);meta.unlink(missing_ok=True);raise

def stream(gz,d,key):
    h=hashlib.sha256();count=0;last=None
    while line:=gz.readline(MAX_LINE_BYTES+1):
        if len(line)>MAX_LINE_BYTES or not line.endswith(b"\n"):raise ValueError("invalid bounded spool row")
        h.update(line);row=json.loads(line);k=key(row)
        if last is not None and last>k:raise ValueError("spool order changed")
        count+=1;last=k;yield row
    if count!=d["rows"] or h.hexdigest()!=d["raw_sha256"]:raise ValueError("spool row/hash changed")

def merge(spool_dir,kind,scope,output,expected_parts,expected_readers):
    output=Path(output);manifest_path=output.with_suffix(".json")
    if output.exists() or manifest_path.exists():raise ValueError("immutable output exists")
    field,_,key=route(kind,scope)
    meta={}
    for path in sorted(Path(spool_dir).glob(f"{kind}-{scope}-p*.jsonl.json")):
        d=json.loads(path.read_text());n=d["partition"];gz=path.with_suffix(".gz")
        if (d["schema"],d["kind"],d["scope"],d["partition_count"])!=(1,kind,scope,64) or n in meta or path.name!=f"{kind}-{scope}-p{n:02d}.jsonl.json":
            raise ValueError("spool identity mismatch")
        if d["reader_sha256"]!=expected_readers.get(n) or d["gzip_bytes"]!=gz.stat().st_size or d["gzip_bytes"]>MAX_SPOOL_BYTES or d["gzip_sha256"]!=p.sha(gz):
            raise ValueError("spool digest or reader mismatch")
        meta[n]=(gz,d)
    if set(meta)!=set(expected_parts) or not meta or set(expected_readers)!=set(expected_parts):
        raise ValueError("spool coverage differs from explicitly pinned reader roster")
    if sum(d["gzip_bytes"] for _,d in meta.values())>MAX_TOTAL_SPOOL_BYTES:raise ValueError("bounded total compressed spool storage exceeded")
    identities={(d["source_commit"],d["archive_commit"],d["baseline_sha256"],d["reader_schema"]) for _,d in meta.values()}
    if len(identities)!=1:raise ValueError("mixed source reader generations")
    source,archive,_,_=next(iter(identities))
    result={"schema":1,"kind":kind,"scope":scope,"key_field":field,"page_size":p.PAGE_SIZE,"partitions":sorted(meta),
            "partition_count":64,"source_commit":source,"archive_commit":archive,
            "reader_pins":{str(n):d["reader_sha256"] for n,(_,d) in meta.items()},
            "coverage_by_partition":{str(n):d["coverage"] for n,(_,d) in meta.items()},"groups":[]}
    rows=0
    try:
        with ExitStack() as stack,output.open("xb") as pack:
            streams=[stream(stack.enter_context(gzip.open(gz,"rb")),d,key) for _,(gz,d) in sorted(meta.items())]
            for (period,k),group in itertools.groupby(heapq.merge(*streams,key=key),key=lambda r:(r["report_period"],r[field])):
                g={"period":period,"id":k,"count":0,"pages":[]}
                while page:=list(itertools.islice(group,p.PAGE_SIZE)):
                    raw=p.encode(page)
                    if len(raw)>p.MAX_FRAME_BYTES:raise ValueError("uncompressed range page exceeds bound")
                    frame=gzip.compress(raw,compresslevel=3,mtime=0);offset=pack.tell()
                    if offset+len(frame)>p.MAX_PACK_BYTES or (rows%10000==0 and shutil.disk_usage(output.parent).free<MIN_FREE):raise ValueError("bounded range pack storage exceeded")
                    pack.write(frame);g["pages"].append({"offset":offset,"length":len(frame),"sha256":p.digest(frame),"raw_sha256":p.digest(raw),"rows":len(page)})
                    rows+=len(page);g["count"]+=len(page)
                result["groups"].append(g)
        if rows!=sum(d["rows"] for _,d in meta.values()):raise ValueError("spool merge row census mismatch")
        result.update({"pack_sha256":p.sha(output),"pack_bytes":output.stat().st_size,"rows":rows,"group_count":len(result["groups"])})
        encoded=p.encode(result)
        if len(encoded)>p.MAX_INDEX_BYTES:raise ValueError("range index exceeds bounded asset")
        manifest_path.write_bytes(encoded+b"\n")
        return result
    except BaseException:
        output.unlink(missing_ok=True);manifest_path.unlink(missing_ok=True);raise

def main():
    a=argparse.ArgumentParser(description=__doc__);s=a.add_subparsers(dest="action",required=True)
    build=s.add_parser("stage")
    build.add_argument("--models",type=Path,required=True);build.add_argument("--kind",required=True);build.add_argument("--scope",required=True);build.add_argument("--out",type=Path,required=True)
    finish=s.add_parser("merge")
    finish.add_argument("--spools",type=Path,required=True);finish.add_argument("--kind",required=True);finish.add_argument("--scope",required=True);finish.add_argument("--reader-pins",type=Path,required=True);finish.add_argument("--out",type=Path,required=True)
    x=a.parse_args()
    if x.action=="stage":
        for _,(path,d) in validate_models(x.models).items():print(json.dumps(stage(path,d,x.kind,x.scope,x.out),indent=2))
    else:
        pins={int(k):v for k,v in json.loads(x.reader_pins.read_text()).items()}
        m=merge(x.spools,x.kind,x.scope,x.out,sorted(pins),pins)
        print(json.dumps({k:v for k,v in m.items() if k not in ("groups","coverage_by_partition","reader_pins")},indent=2))
if __name__=="__main__":main()
