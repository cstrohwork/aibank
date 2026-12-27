#!/usr/bin/env python3
"""Independent bounded readback of actual retained range assets.

Reconstruct each reader's exact sorted JSONL row digest from emitted pages;
verify all directory bytes, frames, routing and manifest groups. The spool
receipts bind the row sequence to the accepted reader SHA. This is transport
acceptance, not proof of hosted performance or independently rebuilt SQL.
"""
import argparse,gzip,hashlib,io,json,re,tempfile,shutil
from collections import defaultdict
from pathlib import Path
import npx_range_pack as pack
import npx_range_index as index
from npx_checkpoint_readback import retrieve

def require(ok,message):
    if not ok:raise ValueError(message)

def exact_cover(intervals,size):
    end=0
    for off,n in sorted(intervals):
        require(type(off) is int and type(n) is int and off==end and n>0,"overlap, gap or invalid frame")
        end+=n
    require(end==size,"uncovered asset bytes")

def frame(src,d,size,cap,intervals):
    off,n=d["offset"],d["length"]
    require(type(off) is int and type(n) is int and 0<=off and 0<n<=cap and off+n<=size,"frame outside bounds")
    src.seek(off);compressed=src.read(n)
    require(len(compressed)==n and hashlib.sha256(compressed).hexdigest()==d["sha256"],"compressed frame digest")
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as z:raw=z.read(cap+1)
    require(len(raw)<=cap and hashlib.sha256(raw).hexdigest()==d["raw_sha256"],"decoded frame digest")
    intervals.append((off,n));return json.loads(raw)

def spool_receipts(spools,kind,scope,parts,pins,path):
    entries=[]
    for n in sorted(parts):
        d=json.loads((Path(spools)/f"{kind}-{scope}-p{n:02d}.jsonl.json").read_text())
        require((d["partition"],d["kind"],d["scope"],d["reader_sha256"])==(n,kind,scope,pins[n]),"wrong spool receipt identity")
        entries.append({k:d[k] for k in ("partition","reader_sha256","rows","raw_sha256","gzip_sha256","gzip_bytes")})
    result={"schema":1,"kind":kind,"scope":scope,"partitions":sorted(parts),"rows":sum(x["rows"] for x in entries),"entries":entries}
    with Path(path).open("xb") as f:f.write(pack.encode(result)+b"\n")
    return result

