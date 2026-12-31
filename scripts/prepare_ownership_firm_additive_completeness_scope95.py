"""Offline #75 firm-only completeness veto. No stage, policy or clock writes."""
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_identity_master import cusip_valid

PERIOD = "2026-09-30"
DB = "960d5724d9bf79aff631fd828613221109f0b73ba1c17af46a9d1e69a2619545"
OLD = "ownership-market-20260930-08d015f5ab479d2a"
OLD_SOURCE = "065f32b3bd0aced51b11addd890cd7b08afd7789a814f6b605270a7098ee6714"
MARKET = "057c97d047df76640e163a929bfcfc3910500e4fba31c10f71eb492e5fdf035d"
ARCHIVE = "98599a64afe840ac3e9e65c5dcacab12936d81b2a23c7bbf3bba14677e45b238"
TREE = "f9a78986066945b1d4385fac015fba9f47a6feeb"
RECEIPT = "47cfd571e20911694a69b429ca95045f91bd6a301471edfe5910d67685463e08"
OVERLAP = "ambiguous_additive_overlap"
COLUMNS = ("security_id,issuer_name,reporter_id,reporter_name,shares,value_usd,"
           "accession,source_row,filing_date,source_url,report_period")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def line(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def pinned(path, pin):
    b = path.read_bytes()
    check(digest(b) == pin, "changed "+path.name)
    return b


def git(kind, raw):
    return hashlib.sha1(f"{kind} {len(raw)}\0".encode()+raw).hexdigest()


def source(root):
    info = json.loads(pinned(root/"scope70/out/receipt.json",RECEIPT))
    market = json.loads(pinned(root/"scope95/market.json",MARKET))
    check(market["report_period"] == PERIOD and market["outcomes_firm"][OVERLAP] == 8952
          and market["assets"]["ownership-firm.parquet"]["sha256"] == info["source"],"market")
    tree = json.loads((root/"scope86/tree.json").read_bytes())["tree"]
    raw = b"".join((x["mode"]+" "+x["path"]+"\0").encode()+bytes.fromhex(x["sha"]) for x in tree)
    check(git("tree",raw) == TREE,"tree")
    paths = {x["path"]:x["sha"] for x in tree}
    archive = json.loads(gzip.decompress(pinned(root/"scope94/current.gz",ARCHIVE)))
    docs, manifest = {}, {}
    for path in sorted((root/"scope70/input/normalized").glob("*.json.gz")):
        data = path.read_bytes()
        check(git("blob",data) == paths[path.name],"normalized blob")
        doc = json.loads(gzip.decompress(data))
        acc = doc["accession"]
        a = archive[acc]
        check(path.name == acc+".json.gz" and doc["report_date"] == PERIOD and
              doc["value_unit"] == "USD" and doc["manager_cik"] == a["cik"] and
              a["status"] == "archived" and all(doc[k] == a[k] for k in
              ("cik","form","source","filing_date","accession")), "archive identity")
        docs[acc] = doc
        manifest[acc] = dict(normalized_sha256=digest(data),blob=paths[path.name],
             archive_member=a["raw_file"],raw_sha256=a["sha256"],asset=a["release_asset_url"],
             asset_sha256=a["release_asset_sha256"],source=a["source"],filed=a["filing_date"],
             reporter="cik:"+doc["manager_cik"],rows=len(doc["holdings"]))
    check(len(docs) == 42,"cohort")
    ledger = list(map(json.loads,pinned(root/"scope70/out/ledger.jsonl",
                                       info["files"]["ledger.jsonl"]).splitlines()))
    return info,market,manifest,compile_rows(docs,ledger)


def compile_rows(docs, ledger):
    by_key = {(r["accession"],r["source_row"]):r for r in ledger}
    check(len(by_key) == len(ledger) == 15953,"source denominator")
    groups = defaultdict(dict)
    for a,d in docs.items():
        role = {("13F-HR",""):"original", ("13F-HR/A","NEW HOLDINGS"):"add"}[
            d["form"],d["amendment_type"]]
        group = groups["cik:"+d["manager_cik"]]
        check(role not in group,"competing revision")
        group[role] = a
    check(len(groups) == 21,"reporters")
    result = {}
    for reporter,pair in sorted(groups.items()):
        check(set(pair) == {"original","add"} and PERIOD < docs[pair["original"]]["filing_date"]
              < docs[pair["add"]]["filing_date"],"baseline or order")
        legs = defaultdict(lambda:defaultdict(list))
        eligible = {}
        for role,a in pair.items():
            d = docs[a]
            for n,h in enumerate(d["holdings"],1):
                key = a,n
                r = by_key.pop(key)
                check(r["holding"] == h and r["revision"] == role and r["reporter_id"] == reporter
                      and r["manager"] == d["manager_name"] and r["source"] == d["source"]
                      and r["normalized_filing_date"] == d["filing_date"],"ledger identity")
                reason = r["disposition"]
                result[key] = dict(accession=a,source_row=n,reporter=reporter,revision=role,
                    security_id=r["security_id"],share_class=h["class"],disposition=reason,
                    peer=r["paired_accession_ordinal_same_label"],ledger_sha256=digest(line(r)),
                    market_row=None,review_expected=False,approved=False)
                if h["cusip"] == "000000000" or not cusip_valid(h["cusip"]):
                    check(reason == "unresolved_security_identifier","identifier")
                elif h["share_type"] != "SH" or h["put_call"]:
                    check(reason == "ineligible_instrument","instrument")
                else:
                    q,v = Decimal(h["shares"]),Decimal(str(h["value_usd"]))
                    check(q.is_finite() and v.is_finite() and q>0 and v>=0,"economics")
                    signature = h["cusip"],h["class"].strip().upper(),q,v
                    legs[signature][role].append(n)
                    eligible[key] = signature
        for (a,n),sig in eligible.items():
            rec = result[a,n]
            role = rec["revision"]
            opposite = "add" if role == "original" else "original"
            cross = legs[sig].get(opposite)
            if cross:
                check(len(cross) == len(legs[sig][role]) == 1 and
                      rec["peer"][:2] == [pair[opposite],cross[0]] and
                      rec["disposition"] == OVERLAP,"overlap")
                continue
            check(rec["peer"] is None and rec["disposition"] in
                  ("retained_review","partial_add_portfolio","additive_chain_review_hold"),"hold")
            d = docs[a]
            rec["review_expected"] = rec["disposition"] == "retained_review"
            rec["market_row"] = ["cusip:"+sig[0],d["holdings"][n-1]["issuer"],reporter,
                d["manager_name"],format(sig[2],".12f"),format(sig[3],".12f"),
                a,n,d["filing_date"],d["source"],PERIOD]
    check(not by_key,"unmatched ordinal")
    return result


def verify(records, observed, phase):
    """Require both directions, including absent entire accessions and forbidden reinsertion."""
    check(phase in ("market","review"),"phase")
    pending = {k:x["market_row"] for k,x in records.items()
               if x["market_row"] is not None and (phase=="market" or x["review_expected"])}
    counts = Counter()
    for row in observed:
        check(len(row)==11 and type(row[7]) is int,"ordinal")
        key = row[6],row[7]
        check(key in pending,"unexpected, repeated or excluded ordinal")
        check(tuple(row) == tuple(pending.pop(key)),"projection mismatch")
        counts[key[0]] += 1
    if pending:
        whole = len({a for a,_ in pending} - set(counts))
        raise ValueError(f"missing {len(pending)} ordinals including {whole} whole accessions")
    return dict(counts)


def load_packet(folder):
    receipt = json.loads(pinned(folder/"receipt.json",
        "529d528fc038b1cee13acf6beb1447b69b807c46593b3ef1845fc34796260ba0"))
    files = {k:pinned(folder/k,v) for k,v in receipt["files"].items()}
    records = {(r["accession"],r["source_row"]):r for r in
               map(json.loads,files["projection.jsonl"].splitlines())}
    return records,json.loads(files["sources.json"])


def compare_current(folder, db, phase):
    """For #75 only, on an independently authenticated immutable connection."""
    check(db.execute("SELECT domain,tag,period,source_sha256 FROM generation").fetchall() ==
          [("firm","ownership-market-20260930-d38c34652f2280ab",PERIOD,
            "62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c")],
          "current generation")
    return reciprocal(db,*load_packet(folder),phase)


def reciprocal(db, records, sources, phase):
    def read(index, field, values):
        for v in sorted(values):
            yield from db.execute(f"SELECT {COLUMNS} FROM positions INDEXED BY {index} WHERE {field}=?",(v,))
    by_acc = verify(records,read("source_key","accession",sources),phase)
    by_mgr = verify(records,read("by_reporter","reporter_id",
                                 {x["reporter"] for x in sources.values()}),phase)
    check(by_acc == by_mgr,"reciprocal")
    return by_acc


def physical(path, records, sources):
    with path.open("rb") as f:
        check(hashlib.file_digest(f,"sha256").hexdigest()==DB,"retained SQL")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        check(db.execute("SELECT * FROM generation").fetchall() ==
              [("firm",OLD,PERIOD,OLD_SOURCE,"firm-review-"+OLD)],"domain or generation")
        by_acc = reciprocal(db,records,sources,"market")
        for a in by_acc:
            check(db.execute("SELECT revision,disposition FROM filing_revision WHERE accession=?",
                             (a,)).fetchall() == [(records[a,1]["revision"],"effective")],"revision")
        return by_acc


def review(folder, info, records, sources):
    receipt = json.loads(pinned(folder/"receipt.json",info["scope68"]))
    check(receipt["domain"]=="firm","domain")
    reporters = {x["reporter"] for x in sources.values()}
    selected = []
    for part in receipt["parts"]:
        for chunk in part["chunks"]:
            raw = gzip.decompress(pinned(folder/chunk["file"],chunk["sha256_gz"]))
            check(digest(raw)==chunk["sha256_plain"],"plain stream")
            for payload in raw.splitlines():
                row = json.loads(payload)
                if row[6] in sources or row[2] in reporters:
                    check(len(row)==16 and row[11]==records[row[6],row[7]]["revision"],"review revision")
                    selected.append(row[:11])
    return verify(records,selected,"review")


def build(root, dest):
    info,market,sources,rows = source(root)
    counts = Counter(x["disposition"] for x in rows.values())
    check(counts==info["counts"],"coverage")
    before = physical(root/"scope95/review.sqlite",rows,sources)
    after = review(root/"Scope68/transport",info,rows,sources)
    check(sum(before.values())==6796 and sum(after.values())==5455,"bounds")
    for a,x in sources.items():
        x.update(old_sql_rows=before.get(a,0),review_rows=after.get(a,0))
    ordered = [rows[k] for k in sorted(rows)]
    files = {"sources.json":line(sources),"projection.jsonl":b"".join(map(line,ordered)),
             "veto.jsonl":b"".join(line([x["accession"],x["source_row"],x["disposition"],
                 digest(line(x["market_row"]))]) for x in ordered
                 if x["market_row"] and not x["review_expected"])}
    result = dict(domain="firm",period=PERIOD,market=market["tag"],source=info["source"],
        normalized_tree=TREE,archive=ARCHIVE,ledger=RECEIPT,transport=info["scope68"],
        old_sql=DB,old_generation=OLD,old_positions=sum(before.values()),old_accessions=len(before),
        review_positions=sum(after.values()),review_accessions=len(after),counts=dict(counts),
        denominator=len(rows),approved=False,admitted=0,files={k:digest(v) for k,v in files.items()})
    dest.mkdir(mode=0o700,exist_ok=False)
    for name,data in files.items():
        (dest/name).write_bytes(data)
    (dest/"receipt.json").write_bytes(line(result))


if __name__ == "__main__":
    start = perf_counter()
    build(*map(Path,sys.argv[1:]))
    print(f"seconds={perf_counter()-start:.3f}")
