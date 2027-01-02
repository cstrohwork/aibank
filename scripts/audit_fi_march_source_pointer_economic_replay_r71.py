#!/usr/bin/env python3
"""Independent source-side FI pointer audit against exact retained March artifacts.
Only aggregate output; no private raw data, identifiers or position rows exported.
"""
import argparse,collections,hashlib,io,json,re,gzip
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from decimal import Decimal
SHA=lambda b:hashlib.sha256(b).hexdigest()
PINS=("e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2","5dc710b9d9091fcd3851b511c20598aaf4ef1eb41389319046bb0d8f10a1a7ae","6ea460105208720a632d9f0b3f27049a9b9725ddbfe7a47077a61bec682fb1c3","2cc63e73e4df57446d7cb5397c67dbc75d2e48de34ee920d2a62346439ff13d5")
DATE="2026-03-31"
def pin(p,h):
    with p.open("rb") as f: assert hashlib.file_digest(f,"sha256").hexdigest()==h
def tag(x): return x.tag.rsplit("}",1)[-1]
def text(x): return (x.text or "").strip() or None
def digest(xs): return SHA(("\n".join(sorted(xs))+"\n").encode())
def exactnum(x,y):
    if x is None or x=="":return y is None or y==""
    return y is not None and Decimal(x)==Decimal(y)
