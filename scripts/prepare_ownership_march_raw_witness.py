#!/usr/bin/env python3
"""Offline source-witness sidecar for a bounded retained SEC cohort; never admits holdings.
Preserves position-level raw identifiers (including N-PORT ISIN attributes), exact
decimals, source ordinal and accepted/public/portfolio dates. No network or DB writes.
"""
import argparse, contextlib, gzip, hashlib, json, re, tarfile
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

DATES={"2025-12-31","2026-03-31","2026-06-30","2026-09-30"}
AC=re.compile(r"\d{10}-\d{2}-\d{6}")
SHA=re.compile(r"[0-9a-f]{64}")
NY=ZoneInfo("America/New_York")
def h(b): return hashlib.sha256(b).hexdigest()
def git(b): return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def enc(d): return (json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False)+"\n").encode()
def local(n): return n.tag.rsplit("}",1)[-1].lower()
def child(n,k): return [c for c in n if local(c)==k.lower()]
def texts(nodes): return [(n.text or "").strip() for n in nodes]
def one(values, label, optional=False):
    if not values and optional:return ""
    if len(values)!=1:raise ValueError("ambiguous_or_missing_"+label)
    return values[0]
def direct(n,k,optional=True): return one(texts(child(n,k)),k,optional)
def nested(n,k,optional=True): return one(texts(x for x in n.iter() if local(x)==k.lower()),k,optional)
def norm(x): return str(x or "").strip()
def iso(x):
    for fmt in ("%Y%m%d","%Y-%m-%d","%m-%d-%Y","%m/%d/%Y"):
        try:return datetime.strptime(x,fmt).date().isoformat()
        except ValueError: pass
    raise ValueError("invalid_calendar_day")
def number(x,optional=False):
    if x in (None,"","N/A") and optional:return None
    d=Decimal(str(x))
    if not d.is_finite():raise ValueError("nonfinite_amount")
    return d
def decstr(x):return None if x is None else format(x,"f")
def cusip_valid(s):
    if not re.fullmatch(r"[0-9A-Z*@#]{8}[0-9]",s) or s=="000000000":return False
    total=0
    for i,c in enumerate(s[:8]):
        n=int(c) if c.isdigit() else ord(c)-55 if c.isalpha() else {"*":36,"@":37,"#":38}[c]
        n*=1+i%2;total+=n//10+n%10
    return (10-total%10)%10==int(s[-1])
