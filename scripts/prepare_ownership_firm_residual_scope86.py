"""September 13F residual source reconciliation. Private diagnostics only."""
from collections import Counter, defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import sys
import tarfile
from types import ModuleType
from xml.etree import ElementTree as ET

POLICY = "4a4a49ebfeffebd56cf8e4fe569ecbb612ed9aea4d08364fa21ee596006dda26"
STATE = "735a253527f7d526e20fac669621767e4a01a960"
REV = "ebf18ac44cd263c0921198f48d791f37880994b6"
PARSER = "896e3dc0cdc1d49e5ca8dd55b6e51c5f31c207e5b5247088093c7e1d6a671ad6"
TREE = "f9a78986066945b1d4385fac015fba9f47a6feeb"
PERIOD = "2026-09-30"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def load84(script):
    data = script.read_bytes()
    check(sha256(data).hexdigest()==PARSER,"parser")
    paired = ModuleType("paired")
    exec(compile(data,str(script),"exec"),vars(paired))
    return paired


def census(path,pin,targets,h):
    data = path.read_bytes()
    check(h.git_blob(data)==pin,"ledger")
    return {a:r for a,r in json.loads(gzip.decompress(data)).items() if r["cik"] in targets
            and r["form"].startswith("13F") and r["filing_date"]>="2026-10-01"}


def chronology(report):
    accepted = report["sec_acceptance_header"]
    check(re.fullmatch("[0-9]{14}",accepted),"acceptance")
    day = datetime.strptime(accepted,"%Y%m%d%H%M%S").date().isoformat()
    check(PERIOD==report["portfolio_date"]<day<=report["filed_as_of"],"chronology")


def source(root,ledger,h,paired,outside):
    tree = json.loads((root/"tree.json").read_bytes())
    body = b"".join((x["mode"]+" "+x["path"]).encode()+bytes([0])+bytes.fromhex(x["sha"]) for x in tree["tree"])
    check(not tree["truncated"] and sha1(b"tree %d\0"%len(body)+body).hexdigest()==TREE,"normalized tree")
    pins = {x["path"]:x["sha"] for x in tree["tree"]}
    groups = defaultdict(list)
    for a,r in ledger.items():
        groups[r["release_asset_sha256"]].append(a)
    for pin,ids in sorted(groups.items()):
        path = root/"shards"/(pin[:8]+".tar")
        check(h.digest(path)==pin,"TAR")
        with tarfile.open(path) as t:
            items = json.load(t.extractfile("MANIFEST.json"))
            index = {x["accession"]:x for x in items}
            check(len(items)==len(index),"manifest collision")
            for a in sorted(ids):
                v = ledger[a]
                raw = gzip.decompress(t.extractfile(v["raw_file"]).read())
                check(sha256(raw).hexdigest()==v["sha256"],"submission")
                official = h.iso(h.sec_header(raw,b"FILED AS OF DATE"))
                if official!=v["filing_date"]:
                    check((a,v["form"],v["filing_date"],official)==
                          ("0001193125-26-464328","13F-HR","2026-11-16","2026-11-17"),
                          "new date discrepancy")
                nodes,report = h.read_source(t,index,dict(v,filing_date=official))
                report.update(archive_filed_on=v["filing_date"],date_conflict=official!=v["filing_date"])
                if report["portfolio_date"]!=PERIOD:
                    outside[a] = report
                    continue
                chronology(report)
                data = (root/"norm"/(a+".json.gz")).read_bytes()
                check(v["normalized_files"]==["history/normalized/13f/"+a+".json.gz"],"normalized path")
                check(h.git_blob(data)==pins[a+".json.gz"],"normalized blob")
                d = json.loads(gzip.decompress(data))
                cover = ET.fromstring(re.search(rb"<XML>\s*(.*?)\s*</XML>",raw,re.S)[1])
                def field(k):
                    return h.text(cover,".//{*}"+k)
                amended = v["form"]=="13F-HR/A"
                check(d["manager_cik"]==v["cik"] and d["value_unit"]=="USD" and
                      d["report_date"]==PERIOD and d["amendment_type"]==report["amendment_type"]
                      and (field("isAmendment")=="true")==amended and
                      all(d[k]==v[k] for k in ("accession","cik","form","source","filing_date")),"filing "+a)
                roster = {}
                for entry in cover.findall(".//{*}otherManager2"):
                    seq = int(h.text(entry,"{*}sequenceNumber"))
                    manager, = entry.findall("{*}otherManager")
                    check(seq>0 and seq not in roster,"roster sequence")
                    roster[seq] = {n.tag.split("}")[-1]:(n.text or "").strip() for n in manager}
                    check(len(roster[seq])==len(manager) and roster[seq]["name"],"roster")
                check(len(roster)==int(field("otherIncludedManagersCount")),"manager count")
                report.update(roster=roster,report_type=field("reportType"),normalized=h.git_blob(data),
                              confidential=field("isConfidentialOmitted"),
                              submission_effective=h.iso(h.sec_header(raw,b"EFFECTIVENESS DATE")),
                              known_on=max(v["filing_date"],h.iso(report["sec_acceptance_header"][:8])))
                lines = []
                for j,(node,x) in enumerate(zip(nodes,d["holdings"],strict=True),1):
                    raw_id,*other = h.fields(node)
                    check(raw_id.isascii() and (raw_id.upper(),*other)==h.normalized(x),"XML line")
                    def value(k):
                        return h.text(node,"{*}"+k)
                    raw_role = value("otherManager")
                    ids = () if raw_role=="NONE" else paired.manager_ids(raw_role)
                    missing = [k for k in ids if k not in roster]
                    votes = [value("votingAuthority/{*}"+k) for k in ("Sole","Shared","None")]
                    kind = ("option" if x["put_call"] else "non_share" if x["share_type"]!="SH"
                            else "nonpositive" if Decimal(x["shares"])<=0 else "share")
                    lines.append(dict(raw_cusip=raw_id,accession=a,ordinal=j,reporter_id="cik:"+v["cik"],
                                      security_id="cusip:"+x["cusip"],issuer=x["issuer"],title=x["class"],
                                      figi=value("figi"),shares=x["shares"],value=x["value_usd"],
                                      unit=x["share_type"],option=x["put_call"],kind=kind,
                                      discretion=value("investmentDiscretion"),manager=raw_role,
                                      sequences=ids,missing=missing,votes=votes))
                yield report,lines


