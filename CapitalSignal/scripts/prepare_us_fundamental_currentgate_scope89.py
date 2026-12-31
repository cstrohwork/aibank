"""Prepare a private #84 review pack, never an admission or serving artifact.

Use a detached cache at MAIN and both original pilot artifacts. There is no
live lookup. An unchanged subset is not evidence about the full database.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha1
import json
from pathlib import Path
import sys

import prepare_us_fundamental_pilotcells_scope88 as cells
import prepare_us_fundamental_reviewpack_scope85 as six
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

pilot = cells.pilot
MAIN = "e800c51539e02cdb0141bfeadeccb97b7dead2c3"
PARENT = "e3cc433f668090cc943e08d5c54c68556fe39558"
PROOF = "183ac72d24edb1bdcb29015e89de99463edde9bfb95124aa4acb19cb8ce4070d"
SIX = "a63370e64da928fa2012b4bd113cae8eea19fbb604a74d5c141ae2b0de042976"
PINS = {
    "filed_statements/0000064040.json": "9e966013344cd7d8e1e5be59df87a98039e657d7",
    "filed_statements/0000320193.json": "ba627ea01a5d31c789beafd689a58df837f28654",
    "filed_statements/0001045810.json": "75f0d361074f19d9c9eea21eafd71b588cef2343",
    "filed_statements/0001418135.json": "9ea584749824aadb70d8c3eaad109216a2376d28",
    "market_inputs.json": "d5e3703ee12ae9453f08593b7f1710b7b4edc1cc",
    "companyfacts/0000064040.json.gz": "4f439fffceee7ad7e2b28488b6070b1fb3bdfd85",
    "companyfacts/0000320193.json.gz": "acfa844c8bb504565fb0392f3ae5f72cff444266",
    "companyfacts/0001045810.json.gz": "f9452f701e00eb8aa8238f9f07625fab9362b105",
    "companyfacts/0001418135.json.gz": "c1fa5c66bc40aa27b2cf3493dedf5bb9b283f5c3",
    "companyfacts/0000008063.json.gz": "6ebb959dff0768e0460e65a4d33701716f742f26",
    "companyfacts/0001034760.json.gz": "4d25f2f1911d06f046613070365277e86d4c532e",
    "companyfacts/0001041024.json.gz": "482a62352cbf18cf4f932a1bffdc00bce7befc54",
    "companyfacts/0001706946.json.gz": "06393d165200dd2615041ebb6e8bea34e9543f61",
    "companyfacts/0001769628.json.gz": "8f251fac8891e38072dada42e6b19fc6d9169027",
    "companyfacts/0001899287.json.gz": "fa89a8be457b7e92866d6273d3bad49be6ae6745"
}
ALLOWED = ("reported","reported_discrete","cumulative_difference")
FORMS = ("10-K","10-Q","10-K/A","10-Q/A")


def cache_files(root):
    records, hashes = {}, {}
    for name,pin in PINS.items():
        raw = (root/name).read_bytes()
        check(sha1(b"blob %d\0"%len(raw)+raw).hexdigest()==pin,"cache drift "+name)
        hashes[name] = sha(raw)
        records[name] = json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)
    return records, hashes


def audit(db, records, hashes, roster):
    coverage = {}
    for cik in roster:
        name = f"companyfacts/{cik}.json.gz"
        data = records[name]
        check(data["cik"]==cik,"issuer")
        source = pilot.gate.post.Rows(data)
        expected = pilot.gate.identities(r for group in source.rows.values() for r in group)
        pilot.gate.compare(db,data,hashes[name],expected)
        path = f"filed_statements/{cik}.json"
        filing = records[path]
        check(filing["cik"]==cik and db.execute(
            "SELECT sha256 FROM source_file WHERE cik=? AND kind='filed_statements'",
            (cik,)).fetchone()[0]==hashes[path],"statement pin")
        ticker = list(db.execute("SELECT ticker,observed_at,source_sha256 FROM ticker_observation "
                                "WHERE cik=? ORDER BY observed_at DESC LIMIT 1",(cik,)))
        check(tuple(ticker[0])==(filing["ticker"],filing["retrieved_at"],hashes[path]),"ticker pin")
        tables = []
        for freq,period in filing["periods"].items():
            for key,st in period["statements"].items():
                tables.append((cik,freq,key,period["accession"],period["form"],period["period_end"],
                               period["filed"],st["title"],st["source_url"],
                               json.dumps(st["rows"],separators=(",",":"))))
        actual = [tuple(r) for r in db.execute("SELECT * FROM filed_statement WHERE cik=?",(cik,))]
        check(len(actual)==6 and sorted(actual)==sorted(tables),"statement drift")
        coverage[cik] = dict(facts=len(expected),tables=len(tables),ticker=filing["ticker"],
                             observations_as_of=filing["retrieved_at"],facts_as_of=data["retrieved_at"])
    prices = records["market_inputs.json"]["observations"]
    entries = [(x["cik"],x["price_date"],x["disclosed_date"],hashes["market_inputs.json"],
                json.dumps(x,sort_keys=True,separators=(",",":"))) for x in prices]
    check(len(entries)==4 and {x[0] for x in entries}==set(roster) and
          sorted(entries)==sorted(tuple(r) for r in db.execute("SELECT * FROM market_input")),"price catalog")
    return coverage


def cause(method,refs):
    if any(x[2] not in FORMS for x in refs):
        return "unsupported_form"
    if method not in ALLOWED or any(x[3]!="us-gaap" for x in refs):
        return "scope_or_table_bridge"
    return None


def proxy_check(db,cik,ref,cutoff):
    accession,filed,form,tax,tag,start,end,value,unit,_ = ref
    check(form=="DEF 14A" and tax=="us-gaap" and tag=="NetIncomeLoss" and unit=="USD"
          and end<filed<=cutoff,"proxy basis")
    rows = [dict(x) for x in db.execute(
        "SELECT * FROM fact WHERE cik=? AND metric='net_income' AND taxonomy=? AND tag=? "
        "AND start_date=? AND end_date=? AND unit=? AND filed<=? AND form IN ('10-K','10-K/A','DEF 14A') "
        "ORDER BY filed,accession,frame",(cik,tax,tag,start,end,unit,cutoff))]
    check(len([x for x in rows if cells.compact(x)==ref])==1,"proxy source")
    filings = [x for x in rows if x["form"]!="DEF 14A"]
    check(filings and all(end<x["filed"]<filed and x["value"]==value and
                          x["form"]=="10-K" and x["fiscal_period"]=="FY" for x in filings),"annual conflict")
    return filings


def native_holds(db,docs,proof,cutoff):
    # The metric overlay must not fall back to a native value simply because
    # its amount agrees. Preserve unmodified filed tables and source pointers.
    holds, aliases, history = [],[],[]
    for c,doc in docs.items():
        for f,v in doc["views"].items():
            h = v["statement_history"]
            for j,end in enumerate(h["periods"]):
                affected = {}
                for table,items in h["statements"].items():
                    for name,series in items.items():
                        cell = series[j]
                        if cell is None:
                            continue
                        refs = [h["sources"][i] for i in cell[4]]
                        why = cause(cell[3],refs)
                        if not why:
                            continue
                        if why=="unsupported_form":
                            check(name=="net_income" and f=="annual" and len(refs)==1,"proxy context")
                            history.append(dict(cik=c,proxy=refs[0],annual=proxy_check(db,c,refs[0],cutoff)))
                        affected[name] = (["statements",table,name,j],cell,why,[name])
                for name,series in h["derived"].items():
                    cell = series[j]
                    if cell is None:
                        continue
                    deps = [k for k,(path,raw,_,_) in affected.items()
                            if path[0]=="statements" and set(raw[4])<=set(cell[4])]
                    if deps:
                        affected[name] = (["derived",name,j],cell,"held_dependency",sorted(deps))
                for name,(path,cell,why,deps) in affected.items():
                    key = [c,f,end,name]
                    refs = [h["sources"][i] for i in cell[4]]
                    holds.append(dict(key=key,path=path,reason=why,components=deps,
                                      cell_sha256=sha(encode(cell)),refs=refs))
                    if end!=v["normalized"]["period_end"]:
                        continue
                    check(end==v["summary"]["period_end"],"alias period")
                    for slot in ("derived","observations","facts"):
                        item = v["summary"][slot].get(name)
                        if item:
                            points = [item] if slot=="facts" else item["inputs"]
                            check(item["value"]==cell[0] and [cells.compact(x) for x in points]==refs,
                                  "summary drift")
                            aliases.append([key,["summary",slot,name],sha(encode(item))])
                    if path[0]=="statements":
                        rows = v["normalized"]["statements"][path[1]]
                        i, = [i for i,r in enumerate(rows) if r["metric"]==name]
                        item = rows[i]["observation"]
                        cells.match(h,cell,item)
                        aliases.append([key,["normalized","statements",path[1],i,"observation"],sha(encode(item))])
    index = {tuple(x["key"]) for x in holds}
    check(len(index)==len(holds) and len(history)==10,"history coverage")
    for entry in proof["ledger"]:
        if entry["relation"]=="native_numeric_preserve_hold":
            check(tuple(entry["key"][:4]) in index,"unbound native hold")
    return dict(history=holds,aliases=aliases,proxy_comparisons=history)


def partition(batch,proof,blocked):
    source = {pilot.key(x):x for x in batch["rows"]}
    candidates, exclusions, references = [],[],set()
    for entry in proof["ledger"]:
        key = tuple(entry["key"])
        row = source.pop(key)
        check(sha(encode(row))==entry["sha256"],"input identity")
        refs = set(row["input_ids"])
        check(refs<=batch["evidence"].keys() and set(entry["additional_hold_ids"])<=refs,"operand IDs")
        held = sorted(blocked.intersection(refs))
        if entry["review_value"] is None:
            check(entry["review_status"]!="pilot_sql_match_for_review","missing decision")
            exclusions.append(dict(key=key,source_sha256=entry["sha256"],value=None,
                                   status=entry["review_status"],reason=entry["reason"] or entry["review_status"],
                                   input_ids=row["input_ids"],blocked=held,extra=entry["additional_hold_ids"]))
            continue
        check(not held and not entry["additional_hold_ids"] and entry["decision"]==
              entry["review_status"]=="pilot_sql_match_for_review" and row["value"]==entry["review_value"]
              and row["status"]=="available" and refs and row["currency"]=="USD"
              and row["calculation"] not in ("point_in_time_valuation","historical_fiscal_pe"),
              "unsafe numeric")
        references.update(refs)
        candidates.append(row)
    check(not source and len(candidates)==298 and len(exclusions)==310,"decision denominator")
    operands = {oid:batch["evidence"][oid] for oid in sorted(references)}
    return candidates,exclusions,operands


def build(selector,manifest,projection,cache):
    records, hashes = cache_files(cache)
    docs,_ = cells.projection(projection,manifest)
    _,raw = cells.build(selector,manifest,projection)
    check(sha(raw)==PROOF,"pilot decisions")
    proof = json.loads(raw)
    batch = pilot.pinned("metric-source-refresh-01")
    native = pilot.gate.load(selector)
    with pilot.gate.sealed(native,manifest,pilot.MANIFEST) as (db,generation):
        coverage = audit(db,records,hashes,docs)
        guards = native_holds(db,docs,proof,batch["as_of"])
    blocked = set()
    for oid,item in batch["evidence"].items():
        if item["kind"]!="normalized_observation":
            continue
        x = item["payload"]
        refs = [cells.compact(f) for f in x["inputs"]]
        if cause(x["method"],refs):
            check(any(h["key"][0]==x["inputs"][0]["cik"] and h["key"][2:]==[x["end_date"],x["metric"]]
                      and h["refs"]==refs for h in guards["history"]),"unbound input")
            blocked.add(oid)
    candidates, exclusions, operands = partition(batch,proof,blocked)
    # Different issuer set. Never bind to the four-issuer SQL generation.
    other = six.build(selector,cache/"companyfacts")
    check(sha(other["receipt.json"])==SIX,"six issuer pack")
    pins = json.loads(other["sources.json"])
    check(len(pins)==6 and not pins.keys() & docs.keys() and
          all(hashes[f"companyfacts/{c}.json.gz"]==x["cache_sha256"] for c,x in pins.items()),"separate six")
    payload = {"metrics.json":candidates,"exclusions.json":exclusions,"operands.json":operands,
               "native_holds.json":guards,"sources.json":dict(git=PINS,sha256=hashes)}
    files = {k:encode(v) for k,v in payload.items()}
    receipt = dict(version="cs227-currentgate-89.1.0",main=MAIN,parent=PARENT,prior_proof=PROOF,
                   generation=generation,projection=cells.PROJECTION,selector=pilot.gate.SELECTOR,
                   pilot=coverage,cutoff=batch["as_of"],projection_as_of=cells.ASOF,
                   denominator=len(proof["ledger"]),metrics=len(candidates),operands=len(operands),
                   calculations=Counter(x["calculation"] for x in candidates),
                   exclusions=Counter(x["status"] for x in exclusions),blocked_observations=len(blocked),
                   blocked_slots=sum(bool(x["blocked"]) for x in exclusions),
                   native=Counter(x["reason"] for x in guards["history"]),aliases=len(guards["aliases"]),
                   annual_witnesses=sum(len(x["annual"]) for x in guards["proxy_comparisons"]),
                   separate_pack=dict(sha256=SIX,counts=json.loads(other["receipt.json"])["counts"],
                                      sql="pending_separate_generation"),
                   files={k:sha(v) for k,v in files.items()},approved=False,admitted=0,
                   limits="Review only. No native fallback, forward layer or current price. "
                          "Subset source equality does not establish a current full SQL generation.")
    files["receipt.json"] = encode(receipt)
    return files


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for arg in ("selector","manifest","projection","cache"):
        parser.add_argument("--"+arg,type=Path,required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out",type=Path)
    mode.add_argument("--verify",type=Path)
    args = parser.parse_args()
    data = build(args.selector,args.manifest,args.projection,args.cache)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,payload in data.items():
            with (args.out/name).open("xb") as handle:
                handle.write(payload)
    six.verify(args.verify or args.out,data)
    sys.stdout.buffer.write(data["receipt.json"])
