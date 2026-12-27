#!/usr/bin/env python3
"""Resumable, nonproduction N-PX processing; all accessions of a CIK stay together.

Reuse the exact previously verified candidate and the read-only archived originals.
A published shard is a checkpoint, not a full-year or production release.
"""
import argparse
import gzip
import hashlib
import io
import tarfile
import tempfile
from contextlib import contextmanager
import json
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import subprocess
import time

import npx_voting as npx
import sec_history

PARTITIONS = 64
MAX_ASSET_BYTES = 1_500_000_000
BASE_TABLES = ("filings", "proposals", "vote_splits", "proposal_categories",
               "proposal_series", "proposal_managers", "ingestion_errors")
DERIVED_TABLES = ("proposal_vote_metrics", "vote_split_classifications", "vote_eligibility")

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def partition(cik):
    cik = str(cik).removeprefix("cik:")
    if not cik.isdigit() or not (1 <= len(cik) <= 10):
        raise ValueError("invalid CIK for partition")
    return int(cik) % PARTITIONS

def load_inventory(root):
    history = Path(root)/"history"
    candidates = {}
    for p in sorted((history/"catalogue").glob("2026*.json.gz")):
        entries = sec_history.load(p, [])
        if not isinstance(entries, list):
            raise ValueError("unexpected catalogue structure")
        for r in entries:
            if r.get("form") in npx.FORMS and r.get("filing_date","").startswith("2026"):
                candidates[r["accession"]] = dict(r, status="discovered")
    for accession,r in sec_history.load(history/"archive_state.json.gz",{}).items():
        if r.get("form") in npx.FORMS and r.get("filing_date","").startswith("2026"):
            if accession not in candidates:
                candidates[accession] = dict(r, archive_outside_catalogue=True)
            else:
                catalogue=candidates[accession]
                if (str(catalogue["cik"]).zfill(10), catalogue["form"], catalogue["filing_date"]) != (str(r["cik"]).zfill(10),r["form"],r["filing_date"]):
                    raise ValueError("archive and catalogue identity conflict: "+accession)
                candidates[accession]=dict(r)
    if not candidates:
        raise ValueError("empty calendar-2026 N-PX inventory")
    for a,r in candidates.items():
        if r["status"]=="archived" and (not r.get("sha256") or not r.get("raw_file")):
            raise ValueError("archived original lacks checksum or path: "+a)
    return candidates

