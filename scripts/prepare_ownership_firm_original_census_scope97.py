"""Residual firm 13F market-to-review census, never a source or approval writer."""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryFile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_ownership_firm_replacement_completeness_scope96 as base
from prepare_ownership_firm_replacement_completeness_scope96 import (
    PERIOD, check, key, line, pinned, prev)

PINS = {
    "scope95/out/sources.json": "a8e8b42fec537b57811c2a8c232ff19517f58b41dfafc0d66dc0ae9daf351b8a",
    "scope96/out/sources.json": "65ab888ad748c5f1b2d3212a5aa3ffcdd5c6bfc156a935bf1e679d9c6cc36636",
    "Scope68/transport/oracle.json": "b746d54224f635b5444ddcbf31f785286e6629915e4f56afe9411cbac9bb59d3",
    "Scope62/input/firm-position-disclosure-98.jsonl": "7564b969c620823575045dad2b608180aa8a17cab174e01e3c3ea9a5dfe9710f",
    "scope87/out/filings.json.gz": base.TRANSPORT,
    "scope95/market.json": prev.MARKET,
}
PREFIX = b"firm/13F/scope59/v1\n"
EMPTY = b',"original",null,null,null,null]\n'


def inputs(root):
    additive, replacements, oracle, dates, compressed, market = (
        pinned(root/name, pin) for name, pin in PINS.items())
    delegated = json.loads(additive) | json.loads(replacements)
    transport = json.loads(gzip.decompress(compressed))
    oracle, market = json.loads(oracle), json.loads(market)
    check(oracle["domain"] == "firm" and oracle["period"] == PERIOD and
          market["tag"] == base.MARKET and oracle["source"] == base.PARQUET ==
          market["assets"]["ownership-firm.parquet"]["sha256"], "generation")
    reports = {a:t for a,t in transport.items() if a not in delegated}
    holds = {}
    for a,n,why in oracle["holds"]:
        k = key(a,n)
        if a not in delegated:
            check(k not in holds and a not in reports, "hold overlaps")
            holds[k] = why
    denied = {a for a,n in holds}
    check(len(delegated)==122 and len(reports)==8635 and len(holds)==8265 and
          len(denied)==26 and len({r["reporter"] for r in reports.values()})==8635,
          "residual scope")
    tree = json.loads((root/"scope86/tree.json").read_bytes())["tree"]
    data = b"".join((e["mode"]+" "+e["path"]+"\0").encode()+bytes.fromhex(e["sha"]) for e in tree)
    check(prev.git("tree",data)==prev.TREE,"normalized tree")
    blobs = {e["path"]:e["sha"] for e in tree}
    del data,tree
    refs = base.archive_refs(root/"scope94/current.gz",reports.keys() | denied)
    held = {}
    for a,x in refs.items():
        reporter = "cik:"+x["cik"]
        check(x["status"]=="archived" and x["accession"]==a and
              x["form"] in ("13F-HR","13F-HR/A"),"archive")
        evidence = dict(blob=blobs[a+".json.gz"],asset=x["release_asset_url"],
                        asset_sha256=x["release_asset_sha256"],member=x["raw_file"])
        if a in denied:
            held[a] = dict(evidence,reporter=reporter,source=x["source"],day=x["filing_date"],
                           form=x["form"],raw_sha256=x["sha256"])
        else:
            r = reports[a]
            check(r["reporter"]==reporter and r["revision"]=="original" and
                  x["form"]==r["form"]=="13F-HR" and r["source"]==x["source"] and
                  r["day"]==x["filing_date"] and r["raw_sha256"]==x["sha256"],"provenance")
            r.update(evidence)
    groups = [{r["reporter"] for r in d.values()} for d in (reports,held,delegated)]
    check(sum(map(len,groups))==len(set.union(*groups)), "manager crossover")
    clocks = {}
    for c in map(json.loads,dates.splitlines()):
        k = key(c["accession"],c["source_row"])
        r = reports[k[0]]
        check(k not in clocks and c["domain"]=="firm" and c["portfolio_date"]==PERIOD and
              c["reporter_id"]==r["reporter"] and c["raw_sha256"]==r["raw_sha256"] and
              c["filing_date"]==r["day"],"clock provenance")
        clocks[k] = c
    check(len(clocks)==98,"clock denominator")
    return reports,held,holds,delegated,clocks


