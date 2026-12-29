#!/usr/bin/env python3
"""#227 scope52: exact retained SEC primary iXBRL context packets, NOT independent review/admission.
Original archive bytes read locally; no acquisition, serving, transport or database writes.
"""
import argparse,collections,datetime as dt,gzip,hashlib,json,re,tarfile
from decimal import Decimal,InvalidOperation,localcontext
from pathlib import Path
from lxml import etree

VERSION="cs227-retained-original-context-scope52-1.0.0"
MAIN="f65decc29021e96d71a1fc53af4c0be88b0b824a"
REGISTRY="5b37b0b47f6cb1b73a4f21b6fa1cce26effc6721"
PARENT="19bbc13728c28331c23df61f73be65fc875af20f"
LEASE=[8185742909,8185743259,8185743589]
LEDGER=("f650817a462b2d11e586777cf65c69926b2678dc","05383c48150459083e3512b64ad9348b3453319907f8de2e25337a74520fc82f")
ROSTER_SHA="4d0d56ca9755f7954bc23e80faa9c98fb8184354c7a6b6aaee2d66e7ca91aae7"
SCOPE={"0001496443":("0001683168-26-008453",572,7),"0000720858":("0000720858-26-000036",578,5),"0000906709":("0001193125-26-458868",581,4)}
EXPECTED_FACT_COUNTS={"0001496443":10,"0000720858":8,"0000906709":8}
SOURCE_HEADS={572:"71caacd829e6a09fdcc311cdb970dc8ab656af1e",578:"803f9c7ea9c040585d53108bfa8af03bc711e226",581:"e16bb00c85e1acd227573508fb39a0c6505d3e96"}
PREFIX="2026-12-29-us-retained-original-context-scope52-"
XBRLI="http://www.xbrl.org/2003/instance"
IX="http://www.xbrl.org/2013/inlineXBRL"
ISO="http://www.xbrl.org/2003/iso4217"
XSI="http://www.w3.org/2001/XMLSchema-instance"
CATALOG={"version":VERSION,"scope":"three exact retained primary 10-Q originals; cache-role operands only","date_contract":"SEC official filing date distinct from acceptance local timestamp and filing reporting period; cache fact own duration exact","context_contract":"direct non-dimensional SEC CIK entity, exact start/end, exact USD simple unit, actual us-gaap namespace QName; all matching valid occurrences agree or hold","numeric_contract":"strict explicit inline-XBRL decimal transformation, exact sign/scale, Decimal arithmetic, no rounding/inference","original_match":"retained original member and strict XML primary, exact tag context and numeric tuple; not independent source acceptance, GAAP statement placement or canonical eligibility"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def stable(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(x):return digest(stable(x))
def pin(b):return dict(bytes=len(b),sha256=digest(b),git_blob=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest())
def write(p,x):
    b=(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+"\n").encode();p.write_bytes(b);return dict(path=p.name,**pin(b))
def striptext(x):
    need(x is not None and isinstance(x.text,str),"missing_text")
    return x.text.strip()
def direct(el,tag):
    v=el.findall(tag);need(len(v)==1,"single_element:"+tag);return v[0]
def qname(el,s):
    need(isinstance(s,str) and s.count(":")==1,"qualified_name")
    prefix,local=s.split(":");need(prefix in el.nsmap and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*",local) is not None,"qualified_name_namespace")
    return el.nsmap[prefix],local
def day(v):
    need(isinstance(v,str) and dt.date.fromisoformat(v).isoformat()==v,"invalid_date");return v
def header_literal(h,key,pattern):
    m=re.findall(rb"(?m)^\s*"+re.escape(key.encode())+rb"[ \t]*("+pattern+rb")[ \t]*\r?$",h)
    need(len(m)==1,"header_literal:"+key);return m[0].decode("ascii")
def parse_archive(raw,r):
    need(pin(raw)["sha256"]==r["sha256"] and len(raw)==r["raw_bytes"],"raw_archive_sha")
    h=raw.split(b"<DOCUMENT>",1)[0]
    acc=header_literal(h,"ACCESSION NUMBER:",rb"[0-9]{10}-[0-9]{2}-[0-9]{6}")
    form=header_literal(h,"CONFORMED SUBMISSION TYPE:",rb"10-Q")
    filed=header_literal(h,"FILED AS OF DATE:",rb"[0-9]{8}")
    pe=header_literal(h,"CONFORMED PERIOD OF REPORT:",rb"[0-9]{8}")
    cik=header_literal(h,"CENTRAL INDEX KEY:",rb"[0-9]{10}")
    ac=re.findall(rb"(?m)^<ACCEPTANCE-DATETIME>([0-9]{14})\r?$",h);need(len(ac)==1,"header_acceptance")
    accepted=dt.datetime.strptime(ac[0].decode("ascii"),"%Y%m%d%H%M%S").isoformat()
    filed=dt.datetime.strptime(filed,"%Y%m%d").date().isoformat();pe=dt.datetime.strptime(pe,"%Y%m%d").date().isoformat()
    need((acc,cik,form,filed)==(r["accession"],r["cik"],r["form"],r["filing_date"]) and pe<=filed,"original_header_ledger_identity")
    ds=re.findall(rb"<DOCUMENT>\s*(.*?)</DOCUMENT>",raw,re.S)
    declared=int(header_literal(h,"PUBLIC DOCUMENT COUNT:",rb"[0-9]+"));need(len(ds)==declared,"submission_document_denominator")
    primary=[d for d in ds if re.search(rb"(?m)^<TYPE>10-Q[ \t]*\r?$",d)]
    need(len(primary)==1,"one_primary_10q")
    d=primary[0];name=header_literal(d.split(b"<TEXT>",1)[0],"<FILENAME>",rb"[A-Za-z0-9_.-]+")
    need(re.search(rb"(?m)^<SEQUENCE>1\s*$",d.split(b"<TEXT>",1)[0]) is not None,"primary_sequence")
    need(d.count(b"<TEXT>")==1 and d.count(b"</TEXT>")==1,"primary_text_wrapper")
    t=d.split(b"<TEXT>",1)[1].split(b"</TEXT>",1)[0].strip()
    need(t.startswith(b"<XBRL>") and t.endswith(b"</XBRL>"),"primary_ixbrl_wrapper")
    doc=t[len(b"<XBRL>"):-len(b"</XBRL>")].strip()
    need(b"<!DOCTYPE" not in doc.upper(),"primary_doctype_unsupported")
    root=etree.fromstring(doc,etree.XMLParser(resolve_entities=False,no_network=True,recover=False))
    need(root.tag=="{http://www.w3.org/1999/xhtml}html","primary_xhtml_root")
    return root,dict(accession=acc,cik=cik,form=form,official_filing_date=filed,acceptance_local_sec=accepted,acceptance_timezone_basis="SEC header local Eastern; not official filing date",filing_report_period=pe,header_sha256=digest(h),submission_documents=declared,primary_filename=name,primary_document_sha256=digest(doc),primary_document_bytes=len(doc),primary_locator_from_archived_filename=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-','')}/{name}",raw_sha256=digest(raw),raw_bytes=len(raw))
def context(el):
    e=direct(el,f"{{{XBRLI}}}entity");p=direct(el,f"{{{XBRLI}}}period");i=direct(e,f"{{{XBRLI}}}identifier")
    need(i.get("scheme")=="http://www.sec.gov/CIK" and re.fullmatch(r"[0-9]{10}",striptext(i)) is not None,"context_cik_scheme")
    need(len(e)==1 and len(el)==2 and len(p)==2,"context_dimensions_or_non_duration")
    start=day(striptext(direct(p,f"{{{XBRLI}}}startDate")));end=day(striptext(direct(p,f"{{{XBRLI}}}endDate")))
    need(start<=end,"duration_order")
    return striptext(i),start,end
def unit(el):
    need(len(el)==1,"unit_not_simple")
    return qname(el,striptext(direct(el,f"{{{XBRLI}}}measure")))
def decimal_ix(el):
    need(el.get(f"{{{XSI}}}nil") not in ("true","1"),"nil_fact")
    need(len(el)==0,"nested_inline_numeric_unsupported")
    text=striptext(el)
    fmt=el.get("format")
    if fmt:
        ns,local=qname(el,fmt)
        need(ns in ("http://www.xbrl.org/inlineXBRL/transformation/2010-04-20","http://www.xbrl.org/inlineXBRL/transformation/2011-07-31","http://www.xbrl.org/inlineXBRL/transformation/2015-02-26","http://www.xbrl.org/inlineXBRL/transformation/2020-02-12","http://www.xbrl.org/inlineXBRL/transformation/2022-02-16") and local in ("numdotdecimal","num-dot-decimal"),"unsupported_inline_transform")
        need(re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?",text) is not None,"invalid_decimal_lexical")
        val=Decimal(text.replace(",",""))
    else:
        need(re.fullmatch(r"-?\d+(?:\.\d+)?",text) is not None,"invalid_untransformed_decimal")
        val=Decimal(text)
    scale=el.get("scale","0");sign=el.get("sign")
    need(re.fullmatch(r"-?\d{1,2}",scale) is not None and -12<=int(scale)<=12,"unsupported_scale")
    need(sign in (None,"-") and (sign is None or val>=0),"unsupported_sign")
    dec=el.get("decimals");need(dec=="INF" or (isinstance(dec,str) and re.fullmatch(r"-?\d{1,2}",dec) is not None),"decimals_missing")
    need(el.get("precision") is None,"precision_not_supported")
    with localcontext() as ctx:
        ctx.prec=max(50,len(val.as_tuple().digits)+abs(int(scale))+5)
        v=val.scaleb(int(scale))
        if sign=="-":v=-v
    return v,text,fmt,scale,sign,dec
def id_map(els):
    out={}
    for x in els:
        k=x.get("id");need(isinstance(k,str) and k and k not in out,"missing_or_duplicate_xml_id");out[k]=x
    return out
def fact_matches(root,expected):
    """Explicit source occurrence set and conflict if any usable same-key fact disagrees."""
    need(expected["taxonomy"]=="us-gaap" and expected["unit"]=="USD","cache_fact_taxonomy_unit")
    contexts=id_map(root.iter(f"{{{XBRLI}}}context"));units=id_map(root.iter(f"{{{XBRLI}}}unit"))
    occurrences=[];invalid=[];other=collections.Counter()
    wanted=(expected["cik"],expected["start_date"],expected["end_date"])
    for x in root.iter(f"{{{IX}}}nonFraction"):
        try:ns,local=qname(x,x.get("name"))
        except ValueError:continue
        if local!=expected["tag"] or not re.fullmatch(r"https?://fasb.org/us-gaap/[0-9]{4}",ns):continue
        c=contexts.get(x.get("contextRef"))
        if c is None:other["missing_context"]+=1;continue
        try:k=context(c)
        except ValueError:other["dimensional_or_non_duration_context"]+=1;continue
        if k!=wanted:other["different_cik_or_period"]+=1;continue
        u=units.get(x.get("unitRef"))
        if u is None:invalid.append({"fact_id":x.get("id"),"reason":"missing_unit"});continue
        try:uq=unit(u)
        except ValueError as e:invalid.append({"fact_id":x.get("id"),"reason":str(e)});continue
        if uq!=(ISO,"USD"):other["other_simple_unit"]+=1;continue
        try:
            value,lex,fmt,scale,sign,dec=decimal_ix(x)
            need(isinstance(x.get("id"),str) and x.get("id"),"missing_fact_id")
            occurrences.append(dict(fact_id=x.get("id"),context_id=x.get("contextRef"),unit_id=x.get("unitRef"),taxonomy_qname=x.get("name"),taxonomy_namespace=ns,source_lexical=lex,format=fmt,scale=scale,sign=sign,decimals=dec,numeric_value=str(value),hidden=any(a.tag==f"{{{IX}}}hidden" for a in x.iterancestors()),fact_element_serialized_sha256=digest(etree.tostring(x,encoding="utf-8",with_tail=False)),context_element_serialized_sha256=digest(etree.tostring(c,encoding="utf-8",with_tail=False)),unit_element_serialized_sha256=digest(etree.tostring(u,encoding="utf-8",with_tail=False))))
        except (ValueError,InvalidOperation) as e:invalid.append({"fact_id":x.get("id"),"reason":str(e)})
    expected_v=Decimal(str(expected["value"]));need(expected_v.is_finite(),"cache_numeric_finite")
    vals={Decimal(x["numeric_value"]) for x in occurrences};ids=[x["fact_id"] for x in occurrences]
    if invalid:status="held_same_key_unsupported_occurrence"
    elif not occurrences:status="held_original_exact_context_unit_fact_missing"
    elif len(set(ids))!=len(ids):status="held_duplicate_fact_xml_id"
    elif vals!={expected_v}:status="held_original_exact_context_value_conflict"
    else:status="retained_original_exact_fact_tuple_match"
    return dict(status=status,expected_value=str(expected_v),occurrences=occurrences,unsupported_same_key_occurrences=invalid,excluded_context_counts=dict(other),canonical_eligible=False)
def packet_rows(panel,cik,accession):
    rows=[r for r in panel["rows"] if r["cik"]==cik]
    need(len(rows)+0<=7 and len({(r["period_type"],r["metric"]) for r in rows})==len(rows),"candidate_slot_conservation")
    docs={};slots=[]
    for r in rows:
        c=r["review_candidate"]
        if c["status"]!="cache_corroborated_pending_original_review":continue
        need(r["value"] is None and c["canonical_admitted"] is False and c["original_filing_authentication"]=="pending","outer_hold_preserved")
        if ("canonical_eligible" in c or "independent_review" in c):
            need(c.get("canonical_eligible") is False and c.get("independent_review")=="pending","explicit_review_hold_preserved")
        else:
            need(cik=="0001496443" and c["formula_version"]=="cs227-mixed-ytd-review-witness-44-1.0.0","legacy_scope44_only")
        key=r["period_type"]+":"+r["metric"]
        roles=[("revenue",k,e) for k,e in c["revenue_anchor_roles"].items()]
        roles += [(m,k,e) for m,z in c["raw_operand_roles"].items() for k,e in z.items()]
        allacc=set();target=set()
        for metric,role,eid in roles:
            item=panel["evidence"][eid];need(sha(item)==eid and item["kind"]=="normalized_observation","candidate_evidence_pin")
            p=item["payload"];need(len(p["inputs"])==1,"single_raw_role")
            fact=p["inputs"][0];need(fact["cik"]==cik and fact["metric"]==metric and fact["unit"]=="USD" and fact["value"]==p["value"] and fact["start_date"]==p["start_date"] and fact["end_date"]==p["end_date"],"role_fact_identity")
            allacc.add(fact["accession"])
            if fact["accession"]!=accession:continue
            target.add(eid);need(fact["form"]=="10-Q","target_form")
            t=docs.setdefault(eid,dict(evidence_id=eid,expected_cached_input=fact,candidate_role_bindings=[]))
            need(t["expected_cached_input"]==fact,"role_fact_conflict")
            b=dict(candidate_slot=key,metric=metric,source_role=role)
            need(b not in t["candidate_role_bindings"],"duplicate_role_binding");t["candidate_role_bindings"].append(b)
        if target:slots.append(dict(slot=key,prior_outer_row_sha256=sha(r),review_candidate_value=c["value"],review_candidate_status=c["status"],target_fact_ids=sorted(target),all_required_accessions=sorted(allacc),remaining_accessions=sorted(allacc-{accession}),full_original_source_review_complete=False,canonical_eligible=False))
    return docs,slots
def build(inp,ledger_path,out,shards=None):
    need(not out.exists(),"immutable_output_exists")
    rawledger=ledger_path.read_bytes();lp=pin(rawledger);need((lp["git_blob"],lp["sha256"])==LEDGER,"ledger_pin")
    ledger=json.loads(gzip.decompress(rawledger));need(len(ledger)==197749 and sum(r["status"]=="archived" for r in ledger.values())==197579,"ledger_denominator")
    rb=(inp/"roster.json").read_bytes();need(digest(rb)==ROSTER_SHA,"roster_pin");roster=json.loads(rb)
    need(len(roster)==3 and {x["cik"]:(x["accession"],x["source_pr"]) for x in roster}=={k:v[:2] for k,v in SCOPE.items()},"scope_roster")
    out.mkdir();op=[];summary=collections.Counter();sources=[]
    for q in roster:
        cik,a,pr=q["cik"],q["accession"],q["source_pr"];r=ledger[a];need(r==q["archive_ledger_entry"] and r["status"]=="archived","archive_ledger_entry")
        b=(inp/(a+".txt.gz")).read_bytes();need(pin(b)==q["raw_member_pin"] and len(b)==r["archive_bytes"],"raw_member_pin")
        if shards:
            tp=shards/(r["release_asset_sha256"]+".tar");need(digest(tp.read_bytes())==r["release_asset_sha256"],"raw_shard_digest")
            with tarfile.open(tp,"r") as t:
                matches=[x for x in t.getmembers() if x.name==r["raw_file"]];need(len(matches)==1 and t.extractfile(matches[0]).read()==b,"raw_shard_exact_member")
        raw=gzip.decompress(b);root,meta=parse_archive(raw,dict(r,accession=a))
        panel_b=(inp/q["panel"]).read_bytes();rec_b=(inp/q["receipt"]).read_bytes();need(pin(panel_b)==q["panel_pin"] and pin(rec_b)==q["receipt_pin"],"prior_panel_receipt_pin")
        panel=json.loads(panel_b);rec=json.loads(rec_b)
        need(any(x["path"]==q["panel"] and all(x[k]==q["panel_pin"][k] for k in ("bytes","sha256","git_blob")) for x in rec["cohorts"]),"prior_receipt_panel_binding")
        docs,slots=packet_rows(panel,cik,a);need(len(slots)==SCOPE[cik][2] and len(docs)==EXPECTED_FACT_COUNTS[cik],"scope_affected_slot_fact_denominator")
        facts=[]
        for eid,d in sorted(docs.items()):
            fact=d["expected_cached_input"];need(fact["accession"]==a and fact["filed"]==meta["official_filing_date"] and fact["form"]==meta["form"],"fact_header_identity")
            z=fact_matches(root,fact);facts.append(d|z);summary[z["status"]]+=1;summary["source_occurrences"]+=len(z["occurrences"]);summary["role_bindings"]+=len(d["candidate_role_bindings"])
        statuses={x["evidence_id"]:x["status"] for x in facts}
        for s in slots:
            s["target_original_fact_count"]=len(s["target_fact_ids"]);s["target_original_match_count"]=sum(statuses[e]=="retained_original_exact_fact_tuple_match" for e in s["target_fact_ids"]);s["target_document_operands_exact"]=s["target_original_match_count"]==s["target_original_fact_count"]
            need(s["remaining_accessions"],"scope_not_full_original_chain")
        summary["candidate_slots_partially_witnessed"]+=len(slots);summary["target_document_complete_slots"]+=sum(s["target_document_operands_exact"] for s in slots)
        sources.append(dict(cik=cik,accession=a,source_pr=pr,source_head=SOURCE_HEADS[pr],panel=q["panel"],panel_pin=q["panel_pin"],receipt=q["receipt"],receipt_pin=q["receipt_pin"],raw_member_pin=q["raw_member_pin"],archive_release_sha256=r["release_asset_sha256"],archive_release_url=r["release_asset_url"],raw_member_path=r["raw_file"],primary_document_sha256=meta["primary_document_sha256"],original_fact_count=len(facts),partial_candidate_slots=len(slots)))
        op.append(write(out/(PREFIX+cik+".json"),dict(schema_version=1,catalog=CATALOG,source=meta,source_pin=sources[-1],facts=facts,candidate_slots=slots,original_byte_witness_only=True,independent_review="pending",canonical_admitted=0)))
    need(summary["candidate_slots_partially_witnessed"]==16 and sum(v for k,v in summary.items() if k.startswith("held_") or k=="retained_original_exact_fact_tuple_match")==26,"scope_conservation")
    return write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,main=MAIN,registry=REGISTRY,parent=PARENT,lease_comments=LEASE,ledger_pin=lp,ledger_records=197749,ledger_archived=197579,roster_sha256=ROSTER_SHA,sources=sources,scope_issuer_denominator=3,scope_target_original_documents=3,scope_candidate_slot_denominator=16,cache_fact_denominator=sum(v for k,v in summary.items() if k.startswith("held_") or k=="retained_original_exact_fact_tuple_match"),counts=dict(summary),original_review_complete_slots=0,canonical_admitted=0,approved_us_denominator=None,estimate_rows=0,valuation_rows=0,cohorts=op,limitations=["only target document role operands; remaining original accession chains not authenticated","source XML element hashes are deterministic serialized element hashes, not raw element byte slice digests; full primary document SHA is exact","original retained byte witness is not independent source/QA admission, all previous outer held values unchanged"]))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",required=True,type=Path);p.add_argument("--ledger",required=True,type=Path);p.add_argument("--output",required=True,type=Path);p.add_argument("--shards",type=Path)
    a=p.parse_args();print(build(a.input,a.ledger,a.output,a.shards))
