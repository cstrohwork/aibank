#!/usr/bin/env python3
"""Prepare a single nonproduction N-PX serving release from independently accepted v2 readers.

Read only already released assets, one decompressed reader at a time, build
bounded compressed sorting spools, merge direct-indexed range packs. No SEC
requests, credentials, database/production writes, or automatic deployment.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import npx_range_pack as p
import npx_range_index as i
import npx_range_spool as s
import npx_search_pack as search
from npx_serving_pack_readback import spool_receipts, source_route_census
from npx_checkpoint_readback import retrieve

ROUTES=tuple((kind,scope) for scope in sorted(p.SUPPORTED) for kind in sorted(p.SUPPORTED[scope]))
MAX_READER_BYTES=3_000_000_000

def run(receipt,metadata,out,seconds=5400,spool_budget=6_000_000_000,release_tag=None):
    receipt,metadata,out=map(Path,(receipt,metadata,out));out.mkdir(parents=True,exist_ok=True)
    source=json.loads(receipt.read_text());tag=source["release_tag"]
    if not re.fullmatch(r"npx-partition-candidate-\d+-\d+",tag):raise ValueError("unapproved predecessor release name")
    if release_tag is not None and not re.fullmatch(r"npx-serving-candidate-\d+-\d+",release_tag):raise ValueError("unapproved serving release name")
    parts={r["partition"]:r for r in source["per_partition_receipts"]}
    if set(parts)!=set(range(64)) or len(source["per_partition_receipts"])!=64 or source["partitions_verified"]!=64:
        raise ValueError("full independently accepted predecessor roster required")
    if seconds<1 or not 100_000_000<=spool_budget<=8_000_000_000:raise ValueError("invalid time or disk bound")
    assets={a["name"]:a for a in json.loads(metadata.read_text())["assets"]}
    pins={n:r["reader_database_sha256"] for n,r in parts.items()}
    deadline=time.monotonic()+seconds;spools=out/"spools";spools.mkdir(exist_ok=True)
    total_spool=0
    search_stage=search.open_stage(out/"search-stage.sqlite")
    for n in range(64):
        if time.monotonic()>=deadline or shutil.disk_usage(out).free<s.MIN_FREE:raise ValueError("bounded serving preparation stopped; predecessor preserved")
        r=parts[n];stem=f"npx-read-p{n:02d}"
        if (r["source_commit"],r["archive_commit"])!=(source["source_commit"],source["archive_commit"]):
            raise ValueError("mixed predecessor reader generations")
        for name,digest in ((stem+".json",r["reader_manifest_sha256"]),(stem+".sqlite.gz",r["reader_gzip_sha256"])):
            a=assets[name]
            if a["digest"]!="sha256:"+digest or a["browser_download_url"]!=f"https://github.com/cstrohwork/aibank/releases/download/{tag}/{name}":
                raise ValueError("predecessor asset metadata differs from accepted receipt")
        with tempfile.TemporaryDirectory(prefix=stem+"-",dir=out) as temp:
            temp=Path(temp);m=temp/(stem+".json");gz=temp/(stem+".sqlite.gz");db=temp/(stem+".sqlite")
            retrieve(assets[m.name],m);d=json.loads(m.read_text())
            if (d["schema_version"],d["partition"],d["partition_count"],d["source_commit"],d["archive_commit"],d["read_database_sha256"],d["gzip_sha256"])!=(2,n,64,source["source_commit"],source["archive_commit"],pins[n],r["reader_gzip_sha256"]):
                raise ValueError("v2 predecessor reader identity mismatch")
            if d["rows"]!=r["reader_counts"]:raise ValueError("predecessor accepted row counts differ")
            retrieve(assets[gz.name],gz)
            with gzip.open(gz,"rb") as src,db.open("xb") as dst:
                while chunk:=src.read(1024*1024):
                    dst.write(chunk)
                    if dst.tell()>MAX_READER_BYTES or (dst.tell()%(32*1024*1024)==0 and shutil.disk_usage(out).free<s.MIN_FREE):
                        raise ValueError("bounded decompressed reader storage exceeded")
            if p.sha(db)!=pins[n]:raise ValueError("decompressed reader differs from acceptance")
            search.stage(db,search_stage)
            for kind,scope in ROUTES:
                if time.monotonic()>=deadline:raise ValueError("bounded stage deadline exceeded")
                spool=s.stage(db,d,kind,scope,spools);source_route_census(kind,scope,r["reader_counts"],spool["rows"]);total_spool+=spool["gzip_bytes"]
                if total_spool>spool_budget:raise ValueError("total spool budget exceeded")
            print(json.dumps({"partition":n,"reader_sha256":pins[n],"spool_bytes_total":total_spool}),flush=True)
    result={"schema":1,"scope":"Nonproduction range packs; hosted access and bounded compound queries require separate acceptance",
            "predecessor_release":tag,"predecessor_receipt_sha256":p.sha(receipt),
            "source_commit":source["source_commit"],"archive_commit":source["archive_commit"],"partitions":64,"reader_pins":{str(k):v for k,v in pins.items()},
            "spool_bytes":total_spool,"routes":[]}
    for kind,scope in ROUTES:
        if time.monotonic()>=deadline:raise ValueError("bounded merge deadline exceeded")
        stem=f"npx-range-{kind}-{scope}";pack=out/(stem+".bin");manifest=pack.with_suffix(".json")
        directory=out/(stem+".directory.bin");root=out/(stem+".root.json")
        m=s.merge(spools,kind,scope,pack,list(pins),pins)
        idx=i.build(pack,manifest,directory,root)
        spool_receipt=out/(stem+".spool-receipts.json")
        spool_census=spool_receipts(spools,kind,scope,list(pins),pins,spool_receipt)
        if spool_census["rows"]!=m["rows"]:raise ValueError("spool/pack census differs")
        desc={"kind":kind,"scope":scope,"rows":m["rows"],"group_count":m["group_count"],"root_sha256":p.sha(root),
              "assets":[{"name":f.name,"sha256":p.sha(f),"bytes":f.stat().st_size} for f in (pack,manifest,directory,root,spool_receipt)]}
        result["routes"].append(desc)
        if release_tag:
            subprocess.run(["gh","release","upload",release_tag,*map(str,(pack,manifest,directory,root,spool_receipt))],check=True)
        # Source-checkpoint and accepted spool pins are preserved in manifests;
        # only temporary route-specific spools are deleted after bounded pack.
        for f in spools.glob(f"{kind}-{scope}-p*.jsonl.*"):f.unlink()
        print(json.dumps(desc),flush=True)
    search_data=out/"npx-search.bin";search_root=out/"npx-search.root.json"
    search_manifest=search.build(search_stage,search_data,search_root,source["source_commit"],source["archive_commit"],list(pins))
    search_stage.close()
    result["search"]={"rows":search_manifest["rows"],"root_sha256":p.sha(search_root),
        "assets":[{"name":f.name,"sha256":p.sha(f),"bytes":f.stat().st_size} for f in (search_data,search_root)]}
    if release_tag:subprocess.run(["gh","release","upload",release_tag,str(search_data),str(search_root)],check=True)
    index=out/"serving-index.json"
    with index.open("xb") as f:f.write(p.encode(result)+b"\n")
    if release_tag:subprocess.run(["gh","release","upload",release_tag,str(index)],check=True)
    return result

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--accepted-receipt",type=Path,required=True)
    a.add_argument("--release-metadata",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a.add_argument("--seconds",type=int,default=5400);a.add_argument("--spool-budget",type=int,default=6_000_000_000)
    a.add_argument("--release-tag")
    x=a.parse_args();run(x.accepted_receipt,x.release_metadata,x.out,x.seconds,x.spool_budget,x.release_tag)
if __name__=="__main__":main()
