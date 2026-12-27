#!/usr/bin/env python3
"""Retained FI four-date narrow economic/source-scope witness ledger; no canonical approval."""
import argparse, collections, hashlib, io, json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
PINS={
"2025-12-31":"ec2da38ed6fedb76c3fdcb75690c2e852fffb248d3df82d6599ab364ab2b02c2",
"2026-03-31":"e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2",
"2026-06-30":"3210d0f15efbbf99ea114dc5410515469d265a2075218f42e12e81924bd9d1e5",
"2026-09-30":"6d5dbbf91c18fbbf17290783d08d10ea8515f4ffd3c81f9fb7317809ae23f98d"}
R72="d379acbeec06f9450b8813b05897d981e3acbfd51e8ee9640ea19545db431835"
R73="5b6078ad638f4bd848c95cb6a70185dfa6a7375f203a82be0cfe8c37cfae95b2"
FIELDS={"reported_asset_category":"Tillgångsslag_enligt_LVF_5_kap","reported_instrument_name":"Instrumentnamn","reported_isin":"ISIN-kod_instrument","reported_issuer_country":"Landkod_Emittent","native_currency":"Valuta","reported_quantity":"Antal","reported_nominal_amount":"Nominellt_belopp","reported_valuation_price":"Kurs_som_använts_vid_värdering_av_instrumentet","reported_conversion_rate_to_sek":"Valutakurs_instrument","market_value":"Marknadsvärde_instrument","pct_portfolio":"Andel_av_fondförmögenhet_instrument"}
NUM=set(list(FIELDS)[5:])
NULLS=("shares","trade_date","effective_or_transaction_date","original_public_filing_date","latest_position_specific_amendment_date","ultimate_parent_id","ownership_denominator_shares")
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(p,h):
    with p.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==h
def tag(x):return x.tag.rsplit("}",1)[-1]
def norm(x):return x.strip() or None if isinstance(x,str) else x
def fields(x):return {tag(c):norm(c.text) for c in x}
def dec(x):
    try:
        v=Decimal(x)
        return v if v.is_finite() else None
    except (InvalidOperation,TypeError):return None
