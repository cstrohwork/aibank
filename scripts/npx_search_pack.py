#!/usr/bin/env python3
"""Source-pinned, bounded prefix directory for an accepted N-PX generation."""
from collections import defaultdict
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

import npx_range_pack as p

FRAME_CAP=4_000_000
PACK_CAP=64_000_000

def fold(s):
    return s.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"))

def stage(db, directory):
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as source:
        directory.executemany("INSERT OR IGNORE INTO directory VALUES (?,?,?)", source.execute("SELECT entity_type,entity_id,label FROM entity_directory"))
    directory.commit()

def build(directory,data,root,source_commit,archive_commit,partitions):
    data,root=Path(data),Path(root)
    if data.exists() or root.exists():raise ValueError("immutable search pack exists")
    groups=defaultdict(list)
    for kind,key,label in directory.execute("SELECT kind,id,label FROM directory"):
        prefix=fold(label)[:2]
        if len(prefix)==2:groups[(kind,prefix)].append({"id":key,"label":label})
    result={"schema":1,"source_commit":source_commit,"archive_commit":archive_commit,"partitions":sorted(partitions),"buckets":{}}
    try:
        with data.open("xb") as out:
            def frame(value):
                raw=p.encode(value)
                if len(raw)>FRAME_CAP:raise ValueError("search frame exceeds bounded size")
                comp=gzip.compress(raw,compresslevel=6,mtime=0)
                if out.tell()+len(comp)>PACK_CAP:raise ValueError("search data exceeds bounded size")
                d={"offset":out.tell(),"length":len(comp),"sha256":p.digest(comp),"raw_sha256":p.digest(raw)}
                out.write(comp);return d
            buckets=defaultdict(list)
            for (kind,prefix),rows in sorted(groups.items()):
                rows.sort(key=lambda r:(fold(r["label"]),r["id"],r["label"]))
                key=[kind,prefix]
                buckets[p.digest(p.encode(key))[:2]].append({"kind":kind,"prefix":prefix,"rows":len(rows),**frame(rows)})
            for key,values in sorted(buckets.items()):result["buckets"][key]={**frame(values),"groups":len(values)}
        result["pack_bytes"]=data.stat().st_size;result["pack_sha256"]=p.sha(data)
        result["rows"]=sum(map(len,groups.values()))
        b=p.encode(result)+b"\n"
        if len(b)>256_001:raise ValueError("search root exceeds bound")
        root.write_bytes(b)
        return result
    except BaseException:
        data.unlink(missing_ok=True);root.unlink(missing_ok=True);raise

def open_stage(path):
    db=sqlite3.connect(path)
    db.execute("CREATE TABLE directory(kind TEXT NOT NULL,id TEXT NOT NULL,label TEXT NOT NULL,PRIMARY KEY(kind,id,label)) WITHOUT ROWID")
    return db
