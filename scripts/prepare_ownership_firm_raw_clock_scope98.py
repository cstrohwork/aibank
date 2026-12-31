"""Private original 13F position evidence. No activation, grants or policy edits."""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from types import ModuleType
from zoneinfo import ZoneInfo
import gzip
import io
import json
import re
import sys
import tarfile
import zlib
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_ownership_firm_original_census_scope97 as prior
import prepare_ownership_firm_singleton_scope88 as single
from prepare_ownership_firm_original_census_scope97 import PERIOD,base,check,line,pinned,prev

TAR = "242ee6ca259c69a75fd8e2710d4239b631c58cb340068e6419036de0a7486dc6"
ROUTES = "31c015792392d706c220cdbea1bcd9c99a9e78e1101c83b8da7a0668d4035551"
SIENA = "54630b36f8b837238e034ba16f7f80e17063125d105ef4f53c1e3e06b5a03747"
ALREADY = ("2adb4755e6c444a2c32c001d4d1d31cad4de4a24c2e306997bfb20f9891f4517",
           "85237b7e69163fc22a6ec7c461831088249f012034f004b7aa88434ec05dd05b")
POLICY = "d2b4358e2a74ec396dae8459f259f0a0e79faf0944ecb89e09ad37939924a969"
CHANGES = "2355c50328c08384cc7a299096f10e687ce790b32e3d3a601e0cfdce8258c355"
EXCLUDE = "0001694126-26-000008"


def archive(path,selected):
    # Stream the pinned compact archive. Any additional recent filing for
    # a reporter vetoes original-only treatment, even if its period is unknown.
    targets = {v["reporter"][4:] for v in selected.values()}
    recent = defaultdict(list)
    refs = {}
    decoder = json.JSONDecoder()
    with gzip.open(io.BytesIO(pinned(path,prev.ARCHIVE)),"rt",encoding="utf-8") as f:
        check(f.read(1)=="{","archive")
        pos,buf = 0,""
        while True:
            if len(buf)-pos<65536:
                pos,buf = 0,buf[pos:]+f.read(262144)
            if buf[pos:pos+1]=="}":
                check(not buf[pos+1:].strip() and not f.read(1),"trailing bytes")
                break
            a,end = decoder.raw_decode(buf,pos)
            check(buf[end]==":","entry")
            x,pos = decoder.raw_decode(buf,end+1)
            if a in selected:
                check(a not in refs,"duplicate accession")
                refs[a] = x
            if x["cik"] in targets and x["form"].startswith("13F") and x["filing_date"]>=PERIOD:
                recent[x["cik"]].append(a)
            check(buf[pos] in ",}","separator")
            pos += int(buf[pos]==",")
    check(refs.keys()==selected.keys(),"missing archive entry")
    return refs,recent


