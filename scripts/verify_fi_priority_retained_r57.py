#!/usr/bin/env python3
"""Source-only offline QA for three retained FI quarterly holdings vintages.
Run: python verify_fi_priority_r57.py --directory <ZIP/witness folder> --out <output directory>.
Never fetch source, mutate canonical tables, assign canonical identity, or infer dates/shares.
"""
import argparse,collections as C,hashlib as H,io,json,re,unicodedata,zipfile
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

PINS={
 17675623414:("2025-12-31",51364122693,112193,706),
 17680581748:("2026-03-31",51375168159,116720,711),
 17685804446:("2026-06-30",51388883251,122262,727),
}
WITNESS_PINS={'S000001268-2025-12-31.json': '3bd9e30fb3563ee97b2892df6643438e17ccbf58', 'S000001268-2026-06-30.json': '805738aea6274441d725c58115d175c5e99f7b89', 'S000002595-2025-12-31.json': '56b7cda2d0225115e5ea06600bf8244a84bd176b', 'S000002595-2026-06-30.json': 'ea5ef835e900e40af9ee0ae201f550ad8a4ca25b', 'S000006865-2025-12-31.json': 'ecadf39fab1ea6a1627742c5717023bd15de3e5f', 'S000006865-2026-06-30.json': 'a56cc91ee8a7137c319e2ec7d7438382853ebac7', 'S000012492-2025-12-31.json': '126db478e3ef60949b5c57f7a82766b48307105f', 'S000012492-2026-03-31.json': 'e851601a9e4bc92111c347d454c26872831a601d', 'S000012492-2026-06-30.json': '6b42365922522304d617894460bce579760535b1', 'S000020954-2025-12-31.json': '59354f42f60cba46c63d1f6701810b516cb5f5fd', 'S000020954-2026-06-30.json': '7fc03061c0089c3facd678eea05b6a65c0da0611', 'S000059561-2026-06-30.json': '856039b285cb5860fcc7f369d97bc9b4d4882edd', 'S000092001-2025-12-31.json': '9bb46c2174f158c987c1a6f9015894d4959ce730', 'S000092001-2026-06-30.json': '86b16cca9174235bc96263247d89429f41c4e4fd'}
ARTIFACT_PINS={'17675623414': 'ec2da38ed6fedb76c3fdcb75690c2e852fffb248d3df82d6599ab364ab2b02c2', '17680581748': 'e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2', '17685804446': '3210d0f15efbbf99ea114dc5410515469d265a2075218f42e12e81924bd9d1e5'}
MAIN="46dbb6f988942f0ea50dd71998922d24ace98624"
TARGETS={"US0378331005":"AAPL","US67066G1040":"NVDA","US78409V1044":"SPGI","US49271V1008":"KDP"}
def sha(b): return H.sha256(b).hexdigest()
def gitsha(b): return H.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def norm(s):
    s=unicodedata.normalize("NFKD",s or "").upper()
    s=re.sub(r"[^A-Z0-9 ]"," ",s)
    tokens=s.split()
    while tokens and tokens[-1] in {"INC","INCORPORATED","CORP","CORPORATION","CO","COMPANY","LTD","LIMITED","PLC"}: tokens.pop()
    return "".join(tokens)
def pos(v): return v is not None and v!="" and Decimal(str(v))>0
def clean(v): return v.strip() if v is not None and v.strip() else None
def eqnum(a,b): return (clean(a) is None and b is None) or (clean(a) is not None and b is not None and Decimal(a)==Decimal(str(b)))
def valid_isin(s):
    if not s or re.fullmatch("[A-Z]{2}[A-Z0-9]{9}[0-9]",s) is None:return False
    v="".join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum(int(c)*2-9 if i%2 and int(c)*2>9 else int(c)*2 if i%2 else int(c) for i,c in enumerate(v[::-1]))%10==0
def valid_lei(s):
    return bool(s and re.fullmatch("[A-Z0-9]{18}[0-9]{2}",s) and int("".join(str(ord(c)-55) if c.isalpha() else c for c in s))%97==1)
def js(obj):return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"))
def stream_json(z,n):
    with z.open(n) as f:
        for ln in f:yield json.loads(ln)
def get(z,s):
    return next(n for n in z.namelist() if n.endswith("/"+s))
