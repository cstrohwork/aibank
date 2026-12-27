#!/usr/bin/env python3
"""Unique indexed security counts, never equate security×period groups with
unique securities or issuers. Uses the actual verified immutable directory.
No network, ingestion, production, or shared registry writes.
"""
import argparse,collections,gzip,hashlib,json
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def census(index,root,directory):
    idx=Path(index).read_bytes();r=Path(root).read_bytes();d=Path(directory).read_bytes()
    z=json.loads(idx);a=next(x for x in z["routes"] if x["kind"]=="proposals" and x["scope"]=="security")
    pins={x["name"]:x for x in a["assets"]}
    names=("npx-range-proposals-security.root.json","npx-range-proposals-security.directory.bin")
    for n,b in zip(names,(r,d)):
        if len(b)!=pins[n]["bytes"] or sha(b)!=pins[n]["sha256"]:raise ValueError("verified route asset mismatch")
    rt=json.loads(r)
    if rt["index_sha256"]!=sha(d) or rt["index_bytes"]!=len(d) or rt["partition_count"]!=64 or rt["partitions"]!=list(range(64)):raise ValueError("invalid root scope")
    g={};counts=collections.Counter();frames=0
    for bucket,b in rt["buckets"].items():
        off,n=b["offset"],b["length"]
        if off<0 or n<1 or off+n>len(d):raise ValueError("invalid bucket")
        data=d[off:off+n]
        if sha(data)!=b["sha256"]:raise ValueError("compressed frame pin")
        raw=gzip.decompress(data)
        if len(raw)>4_000_000 or sha(raw)!=b["raw_sha256"]:raise ValueError("raw frame pin")
        rows=json.loads(raw)
        if len(rows)!=b["groups"]:raise ValueError("group count mismatch")
        for row in rows:
            key=(row["period"],row["id"])
            if key in g or not key[1].startswith("cusip:") or row["count"]<1:raise ValueError("invalid security/period group")
            g[key]=row["count"];counts[key[0]]+=1
        frames+=1
    if len(g)!=rt["group_count"] or sum(g.values())!=rt["rows"]:raise ValueError("directory census mismatch")
    return {"scope":"Unique exact indexed CUSIP tokens among source-backed admitted proposal rows; not issuer count, raw as-filed universe or hosted coverage","serving_index_sha256":sha(idx),"root_sha256":sha(r),"directory_sha256":sha(d),"directory_bytes":len(d),"verified_bucket_frames":frames,"security_period_groups":len(g),"unique_security_ids":len({k[1] for k in g}),"unique_2026_report_period_security_ids":len({k[1] for k in g if k[0].startswith("2026")}),"june_30_2026_security_ids":counts["2026-06-30"],"indexed_proposals":sum(g.values()),"june_30_2026_indexed_proposals":sum(v for k,v in g.items() if k[0]=="2026-06-30"),"period_security_groups":dict(sorted(counts.items()))}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("index","root","directory"):p.add_argument("--"+n,required=True)
    a=p.parse_args();print(json.dumps(census(a.index,a.root,a.directory),indent=2))
