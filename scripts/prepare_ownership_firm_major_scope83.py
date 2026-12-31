"""Offline 13F line evidence. Role matches are never beneficial owner assignments."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import ModuleType
from xml.etree import ElementTree as ET
import gzip
import json
import re
import sys
import tarfile

PINS = {
    "0000895421-26-000309": "937433bc5032e63ea4a8bf18cbb21d6f605696bf",
    "0000895421-26-000360": "f6b5bda14f7210b04e0a833efa7e71c620363053",
    "0000720005-26-000081": "bbe3677376a4fc567d81098acbf333d1c8da03cd",
    "0000720005-26-000089": "2dada3c4590257e5095de3548870f0356a2857fb",
    "0000902219-26-000323": "cc342210b979b950cff5bfca244c2646cc477395",
    "0000902219-26-000399": "93686eb604d9ede0545167ead02f22a12e2b8646"
}
LATEST = "78cbf986d81a86643576cd0d045f3cc02a6f6dcb"
PREVIOUS = "f8d09a5f7fcf3ad9cd7f0e481a38ec87a85996b5eb6a312192a9660625e74eab"
PERIOD = "2026-09-30"


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def tools(root):
    p = root/"source/prepare_ownership_firm_restated_scope82.py"
    b = p.read_bytes()
    check(sha256(b).hexdigest()=="e06a29e85db8e9c06fa59185897aad7f6a6ad098a7b1acf5872ab7e608d98cc8","parser")
    m = ModuleType("restated")
    exec(compile(b,str(p),"exec"),vars(m))
    h = m.helper(root,"verify_firm_scope73_raw","7e2549626c9b9b035aa7c6620650a82d743e4362f14625f391919951a16cd5dc")
    g = m.helper(root,"prepare_ownership_firm_routeguards_scope81","1b0712aee1a2b51272c4c3f60beef5eba517c3bfa6c52f69e34fb73783ed3aff")
    return m,h,g


def sequences(raw):
    if not raw or raw=="00":
        return ()
    pieces = [x.strip() for x in raw.split(",")]
    check(all(x.isascii() and x.isdigit() and int(x)>0 for x in pieces),"invalid reference")
    keys = tuple(sorted(map(int,pieces)))
    check(len(set(keys))==len(keys),"duplicate reference")
    return keys


def source(root,state,latest,catalogue,shards,h):
    def unpack(p,pin):
        b = p.read_bytes()
        check(h.git_blob(b)==pin,p.name)
        return json.loads(gzip.decompress(b))

    def census(path,pin):
        return {a:v for a,v in unpack(path,pin).items() if v["form"].startswith("13F")
                and v["cik"] in ciks and v["filing_date"]>="2026-10-01"}

    ciks = {a[:10] for a in PINS}
    meta = census(state,h.STATE)
    check(meta.keys()==PINS.keys() and meta==census(latest,LATEST),"archive drift")
    cat = unpack(catalogue,"463fc3bc0d311a6560155dd570dbe34d5202092e")
    end = max(x["filing_date"] for x in cat)
    check(end=="2026-11-20","catalogue horizon")
    subset = [r for r in cat if r["cik"] in ciks and r["form"].startswith("13F")]
    check(sorted(x["accession"] for x in subset)==sorted(a for a,x in meta.items()
          if x["filing_date"]<=end),"catalogue")
    for x in subset:
        check(all(x[k]==meta[x["accession"]][k] for k in
                  ("cik","form","filing_date","source")),"catalogue identity")
    grouped = defaultdict(list)
    for a,v in meta.items():
        grouped[v["release_asset_sha256"]].append(a)
    for pin,ids in sorted(grouped.items()):
        path = shards/(pin[:8]+".tar")
        check(h.digest(path)==pin,"TAR")
        with tarfile.open(path) as t:
            items = json.load(t.extractfile("MANIFEST.json"))
            index = {x["accession"]:x for x in items}
            check(len(items)==len(index),"manifest collision")
            for a in sorted(ids):
                v = meta[a]
                d = unpack(root/"norm"/(a+".json.gz"),PINS[a])
                nodes,report = h.read_source(t,index,v)
                raw = gzip.decompress(t.extractfile(v["raw_file"]).read())
                check(sha256(raw).hexdigest()==v["sha256"],"submission")
                cover = ET.fromstring(re.search(rb"<XML>\s*(.*?)\s*</XML>",raw,re.S)[1])
                def field(k):
                    return h.text(cover,".//{*}"+k)
                amended = v["form"]=="13F-HR/A"
                check(d["manager_cik"]==v["cik"] and d["value_unit"]=="USD" and
                      d["report_date"]==report["portfolio_date"]==PERIOD and
                      d["amendment_type"]==report["amendment_type"]==("RESTATEMENT" if amended else "")
                      and report["amendment_number"]==("1" if amended else None)
                      and (field("isAmendment")=="true")==amended and
                      all(d[k]==v[k] for k in ("accession","cik","form","source","filing_date")),"filing")
                roster = {}
                for entry in cover.findall(".//{*}otherManager2"):
                    seq = int(h.text(entry,"{*}sequenceNumber"))
                    manager, = entry.findall("{*}otherManager")
                    check(seq>0 and seq not in roster,"roster sequence")
                    roster[seq] = {n.tag.split("}")[-1]:(n.text or "").strip() for n in manager}
                    check(len(roster[seq])==len(manager) and roster[seq]["name"],"roster")
                check(len(roster)==int(field("otherIncludedManagersCount")),"manager count")
                report.update(roster=roster,report_type=field("reportType"),normalized=PINS[a],
                              confidential=field("isConfidentialOmitted"),catalogued=v["filing_date"]<=end,
                              submission_effective=h.iso(h.sec_header(raw,b"EFFECTIVENESS DATE")),
                              known_on=max(v["filing_date"],h.iso(report["sec_acceptance_header"][:8])))
                lines = []
                for j,(node,x) in enumerate(zip(nodes,d["holdings"],strict=True),1):
                    check(h.fields(node)==h.normalized(x),"XML line")
                    def value(k):
                        return h.text(node,"{*}"+k)
                    raw_role = value("otherManager")
                    ids = sequences(raw_role)
                    check(all(i in roster for i in ids),"unknown sequence")
                    votes = [value("votingAuthority/{*}"+k) for k in ("Sole","Shared","None")]
                    kind = ("option" if x["put_call"] else "non_share" if x["share_type"]!="SH"
                            else "nonpositive" if Decimal(x["shares"])<=0 else "share")
                    lines.append(dict(accession=a,ordinal=j,reporter_id="cik:"+v["cik"],
                                      security_id="cusip:"+x["cusip"],issuer=x["issuer"],title=x["class"],
                                      figi=value("figi"),shares=x["shares"],value=x["value_usd"],
                                      unit=x["share_type"],option=x["put_call"],kind=kind,
                                      discretion=value("investmentDiscretion"),manager=raw_role,
                                      sequences=ids,votes=votes))
                yield report,lines
                del nodes,d,lines,raw


def signature(row):
    return (row["security_id"],row["issuer"],row["title"],row["figi"],row["unit"],
            row["option"],row["discretion"],row["sequences"])


def compare(left,right,other_role):
    if len(left)>1 or len(right)>1:
        return "multiple"
    if not left or not right:
        if other_role:
            return "role_or_class_change"
        return "new" if right else "removed"
    x,y = left[0],right[0]
    return "unchanged" if (Decimal(x["shares"]),x["value"])==(Decimal(y["shares"]),y["value"]) else "amended"


def pair(old,new,lines,m):
    check(old["form"]=="13F-HR" and new["form"]=="13F-HR/A" and
          old["cik"]==new["cik"] and old["known_on"]<new["known_on"],"chain")
    common = set()
    for label,report in (("original",old),("current",new)):
        if report["table_rows_less_cover"] or report["table_value_less_cover"]:
            common.add(label+"_cover")
        if report["confidential"]!="false" or report["report_type"]!="13F HOLDINGS REPORT":
            common.add("partial_or_combination")
    groups = defaultdict(lambda:[[],[]])
    ids = [set(),set()]
    for i,report in enumerate((old,new)):
        for row in lines[report["accession"]]:
            if row["kind"] in ("share","nonpositive"):
                ids[i].add(row["security_id"])
                groups[signature(row)][i].append(row)
    for sig,(left,right) in sorted(groups.items()):
        sid = sig[0]
        flags = set(common)
        if not m.valid_cusip(sid[6:]):
            flags.add("cusip_check")
        if sig[-2]!="SOLE" or sig[-1]:
            flags.add("manager_role")
        if not sig[-1] and sig[-2]=="DFND":
            flags.add("missing_sequence")
        if any(old["roster"].get(k)!=new["roster"].get(k) for k in sig[-1]):
            flags.add("roster_drift")
        if any(x["kind"]!="share" for x in left+right):
            flags.add("nonpositive")
        if any(not all(x["votes"]) or sum(map(Decimal,x["votes"]))!=Decimal(x["shares"]) for x in left+right):
            flags.add("vote_quantity")
        change = compare(left,right,sid in ids[0] and sid in ids[1])
        if "missing_sequence" in flags:
            change = "unmapped"
        elif "roster_drift" in flags:
            change = "roster_drift"
        check("manager_role" in flags,"unexpected scope")
        yield dict(original=old["accession"],observed=new["accession"],security_id=sid,
                   reporter_id="cik:"+old["cik"],prior=[x["ordinal"] for x in left],
                   current=[x["ordinal"] for x in right],comparison=change,reasons=sorted(flags),
                   first_public_filed_on=None,latest_public_update_on=None,
                   position_effective_date=None,trade_date=None)


def residuals(old,new,lines,g):
    """Literal multiset differences. Never choose a removed ordinal within a tie."""
    groups = defaultdict(lambda:[[],[]])
    for side,report in enumerate((old,new)):
        for row in lines[report["accession"]]:
            if row["kind"]!="share":
                continue
            payload = {k:v for k,v in row.items() if k not in ("accession","ordinal")}
            payload["roster_entries"] = [report["roster"][i] for i in row["sequences"]]
            groups[sha256(g.line(payload)).hexdigest()][side].append(row["ordinal"])
    for digest,(before,after) in sorted(groups.items()):
        if len(before)!=len(after):
            yield dict(original=old["accession"],observed=new["accession"],sha256=digest,
                       prior_ordinals=before,current_ordinals=after,
                       difference=len(after)-len(before))


def dump(out,name,items,line):
    path = out/(name+".jsonl.gz")
    with path.open("xb") as stream, gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0,compresslevel=6) as z:
        for x in items:
            z.write(line(x))


def build(root,state,latest,catalogue,shards,base,prior,overlay,out):
    m,h,g = tools(root)
    reports,lines = {},{}
    for report,rows in source(root,state,latest,catalogue,shards,h):
        a = report["accession"]
        reports[a],lines[a] = report,rows
    check(reports.keys()==PINS.keys(),"input coverage")
    transport = base/"transport"
    info = json.loads(g.read(transport/"receipt.json",g.PINS[0]))
    original = json.loads(g.read(prior/"receipt.json",m.PRIOR))
    prev = json.loads(g.read(overlay/"receipt.json",PREVIOUS))
    check(prev["prior"]==m.PRIOR and prev["generation"]==original["generation"]==g.TAG
          and prev["source"]==original["source"]==info["source"] and
          prev["domain"]==original["domain"]==info["domain"]=="firm","generation")
    routes = {}
    for axis in g.AXES:
        name = axis+".json"
        for k,v in json.loads(g.read(prior/name,original["files"][name])).items():
            routes[k] = dict(prior=v["status"],rows=v["rows"],sha256=v["sha256"],
                             before_paging=True,scope82_direct=0,scope83_direct=0,dependencies=0)
    for k,v in json.loads(g.read(overlay/"routes.json",prev["files"]["routes.json"])).items():
        gate = routes[k]
        check(gate["sha256"]==v["prior"]["sha256"] and gate["rows"]==v["prior"]["rows"],
              "overlay mismatch")
        gate.update(prior=v["status"],scope82_direct=v["new_holds"])
    selected = {}
    reporter = {"cik:"+r["cik"] for r in reports.values()}
    for row in map(json.loads,g.read(base/"input/accessions.jsonl",m.ACCESS).splitlines()):
        if row[1] in reporter:
            a = row[0]
            check(a in reports and a not in selected and row[2:4]==[reports[a]["filed_as_of"],"replace"]
                  and row[5]==0 and row[1]=="cik:"+reports[a]["cik"],"selection")
            selected[a] = row[4]
    check(len(selected)==3 and sum(selected.values())==65894,"selection denominator")
    events,delta = [],[]
    for a in sorted(selected):
        old, = (r for r in reports.values() if r["cik"]==reports[a]["cik"] and r["accession"]!=a)
        events.extend(pair(old,reports[a],lines,m))
        delta.extend(residuals(old,reports[a],lines,g))
    pending = {}
    for i,e in enumerate(events):
        for j in e["current"]:
            a = e["observed"]
            if lines[a][j-1]["kind"]=="share":
                check((a,j) not in pending,"duplicate line")
                pending[a,j] = i
    check(Counter(a for a,j in pending)==selected,"selected counts")
    for name in ("negative.jsonl","holds.jsonl"):
        check(not any((x[0],x[1]) in pending for x in g.rows(prior,original,name)),"prior overlap")
    keys = []
    hashes = defaultdict(list)
    counts = Counter()
    # Propagate reporter-level holds across all its positions, even without a direct hit.
    # No reverse inference from a security route to unrelated reporters.
    for part,raw in g.source(transport,info):
        r = json.loads(raw.decode())
        sid,rid,a,j = r[0],r[2],r[6],r[7]
        if rid in reporter or a in reports:
            check((a,j) in pending and rid in reporter,"unexpected source key")
            idx = pending.pop((a,j))
            m.bind(r,lines[a][j-1],reports[a])
            check(events[idx]["security_id"]==sid,"event identity")
            for k in (sid,rid):
                routes[k]["scope83_direct"] += 1
                routes[k].setdefault("first_direct83",len(hashes[k]))
            keys.append([a,j,idx,part,sha256(raw).hexdigest(),divmod(len(hashes[sid]),137),
                         divmod(len(hashes[rid]),137)])
        if rid in reporter or routes[rid]["prior"]=="hold":
            routes[sid]["dependencies"] += 1
            routes[sid].setdefault("first_dependency",[len(hashes[sid]),rid,a,j])
        digest = g.digest(r[:11])
        hashes[sid].append(digest)
        hashes[rid].append(digest)
        counts[r[11]] += 1
    check(not pending and counts==info["revisions"] and hashes.keys()==routes.keys(),"transport census")
    stats = defaultdict(Counter)
    for k,gate in routes.items():
        seq = hashes.pop(k)
        check(len(seq)==gate["rows"] and g.seal(seq)==gate["sha256"],"route mismatch")
        gate["status"] = "hold" if gate["dependencies"] or gate["scope83_direct"] else gate["prior"]
        stats[k.split(":")[0]][gate["prior"]+"_"+gate["status"]] += 1
    out.mkdir(mode=0o700)
    (out/"reports.json").write_bytes(g.line(reports))
    dump(out,"lines",(x for a in sorted(lines) for x in lines[a]),g.line)
    dump(out,"events",events,g.line)
    dump(out,"keys",keys,g.line)
    dump(out,"residuals",delta,g.line)
    dump(out,"routes",([k,routes[k]] for k in sorted(routes)),g.line)
    receipt = dict(domain="firm",period=PERIOD,generation=g.TAG,source=info["source"],prior=m.PRIOR,
                   overlay=PREVIOUS,transport=g.PINS[0],archive=h.STATE,current=LATEST,catalogue=m.CAT,
                   catalogue_through="2026-11-20",accessions=m.ACCESS,selected=selected,
                   scanned=sum(counts.values()),replacement_rows=counts["replace"],
                   raw={a:Counter(x["kind"] for x in rows) for a,rows in lines.items()},
                   residual_counts={a:dict(prior=sum(-x["difference"] for x in delta
                       if x["observed"]==a and x["difference"]<0),
                       current=sum(x["difference"] for x in delta if x["observed"]==a and x["difference"]>0))
                       for a in selected},
                   events=Counter(e["comparison"] for e in events),
                   current_comparisons=Counter(events[x[2]]["comparison"] for x in keys),
                   current_holds=Counter(reason for x in keys for reason in events[x[2]]["reasons"]),
                   routes=stats,admitted=0,clock_eligible=0,
                   dependency_only_new=sum(k.startswith("cusip:") and v["status"]!=v["prior"] and
                                           not v["scope83_direct"] for k,v in routes.items()),
                   files={p.name:h.digest(p) for p in out.iterdir()})
    (out/"receipt.json").write_bytes(g.line(receipt))


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