def main():
    parser=argparse.ArgumentParser()
    for x in ("fi","pointers","prior","increment","output"):parser.add_argument(x,type=Path)
    args=parser.parse_args()
    for p,h in zip((args.fi,args.pointers,args.prior,args.increment),PINS):pin(p,h)
    with ZipFile(args.pointers) as z:
        assert z.testzip() is None
        ptr={}; manifest=json.loads(z.read("PACKAGE-SHA256.json"))
        for n,p in manifest.items():
            b=z.read(n);assert SHA(b)==p["sha256"] and len(b)==p["bytes"]
        for l in z.open("combined910-private-pointers.jsonl"):
            r=json.loads(l);assert r["fi_position_id"] not in ptr and r["canonical_eligible"] is False
            ptr[r["fi_position_id"]]=r
    expected={tuple(x) for r in ptr.values() for x in r["sec_source_ordinals"]}
    assert len(ptr)==16990 and len(expected)==39232
    sec={}; ns=collections.Counter()
    for idx,path in enumerate((args.prior,args.increment)):
        with ZipFile(path) as z:
            for n in z.namelist():
                if not re.fullmatch(r"stage/march\d+-row-dispositions\.jsonl\.gz" if idx==0 else r"stage/rows-\d+\.jsonl\.gz",n):continue
                for l in gzip.GzipFile(fileobj=z.open(n)):
                    r=json.loads(l);k=(r["accession"],r["ordinal"],r["source_sha256"])
                    if k not in expected:continue
                    assert k not in sec and r["portfolio_date"]==DATE and r["family"]=="fund"
                    assert r["disposition"]=="source_witness_candidate" and r["canonical_eligible"] is False
                    assert not r["transfer_reasons" if idx==0 else "holds"]
                    assert r["asset_category"]=="EC" and r["quantity_unit"]=="NS"
                    assert Decimal(r["quantity"])>0 and Decimal(r["value_usd"])>=0
                    assert r["source_denomination_currency"] is not None
                    assert all(r[x] is None for x in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date"))
                    sec[k]=(r["all_reported_isins"],r["source_denomination_currency"],r.get("reporter_id_candidate"),r["source_denomination_basis"])
                    ns[idx]+=1
    assert set(sec)==expected
    # Exact original archive and all six manifest members; raw FI source member hashes.
    cf=collections.Counter(); smokes=collections.defaultdict(collections.Counter); matched=set(); members={}; facts=collections.Counter(); witness_scope=set(); numeric_errors=collections.Counter()
    string_fields={"ISIN-kod_instrument":"reported_isin","Valuta":"native_currency","Tillgångsslag_enligt_LVF_5_kap":"reported_asset_category","Instrumentnamn":"reported_instrument_name","Landkod_Emittent":"reported_issuer_country"}
    numeric_fields={"Antal":"reported_quantity","Nominellt_belopp":"reported_nominal_amount","Kurs_som_använts_vid_värdering_av_instrumentet":"reported_valuation_price","Valutakurs_instrument":"reported_conversion_rate_to_sek","Marknadsvärde_instrument":"market_value","Andel_av_fondförmögenhet_instrument":"pct_portfolio"}
    known={"US0378331005":"AAPL","US67066G1040":"NVDA","US78409V1044":"SPGI","US49271V1008":"KDP"}
    with ZipFile(args.fi) as z:
        assert z.testzip() is None
        base=next(n.rsplit("/",1)[0] for n in z.namelist() if n.endswith("/positions.jsonl"))
        m=json.loads(z.read(base+"/manifest.json"));assert not m["canonical_merge_performed"]
        for n,p in m["files"].items():
            with z.open(base+"/"+n) as f:
                dg=hashlib.sha256();size=0
                for b in iter(lambda:f.read(1024*1024),b""):dg.update(b);size+=len(b)
            assert dg.hexdigest()==p["sha256"] and size==p["bytes"]
        raw=ZipFile(io.BytesIO(z.read(base+"/source.zip")));assert raw.testzip() is None and len(raw.namelist())==711
        for line in z.open(base+"/positions.jsonl"):
            r=json.loads(line);cf["stage_rows"]+=1
            pid=r["position_id"]
            if pid not in ptr:continue
            q=ptr[pid];assert pid not in matched;matched.add(pid)
            assert r["source_member_sha256"]==q["fi_member_sha256"] and r["source_row"]==q["fi_source_row"] and r["portfolio_as_of_date"]==DATE
            if r["source_member"] not in members:
                b=raw.read(r["source_member"]);h=SHA(b);root=ET.fromstring(b)
                members[r["source_member"]]=(h,[{tag(c):text(c) for c in x} for x in root.iter() if tag(x)=="FinansielltInstrument"])
            h,a=members[r["source_member"]]
            assert h==q["fi_member_sha256"] and 0<r["source_row"]<=len(a)
            x=a[r["source_row"]-1]
            for k,v in string_fields.items():
                assert x.get(k)==(r[v].strip() if isinstance(r[v],str) else r[v]),"literal FI source mismatch: "+v
                facts[v]+=1
            for k,v in numeric_fields.items():
                assert exactnum(x.get(k),r[v]),"numeric FI source mismatch: "+v
                facts[v]+=1
            assert all(r[k] is None for k in ("shares","ownership_denominator_shares","original_public_filing_date","latest_position_specific_amendment_date","trade_date","effective_or_transaction_date","ultimate_parent_id"))
            assert r["market_value_currency"]=="SEK"
            cf["source_pointer_rows"]+=1
            refs={tuple(x) for x in q["sec_source_ordinals"]}
            cf["positive_witness_rows"]+=bool(refs)
            if refs:
                for k in refs:
                    isins,currency,reporter,basis=sec[k]
                    assert r["reported_isin"] in isins and r["native_currency"]==currency
                    assert reporter and reporter.startswith("series:S")
                    cf["exact_isin_native_currency_edges"]+=1
                    cf["conditional_denomination_edges"]+=basis=="direct_currencyConditional_attributes"
                witness_scope.add((r["reported_manager_observation_id"],r["holder_observation_id"],r["reported_isin"]))
            if r["reported_isin"] in known:smokes[known[r["reported_isin"]]]["pointer_rows"]+=1;smokes[known[r["reported_isin"]]]["positive_witness_rows"]+=bool(refs)
    assert matched==set(ptr) and cf["stage_rows"]==116720 and cf["positive_witness_rows"]==14096 and cf["exact_isin_native_currency_edges"]==420450
    result={"schema":"fi_march_source_pointer_economic_replay_r71","portfolio_date":DATE,"artifact_sha256":PINS[0],"private_pointer_package_sha256":PINS[1],"outer_zip_crc":True,"fi_manifest_verified_members":len(m["files"]),"raw_xml_archive_members":711,"raw_members_with_pointer_checks":len(members),"stage_counts":dict(cf),"source_fact_checks":dict(facts),"distinct_source_witnesses":len(sec),"witness_rows_by_prior_package":dict(ns),"distinct_manager_fund_source_security_literal_scopes":len(witness_scope),"test_issuer_counts":{k:dict(v) for k,v in smokes.items()},"canonical_writes":0,"canonical_eligible":0,"upstream_gets":0,"scope":"Independent raw FI source dates/fields and exact stored SEC witness edges. SEC same-security/date/denomination EC/NS is not FI ordinary equity/share-unit, market value conversion, legal entity/fund/parent or additive exposure proof. All original holds preserved. No new positions or admissions."}
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");print(json.dumps(result,sort_keys=True))
if __name__=="__main__": main()
