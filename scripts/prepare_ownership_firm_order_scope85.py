"""Detached ordered 13F proofs for #75. No serving, approval or database operations."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys
from types import ModuleType

POLICY = "b753fad89a130d3b9ca75a2ae26bc6d7e69d4c9c7059ac3601e53333d6acc1b3"
LEDGER = "78cbf986d81a86643576cd0d045f3cc02a6f6dcb"
ACCESS = "20b720f359671124213c3746331b82127e883e3d083d7c84ad7d294418f37f82"
PRIOR = ["0e0792fb756f724124ef9fb05f25a73009b7c2bdec733781681b30c6d5af84c3",
         "74c2f45ecbf75cc62f7bdd1461ec7fed99ec165fc2967b4a604024b7f1a8633f",
         "c3e611f098041df6fa19b4e1db22b2297f1f0cdf4647ffa1be7cbc3796f9eeaf"]
TAG = "ownership-market-20260930-d38c34652f2280ab"
COLUMNS = ("cusip:","cik:")


def check(ok,why):
    if not ok:
        raise ValueError(why)


def line(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def read(p,pin):
    b = p.read_bytes()
    check(sha256(b).hexdigest()==pin,"digest "+p.name)
    return b


def archive(path,selected):
    b = path.read_bytes()
    check(sha1(b"blob %d\0"%len(b)+b).hexdigest()==LEDGER,"archive")
    data = json.loads(gzip.decompress(b))
    reports = {}
    for a,(rid,day,count) in selected.items():
        x = data[a]
        check((x["accession"],x["form"],x["status"],x["cik"],x["filing_date"])==
              (a,"13F-HR/A","archived",rid[4:],day),"archive identity")
        reports[a] = {k:x[k] for k in ("accession","cik","form","filing_date","source",
                       "sha256","release_asset_sha256","raw_file","normalized_files")}
        reports[a].update(rows=count,review="prior_slice" if count else "empty")
    return reports


def reviewed(roots):
    known = {}
    for i,(root,pin) in enumerate(zip(roots,PRIOR,strict=True),82):
        b = read(root/("keys.jsonl" if i==82 else "keys.jsonl.gz"),pin)
        for x in map(json.loads,(b if i==82 else gzip.decompress(b)).splitlines()):
            if i==82:
                a,j = x["record"][6:8]
                part,h = x["part"],x["sha256"]
            else:
                a,j,_,part,h = x[:5]
            check((a,j) not in known,"prior collision")
            known[a,j] = (i,part,h)
    return known


def sequence(entries):
    """Strict BINARY other-ID, accession, integer ordinal. Never sort supplied evidence."""
    h = sha256()
    last = None
    for other,a,j,digest in entries:
        key = other,a,j
        check(type(j) is int and j>0 and (last is None or last<key),"order")
        h.update(digest)
        last = key
    return [len(entries),h.hexdigest()]


def record(identity,items,gate,remaining,stats):
    axis = int(identity.startswith("cik:"))
    ordered = sorted(items,key=lambda v:v[:3])
    full = sequence([x[:4] for x in ordered])
    check(gate["rows"]==full[0] and gate["status"] in ("hold","unassessed") and
          gate["before_paging"] is True,"policy")
    groups = [[],[],[]]
    for rank,(other,a,j,digest,part) in enumerate(ordered):
        if (a,j) in remaining:
            x = remaining[a,j]
            check(x[axis]==identity and x[1-axis]==other and x[2]==part and x[3+axis] is None,
                  "reciprocal")
            x[3+axis] = [rank,len(groups[part]),gate["status"]]
        groups[part].append((other,a,j,digest))
    check(sha256(b"".join(sorted(x[3] for x in items))).hexdigest()==gate["sha256"],"whole")
    parts = []
    for group,pin in zip(groups,gate["parts"],strict=True):
        check([len(group),sha256(b"".join(sorted(x[3] for x in group))).hexdigest()]==pin,"range")
        parts.append(sequence(group))
    transitions = [[k,list(ordered[k-1][:3]),list(ordered[k][:3])] for k in range(1,len(ordered))
                   if ordered[k-1][4]!=ordered[k][4]]
    stats["transitions"] += len(transitions)
    stats["positions_reordered"] += sum(x!=y for x,y in zip(ordered,items))
    stats["routes_reordered"] += ordered!=items
    stats[gate["status"]] += 1
    return dict(identity=identity,whole=full,parts=parts,transitions=transitions,
                status=gate["status"],policy_sha256=sha256(line(gate)).hexdigest())


def verify(folder,receipt_pin,generation,identity,groups,merged):
    """Offline diagnostic only. Require all three ordered parts and an ordered merged list."""
    header = json.loads(read(folder/"receipt.json",receipt_pin))
    check(header["generation"]==generation==TAG and header["policy"]==POLICY and
          header["domain"]=="firm" and header["admitted"]==0,"generation")
    raw = read(folder/"ordered.jsonl.gz",header["files"]["ordered.jsonl.gz"])
    gate, = [g for g in map(json.loads,gzip.decompress(raw).splitlines()) if g["identity"]==identity]
    def proof(rows):
        cells = []
        for r in rows:
            axis = 2 if identity.startswith("cik:") else 0
            check(len(r)==11 and r[axis]==identity and r[10]=="2026-09-30","scope")
            cells.append((r[2-axis],r[6],r[7],sha256(line(r)).digest()))
        return sequence(cells)
    check([proof(g) for g in groups]==gate["parts"] and proof(merged)==gate["whole"],"route")
    check(gate["status"] in ("hold","unassessed"),"unauthorized")
    return gate["status"]


def build(base,s82,s83,s84,state,out):
    g = ModuleType("source")
    code = read(s84/"source/prepare_ownership_firm_routeguards_scope81.py",
                "1b0712aee1a2b51272c4c3f60beef5eba517c3bfa6c52f69e34fb73783ed3aff")
    exec(compile(code,"scope81","exec"),vars(g))
    old = s84/"final"
    meta = json.loads(read(old/"receipt.json",POLICY))
    info = json.loads(read(base/"transport/receipt.json",meta["transport"]))
    check(meta["generation"]==TAG and meta["current"]==LEDGER and meta["source"]==info["source"],"pins")
    policy = dict(map(json.loads,gzip.decompress(read(old/"routes.jsonl.gz",
                  meta["files"]["routes.jsonl.gz"])).splitlines()))
    selected = {a:(rid,day,n) for a,rid,day,rev,n,*_ in
                map(json.loads,read(base/"input/accessions.jsonl",ACCESS).splitlines()) if rev=="replace"}
    reports = archive(state,selected)
    known = reviewed([s82,s83,old])
    check(len(selected)==80 and len(known)==92153,"denominator")
    remaining,coverage = {},defaultdict(Counter)
    by_security,by_reporter = defaultdict(list),defaultdict(list)
    revisions = Counter()
    for part,raw in g.source(base/"transport",info):
        r = json.loads(raw.decode())
        sid,rid,a,j = r[0],r[2],r[6],r[7]
        digest = g.digest(r[:11])
        rid,a,sid = map(sys.intern,(rid,a,sid))
        revisions[r[11]] += 1
        if r[11]=="replace":
            x = reports[a]
            check((rid,r[8],r[9])==("cik:"+x["cik"],x["filing_date"],x["source"]),"source")
            pin = sha256(raw).hexdigest()
            if (a,j) in known:
                scope,p,h = known.pop((a,j))
                check((part,pin)==(p,h),"prior row")
                coverage[a][str(scope)] += 1
            else:
                check((a,j) not in remaining,"duplicate")
                remaining[a,j] = [sid,rid,part,None,None,pin]
                coverage[a]["source_review_required"] += 1
        by_security[sid].append((rid,a,j,digest,part))
        by_reporter[rid].append((sid,a,j,digest,part))
    check(not known and revisions==info["revisions"] and len(remaining)==18070,"census")
    for a,x in reports.items():
        check(len(coverage[a])==1 and sum(coverage[a].values())==x["rows"],"accession coverage")
        x["review"] = next(iter(coverage[a]))
    stats = defaultdict(Counter)
    proofs = []
    for i,index in enumerate((by_security,by_reporter)):
        for k in sorted(index):
            check(k.startswith(COLUMNS[i]),"domain")
            proofs.append(record(k,index.pop(k),policy.pop(k),remaining,stats[COLUMNS[i]]))
    check(not policy and all(v[3] and v[4] for v in remaining.values()),"uncovered")
    out.mkdir(mode=0o700)
    for name,rows in (("ordered",proofs),("residual",([a,j,*v] for (a,j),v in sorted(remaining.items())))):
        with (out/(name+".jsonl.gz")).open("xb") as f:
            with gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0,compresslevel=5) as stream:
                for row in rows:
                    stream.write(line(row))
    (out/"accessions.json").write_bytes(line(reports))
    receipt = dict(version=85,domain="firm",period=meta["period"],generation=TAG,source=info["source"],
                   policy=POLICY,transport=meta["transport"],archive=LEDGER,accessions=ACCESS,prior=PRIOR,
                   scanned=sum(revisions.values()),revisions=revisions,axes=stats,
                   reports=Counter(x["review"] for x in reports.values()),unpaired=len(remaining),
                   residual_status={k:Counter(v[i][2] for v in remaining.values())
                                    for k,i in zip(COLUMNS,(3,4))},admitted=0,
                   files={p.name:sha256(p.read_bytes()).hexdigest() for p in out.iterdir()})
    (out/"receipt.json").write_bytes(line(receipt))
    print(line(receipt).decode())


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
