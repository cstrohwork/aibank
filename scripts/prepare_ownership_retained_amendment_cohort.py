"""Read-only retained 13F version handoff. No acquisition, warehouse or serving writes."""
import argparse, collections, datetime as dt, gzip, hashlib, json, re, tarfile
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

PIN="464c052db82f065e123288ea4d0addae1fc76548ccde48790543e34a0bf951cc"
DATES={"2025-12-31","2026-03-31","2026-06-30","2026-09-30"}
SCOPE={"0002059327":"2026-11","0001132699":"2026-11","0002044420":"2026-11",
       "0001630064":"2026-10","0001845521":"2026-10","0001537191":"2026-07","0001767513":"2026-07"}
ROOT="9b4f78681b323422537dd816c1e931ea223aacc3"
def sha(b):return hashlib.sha256(b).hexdigest()
def git_hash(kind,b):return hashlib.sha1(f"{kind} {len(b)}\0".encode()+b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def encode(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)+"\n").encode()
def load(path):return json.loads(path.read_bytes())
def tree_bytes(rows):
    rows=sorted(rows,key=lambda e:e["path"]+("/" if e["type"]=="tree" else ""))
    return b"".join(e["mode"].lstrip("0").encode()+b" "+e["path"].encode()+b"\0"+bytes.fromhex(e["sha"]) for e in rows)
def verify_tree_chain(p):
    want=ROOT
    for name in ("CapitalSignal","data","history","normalized","13f","firm"):
        t=load(p/f"tree-{name}.json")
        require(not t.get("truncated") and git_hash("tree",tree_bytes(t["tree"]))==want,"tree pin: "+name)
        if name!="firm":want=next(e["sha"] for e in t["tree"] if e["path"]==name and e["type"]=="tree")
    return {x["path"]:x["sha"] for x in t["tree"]}
def date(s,fmt):return dt.datetime.strptime(s,fmt).date().isoformat()
def node(x,k,optional=False):
    items=[i for i in x if i.tag.rsplit("}",1)[-1]==k]
    require(len(items)==1 or (optional and not items),"ambiguous XML "+k)
    return items[0] if items else None
def follow(x,*ks):
    for k in ks:x=node(x,k)
    return x
def txt(x,k,optional=False):
    n=node(x,k,optional)
    return (n.text or "").strip() if n is not None else ""
def dec(x):
    d=Decimal(str(x));require(d.is_finite() and d>=0,"invalid amount")
    return d
def canonical_decimal(x):return format(dec(x),"f")
def header(h,k):
    vals=re.findall(r"(?m)^"+re.escape(k)+r":[ \t]*([^\r\n]+)$",h)
    require(len(vals)==1,"ambiguous header "+k)
    return vals[0].strip()