def verify_route(data,manifest,directory,root,spool):
    data,manifest,directory,root,spool=map(Path,(data,manifest,directory,root,spool))
    require(manifest.stat().st_size<=pack.MAX_INDEX_BYTES+1 and root.stat().st_size<=index.MAX_ROOT_BYTES+1,"manifest exceeds bound")
    m=json.loads(manifest.read_text());r=json.loads(root.read_text());s=json.loads(spool.read_text())
    require(r["index_schema"]==2 and r["source_manifest_sha256"]==pack.sha(manifest),"root source manifest pin")
    for k in ("schema","kind","scope","key_field","page_size","partitions","partition_count","source_commit","archive_commit","reader_pins","coverage_by_partition","pack_sha256","pack_bytes","rows","group_count"):
        require(r[k]==m[k],"root/manifest conflict "+k)
    require(r["pack_bytes"]==data.stat().st_size and r["pack_sha256"]==pack.sha(data),"data pack pin")
    require(r["index_bytes"]==directory.stat().st_size and r["index_sha256"]==pack.sha(directory),"directory pack pin")
    require((s["schema"],s["kind"],s["scope"],s["partitions"],s["rows"])==(1,m["kind"],m["scope"],m["partitions"],m["rows"]),"spool route/row roster")
    entries={e["partition"]:e for e in s["entries"]}
    require(len(entries)==len(s["entries"]) and set(entries)==set(m["partitions"]),"spool receipt partition roster differs")
    for n,e in entries.items():
        require(e["reader_sha256"]==m["reader_pins"][str(n)] and re.fullmatch(r"[0-9a-f]{64}",e["raw_sha256"]) is not None,"spool reader/row pin")
    expected={(g["period"],g["id"]):g for g in m["groups"]}
    require(len(expected)==len(m["groups"])==m["group_count"],"duplicate manifest group")
    seen=set();directory_intervals=[]
    with directory.open("rb") as src:
        for bucket,d in r["buckets"].items():
            groups=frame(src,d,r["index_bytes"],index.MAX_BUCKET_RAW_BYTES,directory_intervals)
            require(isinstance(groups,list) and len(groups)==d["groups"],"bucket group count")
            for g in groups:
                key=(g["period"],g["id"])
                require(key in expected and key not in seen and hashlib.sha256(pack.encode(list(key))).hexdigest()[:2]==bucket,"duplicate or misrouted key")
                seen.add(key);reference=expected[key];require(g["count"]==reference["count"],"directory count differs")
                if "chunks" in g:
                    pages=[]
                    for c in g["chunks"]:
                        require(c["first_page"]==len(pages),"directory chunk order")
                        part=frame(src,c,r["index_bytes"],index.MAX_BUCKET_RAW_BYTES,directory_intervals)
                        require(isinstance(part,list) and len(part)==c["pages"],"chunk row count");pages.extend(part)
                    require(g["page_count"]==len(pages),"chunk coverage")
                else:pages=g["pages"]
                require(pages==reference["pages"],"directory/page descriptor mismatch")
    require(seen==set(expected),"directory missing manifest group");exact_cover(directory_intervals,r["index_bytes"])
    sums=defaultdict(int);hashes={n:hashlib.sha256() for n in entries};data_intervals=[];total=0
    with data.open("rb") as src:
        for g in m["groups"]:
            count=0
            for j,d in enumerate(g["pages"]):
                rows=frame(src,d,r["pack_bytes"],pack.MAX_FRAME_BYTES,data_intervals)
                require(isinstance(rows,list) and len(rows)==d["rows"] and len(rows)==min(pack.PAGE_SIZE,g["count"]-count),"page row count")
                for row in rows:
                    require(row["report_period"]==g["period"] and row[m["key_field"]]==g["id"],"page scope mismatch")
                    cik=row["reporting_investor_id"]
                    require(isinstance(cik,str) and re.fullmatch(r"cik:[0-9]{10}",cik) is not None,"invalid reporting CIK")
                    n=int(cik[4:])%64;require(n in entries,"unapproved reader partition")
                    hashes[n].update(pack.encode(row)+b"\n");sums[n]+=1
                count+=len(rows)
            require(count==g["count"],"group cardinality mismatch");total+=count
    exact_cover(data_intervals,r["pack_bytes"])
    for n,e in entries.items():
        require(sums[n]==e["rows"] and hashes[n].hexdigest()==e["raw_sha256"],"source sequence digest mismatch p%02d"%n)
    require(total==m["rows"],"route census differs")
    return {"kind":m["kind"],"scope":m["scope"],"partitions":m["partitions"],"rows":total,"groups":len(seen),
            "page_frames":len(data_intervals),"directory_frames":len(directory_intervals),
            "pack_sha256":r["pack_sha256"],"manifest_sha256":pack.sha(manifest),"directory_sha256":r["index_sha256"],"root_sha256":pack.sha(root),"spool_receipts_sha256":pack.sha(spool),
            "partition_row_sequence_pins":{str(n):{"rows":sums[n],"sha256":hashes[n].hexdigest(),"reader_sha256":entries[n]["reader_sha256"]} for n in entries}}

