"""Offline 13F review only. No eligibility, provider, switch or database operations."""
from collections import Counter,defaultdict
import csv
from datetime import datetime
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile
from types import ModuleType
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

ORDER="4a4a49ebfeffebd56cf8e4fe569ecbb612ed9aea4d08364fa21ee596006dda26"
POLICY="cc451b7c181ae81031700afb3f35cef91fa9c4bb1a4fb2554ed9dd1b8937c105"
ORDINAL="2001a83b13cf50ccc1f1b8437a481f93bd36e0fb2fd1b502fc90d3133fe5568c"
PARSER="7e2549626c9b9b035aa7c6620650a82d743e4362f14625f391919951a16cd5dc"
VARIANCE="7492c0227ceb4f2cf676f9d5474804dace625e695788c756bf050b6e9727a916"
PRIOR="36a4e76ff35bd42843837abe75be4959e488f7e0009b3ebbbed46e1a7fe232bc"
GEN="ownership-market-20260930-d38c34652f2280ab"
PERIOD="2026-09-30"
GROUP="533672d7c44ba8a744ca93baf7362f27e50f2efd4ff2e08c42a3c8527c443b0e"
CLASS={"COM","COMMON","COMMON STOCK","COM NEW","COM STK","CLASS A COM","CL A","CL B","COM CL A"}


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def line(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def pinned(path,pin):
    data=path.read_bytes()
    check(sha256(data).hexdigest()==pin,"digest "+path.name)
    return data


def valid(value):
    alphabet="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#"
    if len(value)!=9 or value[-1] not in alphabet[:10] or not all(c in alphabet for c in value):
        return False
    digits=[alphabet.index(c)*(1+i%2) for i,c in enumerate(value)]
    return sum(n//10+n%10 for n in digits)%10==0


def seal(rows):
    return [len(rows),sha256(b"".join(sha256(line(r)).digest() for r in rows)).hexdigest()]


def clocks(rows):
    return seal([[r[0],r[2],*r[6:11],*r[12:16]] for r in rows])[1]


def choose(root,t,filings,policy,order):
    reporters=Counter(x["reporter"] for x in filings.values())
    small={a for a,x in filings.items() if x["revision"]=="original" and x["rows"]<=25
           and reporters[x["reporter"]]==1 and policy[x["reporter"]]=="unassessed"}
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


def analyze(tar,index,meta,h,rows):
    nodes,report=h.read_source(tar,index,meta)
    raw=gzip.decompress(tar.extractfile(meta["raw_file"]).read())
    roots=[ET.fromstring(x) for x in re.findall(rb"<XML>\s*(.*?)\s*</XML>",raw,re.S)]
    cover,=[x for x in roots if x.tag.endswith("}edgarSubmission")]
    def field(k):
        return h.text(cover,".//{*}"+k)
    stamp=datetime.strptime(report["sec_acceptance_header"],"%Y%m%d%H%M%S")
    accepted=stamp.replace(tzinfo=ZoneInfo("America/New_York")).isoformat()
    day=report["filed_as_of"]
    check(PERIOD==report["portfolio_date"]<stamp.date().isoformat()<=day and
          field("periodOfReport")=="09-30-2026","chronology")
    report.update(accepted=accepted,submission_effective=h.iso(h.sec_header(raw,b"EFFECTIVENESS DATE")),
                  filing_manager=field("filingManager/{*}name"),report_type=field("reportType"),
                  confidential=field("isConfidentialOmitted"),other_managers=field("otherIncludedManagersCount"))
    reasons=set()
    if (report["form"]!="13F-HR" or report["amendment_type"] or report["amendment_number"] or
        field("isAmendment") not in ("","false") or report["report_type"]!="13F HOLDINGS REPORT"):
        reasons.add("scope")
    if report["confidential"]!="false":
        reasons.add("omission_not_excluded")
    if report["other_managers"]!="0" or cover.findall(".//{*}otherManager2"):
        reasons.add("manager_roster")
    if report["table_rows_less_cover"] or report["table_value_less_cover"]:
        reasons.add("cover_totals")
    ix={r[7]:r for r in rows}
    check(len(ix)==len(rows),"duplicate ordinal")
    evidence=[]
    seen=set()
    for j,node in enumerate(nodes,1):
        sid,name,title,value,shares,unit,option=h.fields(node)
        def get(k):
            return h.text(node,"{*}"+k)
        votes=[get("votingAuthority/{*}"+k) for k in ("Sole","Shared","None")]
        role,manager=get("investmentDiscretion"),get("otherManager")
        r=ix.pop(j,None)
        issues=[]
        if r is None:
            issues.append("outside_transport")
        else:
            check((r[2],r[6],r[8],r[9],r[10])==("cik:"+meta["cik"],meta["accession"],day,
                    meta["source"],PERIOD),"identity")
            if r[0]!="cusip:"+sid or r[1]!=name or r[3]!=report["filing_manager"]:
                issues.append("literal_identity")
            if (shares,Decimal(value))!=(Decimal(r[4]),Decimal(r[5])):
                issues.append("amount")
            if not valid(sid):
                issues.append("cusip")
            if unit!="SH" or option or title.upper() not in CLASS or shares<=0 or value<=0:
                issues.append("instrument")
            if sid in seen:
                issues.append("repeat_security")
            if manager or role!="SOLE":
                issues.append("discretion")
            if not all(x.isdigit() for x in votes) or list(map(int,votes))!=[shares,0,0]:
                issues.append("voting")
        seen.add(sid)
        reasons.update(issues)
        evidence.append(dict(ordinal=j,cusip=sid,issuer=name,title=title,figi=get("figi"),
          unit=unit,option=option,shares=str(shares),value=value,manager=manager,
          discretion=role,votes=votes,selected=r is not None,issues=issues))
    check(not ix,"missing ordinal")
    return report,evidence,reasons


def route(identity,part,rows,order,report):
    proof=order[identity]
    expected=seal([r[:11] for r in rows])
    check(proof["whole"]==expected and proof["parts"]==[
          expected if j==part else seal([]) for j in range(3)],"ordered route")
    out=dict(identity=identity,part=part,physical=expected,observed_clocks=clocks(rows),
             candidate=None,approved=False)
    if report:
        enriched=[r[:11]+[None,report["filed_as_of"],None,report["accepted"],report["raw_sha256"]]
                  for r in rows]
        out["candidate"]=dict(rows=enriched,clocks_sha256=clocks(enriched))
    return out


def build(base,ordering,residual,ordinal,state,shards,script,out):
    h=ModuleType("parser")
    exec(compile(pinned(script,PARSER),"scope73","exec"),vars(h))
    def load(folder,pin):
        return json.loads(pinned(folder/"receipt.json",pin))
    def data(folder,meta,name):
        return pinned(folder/name,meta["files"][name])
    m=load(ordinal,ORDINAL)
    o=load(ordering,ORDER)
    p=load(residual,POLICY)
    t=load(base/"transport",m["transport"])
    check(m["generation"]==o["generation"]==p["generation"]==GEN and
          p["policy"]==ORDER and m["policy"]==POLICY and
          m["source"]==t["source"]==o["source"]==p["source"],"generation")
    f=json.loads(gzip.decompress(data(ordinal,m,"filings.json.gz")))
    def records(folder,info,name):
        return map(json.loads,gzip.decompress(data(folder,info,name+".jsonl.gz")).splitlines())
    policy={x[0]:x[2] for x in records(residual,p,"policy")}
    order={x["identity"]:x for x in records(ordering,o,"ordered")}
    check(order.keys()==policy.keys() and len(order)==27138,"policy")
    selected,small,one=choose(base/"transport",t,f,policy,order)
    inventory=json.loads(gzip.decompress(pinned(state,m["archive"])))
    ciks={f[a]["reporter"][4:] for a in selected}
    recent=defaultdict(list)
    for a,x in inventory.items():
        if x["cik"] in ciks and x["form"].startswith("13F") and x["filing_date"]>=PERIOD:
            recent[x["cik"]].append(a)
    available={x["archive_sha256"] for n in ("reports.json","excluded.json")
               for x in json.loads(data(residual,p,n)).values()}
    rejected=Counter(x["market_security"] for x in csv.DictReader(gzip.decompress(pinned(
        base/"input/firm-checkpoint-variance.tsv.gz",VARIANCE)).decode().splitlines(),delimiter="\t"))
    for path,pin in ((base/"input/prior.jsonl",PRIOR),(base/"hold.jsonl",t["hold_sha256"])):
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
                report,lines,reasons=analyze(tar,index,inventory[a],h,b["rows"])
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
            routes[k]=route(k,f[a]["part"],rows,order,None if b["reasons"] else b["report"])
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
    receipt=dict(version="firm-singleton-88.1",domain="firm",generation=GEN,group=GROUP,
        ordinal=ORDINAL,policy=POLICY,order=ORDER,archive=m["archive"],transport=m["transport"],
        period=PERIOD,small=small,singletons=one,shards=len(groups),counts=counts,
        xml_rows=sum(len(b["lines"]) for b in packets.values()),files=files,
        reasons=Counter(r for b in packets.values() for r in b["reasons"]),admitted=0)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


def compare(folder,pin,group,observed,proposed):
    """Check the entire reciprocal review set together. No read permission.
    Both inputs are identity -> ordered lists of 16-column group diagnostics.
    """
    meta=json.loads(pinned(folder/"receipt.json",pin))
    check(group==GROUP==meta["group"] and meta["ordinal"]==ORDINAL and
          meta["policy"]==POLICY and meta["generation"]==GEN,"stale generation")
    routes=json.loads(pinned(folder/"routes.json",meta["files"]["routes.json"]))
    keys={k for k,r in routes.items() if r["candidate"] is not None}
    check(keys==observed.keys()==proposed.keys() and keys,"route scope")
    for identity in keys:
        proof=routes[identity]
        current=observed[identity]
        updated=proposed[identity]
        check(all(len(r)==16 and list(r[11:])==[None]*5 for r in current) and
              seal([r[:11] for r in current])==proof["physical"] and
              clocks(current)==proof["observed_clocks"],"physical drift")
        check(line(updated)==line(proof["candidate"]["rows"]) and
              clocks(updated)==proof["candidate"]["clocks_sha256"],"clock drift")


if __name__=="__main__":
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
