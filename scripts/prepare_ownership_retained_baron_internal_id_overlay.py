#!/usr/bin/env python3
"""Immutable, source-local identifier evidence overlay for the retained Baron scope.

Internal Identifier is a filer-reported token, never a CUSIP/ISIN, verified
security identity, link across registrants, or economic/position-date claim.
All existing holds remain; input snapshots and source rows are never changed.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip, hashlib, json, re, tarfile, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

CIK="0000810902"; DATES=("2025-12-31","2026-03-31","2026-06-30","2026-09-30")
NS="{http://www.sec.gov/edgar/nport}"
PRIOR_MANIFEST="8248b0cc4b015ad2ebfaa9b9de5344d390099e84ee0e81c00cb85b967186cb48"
BARON_MANIFEST="0b1282f6b38b701db7d799749f89c0c76526f063ade90a62a86191bd1598a09c"
BARON_RECEIPT="a374dcd4445db7bfb254f3c0d49ec03c15445a5a5199a068c4e226247ea2a19e"
MAIN="f76c169600c6eaacf99c44c13f6f1d2925f2dedc"
LEDGER=("3a00f69cc39da19043d8b1c1095d4abea83e3f26","47200c500c583d8929fc3bb6eaa0be5ebf1641e9a2996ebec1874b9fe9c2107d")
SCOPE="70564cb16584a44d9228fdf74f11de72e2e95c9f6fa4a05d02751c3c7e64ab63"
SHARDS={"8a71cd466ae4f40e8a7a64078aa4be47d796459009e6243fc8074e8903d68cd5","47f2f9a4c311c61cc18bb3cd6941f556a3ee9b20d4e1819482346a51fc5a4c6a","41e415e710d35dbb45a9efc2da75ec2865ae3f8204725402ca52701617358297","b14e8c952a1fdc870fa671b392314599cf9b890d645194b88f93274565c0a0b7"}
NULLS=("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")

def need(c,m):
    if not c: raise ValueError(m)
def enc(obj):return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def git(b):return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def nodup(pairs):
    d={}
    for k,v in pairs:need(k not in d,"duplicate JSON key");d[k]=v
    return d
def load(b):return json.loads(b,object_pairs_hook=nodup)
def jl(p):
    with gzip.open(p,"rb") as f:return [load(x) for x in f]
def write_jl(p,rows):
    with p.open("xb") as f, gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0) as z:
        for row in rows:z.write(enc(row)+b"\n")
def verify_manifest(root,pin,count):
    p=root/"manifest.json";need(file_sha(p)==pin,"manifest pin");d=load(p.read_bytes());need(len(d)==count,"manifest count")
    for n,v in d.items():
        q=root/n;need(q.is_file() and q.stat().st_size==v["size"] and file_sha(q)==v["sha256"],"manifest member "+n)
    return d
def local(n):return n.tag.rsplit("}",1)[-1].lower()
def one(n,name):
    ds=[x for x in n if local(x)==name.lower()];need(len(ds)==1 and ds[0].tag==NS+name,"direct namespace/cardinality "+name);return ds[0]
def text(n,name):
    x=one(n,name);need(not list(x) and x.text is not None and not x.attrib,"scalar "+name);return x.text
def header(raw,label):
    candidates=re.findall(rb"^"+re.escape(label)+rb"[ \t]*(.*?)\r?$",raw.split(b"<DOCUMENT>",1)[0],re.M)
    need(len(candidates)==1,"SGML header "+str(label));return candidates[0].decode("ascii")
def primary(raw,filing):
    need(header(raw,b"ACCESSION NUMBER:")==filing["accession"],"header accession")
    need(datetime.strptime(header(raw,b"CONFORMED PERIOD OF REPORT:"),"%Y%m%d").date().isoformat()==filing["portfolio_date"],"header period")
    need(datetime.strptime(header(raw,b"FILED AS OF DATE:"),"%Y%m%d").date().isoformat()==filing["public_filing_date"],"header filed")
    need(datetime.strptime(header(raw,b"<ACCEPTANCE-DATETIME>"),"%Y%m%d%H%M%S")==datetime.fromisoformat(filing["accepted_at"]).replace(tzinfo=None),"header accepted")
    ds=[x for x in re.findall(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.S) if re.search(rb"^<TYPE>[ \t]*NPORT-P\r?$",x,re.M)]
    need(len(ds)==1,"primary document");xs=re.findall(rb"<XML>\s*(.*?)\s*</XML>",ds[0],re.S);need(len(xs)==1,"primary XML")
    root=ET.fromstring(xs[0]);need(root.tag==NS+"edgarSubmission","primary namespace")
    head=one(root,"headerData");body=one(root,"formData");gen=one(body,"genInfo")
    need(text(head,"submissionType")=="NPORT-P" and text(gen,"regCik")==CIK and text(gen,"repPdDate")==filing["portfolio_date"] and text(gen,"seriesId")==filing["series_id"],"primary filing scope")
    # Header copies optional; if present cannot disagree or be non-direct.
    all_series=[x for x in root.iter() if local(x)=="seriesid"];need(1<=len(all_series)<=2 and all(x.tag==NS+"seriesId" and not list(x) and x.text==filing["series_id"] for x in all_series),"series corroboration")
    if len(all_series)==2:need(text(one(one(head,"filerInfo"),"seriesClassInfo"),"seriesId")==filing["series_id"],"header series corroboration")
    inv=one(body,"invstOrSecs");nodes=list(inv)
    need(all(x.tag==NS+"invstOrSec" for x in nodes) and len(nodes)==sum(local(x) in ("invstorsec","investmentorsecurity") for x in root.iter())==filing["source_position_count"],"position ordinal scope")
    return nodes
def identifiers(node):
    """Exact direct, same-namespace source attribute. No guessed normalization."""
    kids=[x for x in node if local(x)=="identifiers"]
    need(len(kids)<=1 and all(x.tag==NS+"identifiers" for x in kids),"identifier container")
    all_cont=[x for x in node.iter() if local(x)=="identifiers"]
    need(len(all_cont)==len(kids),"nested identifier container")
    if not kids:return []
    ds=list(kids[0]);need(all(x.tag.startswith(NS) and not list(x) for x in ds),"identifier nested/namespace")
    others=[x for x in ds if local(x)=="other"]
    all_others=[x for x in node.iter() if local(x)=="other" and x.get("otherDesc")=="Internal Identifier"]
    tokens=[]
    for x in others:
        if x.get("otherDesc")!="Internal Identifier":continue
        need(x.tag==NS+"other" and set(x.attrib)=={"otherDesc","value"} and not (x.text or "").strip(),"internal attribute scope")
        v=x.attrib["value"];need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",v) is not None,"internal token literal")
        tokens.append(v)
    need(len(all_others)==len(tokens),"nested internal identifier")
    need(len(tokens)<=1,"ambiguous multiple internal tokens")
    return tokens
def evidence(row,node):
    need(row["raw_source_ordinal_xml_sha256"]==sha(ET.tostring(node,encoding="utf-8")),"raw ordinal hash")
    need(text(node,"cusip")==row["cusip_reported"],"CUSIP literal")
    need(text(node,"name")==row["issuer"] and text(node,"title")==row["position_title"] and text(node,"lei")==row["issuer_lei"],"reported label/LEI literal")
    need(Decimal(text(node,"balance"))==Decimal(row["quantity"]) and Decimal(text(node,"valUSD"))==Decimal(row["value_usd"]),"raw literal arithmetic")
    need(row["canonical_eligible"] is False and all(row[k] is None for k in NULLS),"unexpected prior admission/date")
    tokens=identifiers(node)
    if row["holds"]==["unresolved_security_identifier"]:
        need(row["cusip_reported"]=="000000000" and row["isin_reported"] is None and row["security_id_candidate"] is None,"unresolved held source basis")
    if not tokens:return None
    v=tokens[0]
    return {"accession":row["accession"],"ordinal":row["ordinal"],"registrant_id":"cik:"+CIK,
      "reporter_id_candidate":row["reporter_id_candidate"],"portfolio_date":row["portfolio_date"],
      "public_filing_date":row["public_filing_date"],"accepted_at":row["accepted_at"],
      "source_local_identifier":{"namespace":"SEC NPORT filer Internal Identifier","registrant_cik":CIK,"literal":v,
         "source_locator":"formData/invstOrSecs/invstOrSec/identifiers/other[@otherDesc='Internal Identifier']/@value"},
      "source_local_key_sha256":sha(enc([CIK,"Internal Identifier",v])),
      "source_row_sha256":sha(enc(row)), "source_sha256":row["source_sha256"],
      "raw_source_ordinal_xml_sha256":row["raw_source_ordinal_xml_sha256"],
      "normalized_ordinal_sha256":row["normalized_ordinal_sha256"],"normalized_git_blob":row["normalized_git_blob"],
      "reported_cusip":row["cusip_reported"],"reported_isin":row["isin_reported"],
      "reported_issuer":row["issuer"],"reported_title":row["position_title"],"reported_issuer_lei":row["issuer_lei"],
      "asset_category":row["asset_category"],"unit":row["quantity_unit"],"source_currency":row["source_denomination_currency"],
      "existing_holds":row["holds"],"security_id_candidate":row["security_id_candidate"],
      "canonical_eligible":False,"canonical_security_id":None,"identity_review_status":"source_local_literal_only",
      **{k:None for k in NULLS}}
def groups(evidence_rows,filings):
    """No cross-registrant key or inferred absence. Highlight conflicting labels."""
    by=defaultdict(list)
    for e in evidence_rows:by[e["source_local_key_sha256"]].append(e)
    out=[]
    for key,rs in sorted(by.items()):
        need(len({(r["registrant_id"],r["source_local_identifier"]["literal"]) for r in rs})==1,"source-local namespace collision")
        refs=[{"accession":r["accession"],"ordinal":r["ordinal"],"reporter_id_candidate":r["reporter_id_candidate"],"portfolio_date":r["portfolio_date"],"row_sha256":r["source_row_sha256"],"raw_source_ordinal_xml_sha256":r["raw_source_ordinal_xml_sha256"]} for r in rs]
        labs=sorted({(r["reported_issuer"],r["reported_title"],r["reported_issuer_lei"] or "",r["asset_category"] or "",r["unit"] or "",r["source_currency"] or "",r["reported_cusip"] or "",r["reported_isin"] or "") for r in rs})
        same_scope=Counter((r["reporter_id_candidate"],r["portfolio_date"]) for r in rs)
        out.append({"source_local_key_sha256":key,"source_local_identifier":rs[0]["source_local_identifier"],"observation_refs":refs,"literal_label_basis_variants":[list(x) for x in labs],"label_or_basis_conflict_review":len(labs)>1,"same_series_portfolio_repeated":any(v>1 for v in same_scope.values()),"series_count":len({r["reporter_id_candidate"] for r in rs}),"period_count":len({r["portfolio_date"] for r in rs}),"canonical_eligible":False,"cross_period_position_identity":None,"economic_or_trade_inference":None})
    return out
def build(prior,baron,ledger_path,shards,out):
    verify_manifest(prior,PRIOR_MANIFEST,139);verify_manifest(baron,BARON_MANIFEST,52)
    receipt=baron/"stage/receipt.json";need(file_sha(receipt)==BARON_RECEIPT,"Baron receipt pin");rec=load(receipt.read_bytes())
    need(all(file_sha(baron/"stage"/n)==p for n,p in rec["payload_sha256"].items()),"Baron stage pins")
    ledger_bytes=ledger_path.read_bytes();need((git(ledger_bytes),sha(ledger_bytes))==LEDGER,"current ledger pin")
    ledger=load(gzip.decompress(ledger_bytes));need(sum(r["status"]=="archived" for r in ledger.values())==191975,"archive count")
    old=load((prior/"input/scope.json").read_bytes());old={a:r for a,r in old.items() if r["cik"]==CIK}
    cur={a:r for a,r in ledger.items() if r["cik"]==CIK and r["form"] in ("NPORT-P","NPORT-P/A") and "2025-12-31"<=r["filing_date"]<="2026-12-27"}
    need(len(cur)==28 and cur==old and sha(enc(sorted(cur)))==SCOPE,"current exact bounded scope changed")
    need(all(r["status"]=="archived" and r["form"]=="NPORT-P" for r in cur.values()) and set(r["release_asset_sha256"] for r in cur.values())==SHARDS,"current originals only")
    filings={x["accession"]:x for x in jl(baron/"stage/filings.jsonl.gz")};need(set(filings)==set(cur),"filing scope")
    rows={}
    for p in sorted((baron/"stage").glob("rows-*.jsonl.gz")):
        rr=jl(p);need(rr and len({x["accession"] for x in rr})==1,"position partition");a=rr[0]["accession"];need(a not in rows,"duplicate partition");rows[a]=rr
    need(set(rows)==set(cur) and sum(map(len,rows.values()))==1167,"original ordinal denominator")
    held={(x["accession"],x["ordinal"]):x for x in jl(baron/"stage/held-ordinals.jsonl.gz")};need(len(held)==49,"held denominator")
    ev=[];rejected=[];all_keys=set();counts=Counter();pins={}
    for s in sorted(SHARDS):
        p=shards/(s+".tar");need(file_sha(p)==s,"shard pin");pins[s]=p.stat().st_size
        with tarfile.open(p,"r:") as tf:
            names=Counter(x.name for x in tf.getmembers())
            for a,x in sorted(cur.items()):
                if x["release_asset_sha256"]!=s:continue
                f=filings[a];rr=rows[a];m=tf.getmember(x["raw_file"]);need(m.isfile() and names[m.name]==1 and m.size==x["archive_bytes"],"member scope")
                comp=tf.extractfile(m).read();raw=gzip.decompress(comp);need(len(raw)==x["raw_bytes"] and sha(raw)==x["sha256"]==f["source_sha256"] and sha(comp)==f["compressed_member_sha256"],"member/source pin");nodes=primary(raw,f)
                cpath=prior/"input/funds"/(a+".json.gz");cb=cpath.read_bytes();need(git(cb)==f["normalized_git_blob"] and sha(cb)==f["normalized_sha256"],"normalized source pin")
                cache=load(gzip.decompress(cb));need(len(cache["holdings"])==len(nodes)==len(rr) and len(nodes)==f["source_position_count"],"ordinal denominator")
                for i,(row,node,cr) in enumerate(zip(rr,nodes,cache["holdings"]),1):
                    k=(a,i);need(k not in all_keys and row["accession"]==a and row["ordinal"]==i and row["normalized_ordinal_sha256"]==sha(enc(cr)),"ordinal normalized pin")
                    need(row["source_sha256"]==f["source_sha256"] and row["reporter_id_candidate"]==f["reporter_id"] and row["portfolio_date"]==f["portfolio_date"] and row["accepted_at"]==f["accepted_at"] and row["public_filing_date"]==f["public_filing_date"],"ordinal metadata")
                    all_keys.add(k);counts["source_ordinals_checked"]+=1
                    need((k in held)==bool(row["holds"]),"prior hold join")
                    if k in held:need(all(held[k][z]==row[z] for z in ("holds","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256")),"prior hold pin")
                    e=evidence(row,node)
                    if e is not None:ev.append(e);counts["source_local_tokens"]+=1
                    if k in held:
                        if e is None:rejected.append({"accession":a,"ordinal":i,"reason":"no_exact_direct_internal_identifier","existing_holds":row["holds"]})
                        else:counts["held_identifier_witnesses"]+=1
                    elif e is not None:counts["prior_unheld_with_internal_literal"]+=1
                counts["filings_checked"]+=1
    need(len(all_keys)==1167 and counts["filings_checked"]==28 and counts["held_identifier_witnesses"]+len(rejected)==49,"scope conservation")
    ev.sort(key=lambda x:(x["accession"],x["ordinal"]));g=groups(ev,filings);need(sum(len(x["observation_refs"]) for x in g)==len(ev),"evidence conservation")
    for name,items in (("internal-identifier-evidence",ev),("source-local-identifier-groups",g),("held-no-internal-witness",rejected)):write_jl(out/(name+".jsonl.gz"),items)
    r={"schema":"retained-nport-source-local-identifier-overlay-v1","status":"source_local_identity_review_only","source_revision":MAIN,"archived_count":191975,"ledger_git_blob":LEDGER[0],"ledger_sha256":LEDGER[1],"scope_sha256":SCOPE,"prior_manifest_sha256":PRIOR_MANIFEST,"baron_manifest_sha256":BARON_MANIFEST,"baron_receipt_sha256":BARON_RECEIPT,"shard_sha256_bytes":pins,"source_filings":28,"source_ordinals":1167,"prior_unheld":1118,"prior_held":49,"prior_holds_cleared":0,"counts":dict(counts),"rejected_held_witnesses":len(rejected),"distinct_source_local_literal_groups":len(g),"group_label_or_basis_conflict":sum(x["label_or_basis_conflict_review"] for x in g),"group_same_series_period_repeat":sum(x["same_series_portfolio_repeated"] for x in g),"group_multiple_series":sum(x["series_count"]>1 for x in g),"group_multiple_periods":sum(x["period_count"]>1 for x in g),"canonical_admitted":0,"canonical_eligible":0,"payload_sha256":{p.name:file_sha(p) for p in sorted(out.iterdir())},"limits":["Internal Identifier is a source-reported local literal at a specific ordinal, not CUSIP, ISIN, master security, share class, or economic identity. No canonical holds cleared.","Different reported labels/bases or same-series repeats require review; even matching tokens and labels across dates/series do not prove economic comparability or position-specific disclosure dates.","No new originals or economic rows. Source positions remain original held source observations, no inferred removal/trade/effective date."]}
    (out/"receipt.json").write_bytes(enc(r)+b"\n");return r
def prepare(prior,baron,ledger,shards,out):
    need(not out.exists(),"immutable output exists");out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as t:
        stage=Path(t)/"stage";stage.mkdir();r=build(prior,baron,ledger,shards,stage);stage.rename(out);return r
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("prior",type=Path);p.add_argument("baron",type=Path);p.add_argument("ledger",type=Path);p.add_argument("shards",type=Path);p.add_argument("output",type=Path);a=p.parse_args();print(json.dumps(prepare(a.prior,a.baron,a.ledger,a.shards,a.output),sort_keys=True,indent=2))