def verify_search(data,root,source,archive,parts):
    data,root=Path(data),Path(root);require(root.stat().st_size<=index.MAX_ROOT_BYTES+1,"oversized search root")
    r=json.loads(root.read_text())
    require(r["schema"]==1 and r["source_commit"]==source and r["archive_commit"]==archive and r["partitions"]==parts,"search snapshot identity")
    require(r["pack_bytes"]==data.stat().st_size and r["pack_bytes"]<=64_000_000 and r["pack_sha256"]==pack.sha(data),"search asset pin")
    fold=lambda x:x.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"))
    seen=set();intervals=[];total=0;probes={}
    with data.open("rb") as src:
        for bucket,d in r["buckets"].items():
            groups=frame(src,d,r["pack_bytes"],4_000_000,intervals)
            require(isinstance(groups,list) and len(groups)==d["groups"],"search bucket count")
            for g in groups:
                key=(g["kind"],g["prefix"])
                require(key not in seen and g["kind"] in ("security","investor","topic") and len(g["prefix"])==2 and hashlib.sha256(pack.encode(list(key))).hexdigest()[:2]==bucket,"search bucket misroute")
                seen.add(key);rows=frame(src,g,r["pack_bytes"],4_000_000,intervals)
                require(isinstance(rows,list) and len(rows)==g["rows"] and rows==sorted(rows,key=lambda x:(fold(x["label"]),x["id"],x["label"])),"search row count/order")
                identities=set()
                for row in rows:
                    require(set(row)=={"id","label"} and isinstance(row["id"],str) and isinstance(row["label"],str) and fold(row["label"])[:2]==g["prefix"],"search exact prefix/fields")
                    ident=(row["id"],row["label"]);require(ident not in identities,"duplicate directory entry");identities.add(ident)
                    if g["kind"]=="security":
                        for q in ("nvidia","keurig dr pepper"):
                            if fold(row["label"]).startswith(q):probes.setdefault(q,[]).append(row)
                total+=len(rows)
    require(total==r["rows"],"search census");exact_cover(intervals,r["pack_bytes"])
    return {"rows":total,"groups":len(seen),"frames":len(intervals),"pack_sha256":r["pack_sha256"],"root_sha256":pack.sha(root),"exact_prefix_probes":probes}

def source_route_census(kind,scope,counts,actual):
    """Cross-check published route membership against independently read SQLite.
    The only permitted exclusion is unresolved security identity in two routes.
    """
    table={"security":"security_summary","investor":"investor_summary","topic":"topic_summary",
           "proposals":"category" if scope=="topic" else "proposal",
           "activism":"security_summary","classifications":"classification","filings":"filing_disposition"}[kind]
    source=counts[table]
    unknown_security=scope=="security" and kind in ("proposals","classifications")
    require((0<=actual<=source) if unknown_security else actual==source,
            "route row census differs from accepted reader "+kind+"/"+scope)
    return source-actual