def inventory(root):
    reports,_ = prior.load_packet(root/"scope97/out")
    shard = {a:r for a,r in reports.items() if r["asset_sha256"]==TAR}
    delegated = {EXCLUDE}
    for i,pin in enumerate(ALREADY,88):
        delegated.update(json.loads(pinned(root/f"scope{i}/out/packets.json",pin)))
    overlap = {a:r["rows"] for a,r in shard.items() if a in delegated}
    selected = {a:r for a,r in shard.items() if a not in delegated}
    check(len(selected)==647 and sum(overlap.values())==701 and len(shard)==654 and sum(x["rows"] for x in shard.values())==335692 and
          all(r["clocks"]==0 and r["revision"]=="original" for r in selected.values()),"cohort")
    policy = {x[0]:x[2] for x in map(json.loads,gzip.decompress(pinned(
        root/"scope86/final/policy.jsonl.gz",POLICY)).splitlines())}
    for route,x in json.loads(pinned(root/"scope91/out/changes.json",CHANGES)).items():
        if x["local_only"]=="hold":
            policy[route]="hold"
    routes = dict(map(json.loads,gzip.decompress(pinned(
        root/"scope91/out/successor-routes.jsonl.gz",ROUTES)).splitlines()))
    check(len(policy)==27138 and policy.keys()==routes.keys(),"policy")
    for k,v in routes.items():
        if v["status"]!="unassessed":
            policy[k]="hold"
    for k in json.loads(pinned(root/"scope94/out/ledger.json",SIENA)):
        policy[k]="hold"
    # Even an unassessed route may have excluded market rows outside the
    # physical review group. Intersect the three negative feeds before selection.
    import prepare_ownership_firm_siena_dependencies_scope93 as dependencies
    ordinal = root/"scope87/out"
    hd = json.loads(pinned(ordinal/"receipt.json",single.ORDINAL))
    feed = root/"Scope68"
    t = json.loads(pinned(feed/"transport/receipt.json",hd["transport"]))
    class AllKeys:
        def __contains__(self, key):
            return True
    vetoes = dependencies.exclusions(feed,t,ordinal,hd,AllKeys())
    check(len(vetoes)==9606 and sum(x[0] in policy for x in vetoes)==9585,"exclusion coverage")
    for k,a,n,reason in vetoes:
        policy[k]="hold"
    return selected,overlap,policy


def read_rows(path,selected):
    rows = defaultdict(dict)
    for row in base.market_rows(path,selected):
        a,n = base.key(row[6],row[7])
        check(a in selected and n not in rows[a],"unexpected ordinal")
        prior.identity(row,selected[a])
        rows[a][n] = zlib.compress(line(row),1)
    check(rows.keys()==selected.keys(),"missing accession")

    return rows


def submission_date(raw,parser):
    header, = re.findall(rb"<SEC-HEADER>(.*?)</SEC-HEADER>",raw,re.S)
    if b"EFFECTIVENESS DATE" not in header:
        return None
    return parser.iso(parser.sec_header(raw,b"EFFECTIVENESS DATE"))


def rows(xml):
    it = ET.iterparse(io.BytesIO(xml),events=("start","end"))
    _,root = next(it)
    check(root.tag.endswith("}informationTable"),"table")
    depth = 0
    for event,node in it:
        if event=="start":
            depth += 1
        else:
            if depth==1:
                check(node.tag.endswith("}infoTable"),"row")
                yield node
                node.clear()
                root.clear()
            depth -= 1


def unpack(tar,index,parser,meta):
    a,path = meta["accession"],meta["raw_file"]
    member = tar.getmember(path)
    check(member.isfile() and member.size==meta["archive_bytes"] and
          index[a]==dict(accession=a,member=path,sha256=meta["sha256"],source=meta["source"]),
          "manifest identity")
    raw = gzip.decompress(tar.extractfile(member).read())
    check(len(raw)==meta["raw_bytes"] and prev.digest(raw)==meta["sha256"],"raw digest")
    header = raw[:raw.index(b"</SEC-HEADER>")+len(b"</SEC-HEADER>")]
    check(raw.count(b"<SEC-HEADER>")==raw.count(b"</SEC-HEADER>")==1 and
          parser.sec_header(header,b"ACCESSION NUMBER")==a and
          parser.sec_header(header,b"CONFORMED SUBMISSION TYPE")==meta["form"] and
          parser.sec_header(header,b"CENTRAL INDEX KEY")==meta["cik"],"header")
    check(raw.count(b"<XML>")==raw.count(b"</XML>")==2,"documents")
    parts = []
    offset = 0
    for _ in range(2):
        start = raw.index(b"<XML>",offset)+5
        end = raw.index(b"</XML>",start)
        parts.append(raw[start:end].strip())
        offset = end+6
    del raw
    cover = ET.fromstring(parts[0])
    check(cover.tag.endswith("}edgarSubmission") and
          parser.text(cover,".//{*}reportCalendarOrQuarter")=="09-30-2026","cover")
    return header,cover,parts[1]


