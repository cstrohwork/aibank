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
    "0001140361-26-042358": "112e09431cb55a192c0abf9c8e03894c950740cd",
    "0001140361-26-044466": "58dd8b178d9e6882d6d7824544e69e949af19799",
    "0001085146-26-000952": "f7313a8c8413f4ff2d76908514e6351405fcce3f",
    "0001085146-26-000955": "10e9c4c2d8a5cf68e13078872b0b40927f4fe406",
    "0001830819-26-000011": "951e79fd8c3e5454137a25d4c372e68e01711e87",
    "0001830819-26-000012": "195d5e304646de4f498e53b14fcb10bf9a4283ff",
    "0001978879-26-000008": "898bc4a4c23b6ded9ab937ef876501f5df65b334",
    "0001978879-26-000007": "47a58687a2b8913ab425370ecdbf9f8613e7e52e",
    "0001177206-26-000009": "98a0942d74b985d804ba65ab55422e409572d425",
    "0001177206-26-000010": "4a2a5695b68d99cfa74b6ac9f424993e51d9dc30",
    "0001716774-26-000032": "d588d90021281f067f97424d7d62cd48e0017a77",
    "0001716774-26-000031": "9046a8eb0d118763e6dcd17c4e6be4b36d09cfd8",
    "0001172661-26-005270": "62f8a90fb4eddd5b2d1ab2fa8db194398780a72e",
    "0001172661-26-005497": "701e5e3b33be4b7e9bec25f4dcdb17e4019f4dc3",
    "0001649451-26-000013": "46cecc8447f55800bfcc47b5bdc06dcf460e069a",
    "0001649451-26-000012": "66edbda5acae14b7fe086866ca4320e3ca31ed95",
    "0001912338-26-000010": "3c24bf245afb3683dc4b3bb0f98159703e0b4fd7",
    "0001912338-26-000011": "28dc1a66e07ec0cceba601e908049241dc200d17",
    "0002005403-26-000009": "e64e875a353178ed2f0ae9f343591029d6599d40",
    "0002005403-26-000008": "cfcee9dfe85b8e3910d3c3022cbc718286e6fdb6",
    "0001193125-26-463693": "ba82baf058e495ee5d9aabd3741260cb6b99a27c",
    "0001193125-26-467951": "48f1d3bcf2a386dc74d634fc2d2bc01ea6fec44d"
}
CIKS = set(["0001555170","0001274173","0001830819","0001978879","0001177206","0001716774","0001761013","0001649451","0001912338","0002005403","0002061426"])
LATEST = "78cbf986d81a86643576cd0d045f3cc02a6f6dcb"
PREVIOUS = "d0f56e26b1b31c3702cb61c5df77547687eec25898fe77944363cde9ecea9454"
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


def manager_ids(raw):
    if raw in ("","0","00"):
        return ()
    tokens = [part.strip() for part in raw.split(",")]
    check(all(t.isascii() and t.isdigit() and int(t)>0 for t in tokens),"bad reference")
    ids = tuple(sorted(map(int,tokens)))
    check(len(ids)==len(set(ids)),"repeated reference")
    return ids


def source(root,state,latest,catalogue,shards,h):
    def unpack(p,pin):
        b = p.read_bytes()
        check(h.git_blob(b)==pin,p.name)
        return json.loads(gzip.decompress(b))

    def census(path,pin):
        return {a:v for a,v in unpack(path,pin).items() if v["form"].startswith("13F")
                and v["cik"] in ciks and v["filing_date"]>="2026-10-01"}

    ciks = CIKS  # SEC accession prefixes can identify filing agents.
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
                    ids = manager_ids(raw_role)
                    missing = [k for k in ids if k not in roster]
                    votes = [value("votingAuthority/{*}"+k) for k in ("Sole","Shared","None")]
                    kind = ("option" if x["put_call"] else "non_share" if x["share_type"]!="SH"
                            else "nonpositive" if Decimal(x["shares"])<=0 else "share")
                    lines.append(dict(accession=a,ordinal=j,reporter_id="cik:"+v["cik"],
                                      security_id="cusip:"+x["cusip"],issuer=x["issuer"],title=x["class"],
                                      figi=value("figi"),shares=x["shares"],value=x["value_usd"],
                                      unit=x["share_type"],option=x["put_call"],kind=kind,
                                      discretion=value("investmentDiscretion"),manager=raw_role,
                                      sequences=ids,missing=missing,votes=votes))
                yield report,lines
                del nodes,d,lines,raw