def get_witness(folder):
    pins=WITNESS_PINS
    lookup=C.defaultdict(list); names=C.defaultdict(set); meta=[]
    for n,h in sorted(pins.items()):
        b=(folder/"witness"/n).read_bytes()
        assert gitsha(b)==h,(n,gitsha(b),h)
        d=json.loads(b);date=d["report_date"]
        assert d["form"] in {"NPORT-P","NPORT-P/A"} and d["filing_date"]>=date and n.endswith(date+".json")
        rows=0
        for j,x in enumerate(d["holdings"],1):
            c=x["cusip"]
            if not c or len(c)!=9 or x["asset_category"]!="EC" or x["balance_units"]!="NS" or not pos(x["balance"]) or not pos(x["reported_value_usd"]):continue
            k=(date,c.upper(),x.get("currency_code"))
            names[k].add(norm(x["issuer"]))
            lookup[k].append({"file":n,"git_blob":h,"row":j,"issuer":x["issuer"],"cusip":c,"isin":x["isin"] or None,"asset_category":"EC","balance_units":"NS","report_date":date,"filing_date":d["filing_date"],"form":d["form"],"accession":d["accession"],"source":d["source"]})
            rows+=1
        meta.append({"file":n,"git_blob":h,"portfolio_as_of_date":date,"witness_filing_date":d["filing_date"],"witness_form":d["form"],"accession":d["accession"],"all_rows":len(d["holdings"]),"positive_EC_NS":rows})
    return lookup,names,meta