def isin_valid(s):
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",s):return False
    n="".join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum((v//10+v%10) for i,c in enumerate(reversed(n)) for v in [int(c)*(1+i%2)])%10==0
def lei_valid(s):
    return bool(re.fullmatch(r"[A-Z0-9]{20}",s) and s!="0"*20 and int("".join(str(ord(c)-55) if c.isalpha() else c for c in s))%97==1)
def raw_isins(n):
    # Only direct security identifiers. Never promote an underlying/derivative-leg identifier.
    out=[]
    for k in child(n,"identifiers"):
        for ident in child(k,"isin"):
            v=norm(ident.get("value")); t=norm(ident.text)
            if v and t and v!=t:raise ValueError("isin_attribute_text_conflict")
            if v or t:out.append((v or t).upper())
    return sorted(set(out))
def originals(raw,r):
    header=raw.split(b"<DOCUMENT>",1)[0]
    def hdr(pattern, label, optional=False):
        return one([v.decode("ascii") for v in re.findall(pattern,header,re.M|re.I)],label,optional)
    if len(raw)!=r["raw_bytes"] or h(raw)!=r["sha256"]: raise ValueError("original_bytes_pin")
    if hdr(rb"^ACCESSION NUMBER:[ \t]*(\S+)","accession")!=r["accession"] or hdr(rb"^CONFORMED SUBMISSION TYPE:[ \t]*(\S+)","form")!=r["form"]:raise ValueError("original_identity")
    period=iso(hdr(rb"^CONFORMED PERIOD OF REPORT:[ \t]*(\S+)","portfolio"))
    filed=iso(hdr(rb"^FILED AS OF DATE:[ \t]*(\S+)","filing"))
    a=hdr(rb"<ACCEPTANCE-DATETIME>(\d{14})\b","acceptance")
    dt=datetime.strptime(a,"%Y%m%d%H%M%S").replace(tzinfo=NY)
    if period>filed or period>dt.date().isoformat():raise ValueError("impossible_date_order")
    if filed!=r["filing_date"]:raise ValueError("official_ledger_date_conflict")
    family="firm" if r["form"].startswith("13F-") else "fund"
    roots=[]
    for m in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.I|re.S):
        block=m.group(1); kind=re.search(rb"<TYPE>\s*([^\r\n<]+)",block,re.I)
        if not kind:continue
        kind=kind.group(1).decode("ascii").strip().upper()
        if kind not in {r["form"],"INFORMATION TABLE","INFORMATION TABLE/A"}:continue
        xml=re.search(rb"<XML>\s*(.*?)\s*</XML>",block,re.I|re.S)
        if not xml:raise ValueError("missing_relevant_xml")
        roots.append((kind,ET.fromstring(xml.group(1))))
    primary=one([x for k,x in roots if k==r["form"]],"primary")
    date_tags={"reportcalendarorquarter","periodofreport"} if family=="firm" else {"reppddate","reportdate","reportingperiod"}
    declared=[iso(norm(x.text)) for x in primary.iter() if local(x) in date_tags]
    if not declared or set(declared)!={period}:raise ValueError("header_xml_portfolio_conflict")
    ciks=set(re.findall(rb"^\s*CENTRAL INDEX KEY:[ \t]*(\d+)",header,re.M|re.I))
    if r["cik"].encode() not in ciks:raise ValueError("header_reporter_cik_conflict")
    if family=="firm":
        cover=one([x for x in primary.iter() if local(x)=="coverpage"],"cover")
        manager=one(child(cover,"filingmanager"),"manager")
        # Cover reporter is the source CIK, never the accession prefix.
        pciks={x.zfill(10) for x in texts(y for y in primary.iter() if local(y)=="cik") if x.isdigit()}
        if r["cik"] not in pciks:raise ValueError("xml_reporter_cik_conflict")
        meta={"reporter_id":"cik:"+r["cik"],"reporter_name":direct(manager,"name"),"amendment_type":nested(cover,"amendmenttype").upper(),"amendment_number":direct(cover,"amendmentno") or None}
        rows=[x for k,t in roots if k in {"INFORMATION TABLE","INFORMATION TABLE/A"} for x in t if local(x)=="infotable"]
    else:
        gen=one([x for x in primary.iter() if local(x)=="geninfo"],"geninfo")
        if direct(gen,"regcik").zfill(10)!=r["cik"]:raise ValueError("xml_reporter_cik_conflict")
        series=direct(gen,"seriesid"); sname=direct(gen,"seriesname"); s_lei=direct(gen,"serieslei"); reg_lei=direct(gen,"reglei"); reg=direct(gen,"regname")
        if re.fullmatch(r"S\d{9}",series) and series!="S000000000":
            # The series in header must agree when present.
            hs=set(x.decode() for x in re.findall(rb"<SERIES-ID>(S\d+)",header))
            if hs and hs!={series}:raise ValueError("header_xml_series_conflict")
            rid="series:"+series
        elif not series and lei_valid(reg_lei) and s_lei==reg_lei and sname==reg:rid="fund:registrant:"+r["cik"]
        else:rid=None
        meta={"reporter_id":rid,"reporter_name":sname,"registrant_id":"cik:"+r["cik"],"series_id":series or None,"series_lei":s_lei or None,"registrant_lei":reg_lei or None,"amendment_type":None,"amendment_number":None}
        rows=[x for x in primary.iter() if local(x) in {"invstorsec","investmentorsecurity"}]
    meta.update(accession=r["accession"],family=family,form=r["form"],portfolio_date=period,public_filing_date=filed,accepted_at=dt.isoformat(),knowledge_date=max(filed,dt.date().isoformat()),source_uri=r["source"],source_sha256=r["sha256"],shard_sha256=r["release_asset_sha256"],raw_member=r["raw_file"])
    return meta,rows

def position(n,row,family):
    issues=[]
    def cmp(raw,normed,label):
        if norm(raw)!=norm(normed):issues.append("cache_"+label+"_mismatch")
    c=direct(n,"cusip").upper(); cache_c=norm(row.get("cusip")).upper()
    # Invalid/placeholder source CUSIP may be intentionally stripped by normalizer.
    if c!=cache_c and (cache_c or cusip_valid(c)):issues.append("cache_cusip_mismatch")
    if family=="fund":
        ids=raw_isins(n); reported=ids[0] if len(ids)==1 else None
        if len(ids)>1:issues.append("multiple_source_isins")
        cached=norm(row.get("isin")).upper()
        if cached and cached!=reported:issues.append("cache_isin_mismatch")
        issuer=direct(n,"name") or direct(n,"issuername") or direct(n,"title")
        klass=direct(n,"assetcat")
        unit=direct(n,"units"); currency=direct(n,"curcd")
        amount=number(direct(n,"valusd",False)); qty=number(direct(n,"balance"),True)
        pct=number(direct(n,"pctval"),True)
        cmp(issuer,row.get("issuer"),"issuer"); cmp(klass,row.get("asset_category"),"asset_category")
        cmp(unit,row.get("balance_units"),"units");cmp(currency,row.get("currency_code"),"currency")
        cmp(direct(n,"descothunits"),row.get("balance_units_description"),"units_description")
        if pct!=number(row.get("reported_percentage"),True):issues.append("cache_pct_mismatch")
        other={"pct_nav_reported":decstr(pct),"currency":currency or None,"asset_category":klass or None,"units_description":direct(n,"descothunits") or None,"position_title":direct(n,"title") or None,"issuer_lei":direct(n,"lei") or None,"payoff_profile":direct(n,"payoffprofile") or None,"cached_isin":cached or None,"isin_attribute_recovery":bool(reported and not cached and isin_valid(reported))}
        cq=number(row.get("balance"),True);cv=number(row.get("reported_value_usd"))
    else:
        reported=None; ids=[]; issuer=direct(n,"nameofissuer"); klass=direct(n,"titleofclass")
        unit=nested(n,"sshprnamttype"); amount=number(direct(n,"value",False)); qty=number(nested(n,"sshprnamt",False))
        raw_opt=direct(n,"putcall"); opt=raw_opt.upper(); discretion=direct(n,"investmentdiscretion")
        cmp(issuer,row.get("issuer"),"issuer");cmp(klass,row.get("class"),"class");cmp(unit,row.get("share_type"),"units");cmp(opt,norm(row.get("put_call")).upper(),"option")
        other={"class":klass,"put_call":opt,"put_call_reported":raw_opt,"investment_discretion":discretion,"other_managers":texts(child(n,"othermanager")),"currency":"USD"}
        cq=number(row.get("shares")); cv=number(row.get("value_usd"))
    if qty!=cq:issues.append("cache_quantity_mismatch")
    projected=False
    if amount!=cv:
        if family=="fund" and float(amount)==float(cv):projected=True
        else:issues.append("cache_value_mismatch")
    # CUSIP/ISIN are source-native identifiers, not resolved issuer mappings.
    if reported and not isin_valid(reported):issues.append("invalid_source_isin")
    if cusip_valid(c) and reported and isin_valid(reported) and reported[:2] in {"US","CA"} and reported[2:11]!=c:issues.append("cusip_isin_conflict")
    sid="cusip:"+c if cusip_valid(c) else "isin:"+reported if reported and isin_valid(reported) else None
    if not sid:issues.append("unresolved_security_identifier")
    return {"issuer":issuer,"cusip_reported":c or None,"isin_reported":reported,"all_reported_isins":ids,"security_id_candidate":sid,"quantity":decstr(qty),"quantity_unit":unit or None,"value_usd":decstr(amount),"cache_float_projection":projected,**other},issues

def pair_events(old,new):
    """Only explicit, sequential same-reporter same-portfolio restatement pair."""
    a,ar=old;b,br=new
    if not (a["form"]=="13F-HR" and b["form"]=="13F-HR/A" and b["amendment_type"]=="RESTATEMENT" and b["amendment_number"]=="1" and a["reporter_id"]==b["reporter_id"] and a["portfolio_date"]==b["portfolio_date"] and datetime.fromisoformat(a["accepted_at"])<datetime.fromisoformat(b["accepted_at"]) and a["public_filing_date"]<b["public_filing_date"]):raise ValueError("unverified_pair")
    def index(rows):
        result={};unresolved=[]
        for r in rows:
            k=(r["security_id_candidate"],r["quantity_unit"],r["put_call"])
            if not k[0]:unresolved.append(r);continue
            result.setdefault(k,[]).append(r)
        return result,unresolved
    x,x_unresolved=index(ar);y,y_unresolved=index(br);out=[]
    def emit_hold(p,q,reason,key=None):
        out.append({"security_id_candidate":key,"event":"held","hold_reason":reason,
          "original_accession":a["accession"],"restatement_accession":b["accession"],
          "before_ordinals":[r["ordinal"] for r in p],"after_ordinals":[r["ordinal"] for r in q],
          "portfolio_date":a["portfolio_date"],"first_public_disclosure_candidate":None,
          "latest_position_specific_update_candidate":None,"effective_date":None,"trade_date":None,
          "lineage_scope":"two_verified_archived_vintages_only"})
    # An unresolved key cannot poison other *matched* unique lines. Never infer
    # addition/removal with unresolved lines on either side of the comparison.
    if x_unresolved or y_unresolved:emit_hold(x_unresolved,y_unresolved,"unresolved_source_identity")
    for k in sorted(set(x)|set(y)):
        p=x.get(k,[]);q=y.get(k,[])
        if len(p)>1 or len(q)>1 or any(r["holds"] for r in p+q):
            emit_hold(p,q,"ambiguous_pair_line",k[0]);continue
        p=p[0] if p else None;q=q[0] if q else None
        if p and q:
            if any(p[f]!=q[f] for f in ("class","investment_discretion","other_managers")):
                emit_hold([p],[q],"changed_pair_line_scope",k[0]);continue
            event="unchanged" if all(number(p[f],True)==number(q[f],True) for f in ("quantity","value_usd")) else "amended"
        elif x_unresolved or y_unresolved:
            emit_hold([p] if p else [],[q] if q else [],"unmatched_with_unresolved_source_scope",k[0]);continue
        else:event="removed" if p else "new"
        out.append({"security_id_candidate":k[0],"event":event,"original_accession":a["accession"],"restatement_accession":b["accession"],"before_ordinal":p["ordinal"] if p else None,"after_ordinal":q["ordinal"] if q else None,"portfolio_date":a["portfolio_date"],"first_public_disclosure_candidate":a["public_filing_date"] if p else b["public_filing_date"],"latest_position_specific_update_candidate":b["public_filing_date"] if event!="unchanged" else a["public_filing_date"],"latest_source_filing_date":b["public_filing_date"],"effective_date":None,"trade_date":None,"lineage_scope":"two_verified_archived_vintages_only"})
    return out

def prepare(root,output,expected_pins):
    pins_b=(root/"pins.json").read_bytes()
    if h(pins_b)!=expected_pins:raise ValueError("pins_digest")
    pins=json.loads(pins_b)
    ledger_b=(root/"ledger.json.gz").read_bytes()
    if h(ledger_b)!=pins["ledger_sha256"] or git(ledger_b)!=pins["ledger_git_blob"]:raise ValueError("ledger_digest")
    ledger=json.loads(gzip.decompress(ledger_b)); selected={}
    for p in pins["records"]:
        path=Path(p["path"]);a=path.name.removesuffix(".json.gz")
        if not AC.fullmatch(a) or a in selected:raise ValueError("accession_set")
        r=ledger[a];lane="firm" if path.parent.name=="13f" else "fund"
        if r["status"]!="archived" or r["accession"]!=a or path.as_posix().removeprefix("CapitalSignal/data/") not in r.get("normalized_files",[]):raise ValueError("ledger_pointer")
        selected[a]=(p,r,lane)
    if not 1<=len(selected)<=114:raise ValueError("filing_bound")
    all_rows=[];filings={};rejects=[];counts=Counter();pair={};members={}
    with contextlib.ExitStack() as stack:
        for pin in sorted({r["release_asset_sha256"] for _,r,_ in selected.values()}):
            if not SHA.fullmatch(pin):raise ValueError("asset_pin")
            path=root/(pin+".tar")
            with path.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=pin:raise ValueError("shard_digest")
            t=stack.enter_context(tarfile.open(path,"r:"))
            names=Counter(m.name for m in t.getmembers())
            members[pin]=(t,names)
        for a,(p,r,lane) in sorted(selected.items()):
            context=bool(p.get("context"));counts["context_filings" if context else "candidate_filings"]+=1
            b=(root/lane/(a+".json.gz")).read_bytes()
            if git(b)!=p["sha"]:raise ValueError("normalized_git_pin")
            d=json.loads(gzip.decompress(b),parse_float=Decimal)
            if d["accession"]!=a or d["form"]!=r["form"] or d["source"]!=r["source"]:raise ValueError("normalized_identity")
            t,names=members[r["release_asset_sha256"]]; m=t.getmember(r["raw_file"])
            if not m.isfile() or names[m.name]!=1 or m.size!=r["archive_bytes"] or r["raw_bytes"]>100_000_000:raise ValueError("raw_member_pin_or_bound")
            with t.extractfile(m) as f:
                compressed=f.read(m.size+1)
            with gzip.GzipFile(fileobj=__import__("io").BytesIO(compressed)) as f:raw=f.read(r["raw_bytes"]+1)
            if len(raw)!=r["raw_bytes"] or h(raw)!=r["sha256"]:raise ValueError("raw_digest")
            total=len(d["holdings"]); counts["input_cache_rows_context" if context else "input_cache_rows"]+=total
            if sum(counts[k] for k in ("input_cache_rows","input_cache_rows_context"))>60000:raise ValueError("row_bound")
            try:
                meta,positions=originals(raw,r); meta.update(normalized_git_blob=p["sha"],compressed_member_sha256=h(compressed),context_only=context,source_position_count=len(positions),cached_position_count=total)
                if (meta["portfolio_date"],meta["public_filing_date"])!=(d["report_date"],d["filing_date"]):raise ValueError("cached_date_conflict")
                if meta["family"]!=lane or len(positions)!=total:raise ValueError("raw_cached_ordinal_count_conflict")
                if lane=="firm" and (d.get("manager_cik")!=r["cik"] or d.get("manager_name")!=meta["reporter_name"] or norm(d.get("amendment_type"))!=meta["amendment_type"]):raise ValueError("cached_manager_scope_conflict")
                if lane=="fund" and (d.get("registrant_cik")!=r["cik"] or norm(d.get("series_id"))!=norm(meta["series_id"]) or not meta["reporter_id"]):raise ValueError("cached_fund_scope_conflict")
                rows=[]
                for i,(n,row) in enumerate(zip(positions,d["holdings"]),1):
                    try: item,holds=position(n,row,lane)
                    except (ValueError,InvalidOperation,OverflowError) as e: item={"security_id_candidate":None};holds=["unresolved_row:"+str(e)]
                    item.update(accession=a,ordinal=i,portfolio_date=meta["portfolio_date"],reporter_id_candidate=meta["reporter_id"],family=lane,public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,context_only=context,holds=holds)
                    if meta["portfolio_date"] not in DATES:item["holds"].append("outside_priority_portfolio")
                    rows.append(item)
                keys=Counter((x["security_id_candidate"],x.get("quantity_unit"),x.get("put_call")) for x in rows if x["security_id_candidate"])
                for x in rows:
                    if x["security_id_candidate"] and keys[x["security_id_candidate"],x.get("quantity_unit"),x.get("put_call")]>1:x["holds"].append("multiple_same_source_instrument_lines")
                    if not context:
                        counts["raw_identity_rows"]+=1
                        counts["source_witness_held" if x["holds"] else "source_witness_candidate"]+=1
                        if x.get("isin_attribute_recovery"):
                            counts["isin_recovered"]+=1
                            if norm(x.get("cusip_reported"))=="" or not cusip_valid(norm(x.get("cusip_reported"))):
                                counts["isin_recovered_without_valid_cusip"]+=1
                            if not x["holds"]:counts["isin_recovered_candidate"]+=1
                        if x.get("cache_float_projection"):counts["raw_exact_value_float_projection"]+=1
                    if x["holds"]:rejects.append({"accession":a,"ordinal":x["ordinal"],"holds":x["holds"],"context_only":context})
                counts["date_verified_context" if context else "date_verified_filings"]+=1
                meta["disposition"]="source_witness_only"
                filings[a]=meta;all_rows.extend(rows)
                if a in {"0001619124-26-000001","0001619124-26-000005"}:pair[a]=(meta,rows)
            except (ValueError,InvalidOperation,ET.ParseError,OverflowError) as e:
                counts["filing_scope_held_rows"]+=total if not context else 0
                filings[a]={"accession":a,"disposition":"held","reason":str(e),"source_sha256":r["sha256"],"cached_position_count":total,"context_only":context}
                rejects.append({"accession":a,"ordinal":None,"holds":[str(e)],"context_only":context,"cached_rows":total})
    events=[];pair_hold=None
    if len(pair)==2:
        try:events=pair_events(pair["0001619124-26-000001"],pair["0001619124-26-000005"])
        except (ValueError,InvalidOperation) as e:pair_hold=str(e)
    else:pair_hold="missing_verified_pair"
    if counts["input_cache_rows"]!=sum(counts[k] for k in ("source_witness_candidate","source_witness_held","filing_scope_held_rows")):raise ValueError("row_denominator_not_reconciled")
    out={"filings.json":enc(filings),"rows.jsonl.gz":gzip.compress(b"".join(enc(x) for x in all_rows),mtime=0),"rejects.jsonl.gz":gzip.compress(b"".join(enc(x) for x in rejects),mtime=0),"pair-events.json":enc(events)}
    receipt={"status":"private_source_witness_not_canonical_admission","pins_sha256":expected_pins,"ledger_git_blob":pins["ledger_git_blob"],"row_counts":dict(counts),"pair_event_counts":dict(Counter(x["event"] for x in events)),"pair_hold":pair_hold,"period_lane_counts":[{"portfolio_date":k[0],"family":k[1],"filings":v} for k,v in sorted(Counter((x["portfolio_date"],x["family"]) for x in filings.values() if "portfolio_date" in x and not x["context_only"]).items())],"payload_sha256":{k:h(v) for k,v in out.items()},"canonical_admitted_rows":0,"limitations":["identity candidates not resolved issuer master","full lineage and coverage not granted","pair events describe only two verified archived vintages","trade/effective dates null; no inferred transactions"]}
    out["receipt.json"]=enc(receipt)
    if output.exists():
        if not output.is_dir() or set(p.name for p in output.iterdir())!=set(out) or any((output/k).read_bytes()!=v for k,v in out.items()):raise ValueError("immutable_output_conflict")
    else:
        with TemporaryDirectory(dir=output.parent) as tmp:
            stage=Path(tmp)/"stage";stage.mkdir()
            for k,v in out.items():(stage/k).write_bytes(v)
            stage.rename(output)
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path);p.add_argument("--pins-sha256",required=True)
    a=p.parse_args();print(json.dumps(prepare(a.input,a.output,a.pins_sha256),indent=2,sort_keys=True))
