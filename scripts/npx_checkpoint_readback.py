#!/usr/bin/env python3
"""Independent, read-only checkpoint asset and SQLite verification; never writes production.

Verify actual bytes, not a successful Actions status. One shard at a time per worker,
and durable receipts keyed by the exact prior manifest and compressed asset SHA-256.
"""
import argparse
import concurrent.futures
import gzip
import hashlib
import json
import pathlib
import shutil
import sqlite3
import subprocess
import tempfile

BASE_TABLES = ("filings", "proposals", "vote_splits", "proposal_categories",
               "proposal_series", "proposal_managers", "ingestion_errors")
COUNT_TABLES = ("archive_inventory", "filings", "proposals", "vote_splits",
                "proposal_series", "proposal_categories", "annual_votes", "ingestion_errors")


def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def retrieve(asset, path):
    expected = asset["digest"].removeprefix("sha256:")
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".part")
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "900",
                        "--output", str(tmp), asset["browser_download_url"]], check=True)
        if tmp.stat().st_size != asset["size"] or sha(tmp) != expected:
            tmp.unlink(missing_ok=True)
            raise ValueError("release download digest/size mismatch: " + asset["name"])
        tmp.replace(path)
    if path.stat().st_size != asset["size"] or sha(path) != expected:
        raise ValueError("local release asset differs: " + asset["name"])
    return expected


