"""Offline four-issuer source and namespace bridge for #84. No writes to SQL."""
from contextlib import closing
from datetime import date, timedelta
from hashlib import sha1
from pathlib import Path
from time import perf_counter
import gzip
import json
import sqlite3
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from us_review_facts_scope105 import DB, REV, PINS, check, digest, line, read, vintage

OLD = "f086e7064c765513c52a4b5f68b2b0f6503d8f09"
MAIN = "535f8594f1de25a4bd3c37dd34ac0a472ebf60f8"
RECEIPT = "6abc0b1be76ffd6948df7d3ca34c0c0a616ce307a282725e18f5ebb91360bb88"
PACK = "ae71cadcf3ebdfb5efb0544fc347157438c68e912aaefef09a1c4df092ee3837"
MANIFEST = "8d32574fe91a7771a5e61fc5640a7f5a32256adc497d93477426065816b212be"


def cache_index(facts):
    index = {}
    for metric,rows in facts["fields"].items():
        for ordinal,r in enumerate(rows):
            fact = dict(cik=facts["cik"],metric=metric,source_url=facts["source_url"],
                taxonomy=r["taxonomy"],tag=r["tag"],unit=r["unit"],start_date=r.get("start",""),
                end_date=r["end"],filed=r["filed"],accession=r["accn"],form=r["form"],
                fiscal_year=r.get("fy"),fiscal_period=r.get("fp"),frame=r.get("frame",""),
                value=float(r["val"]))
            fid = digest(line(fact))
            check(fid not in index,"duplicate fact")
            index[fid] = (ordinal,fact)
    return index


def compare(db,cik,old,current,proof):
    base = dict(db.execute("SELECT kind,sha256 FROM source_file WHERE cik=?",(cik,)))
    facts = {digest(line(dict(r))):dict(r) for r in db.execute("SELECT * FROM fact WHERE cik=?",(cik,))}
    tables = sorted(tuple(r) for r in db.execute("SELECT * FROM filed_statement WHERE cik=?",(cik,)))
    check(len(tables)==6,"tables")
    before = (base["companyfacts"],base["filed_statements"])
    files = {}
    for label,directory,pins in [("before",old,before),("after",current,PINS[cik])]:
        check(vintage(directory,cik,pins)==proof[label],"vintage")
        pair = []
        for i,name in enumerate(("companyfacts/"+cik+".json.gz","filed_statements/"+cik+".json")):
            raw = (directory/name).read_bytes()
            check(digest(raw)==pins[i],"cache bytes")
            files[label+"/"+name] = dict(bytes=len(raw),sha256=pins[i],
                blob=sha1(b"blob %d\0"%len(raw)+raw).hexdigest())
            pair.append(json.loads(raw if i else gzip.decompress(raw)))
        data,filing = pair
        positions = cache_index(data)
        check(positions.keys()==facts.keys() and all(line(r)==line(facts[k])
              for k,(_,r) in positions.items()),"full SQL fact parity")
        expected = [(cik,freq,name,p["accession"],p["form"],p["period_end"],p["filed"],
                     tab["title"],tab["source_url"],json.dumps(tab["rows"],separators=(",",":")))
                    for freq,p in filing["periods"].items() for name,tab in p["statements"].items()]
        check(sorted(expected)==tables,"filed tables")
    check(proof["before"]["content"]==proof["after"]["content"],"semantic drift")
    refs = {}
    for fid,f in proof["facts"].items():
        n,r = positions[fid]
        check(line(r)==line(f) and f["filed"]<="2026-12-27","review link")
        refs[fid] = dict(path=["fields",r["metric"],n],accession=r["accession"],
                         filed=r["filed"],unit=r["unit"],source_url=r["source_url"])
    return dict(facts=len(facts),tables=len(tables),fact_set=digest(line(sorted(facts))),
                table_set=digest(line(tables)),inputs=files),refs


def operand(cell,points):
    cik,frequency,end,metric = cell["key"]
    check(len(points)==len(cell["sources"]) and frequency in ("annual","quarterly"),"frequency")
    for f,ref in zip(points,cell["sources"]):
        check((f["cik"],f["metric"],f["unit"])==(cik,metric,cell["unit"]) and
              all(f[k]==v for k,v in ref.items()),"input identity")
    a = points[0]
    check(a["end_date"]==end,"end")
    obj = dict(end_date=end,inputs=points,method=cell["method"],metric=metric,
               start_date=cell["start"],unit=cell["unit"],value=float(cell["value"]))
    if cell["method"]=="cumulative_difference":
        a,b = points
        check(frequency=="quarterly" and a["tag"]==b["tag"] and a["start_date"]==b["start_date"]
              and date.fromisoformat(b["end_date"])+timedelta(days=1)==date.fromisoformat(cell["start"])
              and a["value"]-b["value"]==cell["value"],"cash bridge")
        obj.update(formula="current_ytd_minus_prior_ytd",
                   mixed_filing_vintages=a["accession"]!=b["accession"])
    else:
        check(cell["method"] in ("reported","reported_discrete") and len(points)==1 and
              a["start_date"]==cell["start"] and a["value"]==cell["value"],"reported amount")
    return digest(line(dict(kind="normalized_observation",payload=obj))[:-1])


