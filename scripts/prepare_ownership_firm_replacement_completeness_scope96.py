"""Private 13F nonadditive completeness veto for #75. No writes to databases."""
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
from hashlib import sha256
import gzip
import io
import json
from pathlib import Path
import sys
import sqlite3
from contextlib import closing
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_ownership_firm_additive_completeness_scope95 as prev
import re
from prepare_ownership_firm_additive_completeness_scope95 import pinned, check, PERIOD
from build_identity_master import cusip_valid

MARKET = "ownership-market-20260930-d38c34652f2280ab"


def line(x):
    # Scope87 hashes UTF-8 records with the trailing newline.
    return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def key(a,n):
    check(type(a) is str and re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}",a)
          and type(n) is int and n>0,"source ordinal")
    return a,n


FILES = {
    "scope82/out": ("5e33d0f085799b48cca3f7e7a9b1c6d7da37dbbd7c2f5f996615521edacd176f",
                    "ac57c111003538d8ceb0a77d06b82aa9e81b963010f8bdb372ee8fb6619996f8"),
    "scope83/final": ("947950cff02eb95eab0d3082fe5baa5629fe2638322236c0ac2bd1b9bf908883",
                      "d10af8a4488ff6428d84d959114b95d6e70e2e63cf891aa32d99b97fe037e652"),
    "scope84/final": ("2a32c42e86f30782d415d3b0d9293c292452e58be6ba4e6ca12e16a47d66e01f",
                      "0a9e2a0bf862ce9075add534c07df616727b9ec03376349a4262ecda8eb19b5e"),
    "scope86/final": ("b997119b7f2438d45c46b83950dd2798b39bfc5bd1444cdba3e84b2d371b7135",
                      "403da2ce24d3da0178720d3ab1ca48a958501babbfbbf4761ac30aecdcff4aa0")}
INVENTORY = "ccf0b73faf8f7c9d12bffbaa172d3b0566603ebc86b849a680fc54ac7c3442ff"
TRANSPORT = "22b9dbd0aa438d36879dfda3cb1779c01b812ca5a9ab301dc427cce336f9438e"
PARQUET = "62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c"


def classify(doc, n, raw):
    a = doc["accession"]
    h = doc["holdings"][n-1]
    reporter = "cik:"+doc["manager_cik"]
    cusip = h["cusip"]
    check((raw["accession"],raw["ordinal"],raw["reporter_id"],raw["security_id"]) ==
          (a,n,reporter,"cusip:"+cusip),"raw identity")
    if "raw_cusip" in raw:
        check(raw["raw_cusip"].strip().upper()==cusip,"raw CUSIP")
    check(all(raw[x]==h[y] for x,y in (("issuer","issuer"),("title","class"),
          ("unit","share_type"),("option","put_call"),("value","value_usd"),
          ("shares","shares"))),"raw class or economics")
    if not cusip_valid(cusip) or cusip=="000000000":
        return "invalid_identifier",None
    if h["share_type"]!="SH" or h["put_call"]:
        return "instrument",None
    q,v = Decimal(h["shares"]),Decimal(str(h["value_usd"]))
    check(q.is_finite() and v.is_finite(),"nonfinite")
    if q<=0 or v<0:
        return "quantity_or_value",None
    check(all(Decimal(format(x,".12f"))==x for x in (q,v)),"precision")
    return "review_only",["cusip:"+cusip,h["issuer"],reporter,doc["manager_name"],
        format(q,".12f"),format(v,".12f"),a,n,doc["filing_date"],doc["source"],PERIOD]


def archive_refs(path,index):
    # The immutable archive is one compact JSON object. Decode entries in bounded
    # blocks instead of materializing unrelated source metadata in the process.
    refs = {}
    decoder = json.JSONDecoder()
    with gzip.open(io.BytesIO(pinned(path,prev.ARCHIVE)), "rt", encoding="utf-8") as f:
        check(f.read(1)=="{","archive start")
        buf,pos = "",0
        while True:
            if len(buf)-pos < 65536:
                buf,pos = buf[pos:]+f.read(262144),0
            if buf[pos:pos+1]=="}":
                check(not buf[pos+1:].strip() and not f.read(1),"archive end")
                break
            acc,end = decoder.raw_decode(buf,pos)
            check(buf[end]==":","archive key")
            item,pos = decoder.raw_decode(buf,end+1)
            if acc in index:
                check(acc not in refs,"duplicate metadata")
                refs[acc] = item
            check(buf[pos] in ",}","archive separator")
            pos += int(buf[pos]==",")
    check(set(refs)==set(index),"missing source")
    return refs