def read_filing(tar,index,parser,meta,r,others):
    a = meta["accession"]
    check(meta["form"]=="13F-HR" and meta["status"]=="archived" and
          meta["release_asset_sha256"]==TAR and meta["raw_file"]==r["member"] and
          meta["filing_date"]==r["day"] and meta["sha256"]==r["raw_sha256"] and
          meta["source"]==r["source"] and "cik:"+meta["cik"]==r["reporter"],"archive identity")
    raw,cover,xml = unpack(tar,index,parser,meta)
    filed = parser.iso(parser.sec_header(raw,b"FILED AS OF DATE"))
    field = lambda k: parser.text(cover,".//{*}"+k)
    frequency = Counter()
    total = 0
    for node in rows(xml):
        frequency[parser.text(node,"{*}cusip").upper()] += 1
        total += int(parser.text(node,"{*}value"))
    size = sum(frequency.values())
    count,value = int(field("tableEntryTotal")),int(field("tableValueTotal"))
    report = dict(accession=a,cik=meta["cik"],form=meta["form"],source=r["source"],
        amendment_type=field("amendmentType"),amendment_number=field("amendmentNo") or None,
        portfolio_date=parser.iso(parser.sec_header(raw,b"CONFORMED PERIOD OF REPORT")),
        filed_as_of=filed,sec_acceptance_header=parser.sec_header(raw,b"ACCEPTANCE-DATETIME",True),
        archive_url=r["asset"],archive_sha256=TAR,source_tar_member=r["member"],
        raw_sha256=r["raw_sha256"],table_rows=size,cover_rows=count,table_rows_less_cover=size-count,
        cover_value_literal=value,table_value_literal=total,table_value_less_cover=total-value)
    stamp = datetime.strptime(report["sec_acceptance_header"],"%Y%m%d%H%M%S")
    report.update(accepted=stamp.replace(tzinfo=ZoneInfo("America/New_York")).isoformat(),
        archive_day=r["day"],manager=field("filingManager/{*}name"),
        confidential=field("isConfidentialOmitted"),scope=field("reportType"),
        submission_effective=submission_date(raw,parser),
        reporter=r["reporter"],recent=sorted(others),part=r["part"],projection=r["projection"],
        normalized_blob=r["blob"],trade_date=None,position_effective=None,approved=False)
    check(report["portfolio_date"]==PERIOD and field("periodOfReport")=="09-30-2026" and
          PERIOD<stamp.date().isoformat()<=filed,"period or chronology")
    reasons = set()
    if report["submission_effective"] is None:
        reasons.add("missing_submission_effective")
    if filed!=r["day"]:
        reasons.add("official_day_conflict")
    if others!=[a]:
        reasons.add("additional_filing")
    if (field("isAmendment") not in ("","false") or report["amendment_type"] or
        report["amendment_number"] or report["scope"]!="13F HOLDINGS REPORT"):
        reasons.add("scope")
    if report["confidential"]!="false":
        reasons.add("omission_unverified")
    if field("otherIncludedManagersCount")!="0" or cover.findall(".//{*}otherManager2"):
        reasons.add("manager_roster")
    if report["table_rows_less_cover"] or report["table_value_less_cover"]:
        reasons.add("cover")
    return (rows(xml),frequency),report,reasons


def classify(raw,report,frequency,row):
    sid,name,title,value,shares,unit,option = raw["fields"]
    reasons = set()
    if frequency[sid.upper()]!=1:
        reasons.add("duplicate_security")
    if not single.valid(sid) or sid=="000000000":
        reasons.add("cusip")
    if title.upper() not in single.CLASS or unit!="SH" or option or shares<=0 or value<=0:
        reasons.add("instrument")
    if raw["manager"] or raw["role"]!="SOLE":
        reasons.add("discretion")
    votes = raw["votes"]
    if not all(x.isdigit() for x in votes) or list(map(int,votes))!=[shares,0,0]:
        reasons.add("votes")
    if row is None:
        reasons.add("outside_market")
    else:
        if (row[0],row[1],row[3])!=("cusip:"+sid,name,report["manager"]):
            reasons.add("identity")
        if (single.Decimal(row[4]),single.Decimal(row[5]))!=(shares,value):
            reasons.add("amount")
    return sorted(reasons)