def identity(row,r):
    check(len(row)==11 and row[2]==r["reporter"] and row[8]==r["day"] and
          row[9]==r["source"] and row[10]==PERIOD,"identity or period")


def fingerprint(items,r,suffixes=None):
    plain, ordinals, leaf = sha256(),sha256(),sha256(PREFIX)
    check(items and len(items)==r["rows"] and min(items)==r["first"] and
          max(items)==r["last"],"ordinal coverage")
    for n in sorted(items):
        raw = items[n]
        plain.update(raw)
        ordinals.update(n.to_bytes(8,"big"))
        if suffixes is not None:
            leaf.update(raw[:-2]+suffixes.get(n,EMPTY))
    check(ordinals.hexdigest()==r["ordinal_sha256"],"ordinal drift")
    if suffixes is not None:
        check(len(suffixes)==r["clocks"] and leaf.hexdigest()==r["leaf"],"review drift")
    return plain.hexdigest()


def partition(rows,reports,held,holds,delegated,clocks,files):
    # Input is ordered by security. Spill to anonymous private files, never a DB.
    buckets = {a:files[i%len(files)] for i,a in enumerate(sorted(reports))}
    remaining = set(holds)
    suffixes = defaultdict(dict)
    skips = 0
    rejected = []
    for row in rows:
        a,n = k = key(row[6],row[7])
        if a in delegated:
            check(row[2]==delegated[a]["reporter"],"delegated reporter")
            skips += 1
            continue
        if a in held:
            identity(row,held[a])
            check(k in remaining,"unexpected held key")
            remaining.remove(k)
            rejected.append([a,n,holds[k],prev.digest(line(row))])
            continue
        check(a in reports,"unknown accession")
        identity(row,reports[a])
        if k in clocks:
            c = clocks[k]
            check(c["security_id"]==row[0],"clock security")
            suffixes[a][n] = b','+line(["original",c["position_first_public_filed_on"],
                c["position_latest_public_update_on"],c["sec_accepted_at"],c["raw_sha256"]])[1:]
        buckets[a].write(a.encode()+b" "+str(n).encode()+b" "+line(row))
    check(not remaining,"missing held keys")
    check(sum(map(len,suffixes.values()))==len(clocks),"missing clock")
    return sorted(rejected),suffixes,skips


def census(rows,reports,held,holds,delegated,clocks,scratch):
    seen = set()
    with ExitStack() as stack:
        files = [stack.enter_context(TemporaryFile(dir=scratch)) for _ in range(96)]
        rejected,suffixes,skips = partition(rows,reports,held,holds,delegated,clocks,files)
        for f in files:
            f.seek(0)
            groups = defaultdict(dict)
            for rec in f:
                name,ordinal,raw = rec.split(b" ",2)
                a,n = name.decode(),int(ordinal)
                check(n not in groups[a],"repeated ordinal")
                groups[a][n] = raw
            for a,items in groups.items():
                check(a not in seen,"split accession")
                seen.add(a)
                reports[a]["projection"] = fingerprint(items,reports[a],suffixes[a])
            f.close()
    check(seen==reports.keys(),"missing filing")
    return rejected,skips