def load_sources(root):
    index = json.loads(pinned(root/"scope85/out/accessions.json",INVENTORY))
    transport = json.loads(gzip.decompress(pinned(root/"scope87/out/filings.json.gz",TRANSPORT)))
    check({a for a,t in transport.items() if t["revision"]=="replace"}==set(index),"replacement set")
    tree = json.loads((root/"scope86/tree.json").read_bytes())["tree"]
    data = b"".join((e["mode"]+" "+e["path"]+"\0").encode()+bytes.fromhex(e["sha"]) for e in tree)
    check(prev.git("tree",data)==prev.TREE,"normalized tree")
    paths = {e["path"]:e["sha"] for e in tree}
    del tree,data
    refs = archive_refs(root/"scope94/current.gz",index)
    reports, expected, rejects = {},{},[]
    for folder,(report_pin,line_pin) in FILES.items():
        directory = root/folder
        metadata = json.loads(pinned(directory/"reports.json",report_pin))
        plain = folder=="scope82/out"
        rows = pinned(directory/("ledger.jsonl" if plain else "lines.jsonl.gz"),line_pin)
        selected = set(index).intersection(metadata)
        raw = defaultdict(dict)
        stream = io.BytesIO(rows) if plain else gzip.GzipFile(fileobj=io.BytesIO(rows))
        for r in map(json.loads,stream):
            a,j = key(r["accession"],r["ordinal"])
            if a in selected:
                check(j not in raw[a],"duplicate raw ordinal")
                raw[a][j] = r
        for a in sorted(selected):
            check(a not in reports,"duplicate source")
            m,t,ref = metadata[a],transport[a],refs[a]
            path = directory.parent/"norm"/(a+".json.gz")
            blob = path.read_bytes()
            check(paths[path.name]==prev.git("blob",blob)==m.get("normalized",m.get("normalized_blob")),
                  "normalized source")
            d = json.loads(gzip.decompress(blob))
            check(d["accession"]==a and d["manager_cik"]==ref["cik"]==m["cik"] and
                  d["form"]==m["form"]==ref["form"]=="13F-HR/A" and
                  d["amendment_type"]==m["amendment_type"]=="RESTATEMENT" and
                  d["report_date"]==m["portfolio_date"]==PERIOD and d["value_unit"]=="USD" and
                  d["filing_date"]==m["filed_as_of"]==ref["filing_date"]==t["day"] and
                  d["source"]==ref["source"]==m["source"]==t["source"] and
                  m["raw_sha256"]==ref["sha256"]==t["raw_sha256"] and
                  m["archive_sha256"]==ref["release_asset_sha256"] and
                  m["source_tar_member"]==ref["raw_file"],"source metadata")
            count = len(d["holdings"])
            check(len(raw[a])==m["table_rows"]==count and t["clocks"]==0,"raw denominator")
            leaf = sha256(b"firm/13F/scope59/v1\n")
            ordinals = sha256()
            reasons = Counter()
            for n in range(1,count+1):
                reason,row = classify(d,n,raw[a][n])
                reasons[reason] += 1
                if row is None:
                    rejects.append([a,n,reason,prev.digest(line(raw[a][n]))])
                    continue
                expected[a,n] = row
                leaf.update(line(row+["replace",None,None,None,None]))
                ordinals.update(n.to_bytes(8,"big"))
            check(t["rows"]==index[a]["rows"]==reasons["review_only"] and
                  ordinals.hexdigest()==t["ordinal_sha256"] and leaf.hexdigest()==t["leaf"],
                  "filtered transport drift")
            reports[a] = dict(reporter=t["reporter"],part=t["part"],counts=reasons,
                leaf=t["leaf"],ordinal_sha256=t["ordinal_sha256"],source=m["source"],
                raw_sha256=t["raw_sha256"],asset=ref["release_asset_url"],asset_sha256=m["archive_sha256"],
                member=ref["raw_file"],normalized_sha256=prev.digest(blob),blob=paths[path.name],
                source_report_pin=report_pin,source_line_pin=line_pin,amendment=m["amendment_number"],
                portfolio_date=PERIOD,filing_day=t["day"],acceptance_header=m["sec_acceptance_header"],
                submission_effective=m["submission_effective"],trade_date=None,position_effective=None,
                first_public=None,latest_position_update=None,approved=False)
    check(len(reports)==len({v["reporter"] for v in reports.values()})==80 and
          len(expected)==110223 and len(rejects)==1343,"coverage")
    return reports,expected,rejects


def verify(expected, observed):
    pending = set(expected)
    seen = set()
    for row in observed:
        check(len(row)==11,"schema")
        k = key(row[6],row[7])
        check(k in pending,"duplicate, excluded or superseded source")
        check(tuple(expected[k])==tuple(row),"tuple drift")
        pending.remove(k)
        seen.add(k[0])
    if pending:
        missing = len({a for a,n in pending}-seen)
        raise ValueError(f"missing {len(pending)} rows and {missing} whole accessions")
    return len(expected)