def paired(old,new,lines,m):
    """One CUSIP per comparison, never sum multiple lines or infer from ordinal."""
    check(old["form"]=="13F-HR" and new["form"]=="13F-HR/A" and old["cik"]==new["cik"],"chain")
    flags = set()
    if old["known_on"]>=new["known_on"] or old["filed_as_of"]>=new["filed_as_of"]:
        flags.add("day_order")
    for stage,report in (("original",old),("current",new)):
        if report["table_rows_less_cover"] or report["table_value_less_cover"]:
            flags.add(stage+"_cover")
        if report["report_type"]!="13F HOLDINGS REPORT":
            flags.add("report_scope")
        if report["confidential"]!="false":
            flags.add("omission_flag_unverified")
    groups = defaultdict(lambda:[[],[]])
    for side,r in enumerate((old,new)):
        for x in lines[r["accession"]]:
            if x["kind"] in ("share","nonpositive"):
                groups[x["security_id"]][side].append(x)
    for sid,(left,right) in sorted(groups.items()):
        issues = flags.copy()
        if not m.valid_cusip(sid[6:]):
            issues.add("invalid_cusip")
        if any(x["missing"] for x in left+right):
            issues.add("unknown_manager_reference")
        if any(x["manager"] in ("0","00") for x in left+right):
            issues.add("zero_manager_reference")
        if len(left)==len(right)==1 and left[0]["figi"]!=right[0]["figi"]:
            issues.add("figi_change")
        status,reasons = m.compare(left,right,issues)
        # Distinguish the observed amount comparison from clock eligibility.
        # No amount or identity aggregation when a CUSIP repeats.
        comparison = "unpaired"
        if len(left)<=1 and len(right)<=1:
            if not left:
                comparison = "new"
            elif not right:
                comparison = "removed"
            elif m.valid_cusip(sid[6:]) and not issues.intersection({"figi_change"}) and all(
                  left[0][k]==right[0][k] for k in ("issuer","title","discretion","manager","unit")):
                comparison = ("unchanged" if Decimal(left[0]["shares"])==Decimal(right[0]["shares"])
                              and left[0]["value"]==right[0]["value"] else "amended")
        first = latest = None
        if not reasons:
            first = (new if status=="new" else old)["filed_as_of"]
            if status in ("amended","removed"):
                latest = new["filed_as_of"]
        yield dict(original=old["accession"],observed=new["accession"],reporter_id="cik:"+old["cik"],
                   security_id=sid,prior=[x["ordinal"] for x in left],current=[x["ordinal"] for x in right],
                   status=status,comparison=comparison,reasons=reasons,first_public_filed_on=first,latest_public_update_on=latest,
                   position_effective_date=None,trade_date=None)