def decide(event,lines,chain):
    """Do not pass a same-day, role-changing or incomplete chain through as unchanged."""
    issues = set(event["reasons"])
    if any(r["date_conflict"] for r in chain):
        issues.add("archive_filed_day_conflict")
    if any(lines[a][j-1]["manager"]=="NONE" for a,ordinals in
           ((event["original"],event["prior"]),(event["observed"],event["current"])) for j in ordinals):
        issues.add("non_numeric_manager")
    if len(chain)!=2 or chain[1]["amendment_number"]!="1":
        issues.add("intermediate_or_irregular_chain")
    if any(y["sec_acceptance_header"]<=x["sec_acceptance_header"] for x,y in zip(chain,chain[1:])):
        issues.add("acceptance_order")
    if any(lines[a][j-1]["raw_cusip"]!=event["security_id"][6:] for a,ordinals in
           ((event["original"],event["prior"]),(event["observed"],event["current"])) for j in ordinals):
        issues.add("case_normalized_cusip")
    if any(lines[a][j-1]["title"].upper() in ("CONVERTIBLE BOND","WARRANT") for a,ordinals in
           ((event["original"],event["prior"]),(event["observed"],event["current"])) for j in ordinals):
        issues.add("instrument_class_review")
    if len(event["prior"])==len(event["current"])==1:
        before = lines[event["original"]][event["prior"][0]-1]
        after = lines[event["observed"]][event["current"][0]-1]
        if before["votes"]!=after["votes"] and event["comparison"]=="unchanged":
            issues.add("voting_change")
    if issues:
        event.update(status="unresolved",reasons=sorted(issues),first_public_filed_on=None,
                     latest_public_update_on=None)
    event["chain"] = [x["accession"] for x in chain]
    event["selected_acceptance"] = chain[-1]["sec_acceptance_header"]
    event["portfolio_date"] = PERIOD
    return event


