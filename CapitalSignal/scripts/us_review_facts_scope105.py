"""Reconcile two exact retained cache vintages with the immutable pilot SQL."""
from contextlib import closing
from datetime import datetime
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sqlite3
import sys

DB = "d09129748c9a0c5446905a2060f80cc7a537df7b2463becdfa4012d2bca719de"
REV = "663e4a09e5136c855905bc39899a6c43604364a2"
CURRENT = "1a45a15e8ed54feb8e4470e4b6f2a6f153f3e43d"
PINS = {
    "0000064040": ("548878618c57ce64c696e5842d65d19ffa8b0d8f71dfde5f0cabc523fb130440",
                   "ba65fd72835bd5648df4878df206287e2e071faac5805c42783764d403535ee4"),
    "0000320193": ("ade6f81949e0f6ba938573c51b6864fb5043e397d5b1953f858e6ca600b444ce",
                   "9952320619a3eeb8734ff6e309497d1ed1753f1ec480ca207dbac8c225b47199"),
    "0001045810": ("651673df8e957c6a9aa09a9fb4c19ef12b2fb6dcb20c1c5d4f15b2eb309bfa87",
                   "190425d7ab7caf64c0836319e5a6c07f2b81652f02be21c4b69d3d58af90ec9e"),
    "0001418135": ("b21a708790ce763050272cb4f97c35480ea215631fab023c4084679aecd3e35b",
                   "bb32c478bfc03727a963c1b29852a50905f2d545e544b2e1cf9a545d98d74d0f"),
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def line(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def digest(raw):
    return sha256(raw).hexdigest()


def read(path, pin):
    raw = path.read_bytes()
    check(digest(raw)==pin,"digest "+path.name)
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)


def vintage(folder, cik, pins):
    facts = read(folder/"companyfacts"/(cik+".json.gz"),pins[0])
    filed = read(folder/"filed_statements"/(cik+".json"),pins[1])
    history = filed["quarterly_history"]
    ft,st = facts.pop("retrieved_at"),filed.pop("retrieved_at")
    check(filed["cik"]==cik and history.pop("source_sha256")==pins[0] and
          history.pop("retrieved_at")==ft and history["source_url"]==facts["source_url"],
          "history provenance")
    return dict(companyfacts=pins[0],filed=pins[1],facts_at=ft,filed_at=st,
                content=digest(line([facts,filed])))


def reconcile(sql, old, new, pack, dep):
    check(digest(sql.read_bytes())==DB,"SQL generation")
    sources = read(pack/"sources.json","6a873e54449bc6e0c3e1e2dcd7ab74c8cf8abb008d698c3ff1919975cc1165af")
    bindings = read(dep/"dependencies.json","26da0b673997a2ef063b21c36b960031e98abf6a139fcc67e01423849740b032")
    rows = read(dep/"review.json","08e0c050b78d45f60437496e11c011b0994c895a3a447554d0fcd092f2e91fed")
    used = {key for row in rows for key in row["input_ids"]}
    check(len(used)==186,"operands")
    result = {}
    with closing(sqlite3.connect(sql.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        check(db.execute("SELECT * FROM snapshot_contract").fetchall()==[(1,"3.0",REV)],"contract")
        db.row_factory = sqlite3.Row
        for cik,new_pins in PINS.items():
            pins = dict(db.execute("SELECT kind,sha256 FROM source_file WHERE cik=?",(cik,)))
            before = vintage(old,cik,(pins["companyfacts"],pins["filed_statements"]))
            after = vintage(new,cik,new_pins)
            check(before["content"]==after["content"] and all(
                datetime.fromisoformat(after[k])>=datetime.fromisoformat(before[k])
                for k in ("facts_at","filed_at")),"source drift")
            cells = {}
            for key in sorted(used):
                b = bindings[key]
                if b["cik"]!=cik:
                    continue
                sid = b["statement_id"]
                check(sid and sid not in cells and not b["reason"] and b["source_ids"],"cell")
                cells[sid] = b["source_ids"]
            needed = {fid for ids in cells.values() for fid in ids}
            found = {}
            for row in db.execute("SELECT * FROM fact WHERE cik=?",(cik,)):
                fact = dict(row)
                fid = digest(line(fact))
                if fid in needed:
                    check(fid not in found and line(fact)==line(sources[fid]) and
                          fact["filed"]<="2026-12-27" and fact["accession"],"SQL fact")
                    found[fid] = fact
            check(found.keys()==needed,"SQL coverage")
            result[cik] = dict(before=before,after=after,cells=cells,facts=found)
    check(sum(len(x["facts"]) for x in result.values())==180,"fact denominator")
    return dict(sql=DB,revision=REV,current=CURRENT,issuers=result)


if __name__=="__main__":
    sys.stdout.buffer.write(line(reconcile(*map(Path,sys.argv[1:]))))