def audit(parser,nodes,report,reasons,items,policy,streams):
    nodes,frequency = nodes
    a,rid = report["accession"],report["reporter"]
    if policy[rid]!="unassessed":
        reasons.add("reporter_veto")
    report["holds"] = sorted(reasons)
    totals = Counter()
    for n,node in enumerate(nodes,1):
        get = lambda k: parser.text(node,"{*}"+k)
        raw = dict(fields=parser.fields(node),votes=[get("votingAuthority/{*}"+k)
                   for k in ("Sole","Shared","None")],manager=get("otherManager"),
                   role=get("investmentDiscretion"),figi=get("figi"))
        data = items.pop(n,None)
        row = json.loads(data) if data else None
        if row:
            check(row[6:8]==[a,n] and row[2]==rid,"source key")
        issues = classify(raw,report,frequency,row)
        if row and policy[row[0]]!="unassessed":
            issues.append("security_veto")
        status = "outside" if not row else "held" if issues or reasons else "review"
        totals[status]+=1
        sid,name,title,value,shares,unit,option = raw.pop("fields")
        record = [a,n,sid,name,title,value,str(shares),unit,option,raw,
                  prev.digest(data) if data else None,issues]
        streams[status].write(line(record))
        if status=="review":
            streams["clocks"].write(line(dict(domain="firm",accession=a,source_row=n,
                reporter_id=rid,security_id=row[0],portfolio_date=PERIOD,
                filing_date=report["filed_as_of"],raw_sha256=report["raw_sha256"],
                sec_accepted_at=report["accepted"],position_first_public_filed_on=report["filed_as_of"],
                position_latest_public_update_on=None)))
    check(not items and sum(totals.values())==report["table_rows"],"source coverage")
    report["counts"]=totals
    return totals


def build(root,out):
    from contextlib import ExitStack
    parser = ModuleType("retained")
    exec(compile(pinned(root/"scope84/source/verify_firm_scope73_raw.py",single.PARSER),
                 "retained","exec"),vars(parser))
    selected,overlap,policy = inventory(root)
    refs,recent = archive(root/"scope94/current.gz",selected)
    path = root/"scope86/shards/242ee6ca.tar"
    check(parser.digest(path)==TAR,"shard")
    market = read_rows(root/"scope96/ownership-firm.parquet",selected)
    reports,counts = {},Counter()
    out.mkdir(mode=0o700,exist_ok=False)
    with ExitStack() as stack:
        tar = stack.enter_context(tarfile.open(path,"r:"))
        manifest = json.load(tar.extractfile("MANIFEST.json"))
        index = {x["accession"]:x for x in manifest}
        check(len(index)==len(manifest) and len(tar.getnames())==len(set(tar.getnames())),"manifest")
        streams = {k:stack.enter_context(gzip.GzipFile(str(out/(k+".jsonl.gz")),"wb",
                   compresslevel=4,mtime=0)) for k in ("held","outside","review","clocks")}
        for a,r in sorted(selected.items()):
            meta = refs[a]
            nodes,report,reasons = read_filing(tar,index,parser,meta,r,recent[meta["cik"]])
            items = {n:zlib.decompress(b) for n,b in market.pop(a).items()}
            check(prior.fingerprint(items,r,{})==r["projection"],"market leaf")
            counts.update(audit(parser,nodes,report,reasons,items,policy,streams))
            reports[a] = report
            del nodes
    check(not market and counts["held"]+counts["review"]+sum(overlap.values())==335692,"census")
    (out/"reports.json").write_bytes(line(reports))
    result = dict(domain="firm",period=PERIOD,market=base.MARKET,parquet=base.PARQUET,
        archive=prev.ARCHIVE,tar=TAR,source=prior.RECEIPT,parser=single.PARSER,policy=POLICY,
        changes=CHANGES,routes=ROUTES,siena=SIENA,delegated=overlap,filings=len(reports),counts=counts,
        review_filings=sum(bool(x["counts"]["review"]) for x in reports.values()),
        approvals=0,admitted=0,files={p.name:parser.digest(p) for p in sorted(out.iterdir())})
    (out/"receipt.json").write_bytes(line(result))
    return result


