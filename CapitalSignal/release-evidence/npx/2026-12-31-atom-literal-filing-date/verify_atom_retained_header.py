"""Offline raw-header provenance check for exact already-archived Atom identity.

No live SEC, writes to shared state, source discovery, or canonical admission.
Caller independently verifies source registry and retrieves existing pinned shard.
"""
import argparse,datetime as dt,gzip,hashlib,io,json,pathlib,re,tarfile

def require(ok,reason):
    if not ok: raise ValueError(reason)

def sha(b): return hashlib.sha256(b).hexdigest()

def verify(inputs,tar,accession):
    require(inputs.is_file() and not inputs.is_symlink() and inputs.stat().st_size<=100_000,"bounded input")
    ib=inputs.read_bytes()
    all_rows=json.loads(ib)
    rows=[r for r in all_rows if r.get("accession")==accession]
    require(len(rows)==1,"exact selected identity")
    r=rows[0]
    require(r["form"] in ("N-PX","N-PX/A") and r["discovery_source"]=="sec_latest_filings_atom","Atom provenance")
    require(tar.is_file() and not tar.is_symlink() and 0<tar.stat().st_size<=60_000_000,"shard bounds")
    with tar.open("rb") as f: tsha=hashlib.file_digest(f,"sha256").hexdigest()
    require(tsha==r["release_asset_sha256"],"shard digest")
    with tarfile.open(tar,"r:") as t:
        members=[m for m in t if m.name in {r["raw_file"],"MANIFEST.json"}]
        require(sorted(m.name for m in members)==sorted([r["raw_file"],"MANIFEST.json"]),"unique archive members")
        require(all(m.isfile() and 0<m.size<=1_000_000 for m in members),"member bounds")
        manifest=json.load(t.extractfile("MANIFEST.json"))
        matches=[m for m in manifest if m["accession"]==accession]
        require(matches==[{"accession":r["accession"],"member":r["raw_file"],"sha256":r["sha256"],"source":r["source"]}],"exact manifest")
        gz=t.extractfile(r["raw_file"]).read()
    require(len(gz)==r["archive_bytes"],"gzip size")
    require(type(r["raw_bytes"]) is int and 0<r["raw_bytes"]<=2_000_000,"raw bound")
    with gzip.GzipFile(fileobj=io.BytesIO(gz)) as f: raw=f.read(r["raw_bytes"]+1)
    require(len(raw)==r["raw_bytes"] and sha(raw)==r["sha256"],"raw source digest and size")
    require(raw.count(b"</SEC-HEADER>")==1,"header delimiter")
    h=raw.split(b"</SEC-HEADER>",1)[0]
    fields={}
    for label in ("ACCESSION NUMBER","CONFORMED SUBMISSION TYPE","FILED AS OF DATE","CENTRAL INDEX KEY","CONFORMED PERIOD OF REPORT"):
        fields[label]=[v.decode() for v in re.findall(rb"(?mi)^[ \t]*"+label.encode()+rb":[ \t]*([^\r\n]+?)[ \t]*\r?$",h)]
    for label,value in (("ACCESSION NUMBER",r["accession"]),("CONFORMED SUBMISSION TYPE",r["form"]),("FILED AS OF DATE",r["filing_date"].replace("-","")),("CENTRAL INDEX KEY",r["cik"])):
        require(fields[label]==[value],"literal SEC header disagreement: "+label)
    require(len(fields["CONFORMED PERIOD OF REPORT"])==1,"one reporting cycle")
    ac=[v.decode() for v in re.findall(rb"<ACCEPTANCE-DATETIME>(\d{14})",h)]
    return {"source":r,"input_sha256":sha(ib),"tar_bytes":tar.stat().st_size,"tar_sha256":tsha,
        "member_gzip_sha256":sha(gz),"raw_sha256":sha(raw),"raw_bytes":len(raw),"manifest_record":matches[0],
        "header":fields,"acceptance_datetime_literal":ac,"independent_actual_raw_date_match":True,
        "scope":"one already archived Atom-tagged original; not underlying Atom payload or remaining 27",
        "observed_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"sec_requests":0,"admission":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--inputs",type=pathlib.Path,required=True)
    p.add_argument("--tar",type=pathlib.Path,required=True)
    p.add_argument("--accession",required=True)
    p.add_argument("--output",type=pathlib.Path,required=True)
    a=p.parse_args()
    result=verify(a.inputs,a.tar,a.accession)
    with a.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2);f.write("\n")