def key(r):return tuple(r[x] for x in ("reported_manager_fi_institute","reported_manager_lei","reported_fund_fi_institute","reported_fund_isin","reported_security_isin"))
def jsonl(b):return [json.loads(x) for x in b.splitlines()]
def main():
    p=argparse.ArgumentParser()
    for n in ("dec","mar","jun","sep","r72","r73","output","receipt"):p.add_argument(n,type=Path)
    a=p.parse_args()
    pin(a.r72,R72);pin(a.r73,R73)
    with ZipFile(a.r72) as z:
        assert z.testzip() is None
        b=z.read("private-scope-pointers.jsonl")
        assert sha(b)=="51481e297974d088f3c910a8e3163544f9b716e1d63e2439704f1bb56eb8770e"
        prior={r["fi_position_id"]:r for r in jsonl(b)}
    with ZipFile(a.r73) as z:
        assert z.testzip() is None
        b=z.read("private-pointers.jsonl")
        assert sha(b)=="35b50c7f7bdb65c2fe8dba52615620bbb22e0a4fa70a0f64f331ba2020ac4311"
        selected=[r for r in jsonl(b) if len(r["same_reported_instrument_dates"])==4 and not r["repeat_instrument_dates"]]
    assert len(selected)==1139
    targets={key(prior[r["fi_position_id"]]):r["fi_position_id"] for r in selected}
    assert len(targets)==1139
    target_mgr_sec={(k[0],k[1],k[4]) for k in targets}
    all_rows=collections.defaultdict(list);vintages=[]
    for date,path in zip(PINS,[a.dec,a.mar,a.jun,a.sep]):
        pin(path,PINS[date]); metrics=collections.Counter()
        with ZipFile(path) as z:
            base=next(n.rsplit("/",1)[0] for n in z.namelist() if n.endswith("/entities.jsonl"))
            manifest=json.loads(z.read(base+"/manifest.json"));assert not manifest["canonical_merge_performed"]
            def verified(n):
                b=z.read(base+"/"+n);assert sha(b)==manifest["files"][n]["sha256"] and len(b)==manifest["files"][n]["bytes"];return b
            entities={r["entity_observation_id"]:r for r in jsonl(verified("entities.jsonl"))}
            funds={r["source_member"]:r for r in entities.values() if r["entity_type"]=="reported_ucits_fund"}
            sdoc=jsonl(verified("source_documents.jsonl"))[0]
            assert sdoc["portfolio_as_of_date"]==date and sdoc["original_public_filing_date"] is None
            raw=ZipFile(io.BytesIO(verified("source.zip")));assert raw.testzip() is None
            assert len(raw.namelist())==len(funds)==sdoc["fund_file_denominator"]
            raw_selected={};scope=collections.defaultdict(set)
            for n in raw.namelist():
                rawbytes=raw.read(n);f=funds[n];assert sha(rawbytes)==f["source_member_sha256"]
                root=ET.fromstring(rawbytes);report=fields(next(x for x in root if tag(x)=="Rapportinformation"));assert report["Kvartalsslut"]==date
                md=fields(next(x for x in root if tag(x)=="Bolagsinformation"));fd=fields(next(x for x in root if tag(x)=="Fondinformation" and len(x)))
                mi,lei,fi,fs=md.get("Fondbolag_institutnummer"),md.get("Fondbolag_LEI-kod"),fd.get("Fond_institutnummer"),fd.get("Fond_ISIN-kod")
                for ix,x in enumerate((x for x in root.iter() if tag(x)=="FinansielltInstrument"),1):
                    metrics["full_source_instrument_rows"]+=1
                    row=fields(x);isin=row.get("ISIN-kod_instrument");k=(mi,lei,fi,fs,isin)
                    if (mi,lei,isin) in target_mgr_sec:scope[(mi,lei,isin)].add((fi,fs))
                    if k in targets:
                        assert (n,ix) not in raw_selected
                        raw_selected[n,ix]=(k,row,sha(rawbytes))
                metrics["raw_members_hash_and_date_verified"]+=1
            assert len(raw_selected)==1139 and metrics["full_source_instrument_rows"]==sdoc["source_instrument_row_denominator"]
            # Read all stage rows; compare exact manifest digest, ordinals and source literals.
            h=hashlib.sha256();bytes_seen=0;found=set()
            with z.open(base+"/positions.jsonl") as f:
                for line in f:
                    h.update(line);bytes_seen+=len(line);metrics["full_stage_rows"]+=1
                    r=json.loads(line); pkey=(r["source_member"],r["source_row"])
                    if pkey not in raw_selected:continue
                    k,rr,member_sha=raw_selected[pkey]
                    assert pkey not in found;found.add(pkey)
                    assert r["source_member_sha256"]==member_sha and r["portfolio_as_of_date"]==date and r["source_document_id"]==sdoc["source_document_id"]
                    assert all(r.get(n) is None for n in NULLS)
                    assert r["market_value_currency"]=="SEK" and r["frequency"]=="quarterly"
                    for akey,rkey in FIELDS.items():
                        v,w=norm(r[akey]),rr.get(rkey)
                        assert (dec(v)==dec(w) if akey in NUM else v==w), (date,akey)
                        if akey in NUM:assert (v is None)==(w is None)
                        metrics["raw_stage_field_checks"]+=1
                    assert r["reported_isin"]==k[4]
                    quantity,price,fx,value,nominal=(dec(r[n]) for n in ("reported_quantity","reported_valuation_price","reported_conversion_rate_to_sek","market_value","reported_nominal_amount"))
                    # No currency unit is inferred from value; raw arithmetic is diagnostic, not a share test.
                    ratio_ok=None;residual=None
                    if all(v is not None and v>0 for v in (quantity,price,fx,value)):
                        residual=abs(quantity*price*fx-value)
                        ratio_ok=residual<=max(Decimal("1"),abs(value)*Decimal("0.001"))
                    no_other=scope[(k[0],k[1],k[4])]=={(k[2],k[3])}
                    econ_ok=nominal is None and isinstance(r["native_currency"],str) and len(r["native_currency"])==3 and r["reported_asset_category"]=="ÖverlåtbartVärdepapper" and ratio_ok is True
                    metrics["no_other_fund_same_manager"]+=no_other
                    metrics["positive_transferable_non_nominal_arithmetic_compatible"]+=econ_ok
                    metrics["arithmetic_compatible"]+=ratio_ok is True
                    metrics["arithmetic_not_testable"]+=ratio_ok is None
                    metrics["arithmetic_outside_diagnostic_tolerance"]+=ratio_ok is False
                    metrics["nominal_present"]+=nominal is not None
                    if date=="2026-03-31":assert r["position_id"]==targets[k]
                    all_rows[k].append({"portfolio_as_of_date":date,"source_position_id":r["position_id"],"source_document_id":r["source_document_id"],"source_member_sha256":member_sha,"source_row":r["source_row"],"source_archive_sha256":sdoc["source_sha256"],"source_public_observed_at":sdoc["public_observed_at"],"source_member_report_timestamp_text":r["source_member_report_timestamp_text"],"source_archive_latest_report_timestamp_text":r["archive_latest_report_timestamp_text"],"source_frequency":r["frequency"],"native_currency":r["native_currency"],"market_value_currency":"SEK","reported_asset_category":r["reported_asset_category"],"reported_quantity":r["reported_quantity"],"reported_nominal_amount":r["reported_nominal_amount"],"reported_valuation_price":r["reported_valuation_price"],"reported_conversion_rate_to_sek":r["reported_conversion_rate_to_sek"],"market_value":r["market_value"],"pct_portfolio":r["pct_portfolio"],"no_other_reported_fund_same_manager_security":no_other,"arithmetic_compatible_diagnostic":ratio_ok,"absolute_sek_residual":str(residual) if residual is not None else None,"positive_transferable_non_nominal_arithmetic_compatible":econ_ok,**{n:None for n in NULLS},"canonical_eligible":False,"parent_aggregation_eligible":False})
            assert len(found)==1139 and metrics["full_stage_rows"]==manifest["files"]["positions.jsonl"]["rows"]
            assert h.hexdigest()==manifest["files"]["positions.jsonl"]["sha256"] and bytes_seen==manifest["files"]["positions.jsonl"]["bytes"]
            vintages.append({"date":date,"artifact_sha256":PINS[date],"stage_positions_sha256":h.hexdigest(),"counts":dict(metrics)})
    assert len(all_rows)==1139
    summary=collections.Counter();out=[]
    for k,rows in sorted(all_rows.items()):
        assert [r["portfolio_as_of_date"] for r in rows]==list(PINS)
        no_other=all(r["no_other_reported_fund_same_manager_security"] for r in rows)
        economics=all(r["positive_transferable_non_nominal_arithmetic_compatible"] for r in rows)
        currency=len({r["native_currency"] for r in rows})==1 and rows[0]["native_currency"] is not None
        summary["four_date_no_other_fund"]+=no_other
        summary["four_date_diagnostic_compatible"]+=economics
        summary["four_date_stable_native_currency"]+=currency
        summary["all_three_source_gates"]+=no_other and economics and currency
        out.append({"march_pointer":targets[k],"reported_manager_fi_institute":k[0],"reported_manager_lei":k[1],"reported_fund_fi_institute":k[2],"reported_fund_isin":k[3],"reported_security_isin":k[4],"four_date_no_other_reported_fund":no_other,"four_date_economic_diagnostic":economics,"four_date_stable_native_currency":currency,"canonical_eligible":False,"positions":rows})
    payload="".join(json.dumps(r,sort_keys=True,separators=(",",":"),ensure_ascii=False)+"\n" for r in out).encode()
    a.output.write_bytes(payload)
    receipt={"schema":"fi_four_vintage_economic_scope_r74","previous_r72":R72,"previous_r73":R73,"vintages":vintages,"series":len(out),"source_rows":len(out)*4,"private_payload_sha256":sha(payload),"counts":dict(summary),"diagnostic_tolerance":"absolute residual <= max(1 SEK, 0.1% of positive reported SEK value); not pricing accuracy or ordinary shares","coverage":"Selected strict R73 repeated reported fund/manager/instrument witnesses only; denominator full reported XML stage per vintage, not market coverage. Unknown initial public filing, latest position amendment, trade dates, parent, shares remain null. No derived positions, rollups, legal identity or canonical acceptance; no source requests.","canonical_admission":0,"canonical_writes":0,"source_requests":0}
    a.receipt.write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n");print(json.dumps(receipt,sort_keys=True))
if __name__=="__main__":main()