def verify_pair(assets, number, out, baseline, source, archive, baseline_digest):
    stem = f"npx-p{number:02d}"
    ma, ga = assets[stem+".json"], assets[stem+".sqlite.gz"]
    mp = out/(stem+".json")
    manifest_digest = retrieve(ma, mp)
    m = json.loads(mp.read_text())
    assert m["partition"] == number and m["partition_count"] == 64
    assert m["source_commit"] == source and m["archive_commit"] == archive
    assert m["baseline_sha256"] == baseline_digest
    assert m["gzip_sha256"] == ga["digest"].removeprefix("sha256:")
    assert m["gzip_bytes"] == ga["size"]
    receipt = out/(stem+".verified.json")
    if receipt.exists():
        old = json.loads(receipt.read_text())
        if (old["manifest_sha256"], old["gzip_sha256"], old["database_sha256"],
                old["baseline_sha256"]) == (manifest_digest,m["gzip_sha256"],m["database_sha256"],baseline_digest):
            return old
        raise ValueError("checkpoint changed after independent verification: "+stem)
    with tempfile.TemporaryDirectory(prefix=stem+"-",dir=out) as temp:
        gz, dbpath = pathlib.Path(temp)/"db.gz", pathlib.Path(temp)/"db.sqlite"
        retrieve(ga, gz)
        with gzip.open(gz,"rb") as src, dbpath.open("wb") as dst:
            shutil.copyfileobj(src,dst,1024*1024)
        assert sha(dbpath)==m["database_sha256"]
        actual={}
        with sqlite3.connect(dbpath.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
            assert db.execute("PRAGMA quick_check").fetchone()==("ok",)
            assert db.execute("PRAGMA foreign_key_check").fetchone() is None
            assert db.execute("SELECT count(*) FROM archive_inventory WHERE CAST(filer_cik AS INTEGER)%64!=?",(number,)).fetchone()==(0,)
            for t in COUNT_TABLES:
                actual[t]=db.execute("SELECT count(*) FROM "+t).fetchone()[0]
                assert actual[t]==m[t],(stem,t,actual[t],m[t])
            assert db.execute("SELECT count(*) FROM archive_inventory WHERE archive_status='archived'").fetchone()==(m["archived"],)
            assert db.execute("SELECT count(*) FROM proposals p LEFT JOIN proposal_vote_metrics m USING(accession,ordinal) WHERE m.accession IS NULL").fetchone()==(0,)
            assert dict(db.execute("SELECT status,count(*) FROM proposal_vote_metrics GROUP BY status"))==m["vote_metric_coverage"]
            assert db.execute("SELECT count(*) FROM vote_eligibility").fetchone()==(m["eligible_denominator_proposals"],)
            assert [list(r) for r in db.execute("SELECT accession,error,attempts FROM ingestion_errors ORDER BY accession")]==m["error_detail"]
            for ticker,cusip in (("NVDA","67066G104"),("KDP","49271V100")):
                assert db.execute("SELECT count(*) FROM as_filed_votes WHERE security_id=?",("cusip:"+cusip,)).fetchone()==(m["issuer_probe"][ticker],)
            db.execute("ATTACH DATABASE ? AS base",(baseline.resolve().as_uri()+"?mode=ro&immutable=1",))
            preserved={}
            for t in BASE_TABLES:
                select=f"SELECT * FROM base.{t} WHERE accession IN (SELECT accession FROM main.archive_inventory)"
                expected=db.execute("SELECT count(*) FROM ("+select+")").fetchone()[0]
                assert expected==m["baseline_preserved"][t],(stem,t,expected,m["baseline_preserved"][t])
                assert db.execute(select+f" EXCEPT SELECT * FROM main.{t} LIMIT 1").fetchone() is None,(stem,t)
                preserved[t]=expected
    result={"partition":number,"manifest_sha256":manifest_digest,"gzip_sha256":m["gzip_sha256"],
            "database_sha256":m["database_sha256"],"baseline_sha256":baseline_digest,
            "sqlite_counts":actual,"baseline_exact":preserved,"archived":m["archived"],
            "unarchived":m["unarchived"],"unattempted_archived":m["unattempted_archived"],
            "held_error_accessions":m["held_error_accessions"],"issuer_probe":m["issuer_probe"],
            "eligible_denominator_proposals":m["eligible_denominator_proposals"]}
    receipt.write_text(json.dumps(result,indent=2)+"\n")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release-metadata",type=pathlib.Path,required=True)
    p.add_argument("--baseline-metadata",type=pathlib.Path,required=True)
    p.add_argument("--source-commit",required=True)
    p.add_argument("--archive-commit",required=True)
    p.add_argument("--baseline-sha256",required=True)
    p.add_argument("--out",type=pathlib.Path,required=True)
    p.add_argument("--workers",type=int,choices=(1,2),default=1)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    assets={a["name"]:a for a in json.loads(args.release_metadata.read_text())["assets"]}
    base={a["name"]:a for a in json.loads(args.baseline_metadata.read_text())["assets"]}
    bp=args.out/"baseline.sqlite"
    assert retrieve(base["voting.sqlite"],bp)==args.baseline_sha256
    with sqlite3.connect(bp.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        assert db.execute("PRAGMA quick_check").fetchone()==("ok",)
        for t,count in (("filings",107),("proposals",619817),("vote_splits",660390),("ingestion_errors",3)):
            assert db.execute("SELECT count(*) FROM "+t).fetchone()==(count,)
    numbers=[i for i in range(64) if {f"npx-p{i:02d}.json",f"npx-p{i:02d}.sqlite.gz"}<=assets.keys()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(verify_pair,assets,i,args.out,bp,args.source_commit,args.archive_commit,args.baseline_sha256):i for i in numbers}
        receipts=[]
        for f in concurrent.futures.as_completed(futures):
            receipt=f.result()
            receipts.append(receipt)
            print(json.dumps(receipt),flush=True)
    rollup={"partitions":len(receipts),"partition_ids":sorted(r["partition"] for r in receipts),
            "sqlite_counts":{t:sum(r["sqlite_counts"][t] for r in receipts) for t in COUNT_TABLES},
            "baseline_exact":{t:sum(r["baseline_exact"][t] for r in receipts) for t in BASE_TABLES},
            "archived":sum(r["archived"] for r in receipts),"unarchived":sum(r["unarchived"] for r in receipts),
            "unattempted_archived":sum(r["unattempted_archived"] for r in receipts),
            "held_error_accessions":sum(r["held_error_accessions"] for r in receipts)}
    (args.out/"rollup.json").write_text(json.dumps(rollup,indent=2)+"\n")
    print(json.dumps(rollup),flush=True)


if __name__=="__main__":
    main()
