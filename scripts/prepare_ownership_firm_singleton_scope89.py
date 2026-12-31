"""Retained 13F standalone candidate expansion. Outputs never authorize a route."""
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile
from types import ModuleType



ARCHIVE="fa91a732b6fd71428cfaf584c2be441aee7d51931e855777ac81a095298a8b45"
SUCCESSOR="301cdc541c990c3eb25d3530efefbe0104535e66ec0e00d6f2c9fe85d1d1da31"
CODE="6a1a034b3b2b50b9faa3a01f3cd160f816da545bdd9aa329796c46d9426b296f"
RECEIPT="9922e320affa6253695d4b4ad63be7d17ec071f3b24ed56c98e9d8eeb0a23257"
prior=Path(__file__).with_name("prepare_ownership_firm_singleton_scope88.py").read_bytes()
if sha256(prior).hexdigest()!=CODE:
    raise ValueError("predecessor code")
old=ModuleType("singleton88")
exec(compile(prior,"singleton88","exec"),vars(old))
check, pinned, line = old.check, old.pinned, old.line


def delta(before, after):
    def firm(x):
        return x["form"].startswith("13F")
    changes={a for a,x in before.items() if after.get(a)!=x}
    additions=after.keys()-before.keys()
    check(not any(firm(before[a]) or (a in after and firm(after[a])) for a in changes)
          and not any(firm(after[a]) for a in additions),"firm archive drift")
    return dict(before=len(before),after=len(after),added=len(additions),
                changed_or_removed=len(changes),firm_changed=0,
                unchanged_firm=sum(map(firm,before.values())))


def subset(filings,policy):
    counts=Counter(x["reporter"] for x in filings.values())
    return {a for a,x in filings.items() if x["revision"]=="original" and 26<=x["rows"]<=75
            and counts[x["reporter"]]==1 and policy[x["reporter"]]=="unassessed"}


def choose(root,t,filings,policy,order):
    small=subset(filings,policy)
    one={s for s in order if s.startswith("cusip:") and order[s]["whole"][0]==1 and
         policy[s]=="unassessed"}
    candidates=defaultdict(list)
    for i,part in enumerate(t["parts"]):
        for chunk in part["chunks"]:
            buf=gzip.decompress(pinned(root/chunk["file"],chunk["sha256_gz"]))
            for raw in buf.splitlines():
                r=json.loads(raw.decode())
                if r[6] in small:
                    check(filings[r[6]]["part"]==i and r[11]=="original",
                          "unexpected scope")
                    candidates[r[6]].append(r)
    check(candidates.keys()==small,"reporter inventory")
    selected={}
    for a,rows in candidates.items():
        v=filings[a]
        check(len(rows)==v["rows"] and all(r[2]==v["reporter"] for r in rows),"reporter")
        targets=[r[0] for r in rows if r[0] in one]
        if targets:
            check(all(r[12:]==[None]*4 for r in rows),"already clocked")
            selected[a]=(rows,targets)
    return selected,len(small),len(one)