def audit(path,id,lookup,names,out):
    date,run,total,fundn=PINS[id]
    b=path.read_bytes()
    assert sha(b)==ARTIFACT_PINS[str(id)]
    z=zipfile.ZipFile(io.BytesIO(b))
    assert z.testzip() is None
    manifest_name=get(z,"manifest.json"); manifest_b=z.read(manifest_name);m=json.loads(manifest_b)
    assert m["schema_version"]=="international-ownership-stage-v1" and not m["canonical_merge_performed"]
    base=manifest_name.rsplit("/",1)[0]+"/"
    for n,meta in m["files"].items():
        with z.open(base+n) as f:
            digest=H.sha256();size=0;rows=0
            for chunk in iter(lambda:f.read(2**20),b""):
                digest.update(chunk);size+=len(chunk);rows+=chunk.count(b"\n")
        assert digest.hexdigest()==meta["sha256"] and size==meta["bytes"] and (meta["rows"] is None or rows==meta["rows"]),n
    doc=next(stream_json(z,base+"source_documents.jsonl"))
    assert doc["portfolio_as_of_date"]==date and doc["source_instrument_row_denominator"]==total and doc["fund_file_denominator"]==fundn
    assert doc["source_sha256"]==m["source_sha256"]==m["files"]["source.zip"]["sha256"]
    raw=zipfile.ZipFile(io.BytesIO(z.read(base+"source.zip")))
    # Extract source literals, including source-local identity, without creating any inferred economic values.
    entity={r["entity_observation_id"]:r for r in stream_json(z,base+"entities.jsonl")}
    managers=C.Counter(r["reported_fi_institute_number"] for r in entity.values() if r["entity_type"]=="reported_fund_management_company")
    funds=[r for r in entity.values() if r["entity_type"]=="reported_ucits_fund"]
    assert len(funds)==fundn
    fund_isins=C.Counter(r.get("reported_fund_isin") for r in funds)
    held=set(r["position_id"] for r in stream_json(z,base+"quarantine.jsonl"))
    xmlnames=[n for n in raw.namelist() if n.endswith(".xml")]
    assert len(xmlnames)==fundn and len(set(xmlnames))==fundn
    seen=set(); ids=set(); count=C.Counter();scope=C.Counter();by_country=C.Counter();by_target=C.defaultdict(C.Counter);strong_funds=set();strong_isins=set();matched_funds=set();matched_isins=set();matched_fund_identities={}; strong_classes=set();raw_rows=0
    pairs=C.Counter();member=None;source_fields=0;pointer_dig=H.sha256()
    def load_member(n):
        rt=ET.fromstring(raw.read(n));ns={"x":rt.tag.split("}")[0][1:]}
        def lookup(root,k):return clean(root.findtext("x:"+k, namespaces=ns))
        assert lookup(rt.find("x:Rapportinformation",ns),"Kvartalsslut")==date
        f=rt.find("x:Fondinformation",ns);mg=rt.find("x:Bolagsinformation",ns)
        assert f is not None
        fi=lookup(f,"Fond_institutnummer");fn=lookup(f,"Fond_namn")
        # Inactive reports may omit instruments; only literal XML records count.
        ir=f.findall("x:FinansiellaInstrument/x:FinansielltInstrument",ns)
        return fi,fn,lookup(mg,"Fondbolag_namn"),lookup(f,"Fond_ISIN-kod"),lookup(mg,"Fondbolag_LEI-kod"),ir,ns,sha(raw.read(n))
    for n in xmlnames:
        fi,fn,mn,fisin,lei,ir,ns,srcsh=load_member(n)
        raw_rows+=len(ir)
        for ir0 in ir:
            i=clean(ir0.findtext("x:ISIN-kod_instrument",namespaces=ns))
            if i:pairs[(fi,i)]+=1
    assert raw_rows==total
    fk=0
    with out.open("w",encoding="utf8") as outf:
        for p in stream_json(z,base+"positions.jsonl"):
            assert p["position_id"] not in ids
            ids.add(p["position_id"])
            n=p["source_member"];row=p["source_row"]
            assert (n,row) not in seen
            seen.add((n,row))
            if n!=member:
                fi,fn,mn,fisin,lei,ir,ns,srcsh=load_member(n);member=n
            assert p["source_member_sha256"]==srcsh
            assert p["source_document_id"]==doc["source_document_id"] and p["portfolio_as_of_date"]==date
            assert 1<=row<=len(ir)
            r=ir[row-1]
            for xml,field in [("Tillgångsslag_enligt_LVF_5_kap","reported_asset_category"),("Instrumentnamn","reported_instrument_name"),("ISIN-kod_instrument","reported_isin"),("Landkod_Emittent","reported_issuer_country"),("Valuta","native_currency")]:
                assert clean(r.findtext("x:"+xml,namespaces=ns))==p[field],(id,n,row,field,r.findtext("x:"+xml,namespaces=ns),p[field])
                source_fields+=1
            for xml,field in [("Antal","reported_quantity"),("Nominellt_belopp","reported_nominal_amount"),("Kurs_som_använts_vid_värdering_av_instrumentet","reported_valuation_price"),("Valutakurs_instrument","reported_conversion_rate_to_sek"),("Marknadsvärde_instrument","market_value"),("Andel_av_fondförmögenhet_instrument","pct_portfolio")]:
                assert eqnum(r.findtext("x:"+xml,namespaces=ns),p[field]),(id,n,row,field,r.findtext("x:"+xml,namespaces=ns),p[field])
                source_fields+=1
            assert p["holder_observation_id"]=="fi-fund:"+fi and p["reported_holder_name"]==fn and p["reported_manager_name"]==mn
            assert p["market_value_currency"]=="SEK" and all(p[k] is None for k in ("shares","original_public_filing_date","latest_position_specific_amendment_date","trade_date","effective_or_transaction_date","ownership_denominator_shares","ultimate_parent_id"))
            f=entity[p["holder_observation_id"]]; manager=entity[p["reported_manager_observation_id"]]
            assert f["reported_fund_isin"]==fisin and f["source_member_sha256"]==srcsh and manager["reported_lei"]==lei
            i=p["reported_isin"];count["all_source_rows"]+=1
            if i in TARGETS:by_target[TARGETS[i]]["source_rows"]+=1
            if p["position_id"] in held or not(valid_isin(i) and p["reported_asset_category"]=="ÖverlåtbartVärdepapper" and pos(p["reported_quantity"]) and p["reported_nominal_amount"] is None and pos(p["market_value"]) and pairs[(fi,i)]==1):
                count["source_screen_excluded"]+=1;continue
            count["source_screened"]+=1;by_country[p["reported_issuer_country"]]+=1
            if i in TARGETS:by_target[TARGETS[i]]["screened"]+=1
            if i[:2] not in {"US","CA"} or p["reported_issuer_country"]!=i[:2] or p["native_currency"] not in {"USD","CAD"}:
                count["not_US_CA_country_currency_scope"]+=1;continue
            count["bounded_US_CA_candidates"]+=1
            key=(date,i[2:11],p["native_currency"]);ww=lookup[key]
            matching=[w for w in ww if norm(w["issuer"])==norm(p["reported_instrument_name"]) and (not w["isin"] or w["isin"]==i)]
            if not matching:
                count["no_same_period_exact_cusip_name_currency"]+=1;continue
            count["same_period_id_name_currency"]+=1;matched_funds.add(fi);matched_isins.add(i)
            if i in TARGETS:by_target[TARGETS[i]]["witness_match"]+=1
            if len(names[key])!=1 or not valid_isin(fisin) or fund_isins[fisin]!=1 or not valid_lei(lei) or managers[manager["reported_fi_institute_number"]]!=1 or f["nav_reconciliation_status"]!="within_two_sek":
                count["match_held_local_identity_NAV_or_witness_ambiguity"]+=1;continue
            count["narrow_review_candidates"]+=1;strong_funds.add(fi);strong_isins.add(i)
            if i in TARGETS:by_target[TARGETS[i]]["narrow"]+=1
            matched_fund_identities[fi]=(fisin,fn,lei)
            x={"artifact_id":id,"position_id":p["position_id"],"source_document_id":p["source_document_id"],"source_member":n,"source_member_sha256":srcsh,"source_row":row,"portfolio_as_of_date":date,"fund_reported_number":fi,"fund_reported_isin":fisin,"fund_reported_name":fn,"manager_reported_lei":lei,"manager_reported_identity":manager["reported_fi_institute_number"],"security_reported_isin":i,"reported_instrument_name":p["reported_instrument_name"],"source_asset_category":p["reported_asset_category"],"source_reported_quantity_not_shares":p["reported_quantity"],"source_market_value_SEK":p["market_value"],"source_currency":p["native_currency"],"source_portfolio_pct":p["pct_portfolio"],"source_archive_observed_at":p.get("public_observed_at"),"source_member_timestamp_text":p["source_member_report_timestamp_text"],"original_public_filing_date":None,"latest_position_specific_amendment_date":None,"trade_date":None,"shares":None,"canonical_security_id":None,"canonical_fund_id":None,"canonical_eligible":False,"witnesses":matching}
            line=js(x)+"\n";outf.write(line);pointer_dig.update(line.encode())
    assert len(seen)==len(ids)==raw_rows==total and held<=ids
    assert count["source_screened"]+count["source_screen_excluded"]==total
    assert count["not_US_CA_country_currency_scope"]+count["bounded_US_CA_candidates"]==count["source_screened"]
    assert count["no_same_period_exact_cusip_name_currency"]+count["same_period_id_name_currency"]==count["bounded_US_CA_candidates"]
    assert count["match_held_local_identity_NAV_or_witness_ambiguity"]+count["narrow_review_candidates"]==count["same_period_id_name_currency"]
    return {"artifact_id":id,"workflow_run_id":run,"artifact_zip_sha256":sha(b),"artifact_size":len(b),"manifest_sha256":sha(manifest_b),"payload_checks":len(m["files"]),"source_zip_sha256":m["source_sha256"],"portfolio_as_of_date":date,"source_fund_XML_files":fundn,"source_rows":total,"raw_stage_literal_field_checks":source_fields,"source_quarantine_rows":len(held),"screen_counts":dict(count),"matched_funds":len(matched_funds),"matched_isins":len(matched_isins),"narrow_funds":len(strong_funds),"narrow_isins":len(strong_isins),"narrow_fund_reported_identities":matched_fund_identities,"screened_reported_issuer_country_counts":dict(by_country),"priority_issuer_counts":{k:dict(v) for k,v in by_target.items()},"typed_pointer_index_sha256":pointer_dig.hexdigest(),"typed_pointer_index_bytes":out.stat().st_size,"canonical_eligible":0,"initial_public_filing_date":None,"latest_position_specific_amendment_date":None,"trade_date":None,"source_observed_at":doc["public_observed_at"],"archive_latest_report_timestamp_text":doc["archive_latest_report_timestamp_text"]}
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--directory",type=Path,required=True);ap.add_argument("--out",type=Path,required=True);args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    lookup,names,meta=get_witness(args.directory)
    r=[]
    for i in PINS:
        row=audit(args.directory/f"{i}.zip",i,lookup,names,args.out/f"{i}-candidate-index.jsonl");r.append(row);print(i,row["screen_counts"],flush=True)
    allids=C.defaultdict(set)
    for rr in r:
        for fi,identity in rr.pop("narrow_fund_reported_identities").items():
            allids[fi].add(tuple(identity))
    rc={"schema":"FI-retained-priority-source-only-review-r57","date":"2026-12-26","exact_main_witness_commit":MAIN,"vintages":r,"same_period_SEC_witnesses":meta,"fund_numbers_in_narrow_across_report_periods":len(allids),"fund_numbers_reported_identity_change_or_conflict":len([x for x in allids.values() if len(x)>1]),"new_source_requests":0,"new_source_observations":0,"canonical_eligible":0,"canonical_writes":0,"marketwide_denominator":None,"scope":"One published current-revision archive per exact date; instrument rows, never additive across vintages. Source funds/manager registrations not canonical identity, witness issuer/cusip/type/currency is a dated SEC comparator not class/ownership proof. No position-level shares, initial filing/amendment/trade dates or parent inference. All held.","license":"Finansinspektionen (FI) free attributed processing; cite source and actual date. https://www.fi.se/en/about-fi/about-fi.se/open-data/","narrow_gate":"Source transferable instrument, valid unique literal ISIN, positive literal quantity and SEK value, no nominal or stage quarantine; bounded US/CA issuer country and USD/CAD instrument currency; matching same-date positive SEC EC/NS witness with embedded literal CUSIP and exact normalized issuer name and currency, no conflicting witness normalized name for same key; source fund unique valid reported ISIN, manager unique registration and checksum-valid LEI, NAV residual within 2 SEK. These are held source witnesses, not canonical release-ready."}
    (args.out/"receipt.json").write_text(json.dumps(rc,indent=2,ensure_ascii=False,sort_keys=True)+"\n")
if __name__=="__main__":main()