RECEIPT = "cb084c6181ba18e168746365d1c6e1ce05e0cc666adf8cd94b2d0ab62cb1aa60"
PHASES = "b19db98f25446c29dacbbc9df62041d7e819292c24ab760168e200b892aac4c5"
ORDER = "f4e723252a998e02a16cee4789a9cd97ef5e05b9afa2a6e8102a9f166c031deb"


def packet(folder):
    meta = json.loads(pinned(folder/"receipt.json",RECEIPT))
    blobs = {k:pinned(folder/k,v) for k,v in meta["files"].items()}
    reports = json.loads(blobs["reports.json"])
    def records(kind):
        return map(json.loads,gzip.decompress(blobs[kind+".jsonl.gz"]).splitlines())
    targets = {}
    for c,r in zip(records("clocks"),records("review"),strict=True):
        a,n = k = base.key(*r[:2])
        report = reports[a]
        check(k not in targets and not report["holds"] and not r[-1] and
              (c["accession"],c["source_row"],c["security_id"],c["reporter_id"])==
              (a,n,"cusip:"+r[2],report["reporter"]),"clock key")
        targets[k] = (c,r[-2],report["part"])
    check(len(targets)==133,"clock denominator")
    return targets


def verify_routes(targets,orders,observations):
    """Diagnostic full-range projections only. No permission to use any clock."""
    ids = {c[k] for c,_,_ in targets.values() for k in ("reporter_id","security_id")}
    check(ids==orders.keys()==observations.keys(),"route coverage")
    seen = Counter()
    for route,(denied,parts) in observations.items():
        order = orders[route]
        check(denied is True and order["status"]=="unassessed" and len(parts)==3,"route policy")
        axis = 2 if route.startswith("cik:") else 0
        for part,rows in enumerate(parts):
            check(single.seal([r[:11] for r in rows])==order["parts"][part],"ordered seal")
            for r in rows:
                check(len(r)==16 and r[axis]==route and r[11] is None,"projection")
                k = base.key(r[6],r[7])
                if k in targets:
                    c,expected,i = targets[k]
                    check(i==part and prev.digest(line(r[:11]))==expected and
                          tuple(r[12:])==(None,)*4,"target drift or existing clock")
                    seen[k,axis]+=1
    check(all(seen[k,0]==seen[k,2]==1 for k in targets),"reciprocal coverage")
    return len(targets)


def observe(folder,phase94,phase,manifest,assets,ordered,observations):
    """Caller independently pins the group and reads all assets and denials."""
    meta = json.loads(pinned(phase94/"receipt.json",PHASES))
    check(phase in base.GROUPS and prev.digest(manifest)==base.GROUPS[phase] and
          list(assets)==meta["proposed" if phase=="proposed" else "before_and_restored"] and
          assets[-2]==ROUTES and assets[-1]==ORDER,"phase assets")
    targets = packet(folder)
    orders = {x["identity"]:x for x in map(json.loads,gzip.decompress(
        pinned(ordered,ORDER)).splitlines()) if x["identity"] in observations}
    return verify_routes(targets,orders,observations)


if __name__=="__main__":
    start=perf_counter()
    result=build(*map(Path,sys.argv[1:]))
    print(result["counts"],perf_counter()-start)