def build(base,ordering,residual,ordinal,previous,state,shards,script,out):
    h=ModuleType("parser")
    exec(compile(pinned(script,old.PARSER),"scope73","exec"),vars(h))
    def load(folder,pin):
        return json.loads(pinned(folder/"receipt.json",pin))
    def data(folder,meta,name):
        return pinned(folder/name,meta["files"][name])
    m=load(ordinal,old.ORDINAL)
    o=load(ordering,old.ORDER)
    p=load(residual,old.POLICY)
    t=load(base/"transport",m["transport"])
    check(m["generation"]==o["generation"]==p["generation"]==old.GEN and
          p["policy"]==old.ORDER and m["policy"]==old.POLICY and
          m["source"]==t["source"]==o["source"]==p["source"],"generation")
    f=json.loads(gzip.decompress(data(ordinal,m,"filings.json.gz")))
    def records(folder,info,name):
        return map(json.loads,gzip.decompress(data(folder,info,name+".jsonl.gz")).splitlines())
    policy={x[0]:x[2] for x in records(residual,p,"policy")}
    order={x["identity"]:x for x in records(ordering,o,"ordered")}
    check(order.keys()==policy.keys() and len(order)==27138,"policy")
    selected,small,one=choose(base/"transport",t,f,policy,order)
    inventory=json.loads(gzip.decompress(pinned(state,ARCHIVE)))
    diff=delta(json.loads(gzip.decompress(pinned(previous,m["archive"]))),inventory)
    ciks={f[a]["reporter"][4:] for a in selected}
    recent=defaultdict(list)
    for a,x in inventory.items():
        if x["cik"] in ciks and x["form"].startswith("13F") and x["filing_date"]>=old.PERIOD:
            recent[x["cik"]].append(a)
    available={x["archive_sha256"] for n in ("reports.json","excluded.json")
               for x in json.loads(data(residual,p,n)).values()}
    rejected=Counter(x["market_security"] for x in csv.DictReader(gzip.decompress(pinned(
        base/"input/firm-checkpoint-variance.tsv.gz",old.VARIANCE)).decode().splitlines(),delimiter="\t"))
    for path,pin in ((base/"input/prior.jsonl",old.PRIOR),(base/"hold.jsonl",t["hold_sha256"])):
        rejected.update(json.loads(x)[0] for x in pinned(path,pin).splitlines())
    check(sum(rejected.values())==m["excluded"],"exclusion inventory")
    packets={}
    groups=defaultdict(list)
    for a,(rows,targets) in sorted(selected.items()):
        x=inventory[a]
        check(x["sha256"]==f[a]["raw_sha256"] and x["status"]=="archived","source")
        packets[a]=dict(reporter=f[a]["reporter"],targets=targets,rows=rows,
            recent=sorted(recent[x["cik"]]),archive=x["release_asset_sha256"],
            reasons=["outside_retained_shards"],lines=[],report=None)
        if x["release_asset_sha256"] in available:
            groups[x["release_asset_sha256"]].append(a)
    for pin,ids in sorted(groups.items()):
        file=shards/(pin[:8]+".tar")
        check(h.digest(file)==pin,"shard hash")
        with tarfile.open(file) as tar:
            members=json.load(tar.extractfile("MANIFEST.json"))
            index={x["accession"]:x for x in members}
            check(len(members)==len(index),"manifest")
            for a in ids:
                b=packets[a]
                report,lines,reasons=old.analyze(tar,index,inventory[a],h,b["rows"])
                if b["recent"]!=[a]:
                    reasons.add("filing_chain")
                if any(rejected[k] for k in b["targets"]):
                    reasons.add("excluded_security_dependency")
                b.update(report=report,lines=lines,reasons=sorted(reasons))
    routes={}
    for a,b in packets.items():
        for k in [b["reporter"],*b["targets"]]:
            check(k not in routes and policy[k]=="unassessed","prior hold")
            rows=[r for r in b["rows"] if k in (r[0],r[2])]
            routes[k]=old.route(k,f[a]["part"],rows,order,None if b["reasons"] else b["report"])
    counts=Counter()
    for b in packets.values():
        for k,n in (("reporters",1),("securities",len(b["targets"])),("positions",len(b["rows"]))):
            counts[k]+=n
            counts[k+("_held" if b["reasons"] else "_review")]+=n
            if b["report"]:
                counts[k+"_sourced"]+=n
    out.mkdir(mode=0o700)
    files={}
    for name,obj in (("routes.json",routes),("packets.json",packets)):
        raw=line(obj)
        (out/name).write_bytes(raw)
        files[name]=sha256(raw).hexdigest()
    receipt=dict(version="firm-singleton-89.1",domain="firm",generation=old.GEN,group=SUCCESSOR,delta=diff,predecessor_code=CODE,
        ordinal=old.ORDINAL,policy=old.POLICY,order=old.ORDER,archive=ARCHIVE,previous=m["archive"],transport=m["transport"],
        period=old.PERIOD,small=small,singletons=one,shards=len(groups),counts=counts,
        xml_rows=sum(len(b["lines"]) for b in packets.values()),files=files,
        reasons=Counter(r for b in packets.values() for r in b["reasons"]),admitted=0)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


def reconcile(folder,group_digest,physical):
    """Compare all complete pre-change route reads by part. No approval or writes.

    #75 supplies the independently authenticated successor digest and ordered
    16-column reads of each route across all three immutable physical ranges.
    These inputs are not a substitute for #75's separate host/version checks.
    """
    check(group_digest==SUCCESSOR,"successor")
    meta=json.loads(pinned(folder/"receipt.json",RECEIPT))
    check(meta["group"]==group_digest and meta["archive"]==ARCHIVE,"generation")
    def read(name):
        return json.loads(pinned(folder/name,meta["files"][name]))
    routes=read("routes.json")
    sources=read("packets.json")
    keys={k for k,v in routes.items() if v["candidate"] is not None}
    check(keys==physical.keys() and keys,"route scope")
    updates={}
    for k in sorted(keys):
        proof=routes[k]
        layers=physical[k]
        check(len(layers)==3 and all(len(part)==(proof["physical"][0] if i==proof["part"] else 0)
              for i,part in enumerate(layers)),"range counts")
        rows=layers[proof["part"]]
        check(all(len(r)==16 and list(r[11:])==[None]*5 for r in rows)
              and old.seal([r[:11] for r in rows])==proof["physical"]
              and old.clocks(rows)==proof["observed_clocks"],"physical drift")
        packet=sources[rows[0][6]]
        src=packet["report"]
        check(not packet["reasons"] and {packet["reporter"],*packet["targets"]}<=keys
              and packet["recent"]==[src["accession"]],"filing dependency")
        enriched=[list(r[:11])+[None,src["filed_as_of"],None,src["accepted"],src["raw_sha256"]]
                  for r in rows]
        check(line(enriched)==line(proof["candidate"]["rows"]) and
              old.clocks(enriched)==proof["candidate"]["clocks_sha256"],"source drift")
        updates[k]=enriched
    return updates


if __name__=="__main__":
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
