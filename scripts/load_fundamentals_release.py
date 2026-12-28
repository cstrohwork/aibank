#!/usr/bin/env python3
"""Hydrate a checksum-pinned, read-only fundamentals SQL generation for product jobs.

Use with the current committed read_projection/manifest.json, or a retained
historical projection manifest. No SEC requests, ownership data or credentials.
"""
import argparse
import gzip
import hashlib
import json
import pathlib
import re
import shutil
import tempfile
import urllib.request

ROOT="https://github.com/cstrohwork/aibank/releases/download/"
def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def download(url, target, bound):
    with urllib.request.urlopen(url,timeout=90) as response, target.open("wb") as out:
        count=0
        while chunk:=response.read(1024*1024):
            count+=len(chunk)
            if count>bound:raise ValueError("release asset exceeds manifest bound")
            out.write(chunk)
        if count!=bound:raise ValueError("release asset length mismatch")

def hydrate(projection, destination):
    index=json.loads(projection.read_text()); pointer=index["database_release"]
    tag=pointer["tag"]; digest=pointer["sha256"]; generation=index["generation"]
    if not re.fullmatch("[0-9a-f]{64}",digest) or tag!="fundamentals-sql-"+digest[:24] or digest!=generation["sha256"]:
        raise ValueError("untrusted or mismatched release pointer")
    base=ROOT+tag+"/"
    if pointer["manifest_url"]!=base+"database-manifest.json":
        raise ValueError("unexpected release manifest URL")
    with urllib.request.urlopen(base+"database-manifest.json",timeout=30) as response:
        raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError("release manifest exceeds bound")
    manifest=json.loads(raw); snapshot=manifest["database"]
    name="fundamentals-"+digest+".sqlite"
    if manifest["tag"]!=tag or snapshot["sha256"]!=digest or snapshot["database"]!=name or snapshot["bytes"]!=pointer["bytes"] or snapshot["counts"]!=generation["counts"] or snapshot["source_revision"]!=generation["source_revision"]:
        raise ValueError("release generation fails pinned projection reconciliation")
    parts=manifest["parts"]; destination.mkdir(parents=True,exist_ok=True); db=destination/name
    if len(parts)!=pointer["part_count"] or not 1<=len(parts)<=100 or sum(p["bytes"] for p in parts)!=pointer["compressed_bytes"]:
        raise ValueError("release part inventory differs")
    if not db.exists():
        with tempfile.TemporaryDirectory(dir=destination,prefix=".hydrate-") as temp:
            folder=pathlib.Path(temp); stream_path=folder/"stream.gz"
            with stream_path.open("wb") as combined:
                for i,part in enumerate(parts):
                    expected=f"fundamentals.sqlite.gz.part-{i:03d}"
                    if part["name"]!=expected or not 1<=part["bytes"]<=512*1024**2 or not re.fullmatch("[0-9a-f]{64}",part["sha256"]):
                        raise ValueError("invalid database part")
                    path=folder/expected;download(base+expected,path,part["bytes"])
                    if sha256(path)!=part["sha256"]:raise ValueError("part checksum mismatch")
                    with path.open("rb") as source:shutil.copyfileobj(source,combined)
                    path.unlink()
            staged=folder/name
            with gzip.open(stream_path,"rb") as source, staged.open("wb") as out:
                count=0
                while chunk:=source.read(1024*1024):
                    count+=len(chunk)
                    if count>snapshot["bytes"]:raise ValueError("decompressed database exceeds bound")
                    out.write(chunk)
            if staged.stat().st_size!=snapshot["bytes"] or sha256(staged)!=digest:
                raise ValueError("database checksum mismatch")
            staged.replace(db)
    elif db.stat().st_size!=snapshot["bytes"] or sha256(db)!=digest:
        raise ValueError("existing database is not the pinned snapshot")
    # Complete the existing API's generation manifest from the exact projection.
    current=dict(snapshot,published_at=generation["published_at"],previous_database=None)
    tmp=destination/".current.json.tmp";tmp.write_text(json.dumps(current,sort_keys=True)+"\n")
    tmp.replace(destination/"current.json")
    return str(db)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--projection",type=pathlib.Path,default=pathlib.Path("CapitalSignal/data/fundamentals/read_projection/manifest.json"))
    p.add_argument("--destination",type=pathlib.Path,required=True)
    args=p.parse_args()
    print(hydrate(args.projection,args.destination))