def verify_parts(bundle,pin,generation,identity,groups):
    """Validate three complete independent range projections. Return disposition only."""
    raw = (bundle/"receipt.json").read_bytes()
    check(sha256(raw).hexdigest()==pin,"review pin")
    meta = json.loads(raw)
    check(generation==meta["generation"] and meta["domain"]=="firm" and
          meta["overlay"]==PREVIOUS and len(groups)==3,"range binding")
    name = "routes.jsonl.gz"
    data = (bundle/name).read_bytes()
    check(sha256(data).hexdigest()==meta["files"][name],"control digest")
    gate = dict(map(json.loads,gzip.decompress(data).splitlines())).get(identity)
    check(gate and gate["before_paging"],"unknown route")
    all_hashes = []
    for rows,(n,seal) in zip(groups,gate["parts"],strict=True):
        hashes = []
        for row in rows:
            check(len(row)==11 and row[10]==PERIOD and type(row[7]) is int and row[7]>0 and
                  row[0].startswith("cusip:") and row[2].startswith("cik:") and
                  row[0 if identity.startswith("cusip:") else 2]==identity,"mixed route")
            encoded = (json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
            hashes.append(sha256(encoded).digest())
        check(len(hashes)==n and sha256(b"".join(sorted(hashes))).hexdigest()==seal,"range drift")
        all_hashes.extend(hashes)
    check(len(all_hashes)==gate["rows"] and
          sha256(b"".join(sorted(all_hashes))).hexdigest()==gate["sha256"],"route drift")
    return gate["status"]


def build(root,state,latest,catalogue,shards,base,prior,overlay,out):
    m,h,g = tools(root)
    major = m.helper(root,"prepare_ownership_firm_major_scope83",
                     "7c04086da57919552c2ddcdf4b22a3427235b6c776f672659913228fd47bd0f7")
    reports,lines = {},{}
    for report,rows in source(root,state,latest,catalogue,shards,h):
        a = report["accession"]
        reports[a],lines[a] = report,rows
    check(reports.keys()==PINS.keys(),"input coverage")
    transport = base/"transport"
    info = json.loads(g.read(transport/"receipt.json",g.PINS[0]))
    prev = json.loads(g.read(overlay/"receipt.json",PREVIOUS))
    baseline = json.loads(g.read(prior/"receipt.json",m.PRIOR))
    check(prev["prior"]==m.PRIOR and prev["generation"]==baseline["generation"]==g.TAG and
          prev["source"]==baseline["source"]==info["source"] and
          prev["domain"]==baseline["domain"]==info["domain"]=="firm","generation")
    name = "routes.jsonl.gz"
    routes = dict(map(json.loads,gzip.decompress(g.read(overlay/name,prev["files"][name])).splitlines()))
    for v in routes.values():
        check(v["before_paging"],"prior policy")
        v.update(previous_status=v["status"],scope84_direct=0,scope84_dependencies=0)
    reporters = {"cik:"+c for c in CIKS}
    selected = {}
    for row in map(json.loads,g.read(base/"input/accessions.jsonl",m.ACCESS).splitlines()):
        if row[1] in reporters:
            a = row[0]
            check(a in reports and a not in selected and row[2:4]==[reports[a]["filed_as_of"],"replace"]
                  and row[5]==0 and row[1]=="cik:"+reports[a]["cik"] and
                  routes[row[1]]["previous_status"]=="unassessed","selection")
            selected[a] = row[4]
    check(len(selected)==11 and sum(selected.values())==25200,"selection denominator")
    events = []
    for a in sorted(selected):
        old, = (v for v in reports.values() if v["cik"]==reports[a]["cik"] and v["accession"]!=a)
        events.extend(paired(old,reports[a],lines,m))
    pending = {}
    held = set()
    for i,e in enumerate(events):
        for j in e["current"]:
            a = e["observed"]
            if lines[a][j-1]["kind"]=="share":
                check((a,j) not in pending,"duplicate source key")
                pending[a,j] = i
                if e["reasons"]:
                    held.add(e["reporter_id"])
    check(Counter(a for a,j in pending)==selected,"slice")
    for name in ("negative.jsonl","holds.jsonl"):
        check(not any((x[0],x[1]) in pending for x in g.rows(prior,baseline,name)),"prior overlap")
    keys = []
    counts = Counter()
    parts = defaultdict(lambda:[[],[],[]])
    offsets = Counter()
    check(len(info["parts"])==3,"partition count")
    for part,raw in g.source(transport,info):
        r = json.loads(raw.decode())
        sid,rid,a,j = r[0],r[2],r[6],r[7]
        if rid in reporters or a in reports:
            check((a,j) in pending and rid in reporters,"unexpected source key")
            idx = pending.pop((a,j))
            m.bind(r,lines[a][j-1],reports[a])
            check(events[idx]["security_id"]==sid,"event identity")
            if events[idx]["reasons"]:
                for k in (rid,sid):
                    routes[k]["scope84_direct"] += 1
                    routes[k].setdefault("first_direct84",offsets[k])
            keys.append([a,j,idx,part,sha256(raw).hexdigest(),divmod(offsets[sid],137),
                         divmod(offsets[rid],137),len(parts[sid][part]),len(parts[rid][part])])
        if rid in held:
            routes[sid]["scope84_dependencies"] += 1
            routes[sid].setdefault("first_dependency84",[offsets[sid],rid,a,j])
        digest = g.digest(r[:11])
        for k in (sid,rid):
            parts[k][part].append(digest)
            offsets[k] += 1
        counts[r[11]] += 1
    check(not pending and counts==info["revisions"] and parts.keys()==routes.keys(),"transport census")
    stats = defaultdict(Counter)
    spread = defaultdict(Counter)
    for k,gate in routes.items():
        ranges = parts.pop(k)
        check(offsets[k]==gate["rows"] and g.seal(x for group in ranges for x in group)==gate["sha256"],
              "whole route")
        gate["parts"] = [[len(group),g.seal(group)] for group in ranges]
        if gate["scope84_dependencies"] or gate["scope84_direct"]:
            gate["status"] = "hold"
        axis = k.split(":")[0]
        spread[axis][sum(bool(group) for group in ranges)] += 1
        stats[axis][gate["previous_status"]+"_"+gate["status"]] += 1
    out.mkdir(mode=0o700)
    (out/"reports.json").write_bytes(g.line(reports))
    major.dump(out,"lines",(x for a in sorted(lines) for x in lines[a]),g.line)
    major.dump(out,"events",events,g.line)
    major.dump(out,"keys",keys,g.line)
    major.dump(out,"routes",([k,routes[k]] for k in sorted(routes)),g.line)
    receipt = dict(domain="firm",period=PERIOD,generation=g.TAG,source=info["source"],prior=m.PRIOR,
                   overlay=PREVIOUS,transport=g.PINS[0],archive=h.STATE,current=LATEST,catalogue=m.CAT,
                   catalogue_through="2026-11-20",accessions=m.ACCESS,selected=selected,
                   scanned=sum(counts.values()),replacement_rows=counts["replace"],
                   raw={a:Counter(x["kind"] for x in rows) for a,rows in lines.items()},
                   comparisons=Counter(e["comparison"] for e in events),
                   events=Counter(e["status"] for e in events),
                   current_status=Counter(events[x[2]]["status"] for x in keys),
                   current_holds=Counter(reason for x in keys for reason in events[x[2]]["reasons"]),
                   routes=stats,range_counts=spread,admitted=0,
                   files={p.name:h.digest(p) for p in out.iterdir()})
    (out/"receipt.json").write_bytes(g.line(receipt))


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