def crosswalk(proof,panels):
    result = {}
    for panel in panels:
        header = {k:v for k,v in panel.items() if k!="cells"}
        for cell in panel["cells"]:
            # Exact Scope97 statement wire order, as retained in Scope105.
            raw = dict(schema="cs227-statement-slice-97.1",receipt=PACK,header=header,row=cell)
            sid = digest((json.dumps(raw,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n").encode())
            ids = proof["cells"][sid]
            oid = operand(cell,[proof["facts"][i] for i in ids])
            check(sid not in result and oid!=sid,"namespace collision")
            result[sid] = dict(key=cell["key"],operand=oid,method=cell["method"],sources=ids)
    check(result.keys()==proof["cells"].keys() and
          len({v["operand"] for v in result.values()})==len(result),"statement coverage")
    return result


def comparative_holds(db,ledger,mapping):
    # Six denied KDP keys retain operand IDs despite having no review slot.
    # Rebuild the three missing IDs from SQL, never assign them a statement.
    blocked = {}
    for metric in ("revenue","gross_profit","operating_income"):
        pair = [dict(r) for r in db.execute("""SELECT * FROM fact WHERE cik='0001418135'
            AND metric=? AND accession='0001418135-26-000066' AND unit='USD'
            AND (start_date,end_date) IN (('2026-01-01','2026-09-30'),
            ('2025-01-01','2025-09-30')) ORDER BY start_date DESC""",(metric,))]
        check(len(pair)==2 and pair[0]["tag"]==pair[1]["tag"],"comparative pair")
        obj = dict(kind="same_filing_comparative_ytd",payload=dict(
            current=pair[0],prior=pair[1],metric=metric))
        blocked[digest(line(obj)[:-1])] = [digest(line(r)) for r in pair]
    valid = {x["operand"]:s for s,x in mapping.items()}
    check(not valid.keys() & blocked.keys(),"mixed operand namespaces")
    denied = []
    for i,d in enumerate(ledger):
        if d["reason"] and d["operand_ids"]:
            check(d["key"][:3]==["0001418135","ttm","2026-09-30"] and
                  d["reason"]=="comparative_ytd_outside_statement_policy" and
                  any(o in blocked for o in d["operand_ids"]),"denial evidence")
            for j,o in enumerate(d["operand_ids"]):
                check(o in blocked or o in valid,"unknown denied operand")
                denied.append([i,j,o,valid.get(o)])
    check(len(denied)==24 and sum(x[3] is None for x in denied)==8 and
          len({x[0] for x in denied})==6,"denied references")
    return dict(unmapped=blocked,denied=denied)


def edges(ledger,bodies,mapping):
    seen = set()
    records = []
    for i,d in enumerate(ledger):
        k = tuple(d["key"])
        check(k not in seen and d["value"] is None and d["exportable"] is False,"ledger")
        seen.add(k)
        if d["reason"]:
            check(k not in bodies and d["slot"] is None,"denial")
            continue
        row = bodies[k]
        ids = row["statements"]
        check(ids and [mapping[s]["operand"] for s in ids]==d["operand_ids"],"ordered operand IDs")
        for j,s in enumerate(ids):
            check(mapping[s]["key"][0]==k[0],"issuer crossover")
            records.append([i,j,d["operand_ids"][j],s])
    check(set(bodies)<=seen and {x[3] for x in records}==mapping.keys(),"extra data")
    return records


def build(sql,old,current,packet,out):
    manifest = read(Path(str(sql)+".json"),MANIFEST)
    check(digest(sql.read_bytes())==DB and manifest["database"]==sql.name,"generation")
    receipt = read(packet/"receipt.json",RECEIPT)
    data = {name:read(packet/name,pin) for name,pin in receipt["files"].items()}
    check(receipt["sql"]==DB and not receipt["approved"] and not receipt["grants"],"prior")
    coverage,refs,mapping,bodies = {},{},{},{}
    with closing(sqlite3.connect(sql.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        check(db.execute("SELECT * FROM snapshot_contract").fetchall()==[(1,"3.0",REV)],"contract")
        db.row_factory = sqlite3.Row
        for cik in PINS:
            proof = data["facts.json"]["issuers"][cik]
            coverage[cik],local = compare(db,cik,old,current,proof)
            refs.update(local)
            mapping.update(crosswalk(proof,data[cik+".statement-body.json"]["panels"]))
            for row in data[cik+".metric-body.json"]["rows"]:
                k = tuple(row["key"])
                check(k not in bodies and k[0]==cik,"metric key")
                bodies[k] = row
        holds = comparative_holds(db,data["decisions.json"],mapping)
    ledger = data["decisions.json"]
    links = edges(ledger,bodies,mapping)
    counts = dict(sql_facts=sum(x["facts"] for x in coverage.values()),tables=sum(x["tables"] for x in coverage.values()),
                  facts=len(refs),statements=len(mapping),edges=len(links),keys=len(ledger),review=len(bodies),
                  held=len(ledger)-len(bodies))
    check(tuple(counts.values())==(26455,24,180,186,782,608,292,316),"denominators")
    files = dict(coverage=coverage,sources=refs,statements=mapping,edges=links,holds=holds)
    out.mkdir(mode=0o700,exist_ok=False)
    hashes = {}
    for name,content in files.items():
        raw = line(content)
        hashes[name+".json"] = digest(raw)
        (out/(name+".json")).write_bytes(raw)
    result = dict(schema="cs227-source-crosswalk-106.1",before=OLD,after=MAIN,sql=DB,
                  prior=RECEIPT,manifest=MANIFEST,counts=counts,files=hashes,approved=False,admitted=0,exports=0)
    (out/"receipt.json").write_bytes(line(result))
    return result


if __name__=="__main__":
    start=perf_counter()
    result=build(*map(Path,sys.argv[1:]))
    print(result["counts"],perf_counter()-start)