def clock(event,report,row):
    chronology(report)
    first,latest = event["first_public_filed_on"],event["latest_public_update_on"]
    check(event["observed"]==row[6]==report["accession"] and row[7] in event["current"] and
          event["security_id"]==row[0] and event["reporter_id"]==row[2]=="cik:"+report["cik"] and
          report["filed_as_of"]==row[8] and report["sec_acceptance_header"]==event["selected_acceptance"]
          and row[10]==PERIOD and report["source"]==row[9],"clock identity")
    check(not event["reasons"] and not report["date_conflict"] and PERIOD<first<=row[8] and
          ((event["status"]=="new" and first==row[8] and latest is None) or
           (event["status"]=="amended" and first<latest==row[8]) or
           (event["status"]=="unchanged" and first<row[8] and latest is None)),"position clock")
    accepted = datetime.strptime(event["selected_acceptance"],"%Y%m%d%H%M%S")
    return dict(domain="firm",accession=row[6],source_row=row[7],reporter_id=row[2],security_id=row[0],
                portfolio_date=PERIOD,filing_date=row[8],raw_sha256=report["raw_sha256"],
                sec_accepted_at=accepted.replace(tzinfo=ZoneInfo("America/New_York")).isoformat(),
                position_first_public_filed_on=first,position_latest_public_update_on=latest)


def bind(bundle,trusted_pin,generation):
    """Only compare diagnostic rows. Never confer route approval or create a clock."""
    def pinned(name,pin):
        b = (bundle/name).read_bytes()
        check(sha256(b).hexdigest()==pin,"digest")
        return b
    receipt = json.loads(pinned("receipt.json",trusted_pin))
    check(receipt["generation"]==generation=="ownership-market-20260930-d38c34652f2280ab" and
          receipt["policy"]==POLICY and receipt["domain"]=="firm","generation")
    def rows(name):
        f = name+".jsonl.gz"
        return map(json.loads,gzip.decompress(pinned(f,receipt["files"][f])).splitlines())
    inputs = {(r["accession"],r["source_row"]):r for r in rows("clocks")}
    keys = {(a,j):pin for a,j,i,p,si,ri,pin in rows("keys")}
    def compare(r):
        check(len(r)==15 and type(r[7]) is int and r[11] is None,"row shape")
        k = r[6],r[7]
        d = inputs.get(k)
        check(d is not None,"held or unknown")
        raw = (json.dumps([*r[:11],"replace",None,None,None,None],separators=(",",":"),
                          ensure_ascii=False,allow_nan=False)+"\n").encode()
        check(sha256(raw).hexdigest()==keys[k],"row drift")
        check(list(r[12:])==[d["position_first_public_filed_on"],d["position_latest_public_update_on"],
                            d["sec_accepted_at"]],"disclosure drift")
    return compare


def evidence(base,meta,g,pending):
    folder = base/"transport"
    info = json.loads(g.read(folder/"receipt.json",meta["transport"]))
    check(info["domain"]=="firm" and info["source"]==meta["source"],"transport")
    offsets = Counter()
    for part,raw in g.source(folder,info):
        if b'"replace"' not in raw:
            continue
        r = json.loads(raw)
        key = tuple(r[6:8])
        if key not in pending:
            continue
        sid,rid,p,si,ri,pin = pending.pop(key)
        check((sid,rid,p)==(r[0],r[2],part) and sha256(raw).hexdigest()==pin and
              ri[0]==ri[1]==offsets[rid],"rank or row mismatch")
        offsets[rid]+=1
        yield r,part,si,ri,pin
    check(not pending,"missing source key")