def market_rows(path, reports):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    with path.open("rb") as f0:
        check(hashlib.file_digest(f0,"sha256").hexdigest()==PARQUET,"Parquet digest")
    f = pq.ParquetFile(path)
    check(f.schema_arrow.names==["lane"]+prev.COLUMNS.split(",") and f.metadata.num_rows==3436018,
          "market schema")
    accessions = pa.array(list(reports))
    reporters = pa.array([x["reporter"] for x in reports.values()])
    for batch in f.iter_batches(batch_size=65536,use_threads=False):
        check(pc.all(pc.equal(batch.column(0),"firm")).as_py() and not batch.column(0).null_count,
              "domain")
        keep = pc.or_(pc.is_in(batch.column(7),accessions),pc.is_in(batch.column(3),reporters))
        subset = batch.filter(keep)
        yield from zip(*(c.to_pylist() for c in subset.columns[1:]),strict=True)


RECEIPT = "273fcc26b991677c90dcbc78692a83b99739e228ffc674757c803a8455dcb440"
GROUPS = {"before":"11b5a13a194c4b1af143fb15efda45ee17e2273b179aa1edfe429493b44bc327",
          "proposed":"19bb0cb26ef672ad66d74a7ec6d1db6de9e91e3d33384f1fb8c12bf572fe1167"}
GROUPS["inverse"] = GROUPS["before"]


def load_packet(folder):
    meta = json.loads(pinned(folder/"receipt.json",RECEIPT))
    files = {k:pinned(folder/k,v) for k,v in meta["files"].items()}
    rows = map(json.loads,gzip.decompress(files["review.jsonl.gz"]).splitlines())
    expected = {key(r[6],r[7]):r for r in rows}
    check(len(expected)==meta["market_matches"],"packet coverage")
    return json.loads(files["sources.json"]),expected


def compare_ranges(folder,phase,manifest,paths):
    """Offline #75 veto only. Independent provider, policy and inverse evidence still required."""
    check(phase in GROUPS and prev.digest(manifest)==GROUPS[phase],"phase pin")
    doc = json.loads(manifest)
    check(doc["domain"]=="firm" and doc["period"]==PERIOD and doc["source_sha256"]==PARQUET
          and len(paths)==len(doc["ranges"])==3,"ranges")
    reports,expected = load_packet(folder)
    counts = []
    for i,path in enumerate(paths):
        with path.open("rb") as f:
            check(hashlib.file_digest(f,"sha256").hexdigest()==doc["ranges"][i]["sha256"],
                  "range bytes")
        uri = path.resolve().as_uri()+"?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri,uri=True)) as db:
            check(db.execute("SELECT domain,tag,period,source_sha256 FROM generation").fetchall() ==
                  [("firm",doc["physical_tag"],PERIOD,PARQUET)],"range source")
            local = {k:v for k,v in expected.items() if reports[k[0]]["part"]==i}
            for field,keys in [("accession",list(reports)),
                               ("reporter_id",[r["reporter"] for r in reports.values()])]:
                sql = f"SELECT {prev.COLUMNS} FROM positions WHERE {field} IN ("+",".join("?"*len(keys))+")"
                verify(local,db.execute(sql,keys))
            counts.append(len(local))
    check(sum(counts)==len(expected),"range coverage")
    return counts


def build(root,out):
    market = json.loads(pinned(root/"scope95/market.json",prev.MARKET))
    check(market["tag"]==MARKET and market["assets"]["ownership-firm.parquet"]["sha256"]==PARQUET,
          "market generation")
    reports,expected,rejects = load_sources(root)
    verified = verify(expected,market_rows(root/"scope96/ownership-firm.parquet",reports))
    files = {"sources.json":line(reports),"rejected.jsonl":b"".join(map(line,sorted(rejects))),
             "review.jsonl.gz":gzip.compress(b"".join(line(expected[k]) for k in sorted(expected)),mtime=0)}
    receipt = dict(domain="firm",period=PERIOD,generation=MARKET,source=PARQUET,
        archive=prev.ARCHIVE,tree=prev.TREE,inventory=INVENTORY,transport=TRANSPORT,
        denominator=len(expected)+len(rejects),market_matches=verified,filings=len(reports),
        excluded=Counter(x[2] for x in rejects),approved=False,admitted=0,
        parts=[sum(r["counts"]["review_only"] for r in reports.values() if r["part"]==i) for i in range(3)],
        files={k:prev.digest(v) for k,v in files.items()})
    out.mkdir(mode=0o700,exist_ok=False)
    for name,data in files.items():
        (out/name).write_bytes(data)
    (out/"receipt.json").write_bytes(line(receipt))


if __name__=="__main__":
    start = perf_counter()
    build(*map(Path,sys.argv[1:]))
    print(f"seconds={perf_counter()-start:.3f}")