def inventory_fingerprint(entries):
    # Fingerprint admissions, not the placement of identical originals in release shards.
    return hashlib.sha256(json.dumps(
        sorted((a,str(r["cik"]).zfill(10),r["name"],r["form"],r["filing_date"],r["source"],r["status"],r.get("sha256"))
               for a,r in entries.items()),separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def validate_prior(db, entries):
    for a,cik,name,form,filing_date,source,status,digest in db.execute("SELECT * FROM archive_inventory"):
        r=entries.get(a)
        if r is None:
            raise ValueError("prior accession absent from current inventory: "+a)
        if (cik,form,filing_date)!=(str(r["cik"]).zfill(10),r["form"],r["filing_date"]):
            raise ValueError("prior accession identity changed: "+a)
        if digest and digest!=r.get("sha256"):
            raise ValueError("prior original digest changed: "+a)
        if status=="archived" and r["status"]!="archived":
            raise ValueError("archived original disappeared from latest inventory: "+a)

def seed_shard(path, baseline, entries, number):
    """Copy exact prior rows to their CIK shard; seed full assigned inventory first."""
    if path.exists():
        raise ValueError("seed destination exists")
    db=sqlite3.connect(path.resolve().as_uri()+"?mode=rwc",uri=True)
    db.executescript(npx.SCHEMA.read_text())
    try:
        npx.inventory(db, entries.items())
        db.execute("ATTACH DATABASE ? AS prior", (Path(baseline).resolve().as_uri()+"?mode=ro&immutable=1",))
        # Confirm every archived accession from the old candidate that routes to this
        # partition still has its exact identity and checksum in the newer snapshot.
        old=db.execute("SELECT * FROM prior.archive_inventory WHERE CAST(filer_cik AS INTEGER)%?=?",(PARTITIONS,number)).fetchall()
        for row in old:
            a,cik,name,form,filing_date,source,status,digest=row
            r=entries.get(a)
            if r is None or (cik,form,filing_date)!=(str(r["cik"]).zfill(10),r["form"],r["filing_date"]):
                raise ValueError("baseline accession absent or identity changed: "+a)
            if digest and digest!=r.get("sha256"):
                raise ValueError("baseline checksum changed: "+a)
            if status=="archived" and r["status"]!="archived":
                raise ValueError("baseline archive unavailable: "+a)
        available={r[0] for r in db.execute("SELECT name FROM prior.sqlite_master WHERE type='table'")}
        counts={}
        with db:
            for table in BASE_TABLES+DERIVED_TABLES:
                if table not in available:
                    if table in BASE_TABLES: raise ValueError("baseline table missing: "+table)
                    continue
                clause=f"SELECT * FROM prior.{table} WHERE accession IN (SELECT accession FROM main.archive_inventory)"
                db.execute(f"INSERT INTO main.{table} {clause}")
                transferred=db.execute(f"SELECT count(*) FROM main.{table}").fetchone()[0]
                expected=db.execute(f"SELECT count(*) FROM ({clause})").fetchone()[0]
                if transferred!=expected or db.execute(f"{clause} EXCEPT SELECT * FROM main.{table} LIMIT 1").fetchone():
                    raise ValueError("baseline row preservation failure: "+table)
                counts[table]=transferred
        db.execute("DETACH DATABASE prior")
        while npx.backfill_vote_metrics(db,10000):
            pass
        return db,counts
    except BaseException:
        db.close()
        raise

def recover_shard(path, compressed, checkpoint, entries, number, baseline_digest):
    if checkpoint["partition"]!=number or checkpoint["partition_count"]!=PARTITIONS:
        raise ValueError("checkpoint partition mismatch")
    if checkpoint["baseline_sha256"]!=baseline_digest or sha(compressed)!=checkpoint["gzip_sha256"]:
        raise ValueError("checkpoint baseline or gzip digest mismatch")
    with gzip.open(compressed,"rb") as src,path.open("wb") as dst:
        shutil.copyfileobj(src,dst,1024*1024)
    if sha(path)!=checkpoint["database_sha256"]:
        raise ValueError("resume database digest mismatch")
    db=npx.open_db(path)
    try:
        if db.execute("PRAGMA quick_check").fetchone()!=("ok",):
            raise ValueError("resume integrity failure")
        if db.execute("SELECT count(*) FROM archive_inventory WHERE CAST(filer_cik AS INTEGER)%?!=?",(PARTITIONS,number)).fetchone()[0]:
            raise ValueError("CIK shard isolation violation")
        validate_prior(db,entries)
        npx.inventory(db,entries.items())
        while npx.backfill_vote_metrics(db,10000): pass
        return db,checkpoint["baseline_preserved"]
    except BaseException:
        db.close()
        raise

@contextmanager
def original(root, record):
    """Read a cached/released original, or fetch the exact archived git blob."""
    if (root/record["raw_file"]).is_file() or record.get("release_asset_url"):
        with npx.original_stream(root,record) as source:
            yield source
        return
    raw_path=PurePosixPath(record["raw_file"])
    if raw_path.is_absolute() or ".." in raw_path.parts:
        raise ValueError("unsafe raw path")
    repo=Path(subprocess.check_output(["git","-C",str(root),"rev-parse","--show-toplevel"],text=True).strip())
    gitpath=(root.resolve().relative_to(repo)/raw_path).as_posix()
    with tempfile.TemporaryFile() as raw:
        subprocess.run(["git","-C",str(repo),"show","HEAD:"+gitpath],stdout=raw,stderr=subprocess.PIPE,check=True)
        raw.seek(0)
        with gzip.GzipFile(fileobj=raw,mode="rb") as source:
            yield source

def stage_originals(root, entries, baseline_done, cache, max_bytes, deadline):
    """Group by immutable release asset; extract each archive once within a disk cap."""
    cache.mkdir(parents=True,exist_ok=True)
    grouped={}
    for a,r in entries.items():
        if a not in baseline_done and r["status"]=="archived" and r.get("release_asset_url") and not (root/r["raw_file"]).is_file():
            grouped.setdefault((r["release_asset_url"],r["release_asset_sha256"]),[]).append((a,r))
    used=count=0
    failures={}
    for key,items in sorted(grouped.items(),key=lambda kv:(not any("2026-07-01"<=r["filing_date"]<="2026-09-30" for _,r in kv[1]),kv[0])):
        if used>=max_bytes or time.monotonic()>=deadline or shutil.disk_usage(cache).free<3_000_000_000:
            break
        wanted={r["raw_file"]:(a,r) for a,r in items}
        try:
            payload=sec_history.release_bytes(*key)
            with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
                for member in archive:
                    if member.name not in wanted or not member.isfile(): continue
                    a,r=wanted.pop(member.name)
                    if member.size>max_bytes-used: continue
                    path=cache/(a+".txt.gz")
                    source=archive.extractfile(member)
                    if source is None: raise ValueError("archive member unavailable")
                    with source,path.open("wb") as out:
                        shutil.copyfileobj(source,out,1024*1024)
                    if path.stat().st_size!=member.size:
                        path.unlink(missing_ok=True)
                        raise ValueError("archive member length mismatch")
                    # Only location changes; original decompressed checksum stays immutable
                    # and is verified transactionally by npx.ingest_stream.
                    r["raw_file"]=str(path.resolve())
                    used+=member.size
                    count+=1
                    if time.monotonic()>=deadline: break
        except Exception as e:
            failures[key[0]]=str(e)[:400]
            print(json.dumps({"archive_prefetch_hold":key[0],"error":str(e)[:400]}),flush=True)
    return {"cached_originals":count,"cached_bytes":used,"failed_archive_assets":failures}

def queue(db, entries, retry_errors=False):
    done={r[0] for r in db.execute("SELECT accession FROM filings")}
    failures={r[0]:(r[1],r[2]) for r in db.execute("SELECT accession,attempts,error FROM ingestion_errors")}
    # Keep prior exact reconciliation holds; one new attempt for each fresh accession.
    # An explicit retry run may retry transient failures, but deterministic source errors
    # never enter annual analytics without a separately reviewed correction.
    return sorted(((a,r) for a,r in entries.items()
                   if r["status"]=="archived" and a not in done
                   and (a not in failures or (retry_errors and failures[a][0]<3 and any(term in failures[a][1].lower() for term in ("timeout","timed out","connection","http error 5","http error 429","archive prefetch failed")) and not any(term in failures[a][1].lower() for term in ("checksum","reconcile","unsafe xml","immutable"))))),
                  key=lambda ar:(not ("2026-07-01"<=ar[1]["filing_date"]<="2026-09-30"),
                                 ar[1].get("release_asset_url",""),ar[0]))

def process(db, entries, root, deadline, max_new, retry_errors, failed_assets=None):
    start=time.monotonic()
    attempted=success=0
    for a,r in queue(db,entries,retry_errors)[:max_new]:
        if time.monotonic()>=deadline or shutil.disk_usage(root).free<2_000_000_000:
            break
        attempted+=1
        try:
            if failed_assets and r.get("release_asset_url") in failed_assets and not (root/r["raw_file"]).is_file():
                raise ValueError("archive prefetch failed: "+failed_assets[r["release_asset_url"]])
            with original(root,r) as source:
                success+=int(npx.ingest_stream(db,a,source))
        except Exception as exc:
            with db:
                db.execute("""INSERT INTO ingestion_errors VALUES(?,?,?,1) ON CONFLICT(accession)
                   DO UPDATE SET attempted_at=excluded.attempted_at,error=excluded.error,attempts=attempts+1""",
                   (a,npx.now(),str(exc)[:500]))
    return {"attempted":attempted,"new_filings":success,"elapsed_seconds":round(time.monotonic()-start,3)}

def checkpoint(db, path, entries, number, source_commit, archive_commit, baseline_digest, baseline_counts, progress):
    report=npx.manifest(db,source_commit)
    # Separate unattempted backlog and explicitly quarantined errors.
    pending=db.execute("""SELECT count(*) FROM archive_inventory a LEFT JOIN filings f USING(accession)
       LEFT JOIN ingestion_errors e USING(accession)
       WHERE a.archive_status='archived' AND f.accession IS NULL AND e.accession IS NULL""").fetchone()[0]
    held=db.execute("""SELECT count(*) FROM archive_inventory a JOIN ingestion_errors e USING(accession)
       LEFT JOIN filings f USING(accession) WHERE f.accession IS NULL""").fetchone()[0]
    archived=db.execute("SELECT count(*) FROM archive_inventory WHERE archive_status='archived'").fetchone()[0]
    report.update({"partition":number,"partition_count":PARTITIONS,"archive_commit":archive_commit,
        "baseline_sha256":baseline_digest,"baseline_preserved":baseline_counts,
        "inventory_fingerprint":inventory_fingerprint(entries),"archived":archived,
        "unarchived":len(entries)-archived,"unattempted_archived":pending,"held_error_accessions":held,
        "progress":progress,"scope":"calendar 2026 N-PX isolated CIK shard; never market-wide or production"})
    if db.execute("SELECT count(*) FROM archive_inventory WHERE CAST(filer_cik AS INTEGER)%?!=?",(PARTITIONS,number)).fetchone()[0]:
        raise ValueError("CIK partition isolation violation")
    # A validation hold or unknown classification is not collapsed to zero.
    if report["vote_metric_unclassified"]:
        raise ValueError("derived metric backfill incomplete")
    db.close()
    report["database_sha256"]=sha(path)
    compressed=path.with_suffix(".sqlite.gz")
    with path.open("rb") as src,compressed.open("wb") as out,gzip.GzipFile(filename="",fileobj=out,mode="wb",mtime=0,compresslevel=3) as dst:
        shutil.copyfileobj(src,dst,1024*1024)
    if compressed.stat().st_size>=MAX_ASSET_BYTES:
        raise ValueError("compressed shard exceeds bounded asset cap; split only by full CIK")
    report["gzip_sha256"]=sha(compressed)
    report["gzip_bytes"]=compressed.stat().st_size
    manifest_path=path.with_suffix(".json")
    manifest_path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    return report,compressed,manifest_path

def gh(*args):
    return subprocess.run(["gh",*map(str,args)],check=True,text=True,capture_output=True).stdout

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive-root",type=Path,required=True)
    ap.add_argument("--baseline",type=Path,required=True)
    ap.add_argument("--baseline-sha256",required=True)
    ap.add_argument("--archive-commit",required=True)
    ap.add_argument("--source-commit",required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--partition-start",type=int,default=0)
    ap.add_argument("--partition-stop",type=int,default=PARTITIONS)
    ap.add_argument("--seconds",type=int,default=14400)
    ap.add_argument("--per-partition-seconds",type=int,default=180)
    ap.add_argument("--cache-bytes",type=int,default=3_000_000_000)
    ap.add_argument("--cache-seconds",type=int,default=1200)
    ap.add_argument("--max-new-per-partition",type=int,default=100000)
    ap.add_argument("--release-tag")
    ap.add_argument("--resume-release")
    ap.add_argument("--retry-errors",action="store_true")
    args=ap.parse_args()
    if not 0<=args.partition_start<args.partition_stop<=PARTITIONS or args.seconds<1 or args.max_new_per_partition<1:
        ap.error("invalid partition or batch bounds")
    if sha(args.baseline)!=args.baseline_sha256:
        raise ValueError("immutable baseline checksum mismatch")
    source=load_inventory(args.archive_root)
    with sqlite3.connect(args.baseline.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as baseline:
        validate_prior(baseline,source)
        baseline_counts={t:baseline.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in BASE_TABLES}
        baseline_done={a for (a,) in baseline.execute("SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors")}
    groups={i:{} for i in range(PARTITIONS)}
    for a,r in source.items():
        groups[partition(r["cik"])][a]=r
    args.out.mkdir(parents=True,exist_ok=True)
    resume_assets=set()
    if args.resume_release:
        resume_assets={a["name"] for a in json.loads(gh("release","view",args.resume_release,"--json","assets"))["assets"]}
    deadline=time.monotonic()+args.seconds
    summaries=[]
    cache_report={"cached_originals":0,"cached_bytes":0,"failed_archive_assets":{}}
    selected={a:r for i in range(args.partition_start,args.partition_stop) for a,r in groups[i].items()}
    if args.cache_bytes>0 and args.cache_seconds>0:
        cache_report=stage_originals(args.archive_root,selected,baseline_done,args.out/"raw-cache",args.cache_bytes,min(deadline,time.monotonic()+args.cache_seconds))
        print(json.dumps({"prefetch":cache_report}),flush=True)
    for i in range(args.partition_start,args.partition_stop):
        if time.monotonic()>=deadline or shutil.disk_usage(args.out).free<2_000_000_000:
            break
        stem=f"npx-p{i:02d}"
        path=args.out/(stem+".sqlite")
        entries=groups[i]
        resume_json=stem+".json"
        resume_gzip=stem+".sqlite.gz"
        if args.resume_release and {resume_json,resume_gzip}<=resume_assets:
            gh("release","download",args.resume_release,"--pattern",resume_json,"--dir",args.out)
            previous=json.loads((args.out/resume_json).read_text())
            gh("release","download",args.resume_release,"--pattern",resume_gzip,"--dir",args.out)
            db,counts=recover_shard(path,args.out/resume_gzip,previous,entries,i,args.baseline_sha256)
            (args.out/resume_gzip).unlink()
        else:
            db,counts=seed_shard(path,args.baseline,entries,i)
        shard_deadline=min(deadline,time.monotonic()+args.per_partition_seconds) if args.per_partition_seconds>0 else deadline
        progress=process(db,entries,args.archive_root,shard_deadline,args.max_new_per_partition,args.retry_errors,cache_report["failed_archive_assets"])
        report,compressed,manifest=checkpoint(db,path,entries,i,args.source_commit,args.archive_commit,args.baseline_sha256,counts,progress)
        # Retain each independently verified shard before proceeding. No replacement
        # of a prior release asset and no single monolithic database size ceiling.
        if args.release_tag:
            gh("release","upload",args.release_tag,compressed,manifest)
            compressed.unlink()
            path.unlink()
        summaries.append({k:report[k] for k in ("partition","archive_inventory","archived","unarchived","filings","proposals","vote_splits","annual_votes","unattempted_archived","held_error_accessions","filing_states","vote_metric_coverage","baseline_preserved","gzip_sha256","database_sha256","gzip_bytes","progress")})
        print(json.dumps(summaries[-1]),flush=True)
    manifest={"partition_count":PARTITIONS,"archive_commit":args.archive_commit,"source_commit":args.source_commit,
              "baseline_sha256":args.baseline_sha256,"baseline_counts":baseline_counts,
              "catalogue_accessions":len(source),"catalogue_archived":sum(r["status"]=="archived" for r in source.values()),
              "archive_outside_catalogue":sum(bool(r.get("archive_outside_catalogue")) for r in source.values()),
              "prefetch":cache_report,"partitions":summaries,"completed_checkpoint_partitions":len(summaries),
              "all_partitions_checkpointed":len(summaries)==PARTITIONS,
              "scope":"isolated candidate; no production; incomplete until all partitions and review pass"}
    if len(summaries)==PARTITIONS:
        assert sum(r["archive_inventory"] for r in summaries)==len(source)
        for t,v in baseline_counts.items():
            if sum(r["baseline_preserved"].get(t,0) for r in summaries)!=v:
                raise ValueError("global baseline preservation count failed: "+t)
    for key in ("archive_inventory","archived","unarchived","filings","proposals","vote_splits","annual_votes","unattempted_archived","held_error_accessions"):
        manifest[key]=sum(s[key] for s in summaries)
    index=args.out/"partition-index.json"
    index.write_text(json.dumps(manifest,indent=2)+"\n")
    if args.release_tag: gh("release","upload",args.release_tag,index)
    print(json.dumps({k:v for k,v in manifest.items() if k!="partitions"}),flush=True)
    if not summaries: raise SystemExit("no newly verified partition checkpoint")

if __name__=="__main__":
    main()