def accepted(h):
    v=re.findall(r"(?m)^<ACCEPTANCE-DATETIME>(\d{14})\s*$",h)
    require(len(v)==1,"invalid acceptance")
    a=dt.datetime.strptime(v[0],"%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo("America/New_York"))
    return a.isoformat()
def cusip_valid(v):
    v=v.upper()
    if not re.fullmatch(r"[0-9A-Z*@#]{8}[0-9]",v) or v=="000000000":return False
    n=0
    for i,c in enumerate(v[:8]):
        k=int(c) if c.isdigit() else ord(c)-55 if c.isalpha() else {"*":36,"@":37,"#":38}[c]
        k*=1+i%2;n+=k//10+k%10
    return (10-n%10)%10==int(v[-1])
def extract(r,raw,comp,blob,cache_pin):
    require(len(raw)==r["raw_bytes"] and sha(raw)==r["sha256"],"raw pin")
    require(len(comp)==r["archive_bytes"],"compressed length")
    require(git_hash("blob",blob)==cache_pin,"normalized Git pin")
    c=json.loads(gzip.decompress(blob))
    s=raw.decode("utf-8");h=s.split("</SEC-HEADER>",1)[0]
    require(header(h,"ACCESSION NUMBER")==r["accession"] and header(h,"CONFORMED SUBMISSION TYPE")==r["form"],"header identity")
    f=re.split(r"(?m)^FILER:\s*$",h);require(len(f)==2,"FILER identity")
    ciks=re.findall(r"(?m)^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$",f[1]);require(ciks==[r["cik"]],"FILER CIK")
    period=date(header(h,"CONFORMED PERIOD OF REPORT"),"%Y%m%d")
    official=date(header(h,"FILED AS OF DATE"),"%Y%m%d"); ac=accepted(h)
    require(period in DATES and official==r["filing_date"] and official>=period and ac[:10]>=period,"date scope")
    docs=[ET.fromstring(v.strip()) for v in re.findall(r"<XML>(.*?)</XML>",s,re.S)]
    prim=[x for x in docs if x.tag.rsplit("}",1)[-1]=="edgarSubmission"]; tables=[x for x in docs if x.tag.rsplit("}",1)[-1]=="informationTable"]
    require(len(prim)==len(tables)==1,"ambiguous report documents")
    x=prim[0]; hd=follow(x,"headerData"); fi=follow(hd,"filerInfo")
    require(txt(hd,"submissionType")==r["form"] and txt(follow(fi,"filer","credentials"),"cik")==r["cik"],"XML identity")
    cover=follow(x,"formData","coverPage"); sm=follow(x,"formData","summaryPage")
    require(date(txt(fi,"periodOfReport"),"%m-%d-%Y")==date(txt(cover,"reportCalendarOrQuarter"),"%m-%d-%Y")==period,"XML portfolio")
    amt=node(cover,"amendmentInfo",True); kind=txt(amt,"amendmentType") if amt is not None else ""
    no=txt(cover,"amendmentNo",True)
    require((r["form"]=="13F-HR/A")==bool(kind and no),"amendment evidence")
    require(all(c[k]==r[k] for k in ("accession","cik","filing_date","form","source")) and c["manager_cik"]==r["cik"] and c["report_date"]==period and c.get("amendment_type","")==kind and c["value_unit"]=="USD","cache filing identity")
    base={"accession":r["accession"],"cik":r["cik"],"portfolio_date":period,"official_filing_date":official,"accepted_at":ac,"knowledge_date":max(official,ac[:10]),"source":r["source"],"raw_sha256":sha(raw),"raw_compressed_sha256":sha(comp),"normalized_sha256":sha(blob),"normalized_git":cache_pin,"revision_kind":kind or "ORIGINAL","revision_no":int(no or 0),"report_type":txt(cover,"reportType"),"manager_count":int(txt(sm,"otherIncludedManagersCount"))}
    rs=[]
    for idx,row in enumerate(tables[0],1):
        require(row.tag.rsplit("}",1)[-1]=="infoTable","unexpected table element")
        v=follow(row,"shrsOrPrnAmt"); vote=follow(row,"votingAuthority")
        q=canonical_decimal(txt(v,"sshPrnamt")); value=canonical_decimal(txt(row,"value"))
        literal=txt(row,"cusip")
        rec={"ordinal":idx,"cusip":literal.upper(),"reported_cusip_literal":literal,"issuer":txt(row,"nameOfIssuer"),"class":txt(row,"titleOfClass"),"unit":txt(v,"sshPrnamtType"),"option":txt(row,"putCall",True),"quantity":q,"value_usd":value,"discretion":txt(row,"investmentDiscretion"),"other_manager":txt(row,"otherManager",True),"votes":[canonical_decimal(txt(vote,k)) for k in ("Sole","Shared","None")],"source_xml_sha256":sha(ET.tostring(row)),"first_public_disclosure_date":None,"latest_position_specific_update_date":None,"effective_date":None,"trade_date":None,"canonical_eligible":False}
        reasons=[]
        if not cusip_valid(rec["cusip"]):reasons.append("unresolved_reported_cusip")
        if rec["unit"]!="SH" or rec["option"]:reasons.append("not_ordinary_cash_shares")
        if rec["unit"]=="SH" and not rec["option"] and sum(map(dec,rec["votes"]))!=dec(q):reasons.append("voting_quantity_mismatch")
        if rec["other_manager"]:reasons.append("accession_local_manager_scope_unresolved")
        if idx<=len(c["holdings"]):
            z=c["holdings"][idx-1]
            same=all(rec[k]==str(z[k2]) for k,k2 in (("cusip","cusip"),("issuer","issuer"),("class","class"),("unit","share_type"),("option","put_call"))) and dec(q)==dec(z["shares"]) and dec(value)==dec(z["value_usd"])
            rec["normalized_ordinal_sha256"]=sha(encode(z))
            rec["normalized_cusip_case_only"]=(rec["reported_cusip_literal"]!=rec["cusip"] and rec["cusip"]==z["cusip"])
            if not same:reasons.append("normalized_ordinal_conflict")
        else:reasons.append("normalized_ordinal_missing")
        rec["hold_reasons"]=reasons
        rs.append(rec)
    cc=int(txt(sm,"tableEntryTotal")); cv=dec(txt(sm,"tableValueTotal")); actual=sum(dec(i["value_usd"]) for i in rs)
    b=[]
    if cc!=len(rs):b.append("cover_count_mismatch")
    if cv!=actual:b.append("cover_value_mismatch")
    if len(c["holdings"])!=len(rs):b.append("normalized_count_mismatch")
    if base["report_type"]!="13F HOLDINGS REPORT" or base["manager_count"]:b.append("scope_not_standalone_full_report")
    if any("normalized_ordinal" in why for i in rs for why in i["hold_reasons"]):b.append("filing_normalized_ordinal_conflict")
    counts=collections.Counter(i["cusip"] for i in rs)
    for row in rs:
        if counts[row["cusip"]]>1:row["hold_reasons"].append("repeated_reported_cusip")
        row["hold_reasons"]+=b
        row.update(base)
    return {**base,"cover_count":cc,"actual_count":len(rs),"cache_count":len(c["holdings"]),"cover_value_usd":str(cv),"actual_value_usd":str(actual),"filing_holds":b},rs
def pair(before,after,old,new):
    """Version-relative evidence only: never infer a trade or position first-ever public date."""
    reasons=[]
    if before["filing_holds"] or after["filing_holds"]:reasons.append("filing_level_hold")
    if before["cik"]!=after["cik"] or before["portfolio_date"]!=after["portfolio_date"]:reasons.append("identity_or_period_mismatch")
    if after["revision_no"]!=before["revision_no"]+1 or dt.datetime.fromisoformat(after["accepted_at"])<=dt.datetime.fromisoformat(before["accepted_at"]) or after["official_filing_date"]<before["official_filing_date"]:reasons.append("revision_chronology_unresolved")
    if after["revision_kind"] not in {"RESTATEMENT","NEW HOLDINGS"}:reasons.append("revision_type_unresolved")
    if reasons:return [],reasons
    om=collections.defaultdict(list); nm=collections.defaultdict(list)
    for i in old:om[i["cusip"]].append(i)
    for i in new:nm[i["cusip"]].append(i)
    out=[]
    for k in sorted(om.keys()|nm.keys()):
        a,b=om[k],nm[k]
        # A new-holdings amendment does not replace an omitted original.
        if after["revision_kind"]=="NEW HOLDINGS" and not b:
            # The amendment does not report an update for this original line.
            event="original_not_replaced"
        else:event=None
        hold=[]
        if len(a)>1 or len(b)>1 or any(i["hold_reasons"] for i in a+b):hold.append("source_ordinal_hold")
        if a and b and after["revision_kind"]=="NEW HOLDINGS":hold.append("new_holdings_overlap_nonadditive")
        if a and b and len(a)==len(b)==1 and any(a[0][f]!=b[0][f] for f in ("class","unit","option","discretion","other_manager")):hold.append("reported_scope_changed")
        changed_fields=[f for f in ("quantity","value_usd","votes") if len(a)==len(b)==1 and a[0][f]!=b[0][f]]
        event="held" if hold else event or ("new" if not a else "removed" if not b else "amended" if changed_fields else "unchanged")
        out.append({"cusip":k,"before_accession":before["accession"],"after_accession":after["accession"],"before_ordinals":[i["ordinal"] for i in a],"after_ordinals":[i["ordinal"] for i in b],"event":event,"changed_fields":changed_fields,"before_ordinal_pins":[i["source_xml_sha256"] for i in a],"after_ordinal_pins":[i["source_xml_sha256"] for i in b],"hold_reasons":hold,"portfolio_date":after["portfolio_date"],"source_public_day":None if event=="original_not_replaced" else after["official_filing_date"],"accepted_at":None if event=="original_not_replaced" else after["accepted_at"],"first_public_disclosure_date":None,"latest_position_specific_update_date":None,"effective_date":None,"trade_date":None,"canonical_eligible":False})
    return out,[]
def run(p,out):
    led=(p/"ledger.json.gz").read_bytes();require(sha(led)==PIN,"ledger pin")
    ledger=json.loads(gzip.decompress(led)); rows=sorted((r for r in ledger.values() if r["cik"] in SCOPE and r["filing_date"].startswith(SCOPE[r["cik"]]) and r["form"] in {"13F-HR","13F-HR/A"}),key=lambda r:r["accession"])
    require(len(rows)==15 and all(r["status"]=="archived" and len(r["normalized_files"])==1 for r in rows),"cohort denominator changed")
    tree=verify_tree_chain(p); files=[]; positions=[]; groups=collections.defaultdict(list)
    for asset,rr in sorted(collections.defaultdict(list, {a:[r for r in rows if r["release_asset_url"]==a] for a in {r["release_asset_url"] for r in rows}}).items()):
        path=p/asset.rsplit("/",1)[-1]; require(sha(path.read_bytes())==rr[0]["release_asset_sha256"],"shard pin")
        with tarfile.open(path,"r:") as tar:
            for r in rr:
                member=[m for m in tar.getmembers() if m.name==r["raw_file"]]
                require(len(member)==1 and member[0].isfile(),"raw member")
                comp=tar.extractfile(member[0]).read(); name=Path(r["normalized_files"][0]).name
                f,pos=extract(r,gzip.decompress(comp),comp,(p/name).read_bytes(),tree[name]);files.append(f);positions+=pos;groups[(f["cik"],f["portfolio_date"])].append((f,pos))
    events=[]; chains=[]
    for key,items in sorted(groups.items()):
        items.sort(key=lambda x:x[0]["revision_no"])
        for (a,ap),(b,bp) in zip(items,items[1:]):
            e,h=pair(a,b,ap,bp);events+=e
            if h:
                for row in ap+bp:
                    if "version_chain_hold" not in row["hold_reasons"]:row["hold_reasons"].append("version_chain_hold")
            else:
                for event in e:
                    if event["event"]=="held":
                        for row in ap+bp:
                            if ((row["accession"]==a["accession"] and row["ordinal"] in event["before_ordinals"]) or (row["accession"]==b["accession"] and row["ordinal"] in event["after_ordinals"])):
                                if "version_event_hold" not in row["hold_reasons"]:row["hold_reasons"].append("version_event_hold")
            chains.append({"before":a["accession"],"after":b["accession"],"pair_holds":h,"event_counts":dict(collections.Counter(i["event"] for i in e))})
    files.sort(key=lambda i:i["accession"]);positions.sort(key=lambda i:(i["accession"],i["ordinal"]))
    # Source ordinal status is noncanonical, all versions require chain review.
    holds=[{"accession":i["accession"],"ordinal":i["ordinal"],"raw_sha256":i["raw_sha256"],"source_xml_sha256":i["source_xml_sha256"],"reasons":i["hold_reasons"]} for i in positions if i["hold_reasons"]]
    payload={"filings.json":encode(files),"positions.jsonl":b"".join(map(encode,positions)),"ordinal_holds.jsonl":b"".join(map(encode,holds)),"events.jsonl":b"".join(map(encode,events)),"chains.json":encode(chains)}
    receipt={"source_ledger_sha256":PIN,"source_tree":ROOT,"filings":len(files),"ordinals":len(positions),"source_only":len(positions)-len(holds),"held":len(holds),"canonical_admitted":0,"filing_level_held":sum(bool(i["filing_holds"]) for i in files),"normalized_cusip_case_only":sum(bool(i.get("normalized_cusip_case_only")) for i in positions),"pair_counts":dict(collections.Counter(i["event"] for i in events)),"pair_held":sum(bool(i["pair_holds"]) for i in chains),"pair_total":len(chains),"hold_reason_counts":dict(collections.Counter(k for row in positions for k in row["hold_reasons"])),"by_portfolio":{d:{"filings":sum(f["portfolio_date"]==d for f in files),"ordinals":sum(i["portfolio_date"]==d for i in positions),"held":sum(i["portfolio_date"]==d and bool(i["hold_reasons"]) for i in positions)} for d in sorted(DATES)},"payload_sha256":{k:sha(v) for k,v in payload.items()}}
    payload["receipt.json"]=encode(receipt);out.mkdir(parents=True,exist_ok=True)
    for name,value in payload.items():
        dest=out/name
        if dest.exists():require(dest.read_bytes()==value,"immutable stage conflict")
        else:dest.write_bytes(value)
    return receipt
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("source",type=Path);a.add_argument("output",type=Path);args=a.parse_args();print(json.dumps(run(args.source,args.output),sort_keys=True))