def build(root,script,s84,s85,base,old,out):
    paired = load84(script)
    m,h,g = paired.tools(s84)
    major = m.helper(s84,"prepare_ownership_firm_major_scope83",
                     "7c04086da57919552c2ddcdf4b22a3427235b6c776f672659913228fd47bd0f7")
    meta = json.loads(g.read(s85/"receipt.json",POLICY))
    def read(k):
        return g.read(s85/k,meta["files"][k])
    selected = {a:x for a,x in json.loads(read("accessions.json")).items()
                if x["review"]=="source_review_required"}
    targets = {x["cik"] for x in selected.values()}
    check(len(targets)==len(selected)==59 and meta["generation"]==g.TAG,"scope")
    before = census(old,meta["archive"],targets,h)
    ledger = census(root/"current.gz",STATE,targets,h)
    check(before==ledger and len(ledger)==170,"changed cohort")
    reports,lines,outside = {},{},{}
    for report,rows in source(root,ledger,h,paired,outside):
        a = report["accession"]
        reports[a],lines[a] = report,rows
    check(set(reports)|set(outside)==set(ledger),"source coverage")
    events,lookup = [],{}
    for a,x in sorted(selected.items()):
        check(all(ledger[a][k]==x[k] for k in ("sha256","source","filing_date","cik","form",
              "release_asset_sha256","raw_file","normalized_files")),"accession drift")
        chain = [r for r in reports.values() if r["cik"]==x["cik"]]
        original, = [r for r in chain if r["form"]=="13F-HR"]
        check(reports[a]["amendment_type"]=="RESTATEMENT","current amendment")
        chain = [original]+sorted([r for r in chain if r not in (original,reports[a])],
                                  key=lambda r:r["accession"])+[reports[a]]
        for event in paired.paired(original,reports[a],lines,m):
            for j in event["current"]:
                if lines[a][j-1]["kind"]=="share":
                    check((a,j) not in lookup,"collision")
                    lookup[a,j] = len(events)
            events.append(decide(event,lines,chain))
    pending = {(a,j):v for a,j,*v in map(json.loads,gzip.decompress(read("residual.jsonl.gz")).splitlines())}
    # Positive non-option SH does not establish an eligible security identifier.
    outside_keys = sorted(set(lookup)-set(pending))
    check(outside_keys==[("0001172661-26-005475",j) for j in (75,263,361)]+
          [("0001193125-26-472774",j) for j in (18,19)],"unexpected source-only lines")
    for key in outside_keys:
        e = events[lookup.pop(key)]
        check("invalid_cusip" in e["reasons"] and not m.valid_cusip(e["security_id"][6:]),"identifier")
    check(len(pending)==18070 and set(pending)==set(lookup) and
          Counter(a for a,j in pending)=={a:x["rows"] for a,x in selected.items()},"current coverage")
    keys,held,causes = [],Counter(),Counter()
    clocks = []
    for r,part,si,ri,pin in evidence(base,meta,g,pending):
        a,j = r[6:8]
        m.bind(r,lines[a][j-1],reports[a])
        i = lookup[a,j]
        e = events[i]
        check(r[0]==e["security_id"] and r[2]==e["reporter_id"],"reciprocal identity")
        if e["reasons"]:
            held.update((r[0],r[2]))
            causes.update(e["reasons"])
        else:
            clocks.append(clock(e,reports[a],r))
        keys.append([a,j,i,part,si,ri,pin])
    # Additional reporter dependencies within this cut. Never clear prior policy.
    dependencies = Counter()
    for a,j,i,part,si,ri,pin in keys:
        e = events[i]
        if held[e["reporter_id"]] or ri[2]=="hold":
            dependencies[e["security_id"]]+=1
    policy = []
    stats = defaultdict(Counter)
    for v in map(json.loads,gzip.decompress(read("ordered.jsonl.gz")).splitlines()):
        k = v["identity"]
        prior = v["status"]
        check(prior in ("hold","unassessed"),"unexpected clearance")
        current = "hold" if held[k] or dependencies[k] else prior
        stats[k.split(":")[0]][prior+"_"+current]+=1
        policy.append([k,prior,current,held[k],dependencies[k],sha256(g.line(v)).hexdigest()])
    check(len(policy)==27138 and sum(x[3] for x in policy)==2*sum(bool(events[x[2]]["reasons"]) for x in keys),"policy")
    out.mkdir(mode=0o700)
    (out/"reports.json").write_bytes(g.line(reports))
    (out/"excluded.json").write_bytes(g.line(outside))
    for name,items in (("lines",(r for a in sorted(lines) for r in lines[a])),
                       ("events",events),("clocks",clocks),("keys",keys),("policy",policy)):
        major.dump(out,name,items,g.line)
    receipt = dict(domain="firm",generation=g.TAG,period=PERIOD,revision=REV,normalized_tree=TREE,archive=STATE,
        predecessor=meta["archive"],source=meta["source"],policy=POLICY,parser=PARSER,
        filings=len(ledger),shards=len({x["release_asset_sha256"] for x in ledger.values()}),
        review_clocks=len(clocks),in_period=len(reports),outside=len(outside),accessions=len(selected),
        kinds=Counter(r["kind"] for rows in lines.values() for r in rows),
        coverage=Counter(events[x[2]]["status"] for x in keys),reasons=causes,
        comparisons=Counter(e["comparison"] for e in events),events=Counter(e["status"] for e in events),
        invalid_source_only=outside_keys,
        raw_case_changes=sum(r["raw_cusip"]!=r["security_id"][6:] for rows in lines.values() for r in rows),
        routes=stats,admitted=0,files={p.name:h.digest(p) for p in out.iterdir()})
    (out/"receipt.json").write_bytes(g.line(receipt))
    print(g.line(receipt).decode())


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
