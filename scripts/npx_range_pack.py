#!/usr/bin/env python3
"""Immutable, bounded range-addressable governance research pages.

Nonproduction transport candidate. Each independently compressed page is pinned
to a verified SQLite reader and primary search key. A future approved read-only
host can relay bounded HTTP Range responses without a new database or arbitrary
origin proxy. A gzip-compressed whole SQLite database is NOT random access.
"""
import argparse
from contextlib import ExitStack, closing
import gzip
import hashlib
import heapq
import itertools
import io
import json
from pathlib import Path
import sqlite3

from npx_governance_read_model import TABLES, validate_models, PARTITIONS
from npx_partitioned_candidate import sha

PAGE_SIZE=100
MAX_PACK_BYTES=1_500_000_000
MAX_INDEX_BYTES=64_000_000
MAX_FRAME_BYTES=8_000_000
SCOPES={"security":"security_id","investor":"reporting_investor_id","topic":"category"}
SUPPORTED={
    "security": {"security","topic","proposals","activism","classifications"},
    "investor": {"security","investor","topic","proposals","activism","classifications","filings"},
    "topic":{"topic","proposals"},
}

def encode(value):
    return json.dumps(value,allow_nan=False,ensure_ascii=False,separators=(",",":")).encode()

def digest(value):return hashlib.sha256(value).hexdigest()

def build(models, kind, scope, output):
    if scope not in SUPPORTED or kind not in SUPPORTED[scope]:
        raise ValueError("unsupported primary pack scope")
    output=Path(output);manifest_path=output.with_suffix(".json")
    if output.exists() or manifest_path.exists():raise ValueError("pack output already exists")
    table,sort=TABLES[kind];field=SCOPES[scope]
    source=("SELECT p.*,c.category AS category FROM proposal p JOIN category c USING(accession,ordinal)"
            if kind=="proposals" and scope=="topic" else
            "SELECT p.*,(SELECT json_group_array(category) FROM (SELECT category FROM category c WHERE c.accession=p.accession AND c.ordinal=p.ordinal ORDER BY category)) AS topic_memberships FROM proposal p"
            if kind=="proposals" else f"SELECT * FROM {table}")
    if kind=="filings" and any(d["schema_version"]<2 for _,d in models.values()):
        raise ValueError("filing ledger unavailable")
    columns=list(dict.fromkeys(["report_period",field,*sort]))
    numeric={"ordinal","split_ordinal"}
    order=", ".join("COALESCE("+c+",-1)" if c in numeric else "COALESCE("+c+",'')" for c in columns)
    def rowkey(row):
        return tuple(row[c] if row[c] is not None else (-1 if c in numeric else "") for c in columns)
    metadata={"schema":1,"kind":kind,"scope":scope,"key_field":field,"page_size":PAGE_SIZE,"partitions":sorted(models),
              "partition_count":PARTITIONS,"source_commit":next(iter(models.values()))[1]["source_commit"],
              "archive_commit":next(iter(models.values()))[1]["archive_commit"],
              "reader_pins":{str(n):d["read_database_sha256"] for n,(_,d) in models.items()},
              "coverage_by_partition":{str(n):d["coverage"] for n,(_,d) in models.items()},"groups":[]}
    rows=0
    try:
        with ExitStack() as stack, output.open("xb") as pack:
            streams=[]
            for path,_ in models.values():
                db=stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)))
                db.row_factory=sqlite3.Row
                streams.append(db.execute(f"SELECT * FROM ({source}) WHERE {field} IS NOT NULL ORDER BY {order}"))
            merged=heapq.merge(*streams,key=rowkey)
            for (period,key),group in itertools.groupby(merged,key=lambda r:(r["report_period"],r[field])):
                record={"period":period,"id":key,"count":0,"pages":[]}
                while page:=list(itertools.islice(group,PAGE_SIZE)):
                    values=[dict(r) for r in page];raw=encode(values)
                    if len(raw)>MAX_FRAME_BYTES:raise ValueError("uncompressed range page exceeds bound")
                    frame=gzip.compress(raw,compresslevel=3,mtime=0)
                    offset=pack.tell()
                    if offset+len(frame)>MAX_PACK_BYTES:raise ValueError("pack exceeds bounded asset; split scope offline")
                    pack.write(frame)
                    record["pages"].append({"offset":offset,"length":len(frame),"sha256":digest(frame),
                                             "raw_sha256":digest(raw),"rows":len(values)})
                    record["count"]+=len(values);rows+=len(values)
                metadata["groups"].append(record)
        metadata.update({"pack_sha256":sha(output),"pack_bytes":output.stat().st_size,"rows":rows,"group_count":len(metadata["groups"])})
        data=encode(metadata)
        if len(data)>MAX_INDEX_BYTES:raise ValueError("range index exceeds bounded asset")
        manifest_path.write_bytes(data+b"\n")
        return metadata
    except BaseException:
        output.unlink(missing_ok=True);manifest_path.unlink(missing_ok=True)
        raise

def decode_frame(frame,page,period,key,key_field):
    if len(frame)!=page["length"] or digest(frame)!=page["sha256"]:raise ValueError("range page compressed bytes mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(frame),mode="rb") as stream:raw=stream.read(MAX_FRAME_BYTES+1)
    if len(raw)>MAX_FRAME_BYTES or digest(raw)!=page["raw_sha256"]:raise ValueError("range page raw bytes mismatch")
    rows=json.loads(raw)
    if len(rows)!=page["rows"] or len(rows)>PAGE_SIZE or any(r["report_period"]!=period or r[key_field]!=key for r in rows):
        raise ValueError("range page row count or scope mismatch")
    return rows

def local_read(pack,manifest,period,key):
    if sha(pack)!=manifest["pack_sha256"]:raise ValueError("pack SHA mismatch")
    g=next((x for x in manifest["groups"] if x["period"]==period and x["id"]==key),None)
    if not g:return []
    rows=[]
    with Path(pack).open("rb") as src:
        for page in g["pages"]:
            src.seek(page["offset"]);rows.extend(decode_frame(src.read(page["length"]),page,period,key,manifest["key_field"]))
    if len(rows)!=g["count"]:raise ValueError("group count mismatch")
    if manifest["kind"]=="proposals":
        for row in rows:row.pop("topic_memberships",None);row.pop("category",None)
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models",type=Path,required=True);p.add_argument("--kind",required=True)
    p.add_argument("--scope",choices=SCOPES,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();m=build(validate_models(a.models),a.kind,a.scope,a.out)
    print(json.dumps({k:v for k,v in m.items() if k not in ("groups","coverage_by_partition","reader_pins")},indent=2))
if __name__=="__main__":main()