def build(root,out):
    reports,held,holds,delegated,clocks = inputs(root)
    # Pass every market row through the partition, including completely held filings.
    all_sources = reports | held | delegated
    rows = base.market_rows(root/"scope96/ownership-firm.parquet",all_sources)
    rejected,skips = census(rows,reports,held,holds,delegated,clocks,out.parent)
    parts = [sum(r["rows"] for r in reports.values() if r["part"]==i) for i in range(3)]
    check(sum(parts)==3310734 and sum(parts)+skips+len(rejected)==3436018,"market census")
    files = {"originals.json.gz":gzip.compress(line(reports),mtime=0),
             "held.json":line(held),"excluded.jsonl":b"".join(map(line,rejected)),
             "baseline-clocks.jsonl":b"".join(line(clocks[k]) for k in sorted(clocks))}
    receipt = dict(domain="firm",period=PERIOD,market=base.MARKET,parquet=base.PARQUET,
        inputs=PINS,archive=prev.ARCHIVE,tree=prev.TREE,market_denominator=3436018,
        delegated_market_rows=skips,residual=sum(parts)+len(rejected),review=sum(parts),
        originals=len(reports),held_accessions=len(held),excluded=Counter(holds.values()),
        parts=parts,baseline_clocks=len(clocks),position_effective=None,trade_date=None,
        physical_observed=False,raw_replayed=False,approved=False,admitted=0,
        files={k:prev.digest(v) for k,v in files.items()})
    out.mkdir(mode=0o700,exist_ok=False)
    for name,data in files.items():
        (out/name).write_bytes(data)
    (out/"receipt.json").write_bytes(line(receipt))


RECEIPT = "c21c43668f45f305e3991ca6fe2bdda93e6e6e1f2665c04775117821e7eb026b"


def load_packet(folder):
    meta = json.loads(pinned(folder/"receipt.json",RECEIPT))
    files = {k:pinned(folder/k,v) for k,v in meta["files"].items()}
    return json.loads(gzip.decompress(files["originals.json.gz"])),json.loads(files["held.json"])


def verify_group(a,r,observed):
    items = {}
    for row in observed:
        identity(row,r)
        acc,n = key(row[6],row[7])
        check(acc==a and n not in items,"foreign or duplicate ordinal")
        items[n] = line(row)
    check(fingerprint(items,r)==r["projection"],"position drift")
    return len(items)


def compare_part(reports,held,part,query):
    counts = []
    for index,field in (("source_key","accession"),("by_reporter","reporter_id")):
        count = 0
        for a,r in (reports | held).items():
            observed = iter(query(index,field,a if field=="accession" else r["reporter"]))
            if a in held or r["part"]!=part:
                check(next(observed,None) is None,"held or misplaced position")
            else:
                count += verify_group(a,r,observed)
        counts.append(count)
    check(counts[0]==counts[1],"reciprocal")
    return counts[0]


def compare_ranges(folder,phase,manifest,paths):
    """Review veto on both indexes. Check clocks, revisions and policy separately."""
    import hashlib
    check(phase in base.GROUPS and prev.digest(manifest)==base.GROUPS[phase],"phase pin")
    doc = json.loads(manifest)
    check(doc["domain"]=="firm" and doc["period"]==PERIOD and doc["source_sha256"]==base.PARQUET
          and len(paths)==len(doc["ranges"])==3,"ranges")
    reports,held = load_packet(folder)
    totals = []
    for i,path in enumerate(paths):
        with path.open("rb") as f:
            check(hashlib.file_digest(f,"sha256").hexdigest()==doc["ranges"][i]["sha256"],
                  "range bytes")
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            check(db.execute("SELECT domain,tag,period,source_sha256 FROM generation").fetchall()==[
                ("firm",doc["physical_tag"],PERIOD,base.PARQUET)],"range generation")

            def read(index,field,value):
                return db.execute(f"SELECT {prev.COLUMNS} FROM positions INDEXED BY {index} "
                                  f"WHERE {field}=?",(value,))

            totals.append(compare_part(reports,held,i,read))
    check(totals==[1059622,1126026,1125086],"parts")
    return totals


if __name__=="__main__":
    start = perf_counter()
    build(*map(Path,sys.argv[1:]))
    print(f"seconds={perf_counter()-start:.3f}")