def verify_release(metadata,accepted_receipt,out):
    """Download each route's actual assets in isolation; preserve checked receipts."""
    metadata,accepted_receipt,out=map(Path,(metadata,accepted_receipt,out));out.mkdir(parents=True,exist_ok=True)
    release=json.loads(metadata.read_text());tag=release["tag_name"]
    require(re.fullmatch(r"npx-serving-candidate-[0-9]+-[0-9]+",tag) is not None,"unapproved serving release")
    assets={a["name"]:a for a in release["assets"]};require(len(assets)==len(release["assets"]),"ambiguous asset roster")
    accepted=json.loads(accepted_receipt.read_text());parts=list(range(64))
    pins={str(r["partition"]):r["reader_database_sha256"] for r in accepted["per_partition_receipts"]}
    source_counts={str(r["partition"]):r["reader_counts"] for r in accepted["per_partition_receipts"]}
    require(accepted["partitions_verified"]==64 and set(pins)==set(map(str,parts)),"full independently accepted reader roster required")
    def descriptor(name,pin=None,size=None):
        a=assets[name]
        require(a["browser_download_url"]==f"https://github.com/cstrohwork/aibank/releases/download/{tag}/{name}" and re.fullmatch(r"sha256:[0-9a-f]{64}",a.get("digest","")) is not None,"unexpected release URL or absent pin")
        if pin is not None:require(a["digest"]=="sha256:"+pin and a["size"]==size,"published asset descriptor conflict")
        return a
    def actual(name,path,pin=None,size=None):
        retrieve(descriptor(name,pin,size),path)
    ip=out/"serving-index.json";actual(ip.name,ip)
    require(ip.stat().st_size<=index.MAX_ROOT_BYTES+1,"serving index oversized")
    d=json.loads(ip.read_text())
    require(d["schema"]==1 and d["predecessor_release"]==accepted["release_tag"] and d["predecessor_receipt_sha256"]==pack.sha(accepted_receipt) and d["source_commit"]==accepted["source_commit"] and d["archive_commit"]==accepted["archive_commit"] and d["partitions"]==64 and d["reader_pins"]==pins,"serving index predecessor identity")
    target={(kind,scope) for scope in pack.SUPPORTED for kind in pack.SUPPORTED[scope]}
    require({(r["kind"],r["scope"]) for r in d["routes"]}==target and len(d["routes"])==len(target),"incomplete or duplicate route roster")
    proofs=[]
    for desc in d["routes"]:
        stem=f'npx-range-{desc["kind"]}-{desc["scope"]}'
        expected_names=[stem+x for x in (".bin",".json",".directory.bin",".root.json",".spool-receipts.json")]
        listed={a["name"]:a for a in desc["assets"]}
        require(set(listed)==set(expected_names) and len(desc["assets"])==len(expected_names),"route asset roster conflict")
        for name,a in listed.items():descriptor(name,a["sha256"],a["bytes"])
        path=out/(stem+".verified.json")
        def bind(r):
            require(r["kind"]==desc["kind"] and r["scope"]==desc["scope"] and r["rows"]==desc["rows"] and r["groups"]==desc["group_count"] and r["root_sha256"]==desc["root_sha256"] and r["partitions"]==parts and {n:x["reader_sha256"] for n,x in r["partition_row_sequence_pins"].items()}==pins,"route result differs from accepted index")
            require(sum(x["rows"] for x in r["partition_row_sequence_pins"].values())==r["rows"],"per-reader sequence census differs")
            return {n:source_route_census(desc["kind"],desc["scope"],source_counts[n],x["rows"]) for n,x in r["partition_row_sequence_pins"].items()}
        if path.exists():
            old=json.loads(path.read_text());require(old["asset_pins"]==listed and old["release_tag"]==tag,"prior verified route changed")
            old["unresolved_security_rows_excluded"]=bind(old)
            proofs.append(old);continue
        require(shutil.disk_usage(out).free>=sum(x["bytes"] for x in listed.values())+1_000_000_000,"bounded local readback disk unavailable")
        with tempfile.TemporaryDirectory(prefix=stem+"-",dir=out) as temp:
            td=Path(temp)
            for name,a in listed.items():actual(name,td/name,a["sha256"],a["bytes"])
            root=json.loads((td/(stem+".root.json")).read_text())
            require(root["source_commit"]==accepted["source_commit"] and root["archive_commit"]==accepted["archive_commit"] and root["reader_pins"]==pins,"route snapshot differs from accepted predecessor")
            r=verify_route(*(td/name for name in expected_names))
        r["unresolved_security_rows_excluded"]=bind(r)
        r.update(release_tag=tag,asset_pins=listed)
        with path.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
        proofs.append(r);print("ACCEPTED",stem,r["rows"],flush=True)
    desc=d["search"];listed={a["name"]:a for a in desc["assets"]}
    require(set(listed)=={"npx-search.bin","npx-search.root.json"} and len(desc["assets"])==2,"search asset roster")
    with tempfile.TemporaryDirectory(prefix="search-",dir=out) as temp:
        td=Path(temp)
        for name,a in listed.items():actual(name,td/name,a["sha256"],a["bytes"])
        search=verify_search(td/"npx-search.bin",td/"npx-search.root.json",d["source_commit"],d["archive_commit"],parts)
        require(search["rows"]==desc["rows"] and search["root_sha256"]==desc["root_sha256"],"search result differs from accepted index")
    result={"scope":"Full retained serving pack asset byte and row-sequence parity; hosting/source-query and independent release approval separate.",
            "release_tag":tag,"serving_index_sha256":pack.sha(ip),"source_commit":d["source_commit"],"archive_commit":d["archive_commit"],"predecessor_receipt_sha256":d["predecessor_receipt_sha256"],
            "verified_routes":len(proofs),"route_proofs":proofs,"search":search}
    with (out/"serving-full-readback.json").open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    return result

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ("data","manifest","directory","root","spool","release-metadata","accepted-receipt","out"):a.add_argument("--"+name,type=Path)
    x=a.parse_args()
    if x.release_metadata is not None:
        require(x.accepted_receipt is not None and x.out is not None,"release needs accepted receipt and output")
        r=verify_release(x.release_metadata,x.accepted_receipt,x.out)
        print(json.dumps({"verified_routes":r["verified_routes"],"search":r["search"]["rows"]},indent=2))
    else:
        require(all(getattr(x,k) is not None for k in ("data","manifest","directory","root","spool","out")),"route asset paths required")
        r=verify_route(x.data,x.manifest,x.directory,x.root,x.spool)
        with x.out.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
        print(json.dumps({k:v for k,v in r.items() if k!="partition_row_sequence_pins"},indent=2))
if __name__=="__main__":main()
