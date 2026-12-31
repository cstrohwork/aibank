"""Offline 13F source-key partition proof. No activation, database creation or grants."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

TRANSPORT = "fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5"
INDEX = "20b720f359671124213c3746331b82127e883e3d083d7c84ad7d294418f37f82"
ORACLE = "b746d54224f635b5444ddcbf31f785286e6629915e4f56afe9411cbac9bb59d3"
PRIOR = "36a4e76ff35bd42843837abe75be4959e488f7e0009b3ebbbed46e1a7fe232bc"
ARCHIVE = "949705d28a2c387351715a2994eefbbead478e01cf28d1cc16ade8d0f83d71b6"
RESIDUAL = "cc451b7c181ae81031700afb3f35cef91fa9c4bb1a4fb2554ed9dd1b8937c105"
LEAD = "38c14d84c6e687007dccdb6d4cb2f4d91253499ed0ba998bc1ac671c5566bd57"
GROUP = "3aee296f08ac3e5c7339784c2d585f1033b5319a0ed00877c60fe2c9adc786b5"
MARKET = "ownership-market-20260930-d38c34652f2280ab"
PERIOD = "2026-09-30"
SIZES = [1140519,1142838,1143055]
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
READ = """SELECT p.security_id,p.issuer_name,p.reporter_id,p.reporter_name,p.shares,
p.value_usd,p.accession,p.source_row,p.filing_date,p.source_url,p.report_period,
r.revision,d.first_public_filed_on,d.latest_public_update_on,d.sec_accepted_at,d.raw_sha256,
r.disposition FROM positions p INDEXED BY by_reporter
LEFT JOIN filing_revision r ON r.accession=p.accession
LEFT JOIN position_disclosure d ON d.accession=p.accession AND d.source_row=p.source_row
ORDER BY p.reporter_id,p.security_id,p.accession,p.source_row"""


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def pinned(path,pin):
    b = path.read_bytes()
    check(sha256(b).hexdigest()==pin,"digest "+path.name)
    return b


def line(x):
    return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def key(a,j):
    check(type(a) is str and ACCESSION.fullmatch(a) and type(j) is int and j>0,"source key")
    return a,j


def exclusions(rows):
    held = {}
    for a,j,reason in rows:
        k = key(a,j)
        check(reason and k not in held,"duplicate exclusion")
        held[k] = reason
    return held


def scan(streams,held,filings):
    # One reporter in memory. A completed accession cannot recur under ANY identity
    # or part, even with disjoint ordinals. No eligibility or security filter.
    done,owners,counts = {},set(),[]
    for part,stream in enumerate(streams):
        count = 0
        for owner,group in groupby(stream,key=lambda pair:pair[0][2]):
            check(owner not in owners,"split reporter")
            owners.add(owner)
            buckets = defaultdict(dict)
            for row,raw in group:
                check(len(row)==16 and row[10]==PERIOD,"position schema")
                a,j = key(row[6],row[7])
                check((a,j) not in held,"excluded key")
                check(a not in done and j not in buckets[a],"repeated accession or ordinal")
                b = filings[a]
                check((owner,row[8],row[9],row[11])==
                      (b["reporter"],b["day"],b["source"],b["revision"]),"source identity")
                buckets[a][j] = raw
                count += 1
            for a,items in buckets.items():
                leaf = sha256(b"firm/13F/scope59/v1\n")
                keys = sha256()
                for j in sorted(items):
                    leaf.update(items[j])
                    keys.update(j.to_bytes(8,"big"))
                b = filings[a]
                check(len(items)==b["rows"] and leaf.hexdigest()==b["leaf"],"source leaf")
                done[a] = dict(**b,part=part,first=min(items),last=max(items),
                               ordinal_sha256=keys.hexdigest())
        counts.append(count)
    check(done.keys()==filings.keys(),"missing accession")
    return done,counts


def source(root,spec):
    total = sha256()
    for item in spec["chunks"]:
        data = gzip.decompress(pinned(root/item["file"],item["sha256_gz"]))
        check(sha256(data).hexdigest()==item["sha256_plain"],"plain")
        total.update(data)
        for raw in data.splitlines(keepends=True):
            yield json.loads(raw.decode()),raw
    check(total.hexdigest()==spec["sha256_plain"],"range")


def build(base,state,residual,lead,out):
    root = base/"transport"
    info = json.loads(pinned(root/"receipt.json",TRANSPORT))
    meta = json.loads(pinned(residual/"receipt.json",RESIDUAL))
    check(info["source"]==meta["source"] and meta["generation"]==MARKET,"generation")
    with ZipFile(lead) as z:
        pinned(lead,LEAD)
        proof = json.loads(z.read("actual.json"))
        check(proof["actual_group_rows"]==SIZES and proof["manifest_pin"]==GROUP,"lead")
    policy = {r[0]:r[2] for r in map(json.loads,gzip.decompress(pinned(residual/"policy.jsonl.gz",
              meta["files"]["policy.jsonl.gz"])).splitlines())}
    check(len(policy)==27138 and set(policy.values())=={"hold","unassessed"},"routes")
    oracle = json.loads(pinned(root/"oracle.json",ORACLE))
    held = exclusions(oracle["holds"])
    check(Counter(held.values())==info["exclusions"],"exclusion denominator")
    inventory = list(map(json.loads,pinned(base/"input/accessions.jsonl",INDEX).splitlines()))
    ledger = json.loads(gzip.decompress(pinned(state,ARCHIVE)))
    filings = {}
    for a,rid,day,rev,n,clocks,size,leaf in inventory:
        x = ledger[a]
        check(x["status"]=="archived" and a==x["accession"] and a not in filings and
              rid=="cik:"+x["cik"] and day==x["filing_date"] and
              x["form"]=={"original":"13F-HR","replace":"13F-HR/A","add":"13F-HR/A"}[rev],
              "archive stamp "+a)
        filings[a] = dict(reporter=rid,day=day,revision=rev,rows=n,clocks=clocks,leaf=leaf,
                          source=x["source"],raw_sha256=x["sha256"],form=x["form"])
    del ledger
    removed = Counter()
    for path,pin,reason in [(base/"input/prior.jsonl",PRIOR,"attribution_review"),
                            (base/"hold.jsonl",info["hold_sha256"],"partial_add_portfolio")]:
        for row in map(json.loads,pinned(path,pin).splitlines()):
            a,j = key(*row[6:8])
            check(held[a,j]==reason,"excluded reason")
            removed[a] += 1
    for a,n in removed.items():
        check(filings.pop(a)["rows"]==n,"partial filing")
    done,counts = scan((source(root,s) for s in info["parts"]),held,filings)
    check(counts==SIZES and sum(counts)+len(held)==info["market_rows"],"market denominator")
    revisions,owners,policies = Counter(),defaultdict(list),Counter()
    for a,b in done.items():
        revisions[b["revision"]] += b["rows"]
        owners[b["reporter"]].append((a,b["revision"]))
        policies[policy[b["reporter"]]] += b["rows"]
    check(revisions==info["revisions"] and len(owners)==info["reporters"],"revision counts")
    chains = Counter("+".join(sorted(rev for a,rev in group)) for group in owners.values())
    out.mkdir(mode=0o700)
    files = {}
    for name,obj in (("filings",done),("excluded",oracle["holds"])):
        data = gzip.compress(line(obj),mtime=0)
        (out/(name+".json.gz")).write_bytes(data)
        files[name+".json.gz"] = sha256(data).hexdigest()
    receipt = dict(version="firm-ordinal-87.1",domain="firm",generation=MARKET,period=PERIOD,
          transport=TRANSPORT,archive=ARCHIVE,inventory=INDEX,oracle=ORACLE,policy=RESIDUAL,
          lead=LEAD,group=GROUP,source=info["source"],ranges=counts,rows=sum(counts),
          distinct_keys=sum(counts),excluded=len(held),market=info["market_rows"],
          collisions=0,excluded_overlap=0,reporters=len(owners),accessions=len(done),
          input_accessions=len(inventory),removed_accessions=len(removed),revisions=revisions,
          reporter_policy_rows=policies,chains=chains,admitted=0,physical_files_observed=False,files=files)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


def physical(db):
    for row in db.execute(READ):
        check(row[16]=="review_only","revision disposition")
        yield row[:16],line(row[:16])


def compare(folder,receipt_pin,manifest_bytes,opened):
    """Offline only. Caller supplies independently pinned read-only handles, under
    the lead's lease, paired with verified physical SHA256s in manifest order.
    Caller must recheck versions and separate route and clock guards afterward.
    """
    meta = json.loads(pinned(folder/"receipt.json",receipt_pin))
    check(sha256(manifest_bytes).hexdigest()==GROUP==meta["group"] and
          meta["generation"]==MARKET and meta["transport"]==TRANSPORT and
          meta["policy"]==RESIDUAL and meta["domain"]=="firm","binding")
    doc = json.loads(manifest_bytes)
    check(doc["domain"]=="firm" and doc["period"]==PERIOD and doc["source_sha256"]==meta["source"]
          and len(opened)==len(doc["ranges"])==3,"scope")
    def load(name):
        return json.loads(gzip.decompress(pinned(folder/name,meta["files"][name])))
    held = exclusions(load("excluded.json.gz"))
    expected = load("filings.json.gz")
    inputs = {a:{k:v for k,v in b.items() if k not in ("part","first","last","ordinal_sha256")}
              for a,b in expected.items()}
    for i,(digest,db) in enumerate(opened):
        entry = doc["ranges"][i]
        check(digest==entry["sha256"] and entry["rows"]==SIZES[i],"range pin")
        check(db.execute("SELECT domain,tag,period,source_sha256 FROM generation").fetchall()==[
            ("firm",doc["physical_tag"],PERIOD,meta["source"])],"physical generation")
        in_part = [b for b in expected.values() if b["part"]==i]
        check(tuple(db.execute("SELECT (SELECT count(*) FROM positions),"
             "(SELECT count(*) FROM filing_revision),(SELECT count(*) FROM position_disclosure)").fetchone())
             ==(SIZES[i],len(in_part),sum(b["clocks"] for b in in_part)),"physical counts")
    actual,sizes = scan((physical(db) for _,db in opened),held,inputs)
    check(sizes==SIZES and actual==expected,"physical identity")


if __name__=="__main__":
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
